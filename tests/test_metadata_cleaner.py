import os
import stat
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest.mock import patch

from docx import Document
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TIT2, ID3NoHeaderError
from openpyxl import Workbook, load_workbook
from PIL import Image, PngImagePlugin, TiffImagePlugin
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from src.modules import metadata_cleaner
from src.modules.metadata_cleaner import CleanStatus


def _local_name(tag):
    return tag.rsplit("}", 1)[-1]


class MetadataCleanerTestBase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def assert_no_temp_siblings(self, path):
        self.assertEqual(list(path.parent.glob(f".{path.name}.*.tmp")), [])

    def assert_dpi_close(self, actual, expected):
        self.assertIsNotNone(actual)
        self.assertEqual(len(tuple(actual)), len(tuple(expected)))
        for left, right in zip(actual, expected):
            self.assertLessEqual(abs(float(left) - float(right)), 1.0)

    def capture_image_state(self, path):
        with Image.open(path) as image:
            top_info = dict(image.info)
            frames = []
            for index in range(getattr(image, "n_frames", 1)):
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
                "frame_count": getattr(image, "n_frames", 1),
                "loop": top_info.get("loop"),
                "icc_profile": top_info.get("icc_profile"),
                "dpi": top_info.get("dpi"),
                "transparency": top_info.get("transparency"),
                "background": top_info.get("background"),
                "frames": frames,
            }


class PdfCleaningTests(MetadataCleanerTestBase):
    def make_pdf(self, path, with_metadata=True):
        writer = PdfWriter()
        first = writer.add_blank_page(width=200, height=300)
        second = writer.add_blank_page(width=210, height=305)
        second.cropbox = RectangleObject([1, 2, 199, 298])
        self.assertIsNotNone(first)
        if with_metadata:
            writer.add_metadata(
                {
                    "/Title": "Secret PDF Title",
                    "/Author": "Alice Secret",
                    "/Subject": "Private Subject",
                    "/CreationDate": "D:20200101000000Z",
                }
            )
        else:
            writer.metadata = None
        with open(path, "wb") as output:
            writer.write(output)

    def pdf_layout(self, path):
        with open(path, "rb") as handle:
            reader = PdfReader(handle)
            return {
                "pages": len(reader.pages),
                "boxes": [
                    (
                        tuple(float(value) for value in page.mediabox),
                        tuple(float(value) for value in page.cropbox),
                    )
                    for page in reader.pages
                ],
            }

    def test_pdf_rewrite_removes_metadata_preserves_layout_and_is_idempotent(self):
        path = self.root / "document.pdf"
        self.make_pdf(path)
        original_layout = self.pdf_layout(path)
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_pdf(path))

        with open(path, "rb") as handle:
            cleaned = PdfReader(handle)
            self.assertFalse(cleaned.metadata)
            self.assertIsNone(cleaned.xmp_metadata)
        self.assertEqual(self.pdf_layout(path), original_layout)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertFalse(second.changed)
        self.assertFalse(second.ok)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_pdf_no_metadata_returns_false_without_changing_bytes(self):
        path = self.root / "clean.pdf"
        self.make_pdf(path, with_metadata=False)
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)

    def test_pdf_uses_unique_temp_sibling_and_fsync_before_replace(self):
        first = self.root / "first.pdf"
        second = self.root / "second.pdf"
        self.make_pdf(first)
        self.make_pdf(second)
        temporary_paths = []
        fsync_calls = []
        real_mkstemp = tempfile.mkstemp
        real_fsync = os.fsync

        def tracked_mkstemp(*args, **kwargs):
            fd, name = real_mkstemp(*args, **kwargs)
            temporary_paths.append(Path(name))
            return fd, name

        def tracked_fsync(fd):
            fsync_calls.append(fd)
            return real_fsync(fd)

        with (
            patch.object(
                metadata_cleaner.tempfile,
                "mkstemp",
                side_effect=tracked_mkstemp,
            ),
            patch.object(metadata_cleaner.os, "fsync", side_effect=tracked_fsync),
        ):
            self.assertTrue(metadata_cleaner.remove_metadata_from_pdf(first))
            self.assertTrue(metadata_cleaner.remove_metadata_from_pdf(second))

        self.assertGreaterEqual(len(fsync_calls), 2)
        self.assertEqual(len(temporary_paths), 2)
        self.assertNotEqual(temporary_paths[0], temporary_paths[1])
        for temporary_path in temporary_paths:
            self.assertEqual(temporary_path.parent, self.root)
            self.assertTrue(temporary_path.name.endswith(".tmp"))
            self.assertFalse(temporary_path.exists())
        self.assert_no_temp_siblings(first)
        self.assert_no_temp_siblings(second)

    def test_pdf_replace_failure_preserves_original_and_removes_temp(self):
        path = self.root / "replace-fails.pdf"
        self.make_pdf(path)
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner.os, "replace", side_effect=OSError("disk full")
        ):
            self.assertFalse(metadata_cleaner.remove_metadata_from_pdf(path))
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_pdf_validation_failure_preserves_original_and_reports_status(self):
        path = self.root / "invalid-output.pdf"
        self.make_pdf(path)
        original = path.read_bytes()
        with patch.object(metadata_cleaner, "_pdf_has_metadata", return_value=True):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.VERIFICATION_FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)


class OfficeCleaningTests(MetadataCleanerTestBase):
    def make_docx(self, path):
        document = Document()
        document.add_paragraph("Keep this document content.")
        properties = document.core_properties
        properties.author = "Alice Secret"
        properties.title = "Secret DOCX Title"
        properties.subject = "Private Subject"
        properties.keywords = "secret keywords"
        properties.comments = "hidden comments"
        properties.category = "Confidential"
        properties.last_modified_by = "Bob Secret"
        document.save(str(path))

    def make_xlsx(self, path):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet["A1"] = "Keep this value"
        worksheet["B2"] = 42
        properties = workbook.properties
        properties.creator = "Alice Secret"
        properties.title = "Secret XLSX Title"
        properties.subject = "Private Subject"
        properties.description = "Hidden description"
        properties.keywords = "secret keywords"
        properties.category = "Confidential"
        properties.lastModifiedBy = "Bob Secret"
        workbook.save(str(path))

    def test_docx_cleaning_preserves_content_mode_and_is_idempotent(self):
        path = self.root / "document.docx"
        self.make_docx(path)
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_docx(path))

        cleaned = Document(str(path))
        self.assertEqual(
            [paragraph.text for paragraph in cleaned.paragraphs],
            ["Keep this document content."],
        )
        for field in (
            "author",
            "title",
            "subject",
            "keywords",
            "comments",
            "category",
            "last_modified_by",
        ):
            value = getattr(cleaned.core_properties, field)
            self.assertFalse(str(value or "").strip())
        with zipfile.ZipFile(path) as archive:
            core_xml = archive.read("docProps/core.xml")
        self.assertNotIn(b"Alice Secret", core_xml)
        self.assertNotIn(b"Secret DOCX Title", core_xml)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_docx_serializes_temp_sibling_before_atomic_replace(self):
        path = self.root / "atomic.docx"
        self.make_docx(path)
        original = path.read_bytes()
        observed = []

        def fail_replace(source, destination):
            temp_path = Path(source)
            observed.append(
                (
                    temp_path,
                    Path(destination),
                    temp_path.exists(),
                    temp_path.parent == path.parent,
                    temp_path.name.startswith(".atomic.docx."),
                    temp_path.name.endswith(".tmp"),
                )
            )
            raise OSError("disk full")

        with patch.object(metadata_cleaner.os, "replace", side_effect=fail_replace):
            result = metadata_cleaner.remove_metadata_with_status(path)

        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(len(observed), 1)
        _temp_path, destination, existed, same_parent, prefix, suffix = observed[0]
        self.assertTrue(existed)
        self.assertTrue(same_parent)
        self.assertTrue(prefix)
        self.assertTrue(suffix)
        self.assertEqual(destination, path)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_docx_validation_failure_preserves_original(self):
        path = self.root / "invalid-output.docx"
        self.make_docx(path)
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner, "_core_props_has_metadata", return_value=True
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.VERIFICATION_FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_xlsx_cleaning_preserves_data_mode_and_is_idempotent(self):
        path = self.root / "workbook.xlsx"
        self.make_xlsx(path)
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_xlsx(path))

        cleaned = load_workbook(str(path))
        try:
            worksheet = cleaned.active
            self.assertEqual(worksheet["A1"].value, "Keep this value")
            self.assertEqual(worksheet["B2"].value, 42)
            for field in (
                "creator",
                "title",
                "subject",
                "description",
                "keywords",
                "category",
                "contentStatus",
                "lastModifiedBy",
            ):
                value = getattr(cleaned.properties, field, None)
                self.assertFalse(str(value or "").strip())
        finally:
            cleaned.close()
        with zipfile.ZipFile(path) as archive:
            core_xml = archive.read("docProps/core.xml")
        self.assertNotIn(b"Alice Secret", core_xml)
        self.assertNotIn(b"Secret XLSX Title", core_xml)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_xlsx_serializes_temp_sibling_before_atomic_replace(self):
        path = self.root / "atomic.xlsx"
        self.make_xlsx(path)
        original = path.read_bytes()
        observed = []

        def fail_replace(source, destination):
            temp_path = Path(source)
            observed.append(
                (
                    temp_path,
                    Path(destination),
                    temp_path.exists(),
                    temp_path.parent == path.parent,
                    temp_path.name.startswith(".atomic.xlsx."),
                    temp_path.name.endswith(".tmp"),
                )
            )
            raise OSError("disk full")

        with patch.object(metadata_cleaner.os, "replace", side_effect=fail_replace):
            result = metadata_cleaner.remove_metadata_with_status(path)

        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(len(observed), 1)
        _temp_path, destination, existed, same_parent, prefix, suffix = observed[0]
        self.assertTrue(existed)
        self.assertTrue(same_parent)
        self.assertTrue(prefix)
        self.assertTrue(suffix)
        self.assertEqual(destination, path)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_xlsx_validation_failure_preserves_original(self):
        path = self.root / "invalid-output.xlsx"
        self.make_xlsx(path)
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner, "_xlsx_string_properties_clean", return_value=False
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.VERIFICATION_FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)


class ImageCleaningTests(MetadataCleanerTestBase):
    def make_jpeg(self, path):
        pixels = [
            ((x * 13) % 256, (y * 17) % 256, ((x + y) * 7) % 256)
            for y in range(12)
            for x in range(16)
        ]
        image = Image.new("RGB", (16, 12))
        image.putdata(pixels)
        exif = Image.Exif()
        exif[270] = "Secret image description"
        exif[315] = "Alice Secret"
        image.save(
            path,
            format="JPEG",
            quality=95,
            exif=exif,
            comment=b"Secret JPEG comment",
            icc_profile=b"fake-icc-profile-data",
            dpi=(300, 300),
        )

    def make_palette_png(self, path):
        image = Image.new("P", (8, 8), 0)
        palette = [255, 0, 0, 0, 255, 0, 0, 0, 255] + [0] * (256 * 3 - 9)
        image.putpalette(palette)
        image.putpixel((1, 1), 1)
        image.putpixel((2, 2), 2)
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Alice Secret")
        info.add_text("Comment", "Secret PNG text")
        image.save(
            path,
            format="PNG",
            transparency=0,
            pnginfo=info,
            icc_profile=b"fake-icc-profile-data",
            dpi=(300, 300),
        )

    def make_apng(self, path):
        frames = [
            Image.new("RGBA", (16, 16), color)
            for color in [(255, 0, 0, 255), (0, 255, 0, 128), (0, 0, 255, 0)]
        ]
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Alice Secret")
        frames[0].save(
            path,
            format="PNG",
            save_all=True,
            append_images=frames[1:],
            duration=[100, 200, 300],
            loop=2,
            disposal=[1, 2, 0],
            blend=[0, 1, 0],
            pnginfo=info,
            icc_profile=b"fake-icc-profile-data",
            dpi=(144, 144),
        )

    def make_animated_gif(self, path):
        palette = [255, 0, 0, 0, 255, 0, 0, 0, 255] + [0] * (256 * 3 - 9)
        frames = []
        for index in range(3):
            frame = Image.new("P", (16, 16), index)
            frame.putpalette(palette)
            frames.append(frame)
        frames[0].save(
            path,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=[100, 200, 300],
            loop=1,
            disposal=[1, 2, 2],
            transparency=0,
            comment=b"Secret GIF comment",
            optimize=False,
        )

    def make_multipage_tiff(self, path):
        pages = [
            Image.new("RGB", (12, 10), color)
            for color in [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
        ]
        tags = TiffImagePlugin.ImageFileDirectory_v2()
        tags[270] = "Secret TIFF description"
        tags[305] = "SecretTIFFSoftware"
        tags[315] = "Alice Secret"
        pages[0].save(
            path,
            format="TIFF",
            save_all=True,
            append_images=pages[1:],
            tiffinfo=tags,
            icc_profile=b"fake-icc-profile-data",
            dpi=(300, 300),
            compression="tiff_lzw",
        )

    def test_jpeg_cleaning_strips_metadata_without_reencoding(self):
        path = self.root / "photo.jpg"
        self.make_jpeg(path)
        before = self.capture_image_state(path)
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_jpeg(path))

        after = self.capture_image_state(path)
        self.assertEqual(after["frame_count"], 1)
        self.assertEqual(after["frames"], before["frames"])
        self.assertEqual(after["icc_profile"], before["icc_profile"])
        self.assert_dpi_close(after["dpi"], before["dpi"])
        with Image.open(path) as image:
            self.assertFalse(image.getexif())
            self.assertFalse(image.info.get("exif"))
            self.assertFalse(image.info.get("comment"))
            self.assertFalse(image.info.get("xmp"))
        self.assertNotIn(b"Secret JPEG comment", path.read_bytes())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        self.assertFalse(metadata_cleaner.remove_metadata_from_jpeg(path))
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_jpeg_replace_failure_preserves_original_and_removes_temp(self):
        path = self.root / "atomic.jpg"
        self.make_jpeg(path)
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner.os, "replace", side_effect=OSError("disk full")
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_png_palette_cleaning_preserves_palette_transparency_icc_and_dpi(self):
        path = self.root / "palette.png"
        self.make_palette_png(path)
        before = self.capture_image_state(path)
        self.assertTrue(metadata_cleaner.remove_metadata_from_image(path))

        after = self.capture_image_state(path)
        self.assertEqual(after["frames"], before["frames"])
        self.assertEqual(after["frames"][0]["mode"], "P")
        self.assertEqual(after["frames"][0]["palette"], before["frames"][0]["palette"])
        self.assertEqual(after["transparency"], before["transparency"])
        self.assertEqual(after["icc_profile"], before["icc_profile"])
        self.assert_dpi_close(after["dpi"], before["dpi"])
        with Image.open(path) as image:
            self.assertNotIn("Author", image.info)
            self.assertNotIn("Comment", image.info)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        self.assertFalse(metadata_cleaner.remove_metadata_from_image(path))
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_apng_cleaning_preserves_frames_durations_disposal_blend_loop_icc_dpi(
        self,
    ):
        path = self.root / "animation.png"
        self.make_apng(path)
        before = self.capture_image_state(path)
        self.assertEqual(before["frame_count"], 3)
        self.assertTrue(metadata_cleaner.remove_metadata_from_image(path))

        after = self.capture_image_state(path)
        self.assertEqual(after["frame_count"], 3)
        self.assertEqual(after["frames"], before["frames"])
        self.assertEqual(
            [frame["duration"] for frame in after["frames"]],
            [100.0, 200.0, 300.0],
        )
        self.assertEqual(
            [frame["duration"] for frame in before["frames"]],
            [100.0, 200.0, 300.0],
        )
        self.assertEqual([frame["disposal"] for frame in after["frames"]], [1, 2, 0])
        self.assertEqual([frame["blend"] for frame in after["frames"]], [0, 1, 0])
        self.assertEqual(after["loop"], 2)
        self.assertEqual(after["icc_profile"], b"fake-icc-profile-data")
        self.assert_dpi_close(after["dpi"], (144, 144))
        with Image.open(path) as image:
            self.assertNotIn("Author", image.info)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        self.assertFalse(metadata_cleaner.remove_metadata_from_image(path))
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_gif_animation_cleaning_preserves_frames_timing_disposal_loop_pixels(
        self,
    ):
        path = self.root / "animation.gif"
        self.make_animated_gif(path)
        before = self.capture_image_state(path)
        self.assertEqual(before["frame_count"], 3)
        self.assertTrue(metadata_cleaner.remove_metadata_from_image(path))

        after = self.capture_image_state(path)
        self.assertEqual(after["frame_count"], 3)
        self.assertEqual(after["frames"], before["frames"])
        self.assertEqual(after["loop"], before["loop"])
        self.assertEqual(
            [frame["duration"] for frame in after["frames"]], [100, 200, 300]
        )
        self.assertEqual([frame["disposal"] for frame in after["frames"]], [1, 2, 2])
        self.assertEqual(after["transparency"], before["transparency"])
        with Image.open(path) as image:
            self.assertFalse(image.info.get("comment"))
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        self.assertFalse(metadata_cleaner.remove_metadata_from_image(path))
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_tiff_multipage_cleaning_removes_private_tags_and_preserves_pages(self):
        path = self.root / "pages.tiff"
        self.make_multipage_tiff(path)
        before = self.capture_image_state(path)
        self.assertEqual(before["frame_count"], 3)
        self.assertTrue(metadata_cleaner.remove_metadata_from_image(path))

        after = self.capture_image_state(path)
        self.assertEqual(after["frame_count"], 3)
        self.assertEqual(after["frames"], before["frames"])
        self.assertEqual(after["icc_profile"], b"fake-icc-profile-data")
        self.assert_dpi_close(after["dpi"], (300, 300))
        with Image.open(path) as image:
            self.assertEqual(image.info.get("compression"), "tiff_lzw")
            for tag in (270, 305, 315):
                self.assertNotIn(tag, image.tag_v2)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        self.assertFalse(metadata_cleaner.remove_metadata_from_image(path))
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_jpeg_compressed_tiff_is_refused_without_modification(self):
        path = self.root / "lossy.tiff"
        tags = TiffImagePlugin.ImageFileDirectory_v2()
        tags[270] = "Secret description"
        tags[315] = "Alice Secret"
        Image.new("RGB", (16, 16), (10, 20, 30)).save(
            path, format="TIFF", compression="jpeg", tiffinfo=tags
        )
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertIn("Refusing", result.message)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_image_format_mismatch_is_unsupported_without_modification(self):
        path = self.root / "not-a-gif.gif"
        Image.new("RGB", (6, 6), (10, 20, 30)).save(path, format="PNG")
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNSUPPORTED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)


class EpubCleaningTests(MetadataCleanerTestBase):
    def write_epub(self, path, opf, extra_entries=None):
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            mimetype_info = zipfile.ZipInfo("mimetype")
            mimetype_info.compress_type = zipfile.ZIP_STORED
            archive.writestr(mimetype_info, "application/epub+zip")
            archive.writestr("OEBPS/content.opf", opf)
            for name, content in extra_entries or []:
                archive.writestr(name, content)

    def full_opf(self):
        return b"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0"
         unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="uid">urn:isbn:9780000000001</dc:identifier>
    <dc:title>Public Book Title</dc:title>
    <dc:language>en</dc:language>
    <dc:creator id="creator">Alice Secret</dc:creator>
    <dc:contributor>Bob Secret</dc:contributor>
    <dc:date>2020-01-01</dc:date>
    <dc:publisher>Secret Publisher</dc:publisher>
    <dc:rights>Secret Rights</dc:rights>
    <dc:description>Secret Description</dc:description>
    <dc:subject>Fiction</dc:subject>
    <meta property="dcterms:modified">2020-01-01T00:00:00Z</meta>
    <meta name="calibre:timestamp" content="2020-01-01"/>
    <meta refines="#creator" property="role">aut</meta>
    <meta name="cover" content="cover-img"/>
    <meta property="schema:accessibilityFeature">alternativeText</meta>
  </metadata>
  <manifest>
    <item id="cover-img" href="cover.jpg" media-type="image/jpeg"/>
    <item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="c1"/>
  </spine>
</package>
"""

    def test_epub_removes_privacy_metadata_and_preserves_package_data(self):
        path = self.root / "book.epub"
        chapter = b"<html><body>Chapter One</body></html>"
        cover = b"fake-cover-image-bytes"
        self.write_epub(
            path,
            self.full_opf(),
            [("OEBPS/c1.xhtml", chapter), ("OEBPS/cover.jpg", cover)],
        )
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_epub(path))

        with zipfile.ZipFile(path) as archive:
            self.assertEqual(
                archive.namelist(),
                [
                    "mimetype",
                    "OEBPS/content.opf",
                    "OEBPS/c1.xhtml",
                    "OEBPS/cover.jpg",
                ],
            )
            self.assertEqual(
                archive.getinfo("mimetype").compress_type, zipfile.ZIP_STORED
            )
            self.assertEqual(archive.read("mimetype"), b"application/epub+zip")
            self.assertEqual(archive.read("OEBPS/c1.xhtml"), chapter)
            self.assertEqual(archive.read("OEBPS/cover.jpg"), cover)
            self.assertIsNone(archive.testzip())
            cleaned_opf = archive.read("OEBPS/content.opf")

        root = ET.fromstring(cleaned_opf)
        metadata = next(
            element for element in root.iter() if _local_name(element.tag) == "metadata"
        )
        children = list(metadata)
        public_values = {
            (_local_name(child.tag), (child.text or "").strip())
            for child in children
            if _local_name(child.tag) in {"identifier", "title", "language", "subject"}
        }
        self.assertEqual(
            public_values,
            {
                ("identifier", "urn:isbn:9780000000001"),
                ("title", "Public Book Title"),
                ("language", "en"),
                ("subject", "Fiction"),
            },
        )
        privacy_fields = {
            "creator",
            "contributor",
            "date",
            "publisher",
            "rights",
            "description",
        }
        self.assertFalse(
            any(_local_name(child.tag) in privacy_fields for child in children)
        )
        meta_elements = [
            child for child in children if _local_name(child.tag) == "meta"
        ]
        self.assertTrue(
            any(
                element.attrib.get("name") == "cover"
                and element.attrib.get("content") == "cover-img"
                for element in meta_elements
            )
        )
        self.assertTrue(
            any(
                element.attrib.get("property") == "schema:accessibilityFeature"
                and (element.text or "").strip() == "alternativeText"
                for element in meta_elements
            )
        )
        self.assertFalse(
            any(
                "modified" in element.attrib.get("property", "")
                or "timestamp" in element.attrib.get("name", "")
                or element.attrib.get("refines") == "#creator"
                for element in meta_elements
            )
        )
        for secret in (
            b"Alice Secret",
            b"Bob Secret",
            b"Secret Publisher",
            b"Secret Rights",
            b"Secret Description",
            b"dcterms:modified",
            b"calibre:timestamp",
        ):
            self.assertNotIn(secret, cleaned_opf)

        manifest = next(
            element for element in root if _local_name(element.tag) == "manifest"
        )
        self.assertEqual(
            [
                (
                    item.attrib.get("id"),
                    item.attrib.get("href"),
                    item.attrib.get("media-type"),
                )
                for item in manifest
            ],
            [
                ("cover-img", "cover.jpg", "image/jpeg"),
                ("c1", "c1.xhtml", "application/xhtml+xml"),
            ],
        )
        spine = next(element for element in root if _local_name(element.tag) == "spine")
        self.assertEqual([item.attrib.get("idref") for item in spine], ["c1"])
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_epub_legacy_unnamespaced_title_only_opf_is_cleaned(self):
        path = self.root / "legacy.epub"
        self.write_epub(
            path,
            b"<package><metadata><title>Private</title></metadata></package>",
        )
        self.assertTrue(metadata_cleaner.remove_metadata_from_epub(path))
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.namelist()[0], "mimetype")
            self.assertEqual(
                archive.getinfo("mimetype").compress_type, zipfile.ZIP_STORED
            )
            self.assertNotIn(b"Private", archive.read("OEBPS/content.opf"))

    def test_epub_without_privacy_metadata_returns_false_without_changes(self):
        path = self.root / "public.epub"
        opf = b"""<package xmlns="http://www.idpf.org/2007/opf">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="uid">urn:isbn:1</dc:identifier>
    <dc:title>Public Title</dc:title>
    <dc:language>en</dc:language>
    <meta name="cover" content="cover-img"/>
  </metadata>
  <manifest><item id="c1" href="c1.xhtml"/></manifest>
  <spine><itemref idref="c1"/></spine>
</package>"""
        self.write_epub(path, opf)
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)

    def test_epub_malformed_opf_returns_false_without_modifying_original(self):
        path = self.root / "malformed.epub"
        self.write_epub(path, b"<package><metadata><dc:creator>Alice</metadata>")
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_epub_without_opf_returns_unchanged(self):
        path = self.root / "no-opf.epub"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            info = zipfile.ZipInfo("mimetype")
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, "application/epub+zip")
            archive.writestr("OEBPS/c1.xhtml", b"<html>Hello</html>")
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)

    def test_epub_replace_failure_preserves_original_and_removes_temp(self):
        path = self.root / "atomic.epub"
        self.write_epub(path, self.full_opf())
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner.os, "replace", side_effect=OSError("disk full")
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)

    def test_epub_validation_failure_preserves_original_and_is_reported(self):
        path = self.root / "invalid.epub"
        self.write_epub(path, self.full_opf())
        original = path.read_bytes()
        with patch.object(
            metadata_cleaner,
            "_validate_cleaned_opf",
            side_effect=metadata_cleaner._VerificationError("forced failure"),
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.VERIFICATION_FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)
        self.assert_no_temp_siblings(path)


class RtfCleaningTests(MetadataCleanerTestBase):
    def test_rtf_removes_nested_groups_and_escaped_braces_safely(self):
        path = self.root / "document.rtf"
        content = (
            b"{\\rtf1\\ansi\\deff0 "
            b"{\\info{\\author Alice \\{Smith\\}}{\\title Secret {nested}}"
            b"{\\company Acme}}"
            b"Hello \\{world\\} {\\b bold} \\par}"
        )
        path.write_bytes(content)
        original_mode = stat.S_IMODE(path.stat().st_mode)
        self.assertTrue(metadata_cleaner.remove_metadata_from_rtf(path))
        self.assertEqual(
            path.read_bytes(),
            b"{\\rtf1\\ansi\\deff0 Hello \\{world\\} {\\b bold} \\par}",
        )
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), original_mode)
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_rtf_handles_multiple_optional_info_groups_and_binary_blocks(self):
        path = self.root / "multiple.rtf"
        path.write_bytes(
            b"{\\rtf1 Keep{\\*\\info{\\author Bob}}Middle"
            b"{\\info{\\title Secret}}\\bin4 }}X}End}"
        )
        self.assertTrue(metadata_cleaner.remove_metadata_from_rtf(path))
        self.assertEqual(
            path.read_bytes(),
            b"{\\rtf1 KeepMiddle\\bin4 }}X}End}",
        )
        self.assert_no_temp_siblings(path)

    def test_rtf_malformed_inputs_fail_without_modifying_original(self):
        cases = {
            "unclosed-group": b"{\\rtf1 {\\info{\\author Alice}Oops",
            "extra-closing-brace": b"{\\rtf1 Hello}}",
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                path = self.root / f"{name}.rtf"
                path.write_bytes(content)
                result = metadata_cleaner.remove_metadata_with_status(path)
                self.assertEqual(result.status, CleanStatus.FAILED)
                self.assertFalse(result)
                self.assertEqual(path.read_bytes(), content)
                self.assert_no_temp_siblings(path)

    def test_rtf_replace_failure_preserves_original_and_removes_temp(self):
        path = self.root / "atomic.rtf"
        content = b"{\\rtf1 {\\info{\\author Alice}}Body}"
        path.write_bytes(content)
        with patch.object(
            metadata_cleaner.os, "replace", side_effect=OSError("disk full")
        ):
            result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.FAILED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), content)
        self.assert_no_temp_siblings(path)

    def test_rtf_removal_does_not_merge_adjacent_control_words(self):
        path = self.root / "delimiters.rtf"
        path.write_bytes(
            b"{\\rtf1\\ansi\\b{\\info{\\author Alice}}Bold"
            b"\\fs20{\\info{\\title Secret}}20 \\\\{\\info{\\company Acme}}Tail}"
        )
        self.assertTrue(metadata_cleaner.remove_metadata_from_rtf(path))
        self.assertEqual(
            path.read_bytes(),
            b"{\\rtf1\\ansi\\b Bold\\fs20 20 \\\\Tail}",
        )
        self.assert_no_temp_siblings(path)

    def test_rtf_without_info_returns_false_without_changes(self):
        path = self.root / "clean.rtf"
        content = b"{\\rtf1\\ansi Just text}"
        path.write_bytes(content)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), content)


class SuccessSemanticsTests(MetadataCleanerTestBase):
    def make_tagged_mp3(self, path):
        tag_path = self.root / "tag-only.bin"
        tag = ID3()
        tag.add(TIT2(encoding=3, text=["Secret title"]))
        tag.save(str(tag_path))
        audio = b"\xff\xfb\x90\x00" + b"\x00" * 417
        path.write_bytes(tag_path.read_bytes() + audio)
        return audio

    def flac_bytes(self, comments=()):
        stream_info = (
            struct.pack(">HH", 4096, 4096)
            + b"\x00" * 6
            + ((44100 << 44) | ((1 - 1) << 41) | ((16 - 1) << 36)).to_bytes(8, "big")
            + b"\x00" * 16
        )
        self.assertEqual(len(stream_info), 34)
        if not comments:
            return (
                b"fLaC"
                + bytes([0x80])
                + len(stream_info).to_bytes(3, "big")
                + stream_info
            )
        vendor = b"test"
        payload = (
            struct.pack("<I", len(vendor)) + vendor + struct.pack("<I", len(comments))
        )
        for comment in comments:
            raw = comment.encode("utf-8")
            payload += struct.pack("<I", len(raw)) + raw
        return (
            b"fLaC"
            + b"\x00"
            + len(stream_info).to_bytes(3, "big")
            + stream_info
            + b"\x84"
            + len(payload).to_bytes(3, "big")
            + payload
        )

    def test_unsupported_extension_returns_false_and_unsupported_status(self):
        path = self.root / "notes.txt"
        original = b"unsupported file content"
        path.write_bytes(original)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNSUPPORTED)
        self.assertFalse(result)
        self.assertFalse(result.changed)
        self.assertFalse(result.ok)
        self.assertFalse(metadata_cleaner.remove_metadata(path))
        self.assertEqual(path.read_bytes(), original)

    def test_invalid_path_type_returns_unsupported_without_exception(self):
        result = metadata_cleaner.remove_metadata_with_status(12345)
        self.assertEqual(result.status, CleanStatus.UNSUPPORTED)
        self.assertFalse(result)
        self.assertFalse(metadata_cleaner.remove_metadata(None))

    def test_mp3_cleaning_removes_id3v2_preserves_audio_and_is_idempotent(self):
        path = self.root / "tagged.mp3"
        audio = self.make_tagged_mp3(path)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.CLEANED)
        self.assertTrue(result)
        self.assertTrue(result.ok)
        self.assertEqual(path.read_bytes(), audio)
        with self.assertRaises(ID3NoHeaderError):
            ID3(str(path))

        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), audio)

    def test_mp3_id3v1_only_cleaning_strips_trailing_tag(self):
        path = self.root / "id3v1.mp3"
        audio = b"\xff\xfb\x90\x00" + b"\x00" * 413
        tag_v1 = b"TAG" + b"Secret".ljust(30, b"\x00") + b"\x00" * 95
        self.assertEqual(len(tag_v1), 128)
        path.write_bytes(audio + tag_v1)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.CLEANED)
        self.assertTrue(result)
        self.assertEqual(path.read_bytes(), audio)
        self.assert_no_temp_siblings(path)

    def test_mp3_without_tags_returns_false_without_changing_bytes(self):
        path = self.root / "clean.mp3"
        content = b"not an mp3 container but has no ID3 header"
        path.write_bytes(content)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), content)

    def test_flac_cleaning_removes_vorbis_comments_and_is_idempotent(self):
        path = self.root / "tagged.flac"
        path.write_bytes(self.flac_bytes(["ARTIST=Alice Secret", "TITLE=Secret"]))
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.CLEANED)
        self.assertTrue(result)
        self.assertIsNone(FLAC(str(path)).tags)
        self.assertTrue(path.read_bytes().startswith(b"fLaC"))
        self.assert_no_temp_siblings(path)

        cleaned_bytes = path.read_bytes()
        second = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(second.status, CleanStatus.UNCHANGED)
        self.assertFalse(second)
        self.assertEqual(path.read_bytes(), cleaned_bytes)

    def test_flac_without_comments_returns_false_without_changing_bytes(self):
        path = self.root / "clean.flac"
        original = self.flac_bytes()
        path.write_bytes(original)
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertEqual(path.read_bytes(), original)

    def test_zip_dispatch_truthfulness_and_legacy_handler_compatibility(self):
        path = self.root / "plain.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("notes.txt", "safe content")
        original = path.read_bytes()
        result = metadata_cleaner.remove_metadata_with_status(path)
        self.assertEqual(result.status, CleanStatus.UNCHANGED)
        self.assertFalse(result)
        self.assertFalse(metadata_cleaner.remove_metadata(path))
        self.assertEqual(path.read_bytes(), original)
        # Existing public ZIP handler remains truthy for a valid processed ZIP.
        self.assertTrue(metadata_cleaner.remove_metadata_from_zip(path))
        self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
