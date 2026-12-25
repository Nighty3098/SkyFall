import gc
import io
import os
import shutil
import stat
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath, PureWindowsPath

import piexif  # noqa: F401
from docx import Document
from loguru import logger
from mutagen.flac import FLAC
from mutagen.id3 import ID3, ID3NoHeaderError
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader, PdfWriter

try:
    from pptx import Presentation

    CAN_HANDLE_PPTX = True
except ImportError:
    CAN_HANDLE_PPTX = False

try:
    from odf.opendocument import load as odf_load

    CAN_HANDLE_ODF = True
except ImportError:
    CAN_HANDLE_ODF = False


MAX_ARCHIVE_MEMBERS = 10_000
MAX_ARCHIVE_SIZE = 1_073_741_824
MAX_NESTED_ARCHIVE_DEPTH = 5
METADATA_SUPPORTED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".tif",
    ".tiff",
    ".pdf",
    ".docx",
    ".mp3",
    ".flac",
    ".xlsx",
    ".zip",
    ".pptx",
    ".ppt",
    ".odt",
    ".ods",
    ".epub",
    ".rtf",
}

_CORE_PROPERTY_FIELDS = (
    "author",
    "category",
    "comments",
    "content_status",
    "created",
    "identifier",
    "keywords",
    "language",
    "last_modified_by",
    "last_printed",
    "modified",
    "revision",
    "subject",
    "title",
    "version",
)
_XLSX_STRING_FIELDS = (
    "creator",
    "title",
    "subject",
    "description",
    "keywords",
    "category",
    "contentStatus",
    "lastModifiedBy",
    "identifier",
    "language",
    "version",
    "revision",
)
_CLEAN_XLSX_CORE_XML = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    b"<cp:coreProperties "
    b'xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
    b'metadata/core-properties" '
    b'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    b'xmlns:dcterms="http://purl.org/dc/terms/" '
    b'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
    b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    b"<dc:creator/></cp:coreProperties>"
)

_TIFF_PRIVATE_TAGS = {
    269,  # DocumentName
    270,  # ImageDescription
    271,  # Make
    272,  # Model
    285,  # PageName
    305,  # Software
    306,  # DateTime
    315,  # Artist
    316,  # HostComputer
    700,  # XMP
    18249,  # Rating
    33432,  # Copyright
    33723,  # IPTC
    34377,  # Photoshop
    34665,  # Exif IFD
    34853,  # GPS IFD
    40091,  # XPTitle
    40092,  # XPComment
    40093,  # XPAuthor
    40094,  # XPKeywords
    40095,  # XPSubject
    42016,  # ImageUniqueID
}
_IMAGE_COMMON_INFO_KEYS = {
    "aspect",
    "background",
    "bbox",
    "bits",
    "blend",
    "chromaticity",
    "compression",
    "default_image",
    "disposal",
    "dpi",
    "duration",
    "extension",
    "gamma",
    "icc_profile",
    "interlace",
    "loop",
    "palette",
    "resolution",
    "srgb",
    "transparency",
    "version",
}
_OPF_PRIVATE_FIELDS = {
    "creator",
    "contributor",
    "date",
    "publisher",
    "rights",
    "description",
}
_OPF_PRIVATE_META_TOKENS = (
    "modified",
    "timestamp",
    "creator",
    "author",
    "contributor",
    "publisher",
    "rights",
    "description",
    "date",
    "generator",
    "producer",
)


class CleanStatus(StrEnum):
    CLEANED = "cleaned"
    UNCHANGED = "unchanged"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"
    VERIFICATION_FAILED = "verification_failed"


@dataclass(frozen=True)
class CleanResult:
    status: CleanStatus
    message: str = ""
    changed: bool = False

    def __bool__(self):
        return self.changed

    @property
    def ok(self):
        return self.status is CleanStatus.CLEANED


class _VerificationError(Exception):
    pass


def _cleaned(message=""):
    return CleanResult(CleanStatus.CLEANED, message, changed=True)


def _unchanged(message=""):
    return CleanResult(CleanStatus.UNCHANGED, message, changed=False)


def _failed(message="", verification=False):
    status = CleanStatus.VERIFICATION_FAILED if verification else CleanStatus.FAILED
    return CleanResult(status, message, changed=False)


def _unsupported(message=""):
    return CleanResult(CleanStatus.UNSUPPORTED, message, changed=False)


def _ensure(condition, message):
    if not condition:
        raise _VerificationError(message)


def _remove_file_quietly(path):
    for attempt in range(2):
        try:
            os.unlink(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 0:
                gc.collect()


def _fsync_file(path):
    with open(path, "rb+") as handle:
        handle.flush()
        os.fsync(handle.fileno())


def _replace_file_atomically(source_path, writer, validator=None):
    """Write through a unique temporary sibling and replace only after validation."""
    source_path = Path(source_path)
    original_mode = stat.S_IMODE(source_path.stat().st_mode)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{source_path.name}.",
        suffix=".tmp",
        dir=str(source_path.parent),
    )
    os.close(fd)
    temporary_path = Path(temporary_name)
    ok = False
    verification_failed = False
    error = ""
    try:
        writer(temporary_path)
        os.chmod(temporary_path, original_mode)
        _fsync_file(temporary_path)
        if validator is not None:
            try:
                validator(temporary_path)
            except _VerificationError:
                verification_failed = True
                raise
            except Exception as exc:
                verification_failed = True
                raise _VerificationError(str(exc)) from exc
        os.replace(temporary_path, source_path)
        ok = True
    except _VerificationError as exc:
        verification_failed = True
        error = str(exc)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    if not ok:
        _remove_file_quietly(temporary_path)
    return ok, error, verification_failed


def _validated_zip_members(zip_ref, budget=None):
    members = zip_ref.infolist()
    if len(members) > MAX_ARCHIVE_MEMBERS:
        raise ValueError("Archive contains too many entries.")
    if budget is not None:
        budget["members"] += len(members)
        if budget["members"] > MAX_ARCHIVE_MEMBERS:
            raise ValueError("Nested archives contain too many entries.")

    total_size = 0
    seen = set()
    validated = []
    for member in members:
        name = member.filename
        path = PurePosixPath(name)
        windows_path = PureWindowsPath(name)
        parts = path.parts
        if (
            not name
            or "\x00" in name
            or ":" in name
            or "\\" in name
            or path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or any(part in {"", ".", ".."} for part in name.rstrip("/").split("/"))
        ):
            raise ValueError(f"Unsafe archive member path: {name!r}")

        normalized = "/".join(parts)
        if normalized in seen:
            raise ValueError(f"Duplicate archive member path: {name!r}")
        seen.add(normalized)

        mode = member.external_attr >> 16
        file_type = stat.S_IFMT(mode)
        is_directory = member.is_dir()
        if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError(f"Unsupported archive member type: {name!r}")
        if is_directory != (file_type == stat.S_IFDIR) and file_type:
            raise ValueError(f"Invalid archive directory entry: {name!r}")
        if not is_directory:
            total_size += member.file_size
            if total_size > MAX_ARCHIVE_SIZE:
                raise ValueError("Archive exceeds the maximum expanded size.")
        validated.append((member, parts))
    return validated


def _extract_validated_zip(zip_ref, destination, members, budget=None):
    destination = Path(destination).resolve()
    written_size = 0
    for member, parts in members:
        target = destination.joinpath(*parts)
        if not target.resolve().is_relative_to(destination):
            raise ValueError(
                f"Archive member escapes extraction directory: {member.filename!r}"
            )
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zip_ref.open(member) as source, target.open("xb") as output:
            while chunk := source.read(1024 * 1024):
                written_size += len(chunk)
                if written_size > MAX_ARCHIVE_SIZE:
                    raise ValueError("Archive exceeds the maximum expanded size.")
                if budget is not None:
                    budget["expanded"] += len(chunk)
                    if budget["expanded"] > MAX_ARCHIVE_SIZE:
                        raise ValueError(
                            "Nested archives exceed the maximum expanded size."
                        )
                output.write(chunk)


def _replace_archive_atomically(source_path, build_archive, validator=None):
    ok, error, verification_failed = _replace_file_atomically(
        source_path, build_archive, validator
    )
    if not ok:
        if verification_failed:
            raise _VerificationError(error or "Could not verify rebuilt archive.")
        raise RuntimeError(error or "Could not replace archive atomically.")
    return True


def _rewrite_archive_from_directory(
    source_path, members, extracted_root, validator=None
):
    def build_archive(temporary_path):
        with zipfile.ZipFile(temporary_path, "w") as output_zip:
            for member, parts in members:
                output_info = zipfile.ZipInfo(
                    member.filename, date_time=member.date_time
                )
                output_info.compress_type = member.compress_type
                output_info.create_system = member.create_system
                output_info.external_attr = member.external_attr
                if member.is_dir():
                    output_zip.writestr(output_info, b"")
                    continue
                cleaned_path = Path(extracted_root).joinpath(*parts)
                with (
                    cleaned_path.open("rb") as source,
                    output_zip.open(output_info, "w") as output,
                ):
                    shutil.copyfileobj(source, output, length=1024 * 1024)

    _replace_archive_atomically(source_path, build_archive, validator)


def _zip_validator(expected_names):
    def validate(temporary_path):
        with zipfile.ZipFile(temporary_path, "r") as zip_ref:
            names = [member.filename for member in zip_ref.infolist()]
            _ensure(
                names == expected_names,
                "Rebuilt archive member list changed unexpectedly.",
            )
            bad_member = zip_ref.testzip()
            _ensure(
                bad_member is None,
                f"Rebuilt archive CRC check failed: {bad_member}",
            )

    return validate


def _copy_archive_atomically(source_path, validator=None):
    def build_archive(temporary_path):
        shutil.copyfile(source_path, temporary_path)

    _replace_archive_atomically(source_path, build_archive, validator)


def _write_zip_with_replacements(source, destination, replacements):
    with (
        zipfile.ZipFile(source, "r") as source_zip,
        zipfile.ZipFile(destination, "w") as output_zip,
    ):
        for member in source_zip.infolist():
            payload = source_zip.read(member.filename)
            if member.filename in replacements:
                payload = replacements[member.filename]
            output_info = zipfile.ZipInfo(member.filename, date_time=member.date_time)
            output_info.compress_type = member.compress_type
            output_info.create_system = member.create_system
            output_info.external_attr = member.external_attr
            output_zip.writestr(output_info, payload)


def _clean_zip_detailed(zip_path, depth, budget):
    try:
        logger.info(f"Processing ZIP: {zip_path}")
        zip_path = Path(zip_path)
        if depth > MAX_NESTED_ARCHIVE_DEPTH:
            raise ValueError("Nested archive depth exceeds the maximum.")
        changed_any = False
        with tempfile.TemporaryDirectory(prefix="skyfall_zip_") as temp_dir:
            with zipfile.ZipFile(zip_path, "r") as zip_ref:
                members = _validated_zip_members(zip_ref, budget)
                _extract_validated_zip(zip_ref, temp_dir, members, budget)

            for member, parts in members:
                if member.is_dir():
                    continue
                file_path = Path(temp_dir).joinpath(*parts)
                if file_path.suffix.lower() == ".zip":
                    result = _clean_zip_detailed(file_path, depth + 1, budget)
                    if result.status in (
                        CleanStatus.FAILED,
                        CleanStatus.VERIFICATION_FAILED,
                    ):
                        raise RuntimeError(
                            f"Could not clean archive entry: {member.filename}: "
                            f"{result.message}"
                        )
                    changed_any = changed_any or result.changed
                else:
                    result = _clean_file_detailed(file_path)
                    if result.status in (
                        CleanStatus.FAILED,
                        CleanStatus.VERIFICATION_FAILED,
                    ):
                        raise RuntimeError(
                            f"Could not clean archive entry: {member.filename}: "
                            f"{result.message}"
                        )
                    changed_any = changed_any or result.changed

            expected_names = [member.filename for member, _ in members]
            validator = _zip_validator(expected_names)
            if changed_any:
                _rewrite_archive_from_directory(
                    zip_path,
                    members,
                    temp_dir,
                    validator=validator,
                )
            else:
                _copy_archive_atomically(zip_path, validator=validator)

        if changed_any:
            return _cleaned(f"Archive processed and entries cleaned: {zip_path}")
        return _unchanged(f"Archive contained no removable metadata: {zip_path}")
    except _VerificationError as exc:
        message = f"ZIP verification failed for {zip_path}: {exc}"
        logger.exception(message)
        return _failed(message, verification=True)
    except Exception as exc:
        message = f"Error processing ZIP {zip_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_zip(zip_path):
    """Unzip -> remove metadata from each supported entry -> re-zip atomically.

    Kept truthy for a successfully processed archive for backwards compatibility.
    """
    result = _clean_zip_detailed(
        zip_path,
        depth=0,
        budget={"members": 0, "expanded": 0},
    )
    return result.status in (CleanStatus.CLEANED, CleanStatus.UNCHANGED)


# ── Images ──────────────────────────────────────────────────────────────────


def _snapshot_image(path):
    with Image.open(path) as image:
        frame_count = getattr(image, "n_frames", 1)
        top_info = dict(image.info)
        frames = []
        for index in range(frame_count):
            image.seek(index)
            frame = image.copy()
            frame_info = dict(image.info)
            frames.append(
                {
                    "mode": frame.mode,
                    "size": frame.size,
                    "rgba": frame.convert("RGBA").tobytes(),
                    "palette": (
                        frame.getpalette() if frame.mode in {"P", "PA"} else None
                    ),
                    "transparency": frame_info.get("transparency"),
                    "duration": frame_info.get("duration"),
                    "disposal": frame_info.get(
                        "disposal", getattr(image, "disposal_method", None)
                    ),
                    "blend": frame_info.get("blend"),
                }
            )
        return {
            "format": image.format,
            "frame_count": frame_count,
            "mode": image.mode,
            "size": image.size,
            "frames": frames,
            "icc_profile": top_info.get("icc_profile"),
            "dpi": top_info.get("dpi"),
            "transparency": top_info.get("transparency"),
            "loop": top_info.get("loop"),
            "background": top_info.get("background"),
            "duration": top_info.get("duration"),
        }


def _dpi_equal(first, second):
    if first is None and second is None:
        return True
    if first is None or second is None:
        return False
    return all(abs(float(a) - float(b)) <= 1.0 for a, b in zip(first, second))


def _transparency_equal(first, second):
    if isinstance(first, (list, tuple)):
        first = tuple(first)
    if isinstance(second, (list, tuple)):
        second = tuple(second)
    return first == second


def _verify_image_snapshot(original, cleaned):
    _ensure(
        original["frame_count"] == cleaned["frame_count"],
        "Clean image changed the number of frames or pages.",
    )
    _ensure(
        original["format"] == cleaned["format"],
        "Clean image changed format unexpectedly.",
    )
    _ensure(
        original["icc_profile"] == cleaned["icc_profile"],
        "Clean image did not preserve ICC profile.",
    )
    _ensure(
        _dpi_equal(original["dpi"], cleaned["dpi"]),
        "Clean image did not preserve DPI metadata.",
    )
    _ensure(
        original["loop"] == cleaned["loop"],
        "Clean image did not preserve animation loop count.",
    )
    _ensure(
        original["background"] == cleaned["background"],
        "Clean image did not preserve animation background.",
    )
    _ensure(
        _transparency_equal(original["transparency"], cleaned["transparency"]),
        "Clean image did not preserve transparency.",
    )
    for index, (original_frame, cleaned_frame) in enumerate(
        zip(original["frames"], cleaned["frames"])
    ):
        _ensure(
            original_frame["size"] == cleaned_frame["size"],
            f"Clean image changed frame {index} dimensions.",
        )
        _ensure(
            original_frame["mode"] == cleaned_frame["mode"],
            f"Clean image changed frame {index} pixel mode/palette.",
        )
        _ensure(
            original_frame["palette"] == cleaned_frame["palette"],
            f"Clean image changed frame {index} palette.",
        )
        _ensure(
            original_frame["rgba"] == cleaned_frame["rgba"],
            f"Clean image changed frame {index} pixels.",
        )
        _ensure(
            _transparency_equal(
                original_frame["transparency"], cleaned_frame["transparency"]
            ),
            f"Clean image changed frame {index} transparency.",
        )
        _ensure(
            original_frame["duration"] == cleaned_frame["duration"],
            f"Clean image changed frame {index} duration.",
        )
        _ensure(
            original_frame["disposal"] == cleaned_frame["disposal"],
            f"Clean image changed frame {index} disposal method.",
        )
        _ensure(
            original_frame["blend"] == cleaned_frame["blend"],
            f"Clean image changed frame {index} blend mode.",
        )


def _image_metadata_present(image, fmt):
    info = image.info
    if fmt != "TIFF" and image.getexif():
        return True
    if fmt == "PNG":
        return any(key not in _IMAGE_COMMON_INFO_KEYS for key in info)
    if fmt == "GIF":
        if info.get("comment") or info.get("xmp"):
            return True
        extension = info.get("extension")
        if extension is not None:
            if isinstance(extension, (tuple, list)) and extension:
                identifier = extension[0]
            else:
                identifier = extension
            if not (
                isinstance(identifier, bytes)
                and identifier.startswith((b"NETSCAPE2.0", b"ANIMEXTS1.0"))
            ):
                return True
        return any(key not in _IMAGE_COMMON_INFO_KEYS for key in info)
    if fmt == "TIFF":
        if any(key not in _IMAGE_COMMON_INFO_KEYS for key in info):
            return True
        frame_count = getattr(image, "n_frames", 1)
        for index in range(frame_count):
            image.seek(index)
            tags = getattr(image, "tag_v2", {})
            if any(tag in tags for tag in _TIFF_PRIVATE_TAGS):
                return True
        image.seek(0)
        return False
    if fmt == "BMP":
        return any(key not in _IMAGE_COMMON_INFO_KEYS for key in info)
    return any(key not in _IMAGE_COMMON_INFO_KEYS for key in info)


def _image_has_metadata(path, fmt):
    with Image.open(path) as image:
        actual_format = image.format
        if fmt is not None and actual_format != fmt:
            return True
        return _image_metadata_present(image, actual_format)


def _jpeg_segments(data):
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Not a JPEG file.")
    position = 2
    segments = []
    while position < len(data):
        marker_start = position
        if data[position] != 0xFF:
            raise ValueError("Malformed JPEG marker stream.")
        while position < len(data) and data[position] == 0xFF:
            position += 1
        if position >= len(data):
            raise ValueError("Truncated JPEG marker.")
        marker = data[position]
        position += 1
        if marker == 0xD9:
            segments.append((marker, marker_start, position, b""))
            break
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            segments.append((marker, marker_start, position, b""))
            continue
        if marker == 0xDA:
            segments.append((marker, marker_start, len(data), b""))
            # Entropy-coded scan data is kept verbatim from the SOS marker onward.
            return segments, marker_start
        if position + 2 > len(data):
            raise ValueError("Truncated JPEG segment length.")
        length = int.from_bytes(data[position : position + 2], "big")
        if length < 2 or position + length > len(data):
            raise ValueError("Invalid JPEG segment length.")
        payload = data[position + 2 : position + length]
        segments.append((marker, marker_start, position + length, payload))
        position += length
    return segments, len(data)


def _strip_jpeg_metadata_bytes(data):
    segments, tail_start = _jpeg_segments(data)
    output = bytearray(data[:2])
    removed = 0
    for marker, start, end, payload in segments:
        if marker == 0xDA:
            break
        remove = False
        if marker == 0xE0:
            remove = not payload.startswith(b"JFIF\x00")
        elif marker == 0xE2:
            remove = not payload.startswith(b"ICC_PROFILE\x00")
        elif marker == 0xEE:
            remove = not payload.startswith(b"Adobe")
        elif 0xE1 <= marker <= 0xEF or marker == 0xFE:
            remove = True
        if remove:
            removed += 1
        else:
            output.extend(data[start:end])
    output.extend(data[tail_start:])
    return bytes(output), removed


def _jpeg_has_removable_metadata(data):
    segments, _tail = _jpeg_segments(data)
    for marker, _start, _end, payload in segments:
        if marker == 0xDA:
            break
        if marker == 0xE0:
            if not payload.startswith(b"JFIF\x00"):
                return True
        elif marker == 0xE2:
            if not payload.startswith(b"ICC_PROFILE\x00"):
                return True
        elif marker == 0xEE:
            if not payload.startswith(b"Adobe"):
                return True
        elif 0xE1 <= marker <= 0xEF or marker == 0xFE:
            return True
    return False


def _jpeg_snapshot(path):
    with Image.open(path) as image:
        frame_count = getattr(image, "n_frames", 1)
        frames = []
        for index in range(frame_count):
            image.seek(index)
            frames.append(
                (
                    image.mode,
                    image.size,
                    image.convert("RGB").tobytes(),
                )
            )
        return {
            "format": image.format,
            "icc_profile": image.info.get("icc_profile"),
            "dpi": image.info.get("dpi"),
            "frames": frames,
        }


def _clean_jpeg_detailed(file_path):
    try:
        logger.info(f"Stripping JPEG metadata: {file_path}")
        path = Path(file_path)
        data = path.read_bytes()
        original_snapshot = _jpeg_snapshot(path)
        if original_snapshot["format"] != "JPEG":
            return _unsupported("File is not a JPEG image.")
        if len(original_snapshot["frames"]) > 1:
            return _failed(
                "Refusing to clean multi-picture JPEG without risking frame loss."
            )
        cleaned_data, removed = _strip_jpeg_metadata_bytes(data)
        if removed == 0:
            return _unchanged("No supported removable JPEG metadata found.")

        def write_temp(temporary_path):
            with open(temporary_path, "wb") as output:
                output.write(cleaned_data)

        def validate(temporary_path):
            cleaned_bytes = Path(temporary_path).read_bytes()
            _ensure(
                not _jpeg_has_removable_metadata(cleaned_bytes),
                "JPEG metadata remains after cleaning.",
            )
            cleaned_snapshot = _jpeg_snapshot(temporary_path)
            _ensure(
                cleaned_snapshot["frames"] == original_snapshot["frames"],
                "JPEG pixel data changed during metadata removal.",
            )
            _ensure(
                cleaned_snapshot["icc_profile"] == original_snapshot["icc_profile"],
                "JPEG ICC profile changed during metadata removal.",
            )
            _ensure(
                _dpi_equal(cleaned_snapshot["dpi"], original_snapshot["dpi"]),
                "JPEG DPI metadata changed during metadata removal.",
            )
            with Image.open(temporary_path) as image:
                _ensure(
                    not image.info.get("exif")
                    and not image.info.get("xmp")
                    and not image.info.get("comment")
                    and not image.getexif(),
                    "JPEG privacy metadata remains after cleaning.",
                )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"JPEG metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"JPEG metadata removed: {file_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing JPEG {file_path}: {exc}"
        logger.exception(message)
        return _failed(message)


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_REMOVABLE_CHUNKS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"}


def _png_chunks(data):
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError("Not a PNG file.")
    position = len(_PNG_SIGNATURE)
    chunks = []
    seen_iend = False
    while position < len(data):
        if position + 8 > len(data):
            raise ValueError("Truncated PNG chunk header.")
        length = int.from_bytes(data[position : position + 4], "big")
        chunk_type = data[position + 4 : position + 8]
        end = position + 12 + length
        if end > len(data):
            raise ValueError("Truncated PNG chunk data.")
        chunks.append((chunk_type, position, end))
        position = end
        if chunk_type == b"IEND":
            seen_iend = True
            break
    if not chunks or not seen_iend:
        raise ValueError("PNG is missing IEND.")
    return chunks, position


def _png_has_removable_metadata(data):
    chunks, _end = _png_chunks(data)
    return any(chunk_type in _PNG_REMOVABLE_CHUNKS for chunk_type, _, _ in chunks)


def _strip_png_metadata_bytes(data):
    chunks, _end = _png_chunks(data)
    output = bytearray(_PNG_SIGNATURE)
    removed = 0
    for chunk_type, start, end in chunks:
        if chunk_type in _PNG_REMOVABLE_CHUNKS:
            removed += 1
        else:
            output.extend(data[start:end])
    return bytes(output), removed


def _clean_png_detailed(file_path):
    try:
        logger.info(f"Stripping PNG metadata: {file_path}")
        path = Path(file_path)
        data = path.read_bytes()
        with Image.open(path) as image:
            if image.format != "PNG":
                return _unsupported("File is not a PNG image.")
        if not _png_has_removable_metadata(data):
            return _unchanged("No supported removable PNG metadata found.")
        original_snapshot = _snapshot_image(path)
        cleaned_data, _removed = _strip_png_metadata_bytes(data)

        def write_temp(temporary_path):
            with open(temporary_path, "wb") as output:
                output.write(cleaned_data)

        def validate(temporary_path):
            _ensure(
                not _png_has_removable_metadata(Path(temporary_path).read_bytes()),
                "PNG metadata remains after cleaning.",
            )
            cleaned_snapshot = _snapshot_image(temporary_path)
            _verify_image_snapshot(original_snapshot, cleaned_snapshot)
            _ensure(
                not _image_has_metadata(temporary_path, "PNG"),
                "PNG metadata remains after cleaning.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"PNG metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"PNG metadata removed: {file_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing PNG {file_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def _clean_pillow_image_detailed(image_path, expected_format=None):
    try:
        logger.info(f"Processing image: {image_path}")
        path = Path(image_path)
        with Image.open(path) as image:
            fmt = expected_format or image.format
            if fmt is None:
                return _failed("Could not determine image format.")
            if image.format != fmt:
                return _unsupported(
                    f"File content format {image.format!r} does not match "
                    f"expected {fmt!r}."
                )
            if not _image_metadata_present(image, fmt):
                return _unchanged("No supported removable image metadata found.")
            original_snapshot = _snapshot_image(path)
            info = dict(image.info)
            frame_count = getattr(image, "n_frames", 1)
            frames = []
            durations = []
            disposals = []
            blends = []
            for index in range(frame_count):
                image.seek(index)
                frame_copy = image.copy()
                frame_info = dict(image.info)
                frame_copy.info = {}
                if fmt == "GIF" and frame_info.get("transparency") is not None:
                    frame_copy.info["transparency"] = frame_info["transparency"]
                frames.append(frame_copy)
                durations.append(frame_info.get("duration"))
                disposals.append(
                    frame_info.get("disposal", getattr(image, "disposal_method", None))
                )
                blends.append(frame_info.get("blend"))
            compression = info.get("compression")
            if fmt == "TIFF" and isinstance(compression, str):
                if compression in {"jpeg", "tiff_jpeg", "ojpeg"}:
                    return _failed(
                        "Refusing to clean JPEG-compressed TIFF: re-encoding "
                        "would lose image fidelity."
                    )

        save_options = {"format": fmt}
        if info.get("icc_profile"):
            save_options["icc_profile"] = info["icc_profile"]
        if info.get("dpi"):
            save_options["dpi"] = info["dpi"]
        if fmt in {"PNG", "GIF"} and info.get("transparency") is not None:
            save_options["transparency"] = info["transparency"]
        if fmt == "GIF":
            save_options["optimize"] = False
            save_options["comment"] = b""
            if info.get("background") is not None:
                save_options["background"] = info["background"]
        if fmt == "TIFF":
            if compression:
                save_options["compression"] = compression
        if frame_count > 1:
            save_options["save_all"] = True
            if fmt in {"GIF", "PNG"}:
                if any(value is not None for value in durations):
                    save_options["duration"] = [
                        value if value is not None else 0 for value in durations
                    ]
                if info.get("loop") is not None:
                    save_options["loop"] = info["loop"]
                if fmt == "GIF":
                    # Per-frame transparency is carried on each copied frame;
                    # a global value would override those local indices.
                    save_options.pop("transparency", None)
                if any(value is not None for value in disposals):
                    save_options["disposal"] = [
                        value if value is not None else 0 for value in disposals
                    ]
            if fmt == "PNG":
                if all(value is not None for value in blends):
                    save_options["blend"] = blends
                default_image = info.get("default_image")
                if default_image is not None:
                    save_options["default_image"] = default_image
        if frame_count > 1:
            save_options["append_images"] = frames[1:]

        def write_temp(temporary_path):
            frames[0].save(str(temporary_path), **save_options)

        def validate(temporary_path):
            cleaned_snapshot = _snapshot_image(temporary_path)
            _verify_image_snapshot(original_snapshot, cleaned_snapshot)
            _ensure(
                not _image_has_metadata(temporary_path, fmt),
                "Image metadata remains after cleaning.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(
                f"Image metadata cleaning failed or was refused for {path}: {error}"
            )
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from image: {image_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing image {image_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def _reencode_jpeg(file_path):
    """Compatibility helper: losslessly strip JPEG metadata atomically."""
    result = _clean_jpeg_detailed(file_path)
    if not result.changed:
        raise RuntimeError(
            result.message or "JPEG was not changed by metadata cleaning."
        )


def remove_exif_jpeg(file_path):
    """Strip all removable JPEG metadata atomically; return True if changed."""
    return _clean_jpeg_detailed(file_path).changed


def remove_metadata_from_jpeg(file_path):
    """Remove EXIF/XMP/IPTC/comment metadata from JPEG without re-encoding."""
    return _clean_jpeg_detailed(file_path).changed


def remove_metadata_from_image(image_path):
    """Clean images while preserving frames/pages, ICC, palette and transparency."""
    result = _clean_image_detailed(image_path)
    return result.changed


def _clean_image_detailed(image_path):
    try:
        if not isinstance(image_path, (str, bytes, os.PathLike)):
            return _unsupported("Invalid image path type.")
        path = Path(image_path)
        ext = path.suffix.lower()
        if ext in {".jpg", ".jpeg"}:
            return _clean_jpeg_detailed(path)
        if ext == ".png":
            return _clean_png_detailed(path)
        format_by_extension = {
            ".png": "PNG",
            ".gif": "GIF",
            ".bmp": "BMP",
            ".tif": "TIFF",
            ".tiff": "TIFF",
        }
        expected_format = format_by_extension.get(ext)
        if expected_format is None:
            return _unsupported(f"Unsupported image extension: {ext or '(none)'}")
        return _clean_pillow_image_detailed(path, expected_format)
    except Exception as exc:
        message = f"Error processing image {image_path}: {exc}"
        logger.exception(message)
        return _failed(message)


# ── PDF ─────────────────────────────────────────────────────────────────────


def _pdf_has_metadata(reader):
    try:
        if reader.metadata and len(reader.metadata) > 0:
            return True
    except Exception:
        return True
    try:
        if reader.xmp_metadata is not None:
            return True
    except Exception:
        return True
    try:
        root = reader.trailer.get("/Root")
        if root is not None and "/Metadata" in root.get_object():
            return True
    except Exception:
        pass
    return False


def _pdf_page_boxes(reader):
    boxes = []
    for page in reader.pages:
        box = page.mediabox
        boxes.append(
            (float(box.left), float(box.bottom), float(box.right), float(box.top))
        )
    return boxes


def _clean_pdf_detailed(pdf_path):
    try:
        logger.info(f"Processing PDF: {pdf_path}")
        path = Path(pdf_path)
        with open(path, "rb") as source:
            reader = PdfReader(source)
            has_metadata = _pdf_has_metadata(reader)
            page_count = len(reader.pages)
            page_boxes = _pdf_page_boxes(reader)
        if not has_metadata:
            return _unchanged("No removable PDF metadata found.")

        def write_temp(temporary_path):
            with open(path, "rb") as source:
                reader = PdfReader(source)
                writer = PdfWriter()
                writer.metadata = None
                for page in reader.pages:
                    writer.add_page(page)
                writer.metadata = None
                try:
                    writer._root_object.pop("/Metadata", None)
                except Exception:
                    pass
                with open(temporary_path, "wb") as output:
                    writer.write(output)
                    output.flush()
                    os.fsync(output.fileno())

        def validate(temporary_path):
            with open(temporary_path, "rb") as handle:
                cleaned_reader = PdfReader(handle)
                _ensure(
                    len(cleaned_reader.pages) == page_count,
                    "Cleaned PDF changed page count.",
                )
                _ensure(
                    _pdf_page_boxes(cleaned_reader) == page_boxes,
                    "Cleaned PDF changed page dimensions.",
                )
                _ensure(
                    not _pdf_has_metadata(cleaned_reader),
                    "PDF metadata remains after cleaning.",
                )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"PDF metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from PDF: {pdf_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing PDF {pdf_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_pdf(pdf_path):
    """Atomically rewrite a PDF without document information or XMP metadata."""
    return _clean_pdf_detailed(pdf_path).changed


# ── Office / OpenDocument ───────────────────────────────────────────────────


def _core_props_has_metadata(properties):
    for field in _CORE_PROPERTY_FIELDS:
        try:
            value = getattr(properties, field)
        except Exception:
            continue
        if isinstance(value, str):
            if value.strip():
                return True
        elif value not in (None, 0):
            return True
    return False


def _clear_core_properties_element(properties):
    element = getattr(properties, "_element", None)
    if element is None:
        return False
    children = list(element)
    if not children:
        return False
    for child in children:
        element.remove(child)
    return True


def _ooxml_core_xml_has_metadata(data):
    try:
        root = ET.fromstring(data)
    except Exception:
        return True
    for child in root.iter():
        if child is root:
            continue
        if (child.text or "").strip():
            return True
    return False


def _ooxml_core_xml_has_metadata_in_file(path):
    try:
        with zipfile.ZipFile(path, "r") as archive:
            names = archive.namelist()
            if "docProps/core.xml" not in names:
                return False
            return _ooxml_core_xml_has_metadata(archive.read("docProps/core.xml"))
    except Exception:
        # Treat unreadable/corrupt OOXML packages as potentially dirty so the
        # caller reports a failure instead of claiming no metadata was found.
        return True


def _clean_docx_detailed(docx_path):
    try:
        logger.info(f"Processing DOCX: {docx_path}")
        path = Path(docx_path)
        doc = Document(str(path))
        if not _core_props_has_metadata(doc.core_properties):
            return _unchanged("No removable DOCX metadata found.")
        original_paragraphs = [paragraph.text for paragraph in doc.paragraphs]
        _clear_core_properties_element(doc.core_properties)
        try:
            doc.settings.odd_and_even_pages_header_footer = False
        except Exception:
            pass

        def write_temp(temporary_path):
            doc.save(str(temporary_path))

        def validate(temporary_path):
            checked = Document(str(temporary_path))
            _ensure(
                not _core_props_has_metadata(checked.core_properties),
                "DOCX core properties remain after cleaning.",
            )
            _ensure(
                [paragraph.text for paragraph in checked.paragraphs]
                == original_paragraphs,
                "DOCX document content changed during cleaning.",
            )
            _ensure(
                not _ooxml_core_xml_has_metadata_in_file(temporary_path),
                "DOCX core properties part still contains metadata.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"DOCX metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from DOCX: {docx_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing DOCX {docx_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_docx(docx_path):
    """Clear DOCX core properties by atomically replacing the source file."""
    return _clean_docx_detailed(docx_path).changed


def _pptx_shape_texts(presentation):
    texts = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                texts.append(shape.text)
    return texts


def _clean_pptx_detailed(pptx_path):
    if not CAN_HANDLE_PPTX:
        logger.warning("python-pptx not installed; cannot process PPTX.")
        return _unsupported("python-pptx not installed; cannot process PPTX.")
    try:
        logger.info(f"Processing PPTX: {pptx_path}")
        path = Path(pptx_path)
        presentation = Presentation(str(path))
        if not _core_props_has_metadata(presentation.core_properties):
            return _unchanged("No removable PPTX metadata found.")
        original_texts = _pptx_shape_texts(presentation)
        original_slide_count = len(presentation.slides)
        _clear_core_properties_element(presentation.core_properties)

        def write_temp(temporary_path):
            presentation.save(str(temporary_path))

        def validate(temporary_path):
            checked = Presentation(str(temporary_path))
            _ensure(
                not _core_props_has_metadata(checked.core_properties),
                "PPTX core properties remain after cleaning.",
            )
            _ensure(
                len(checked.slides) == original_slide_count,
                "PPTX slide count changed during cleaning.",
            )
            _ensure(
                _pptx_shape_texts(checked) == original_texts,
                "PPTX slide content changed during cleaning.",
            )
            _ensure(
                not _ooxml_core_xml_has_metadata_in_file(temporary_path),
                "PPTX core properties part still contains metadata.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"PPTX metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from PPTX: {pptx_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing PPTX {pptx_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_pptx(pptx_path):
    """Clear PPTX core properties by atomically replacing the source file."""
    if not CAN_HANDLE_PPTX:
        logger.warning("python-pptx not installed; cannot process PPTX.")
        return False
    return _clean_pptx_detailed(pptx_path).changed


def remove_metadata_from_ppt(ppt_path):
    """PPT (legacy binary) is unsupported and is left unchanged."""
    logger.warning(
        f".ppt is legacy binary; recommended to convert {ppt_path} to .pptx first."
    )
    return False


def _find_odf_meta(root):
    for element in root.iter():
        if _local_name(element.tag) == "meta":
            return element
    return None


def _validate_odf_metadata(data):
    root = ET.fromstring(data)
    metadata = _find_odf_meta(root)
    _ensure(metadata is not None, "ODF meta.xml is missing office:meta.")
    _ensure(
        len(list(metadata)) == 0,
        "ODF metadata remains after cleaning.",
    )


def _clean_odf_detailed(odf_path, kind):
    if not CAN_HANDLE_ODF:
        logger.warning(f"odfpy not installed; cannot process {kind}.")
        return _unsupported(f"odfpy not installed; cannot process {kind}.")
    try:
        logger.info(f"Processing {kind}: {odf_path}")
        path = Path(odf_path)
        with tempfile.TemporaryDirectory(prefix="skyfall_odf_") as temp_dir:
            with zipfile.ZipFile(path, "r") as zip_ref:
                members = _validated_zip_members(zip_ref)
                _extract_validated_zip(zip_ref, temp_dir, members)

            expected_names = [member.filename for member, _ in members]
            meta_members = [
                (member, Path(temp_dir).joinpath(*parts))
                for member, parts in members
                if not member.is_dir() and member.filename.lower() == "meta.xml"
            ]
            if not meta_members:
                return _unchanged(f"{kind} contains no metadata part.")

            cleaned_parts = {}
            for member, meta_file in meta_members:
                original_data = meta_file.read_bytes()
                root = ET.fromstring(original_data)
                metadata = _find_odf_meta(root)
                if metadata is None:
                    _ensure(False, "ODF meta.xml is missing office:meta.")
                children = list(metadata)
                if not children:
                    continue
                for child in children:
                    metadata.remove(child)
                cleaned_data = _serialize_xml(root, original_data)
                meta_file.write_bytes(cleaned_data)
                cleaned_parts[member.filename] = cleaned_data

            if not cleaned_parts:
                return _unchanged(f"No removable {kind} metadata found.")

            expected_mimetype = None
            for member, _parts in members:
                if member.filename.lower() == "mimetype":
                    expected_mimetype = (
                        member.filename == expected_names[0]
                        if expected_names
                        else False,
                        member.compress_type,
                    )
                    break

            def validate(temporary_path):
                with zipfile.ZipFile(temporary_path, "r") as archive:
                    infos = archive.infolist()
                    names = [info.filename for info in infos]
                    _ensure(
                        names == expected_names,
                        f"Rebuilt {kind} changed its member list.",
                    )
                    bad_member = archive.testzip()
                    _ensure(
                        bad_member is None,
                        f"Rebuilt {kind} CRC check failed: {bad_member}",
                    )
                    if expected_mimetype is not None:
                        is_first, compression = expected_mimetype
                        mimetype_info = next(
                            info
                            for info in infos
                            if info.filename.lower() == "mimetype"
                        )
                        if is_first:
                            _ensure(
                                infos[0].filename.lower() == "mimetype",
                                f"{kind} mimetype is no longer the first entry.",
                            )
                        _ensure(
                            mimetype_info.compress_type == compression,
                            f"{kind} mimetype compression changed.",
                        )
                    for name, cleaned_data in cleaned_parts.items():
                        actual_data = archive.read(name)
                        _ensure(
                            actual_data == cleaned_data,
                            f"Rebuilt {kind} metadata part changed: {name}",
                        )
                        _validate_odf_metadata(actual_data)
                checked = odf_load(str(temporary_path))
                _ensure(
                    not list(checked.meta.childNodes),
                    f"{kind} metadata remains after cleaning.",
                )

            _rewrite_archive_from_directory(
                path,
                members,
                temp_dir,
                validator=validate,
            )
        logger.info(f"Metadata removed from {kind}: {odf_path}")
        return _cleaned()
    except _VerificationError as exc:
        message = f"{kind} verification failed for {odf_path}: {exc}"
        logger.error(message)
        return _failed(message, verification=True)
    except Exception as exc:
        message = f"Error processing {kind} {odf_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_odt(odt_path):
    """Remove OpenDocument text metadata atomically."""
    if not CAN_HANDLE_ODF:
        logger.warning("odfpy not installed; cannot process ODT.")
        return False
    return _clean_odf_detailed(odt_path, "ODT").changed


def remove_metadata_from_ods(ods_path):
    """Remove OpenDocument spreadsheet metadata atomically."""
    if not CAN_HANDLE_ODF:
        logger.warning("odfpy not installed; cannot process ODS.")
        return False
    return _clean_odf_detailed(ods_path, "ODS").changed


# ── EPUB ────────────────────────────────────────────────────────────────────


def _local_name(tag):
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _opf_is_private_element(element, has_required_metadata):
    local = _local_name(element.tag)
    if local in _OPF_PRIVATE_FIELDS:
        return True
    if local == "meta":
        tokens = " ".join(
            str(element.attrib.get(key, ""))
            for key in ("property", "name", "refines", "value")
        ).lower()
        if any(token in tokens for token in _OPF_PRIVATE_META_TOKENS):
            return True
    if local == "title" and not has_required_metadata:
        return True
    return False


def _find_opf_metadata(root):
    for element in root.iter():
        if _local_name(element.tag) == "metadata":
            return element
    return None


def _opf_structure_signature(root):
    def signature(element):
        if not isinstance(element.tag, str):
            return None
        return (
            _local_name(element.tag),
            tuple(
                sorted(
                    (_local_name(key), value) for key, value in element.attrib.items()
                )
            ),
            (element.text or "").strip(),
            tuple(
                child_signature
                for child in element
                if (child_signature := signature(child)) is not None
            ),
        )

    manifest = None
    spine = None
    for child in root:
        local = _local_name(child.tag)
        if local == "manifest":
            manifest = signature(child)
        elif local == "spine":
            spine = signature(child)
    return manifest, spine


def _opf_required_values(metadata):
    values = []
    for child in metadata:
        local = _local_name(child.tag)
        if local in {"identifier", "title", "language"}:
            values.append((local, (child.text or "").strip()))
    return values


def _register_xml_namespaces(original_data):
    namespaces = []
    try:
        for _event, (prefix, uri) in ET.iterparse(
            io.BytesIO(original_data), events=("start-ns",)
        ):
            if (prefix, uri) not in namespaces:
                namespaces.append((prefix, uri))
    except Exception:
        pass
    for prefix, uri in namespaces:
        try:
            ET.register_namespace(prefix, uri)
        except ValueError:
            pass


def _serialize_xml(root, original_data):
    _register_xml_namespaces(original_data)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _serialize_opf(root, original_data):
    return _serialize_xml(root, original_data)


def _clean_opf_bytes(data):
    root = ET.fromstring(data)
    metadata = _find_opf_metadata(root)
    if metadata is None:
        return data, False, None
    children = list(metadata)
    has_identifier = any(_local_name(child.tag) == "identifier" for child in children)
    has_language = any(_local_name(child.tag) == "language" for child in children)
    has_required = has_identifier or has_language
    structures = _opf_structure_signature(root)

    removed_ids = {
        child.attrib["id"]
        for child in children
        if child.attrib.get("id") and _opf_is_private_element(child, has_required)
    }
    while True:
        added_ids = set()
        for child in children:
            child_id = child.attrib.get("id")
            if not child_id or child_id in removed_ids:
                continue
            if _local_name(child.tag) != "meta":
                continue
            refines = child.attrib.get("refines", "")
            if refines.startswith("#") and refines[1:] in removed_ids:
                added_ids.add(child_id)
        if not added_ids:
            break
        removed_ids.update(added_ids)

    to_remove = []
    for child in children:
        should_remove = _opf_is_private_element(child, has_required)
        if _local_name(child.tag) == "meta":
            refines = child.attrib.get("refines", "")
            if refines.startswith("#") and refines[1:] in removed_ids:
                should_remove = True
        if should_remove:
            to_remove.append(child)

    if not to_remove:
        return data, False, None

    expected_required = [
        (_local_name(child.tag), (child.text or "").strip())
        for child in children
        if child not in to_remove
        and _local_name(child.tag) in {"identifier", "title", "language"}
    ]
    for child in to_remove:
        metadata.remove(child)
    cleaned_data = _serialize_opf(root, data)
    check_root = ET.fromstring(cleaned_data)
    check_metadata = _find_opf_metadata(check_root)
    check_required = (
        _opf_required_values(check_metadata) if check_metadata is not None else []
    )
    validation_info = {
        "required": check_required,
        "expected_required": expected_required,
        "structures": structures,
    }
    return cleaned_data, True, validation_info


def _validate_cleaned_opf(data, validation_info):
    root = ET.fromstring(data)
    metadata = _find_opf_metadata(root)
    _ensure(metadata is not None, "EPUB OPF metadata element is missing.")
    children = list(metadata)
    has_identifier = any(_local_name(child.tag) == "identifier" for child in children)
    has_language = any(_local_name(child.tag) == "language" for child in children)
    has_required = has_identifier or has_language
    _ensure(
        not any(_opf_is_private_element(child, has_required) for child in children),
        "EPUB OPF privacy-sensitive metadata remains.",
    )
    _ensure(
        _opf_required_values(metadata) == validation_info["required"],
        "EPUB OPF required package metadata changed unexpectedly.",
    )
    _ensure(
        _opf_required_values(metadata) == validation_info["expected_required"],
        "EPUB OPF required package metadata was not preserved.",
    )
    _ensure(
        _opf_structure_signature(root) == validation_info["structures"],
        "EPUB OPF manifest/spine structure changed unexpectedly.",
    )


def _clean_epub_detailed(epub_path):
    try:
        logger.info(f"Processing EPUB: {epub_path}")
        epub_path = Path(epub_path)
        with tempfile.TemporaryDirectory(prefix="skyfall_epub_") as temp_dir:
            with zipfile.ZipFile(epub_path, "r") as zip_ref:
                members = _validated_zip_members(zip_ref)
                _extract_validated_zip(zip_ref, temp_dir, members)

            opf_members = [
                (member, Path(temp_dir).joinpath(*parts))
                for member, parts in members
                if not member.is_dir() and member.filename.lower().endswith(".opf")
            ]
            if not opf_members:
                return _unchanged("EPUB contains no OPF package document.")

            changed_any = False
            expected_opf = {}
            for member, opf_file in opf_members:
                original_data = opf_file.read_bytes()
                cleaned_data, changed, validation_info = _clean_opf_bytes(original_data)
                if changed:
                    opf_file.write_bytes(cleaned_data)
                    expected_opf[member.filename] = (cleaned_data, validation_info)
                    changed_any = True
                    logger.info(f"Metadata stripped from OPF member: {member.filename}")

            if not changed_any:
                return _unchanged("EPUB OPF contains no privacy-sensitive metadata.")

            expected_names = [member.filename for member, _ in members]
            expected_mimetype = None
            for member, _parts in members:
                if member.filename.lower() == "mimetype":
                    expected_mimetype = (
                        member.filename == expected_names[0]
                        if expected_names
                        else False,
                        member.compress_type,
                    )
                    break

            def validate(temporary_path):
                with zipfile.ZipFile(temporary_path, "r") as archive:
                    infos = archive.infolist()
                    names = [info.filename for info in infos]
                    _ensure(
                        names == expected_names,
                        "Rebuilt EPUB changed its member list.",
                    )
                    bad_member = archive.testzip()
                    _ensure(
                        bad_member is None,
                        f"Rebuilt EPUB CRC check failed: {bad_member}",
                    )
                    if expected_mimetype is not None:
                        is_first, compression = expected_mimetype
                        mimetype_info = next(
                            info
                            for info in infos
                            if info.filename.lower() == "mimetype"
                        )
                        if is_first:
                            _ensure(
                                infos[0].filename.lower() == "mimetype",
                                "EPUB mimetype is no longer the first entry.",
                            )
                        _ensure(
                            mimetype_info.compress_type == compression,
                            "EPUB mimetype compression changed.",
                        )
                        if compression == zipfile.ZIP_STORED:
                            _ensure(
                                mimetype_info.compress_type == zipfile.ZIP_STORED,
                                "EPUB mimetype must remain uncompressed.",
                            )
                    for name, (cleaned_data, validation_info) in expected_opf.items():
                        actual_data = archive.read(name)
                        _ensure(
                            actual_data == cleaned_data,
                            f"Rebuilt EPUB OPF member changed: {name}",
                        )
                        _validate_cleaned_opf(actual_data, validation_info)

            _rewrite_archive_from_directory(
                epub_path,
                members,
                temp_dir,
                validator=validate,
            )
        logger.info(f"Re-zipped EPUB after metadata removal: {epub_path}")
        return _cleaned()
    except _VerificationError as exc:
        message = f"EPUB verification failed for {epub_path}: {exc}"
        logger.error(message)
        return _failed(message, verification=True)
    except Exception as exc:
        message = f"Error processing EPUB {epub_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_epub(epub_path):
    """Remove privacy-sensitive OPF metadata while preserving required package data."""
    return _clean_epub_detailed(epub_path).changed


# ── RTF ─────────────────────────────────────────────────────────────────────


def _skip_rtf_escape(data, index):
    length = len(data)
    position = index + 1
    if position >= length:
        raise ValueError("Truncated RTF escape.")
    char = data[position]
    if char == 0x27:  # \'hh
        end = index + 4
        if end > length:
            raise ValueError("Truncated RTF hexadecimal escape.")
        try:
            int(data[index + 2 : end], 16)
        except ValueError as exc:
            raise ValueError("Invalid RTF hexadecimal escape.") from exc
        return end
    if 0x41 <= char <= 0x5A or 0x61 <= char <= 0x7A:
        word_end = position
        while word_end < length and (
            0x41 <= data[word_end] <= 0x5A or 0x61 <= data[word_end] <= 0x7A
        ):
            word_end += 1
        word = data[position:word_end].lower()
        if word == b"bin":
            cursor = word_end
            if cursor < length and data[cursor] == 0x20:
                cursor += 1
            digits_start = cursor
            if cursor < length and data[cursor] == 0x2D:
                cursor += 1
            while cursor < length and 0x30 <= data[cursor] <= 0x39:
                cursor += 1
            if cursor == digits_start:
                raise ValueError("Malformed RTF \\bin control word.")
            count = int(data[digits_start:cursor])
            if cursor < length and data[cursor] == 0x20:
                cursor += 1
            if count < 0 or cursor + count > length:
                raise ValueError("Invalid RTF \\bin length.")
            return cursor + count
        return word_end
    return position + 1


def _rtf_group_starts_with_info(data, start):
    length = len(data)
    position = start + 1
    while position < length and data[position] in b" \t\r\n":
        position += 1
    if position >= length or data[position] != 0x5C:
        return False
    position += 1
    if position < length and data[position] == 0x2A:  # optional \*
        position += 1
        while position < length and data[position] in b" \t\r\n":
            position += 1
        if position >= length or data[position] != 0x5C:
            return False
        position += 1
    word_start = position
    while position < length and (
        0x41 <= data[position] <= 0x5A or 0x61 <= data[position] <= 0x7A
    ):
        position += 1
    return data[word_start:position].lower() == b"info"


def _rtf_group_end(data, start):
    depth = 0
    position = start
    length = len(data)
    while position < length:
        byte = data[position]
        if byte == 0x7B:
            depth += 1
            position += 1
        elif byte == 0x7D:
            depth -= 1
            if depth == 0:
                return position
            if depth < 0:
                raise ValueError("Unbalanced RTF closing brace.")
            position += 1
        elif byte == 0x5C:
            position = _skip_rtf_escape(data, position)
        else:
            position += 1
    raise ValueError("Unclosed RTF group.")


def _needs_rtf_delimiter(output, next_byte):
    """Return True when removing a group would extend an RTF control word."""
    if (
        next_byte
        not in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-"
    ):
        return False
    if not output or output[-1] in b" \t\r\n":
        return False

    index = len(output) - 1
    while index >= 0 and (output[index] == 0x2D or 0x30 <= output[index] <= 0x39):
        index -= 1
    letters_end = index
    while index >= 0 and (
        0x41 <= output[index] <= 0x5A or 0x61 <= output[index] <= 0x7A
    ):
        index -= 1
    if index == letters_end:
        return False

    backslash = index
    while backslash >= 0 and output[backslash] == 0x5C:
        backslash -= 1
    return (index - backslash) % 2 == 1


def _strip_rtf_info(data):
    output = bytearray()
    depth = 0
    removed = 0
    position = 0
    length = len(data)
    while position < length:
        byte = data[position]
        if byte == 0x5C:
            next_position = _skip_rtf_escape(data, position)
            output.extend(data[position:next_position])
            position = next_position
        elif byte == 0x7B:
            if _rtf_group_starts_with_info(data, position):
                group_end = _rtf_group_end(data, position)
                removed += 1
                position = group_end + 1
                if position < length and _needs_rtf_delimiter(output, data[position]):
                    output.append(0x20)
            else:
                depth += 1
                output.append(byte)
                position += 1
        elif byte == 0x7D:
            depth -= 1
            if depth < 0:
                raise ValueError("Unbalanced RTF closing brace.")
            output.append(byte)
            position += 1
        else:
            output.append(byte)
            position += 1
    if depth != 0:
        raise ValueError("Unclosed RTF group.")
    return bytes(output), removed


def _verify_rtf_clean(data, original_had_header):
    if original_had_header:
        stripped = data.lstrip(b" \t\r\n\xef\xbb\xbf")
        _ensure(
            stripped.startswith(b"{\\rtf"),
            "Cleaned RTF lost its document header.",
        )
    try:
        _cleaned, remaining = _strip_rtf_info(data)
    except Exception as exc:
        raise _VerificationError(f"Cleaned RTF is malformed: {exc}") from exc
    _ensure(remaining == 0, "RTF \\info metadata group remains after cleaning.")


def _clean_rtf_detailed(rtf_path):
    try:
        logger.info(f"Processing RTF: {rtf_path}")
        path = Path(rtf_path)
        data = path.read_bytes()
        original_had_header = data.lstrip(b" \t\r\n\xef\xbb\xbf").startswith(b"{\\rtf")
        cleaned_data, removed = _strip_rtf_info(data)
        if removed == 0:
            return _unchanged("No RTF \\info metadata group found.")

        def write_temp(temporary_path):
            with open(temporary_path, "wb") as output:
                output.write(cleaned_data)

        def validate(temporary_path):
            check_data = Path(temporary_path).read_bytes()
            _ensure(
                check_data == cleaned_data,
                "RTF temporary output differs from cleaned RTF bytes.",
            )
            _verify_rtf_clean(check_data, original_had_header)

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"RTF metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from RTF: {rtf_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing RTF {rtf_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_rtf(rtf_path):
    """Remove nested RTF \\info groups using brace-aware parsing atomically."""
    return _clean_rtf_detailed(rtf_path).changed


# ── Audio ───────────────────────────────────────────────────────────────────


def _has_id3v1_tag(path):
    size = path.stat().st_size
    if size < 128:
        return False
    with open(path, "rb") as handle:
        handle.seek(-128, os.SEEK_END)
        return handle.read(3) == b"TAG"


def _strip_id3v1_from_file(path):
    size = path.stat().st_size
    if size < 128:
        return
    with open(path, "rb+") as handle:
        handle.seek(-128, os.SEEK_END)
        if handle.read(3) == b"TAG":
            handle.truncate(size - 128)


def _clean_mp3_detailed(mp3_path):
    try:
        logger.info(f"Processing MP3: {mp3_path}")
        path = Path(mp3_path)
        has_id3v1 = _has_id3v1_tag(path)
        try:
            id3 = ID3(str(path))
        except ID3NoHeaderError:
            id3 = None
        if id3 is None and not has_id3v1:
            return _unchanged("No ID3 metadata found in MP3.")

        def write_temp(temporary_path):
            shutil.copy2(path, temporary_path)
            if id3 is not None:
                temporary_id3 = ID3(str(temporary_path))
                temporary_id3.delete(str(temporary_path))
            if has_id3v1:
                _strip_id3v1_from_file(Path(temporary_path))

        def validate(temporary_path):
            try:
                ID3(str(temporary_path))
            except ID3NoHeaderError:
                pass
            else:
                raise _VerificationError("ID3v2 metadata remains after MP3 cleaning.")
            _ensure(
                not _has_id3v1_tag(Path(temporary_path)),
                "ID3v1 metadata remains after MP3 cleaning.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"MP3 metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from MP3: {mp3_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing MP3 {mp3_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_mp3(mp3_path):
    """Delete ID3 tags atomically; return False when there is no tag to remove."""
    return _clean_mp3_detailed(mp3_path).changed


def _clean_flac_detailed(flac_path):
    try:
        logger.info(f"Processing FLAC: {flac_path}")
        path = Path(flac_path)
        audio = FLAC(str(path))
        tags = audio.tags
        if tags is None or len(tags) == 0:
            return _unchanged("No Vorbis comments found in FLAC.")

        def write_temp(temporary_path):
            shutil.copy2(path, temporary_path)
            temporary_audio = FLAC(str(temporary_path))
            temporary_audio.delete()

        def validate(temporary_path):
            checked = FLAC(str(temporary_path))
            _ensure(
                checked.tags is None or len(checked.tags) == 0,
                "FLAC tags remain after cleaning.",
            )

        ok, error, verification_failed = _replace_file_atomically(
            path, write_temp, validate
        )
        if not ok:
            logger.warning(f"FLAC metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from FLAC: {flac_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing FLAC {flac_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_flac(flac_path):
    """Delete FLAC Vorbis comments atomically; return False if none exist."""
    return _clean_flac_detailed(flac_path).changed


# ── XLSX ────────────────────────────────────────────────────────────────────


def _xlsx_string_properties_clean(properties):
    for field in _XLSX_STRING_FIELDS:
        value = getattr(properties, field, None)
        if isinstance(value, str):
            if value.strip():
                return False
        elif value not in (None, 0):
            return False
    return True


def _clean_xlsx_detailed(xlsx_path):
    try:
        logger.info(f"Processing XLSX: {xlsx_path}")
        path = Path(xlsx_path)
        if not _ooxml_core_xml_has_metadata_in_file(path):
            return _unchanged("No removable XLSX metadata found.")
        workbook = load_workbook(filename=str(path))
        try:
            original_layout = [
                (worksheet.title, worksheet.max_row, worksheet.max_column)
                for worksheet in workbook.worksheets
            ]
            properties = workbook.properties
            for field in _XLSX_STRING_FIELDS:
                try:
                    setattr(properties, field, "")
                except Exception:
                    pass
            try:
                properties.lastPrinted = None
            except Exception:
                pass
            # openpyxl cannot serialize None for created/modified; they are
            # removed from docProps/core.xml after saving instead.
            try:
                import datetime

                if properties.created is None:
                    properties.created = datetime.datetime(2000, 1, 1)
                if properties.modified is None:
                    properties.modified = datetime.datetime(2000, 1, 1)
            except Exception:
                pass

            def write_temp(temporary_path):
                buffer = io.BytesIO()
                workbook.save(buffer)
                buffer.seek(0)
                _write_zip_with_replacements(
                    buffer,
                    temporary_path,
                    {"docProps/core.xml": _CLEAN_XLSX_CORE_XML},
                )

            def validate(temporary_path):
                with zipfile.ZipFile(temporary_path, "r") as archive:
                    bad_member = archive.testzip()
                    _ensure(
                        bad_member is None,
                        f"Cleaned XLSX CRC check failed: {bad_member}",
                    )
                    names = archive.namelist()
                    _ensure(
                        "docProps/core.xml" in names,
                        "Cleaned XLSX is missing docProps/core.xml.",
                    )
                    _ensure(
                        not _ooxml_core_xml_has_metadata(
                            archive.read("docProps/core.xml")
                        ),
                        "XLSX core properties remain after cleaning.",
                    )
                with open(temporary_path, "rb") as handle:
                    checked = load_workbook(filename=handle)
                try:
                    _ensure(
                        [
                            (
                                worksheet.title,
                                worksheet.max_row,
                                worksheet.max_column,
                            )
                            for worksheet in checked.worksheets
                        ]
                        == original_layout,
                        "XLSX worksheet structure changed during cleaning.",
                    )
                    _ensure(
                        _xlsx_string_properties_clean(checked.properties),
                        "XLSX string properties remain after cleaning.",
                    )
                finally:
                    checked.close()

            ok, error, verification_failed = _replace_file_atomically(
                path, write_temp, validate
            )
        finally:
            try:
                workbook.close()
            except Exception:
                pass
        if not ok:
            logger.warning(f"XLSX metadata cleaning failed: {error}")
            return _failed(error, verification=verification_failed)
        logger.info(f"Metadata removed from XLSX: {xlsx_path}")
        return _cleaned()
    except Exception as exc:
        message = f"Error processing XLSX {xlsx_path}: {exc}"
        logger.exception(message)
        return _failed(message)


def remove_metadata_from_xlsx(xlsx_path):
    """Clear XLSX workbook properties by atomically replacing the source file."""
    return _clean_xlsx_detailed(xlsx_path).changed


# ── Dispatch ────────────────────────────────────────────────────────────────


def _clean_file_detailed(file_path):
    logger.debug(f"File: {file_path}")
    if not isinstance(file_path, (str, bytes, os.PathLike)):
        logger.error(f"Invalid file path type: {type(file_path).__name__}")
        return _unsupported("Invalid file path type.")
    if isinstance(file_path, bytes):
        file_path = os.fsdecode(file_path)
    file_extension = os.path.splitext(file_path)[1].lower()

    if file_extension in [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff"]:
        return _clean_image_detailed(file_path)
    if file_extension == ".pdf":
        return _clean_pdf_detailed(file_path)
    if file_extension == ".docx":
        return _clean_docx_detailed(file_path)
    if file_extension == ".mp3":
        return _clean_mp3_detailed(file_path)
    if file_extension == ".flac":
        return _clean_flac_detailed(file_path)
    if file_extension == ".xlsx":
        return _clean_xlsx_detailed(file_path)
    if file_extension == ".zip":
        return _clean_zip_detailed(
            file_path,
            depth=0,
            budget={"members": 0, "expanded": 0},
        )
    if file_extension == ".pptx":
        return _clean_pptx_detailed(file_path)
    if file_extension == ".ppt":
        logger.warning(
            f".ppt is legacy binary and unsupported; convert {file_path} first."
        )
        return _unsupported(".ppt is legacy binary and unsupported.")
    if file_extension == ".odt":
        return _clean_odf_detailed(file_path, "ODT")
    if file_extension == ".ods":
        return _clean_odf_detailed(file_path, "ODS")
    if file_extension == ".epub":
        return _clean_epub_detailed(file_path)
    if file_extension == ".rtf":
        return _clean_rtf_detailed(file_path)
    logger.warning(f"Unsupported file type {file_extension} for {file_path}.")
    return _unsupported(f"Unsupported file type {file_extension}.")


def remove_metadata_with_status(file_path):
    """Return a CleanResult with a distinct status for callers needing detail."""
    return _clean_file_detailed(file_path)


def remove_metadata(file_path):
    """Decide how to remove metadata based on file extension.

    Returns True only when supported privacy metadata was removed and verified.
    ZIP containers are unchanged by this wrapper's truthfulness contract; use
    :func:`remove_metadata_with_status` for per-format status details.
    """
    return _clean_file_detailed(file_path).changed
