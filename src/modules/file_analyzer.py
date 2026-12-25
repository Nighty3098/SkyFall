import asyncio
import datetime
import hashlib
import os
import re as _re
import stat
import time
from pathlib import Path
from urllib.parse import urlsplit

import hachoir.core.config as _hconfig
import hachoir.metadata.setter as _hms
import httpx
import magic
from fake_useragent import UserAgent
from hachoir.metadata import extractMetadata
from hachoir.parser import createParser
from loguru import logger

_hconfig.quiet = True

_hms.DATETIME_REGEX1 = _re.compile(
    r"^([0-9]{4})~([01][0-9])~([0-9]{1,2})~([0-9]{1,2})~([0-9]{1,2})~([0-9]{1,2})$"
)
_hms.DATETIME_REGEX2 = _re.compile(
    r"^([01]?[0-9])~([0-9]{1,2})~([0-9]{4})~([0-9]{1,2})~([0-9]{1,2})~([0-9]{1,2})$"
)

_MIB = 1024 * 1024

# Safety limits for local file analysis and VirusTotal operations.
MAX_IN_MEMORY_READ_BYTES = 8 * _MIB
TAIL_SCAN_CHUNK_BYTES = 1 * _MIB
STRING_SCAN_CHUNK_BYTES = 1 * _MIB
MAX_STRINGS_FILE_BYTES = 256 * _MIB
MAX_STRINGS_OUTPUT_BYTES = 8 * _MIB
MAX_STRINGS_COUNT = 50_000
MAX_STRING_LENGTH = 1 * _MIB
MAX_VIRUSTOTAL_UPLOAD_BYTES = 650 * _MIB
VIRUSTOTAL_LARGE_FILE_THRESHOLD_BYTES = 32 * _MIB

# VirusTotal returns pre-signed large-file upload URLs on these hosts.
ALLOWED_VIRUSTOTAL_UPLOAD_HOSTS = frozenset(
    {"www.virustotal.com", "bigfiles.virustotal.com"}
)

# VirusTotal analysis polling policy.
ANALYSIS_POLL_INTERVAL_SECONDS = 30.0
ANALYSIS_TIMEOUT_SECONDS = 300.0
ANALYSIS_MAX_POLLS = 10
ANALYSIS_TERMINAL_FAILURE_STATUSES = frozenset(
    {"failed", "error", "cancelled", "canceled"}
)

PNG_EOF_MARKER = b"IEND\xaeB`\x82"


class FileSizeLimitError(ValueError):
    """Raised when a file or generated output exceeds a documented safety limit."""


def validate_virustotal_upload_url(url):
    """Validate a VirusTotal-provided upload URL before sending any data to it.

    Large-file upload URLs are pre-signed and must use HTTPS on a known
    VirusTotal upload host without credentials or a non-default port.
    """
    if not isinstance(url, str) or not url:
        raise ValueError("VirusTotal upload URL must be a non-empty string")
    if url != url.strip() or any(
        ord(ch) <= 0x20 or ord(ch) == 0x7F or ch == "\\" for ch in url
    ):
        raise ValueError("VirusTotal upload URL contains unsafe characters")

    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ValueError("VirusTotal upload URL is malformed") from exc

    if parsed.scheme.lower() != "https":
        raise ValueError("VirusTotal upload URL must use HTTPS")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("VirusTotal upload URL must not contain credentials")
    if hostname not in ALLOWED_VIRUSTOTAL_UPLOAD_HOSTS:
        raise ValueError(f"VirusTotal upload URL host is not allowed: {hostname!r}")
    if port not in (None, 443):
        raise ValueError("VirusTotal upload URL must use the default HTTPS port")
    return url


class FileAnalyzer:
    def __init__(self, virustotal_api_key):
        logger.debug("Init: FileAnalyzer")
        self.API_KEYS = {
            "VIRUSTOTAL": virustotal_api_key,
        }
        self.HEADERS = {
            "accept": "application/json",
            "x-apikey": self.API_KEYS["VIRUSTOTAL"],
        }
        self.ua = UserAgent()
        # The API key is supplied per request to trusted API endpoints only.
        # Redirects are never followed automatically, including for uploads.
        self._client = httpx.AsyncClient(timeout=120, follow_redirects=False)

    def _api_headers(self):
        return {
            "accept": "application/json",
            "x-apikey": self.API_KEYS.get("VIRUSTOTAL", ""),
        }

    def update_api_key(self, new_key):
        self.API_KEYS["VIRUSTOTAL"] = new_key
        self.HEADERS["x-apikey"] = new_key

    async def close(self):
        await self._client.aclose()

    async def _read_file_bytes(self, path, max_bytes=None):
        limit = MAX_IN_MEMORY_READ_BYTES if max_bytes is None else max_bytes

        def _read(path):
            file_size = os.path.getsize(path)
            if file_size > limit:
                raise FileSizeLimitError(
                    f"File '{path}' is {file_size} bytes and exceeds the "
                    f"{limit}-byte in-memory read limit."
                )
            with open(path, "rb") as f:
                data = f.read(limit + 1)
            if len(data) > limit:
                raise FileSizeLimitError(
                    f"File '{path}' exceeds the {limit}-byte in-memory read limit."
                )
            return data

        return await asyncio.to_thread(_read, path)

    async def _calculate_sha256(self, path):
        logger.debug("Calc file sha256...")

        def _hash(path):
            sha256_hash = hashlib.sha256()
            with open(path, "rb") as f:
                for byte_block in iter(lambda: f.read(65536), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()

        return await asyncio.to_thread(_hash, path)

    async def check_file_by_hash(self, path):
        url = f"https://www.virustotal.com/api/v3/files/{path}"
        response = await self._client.get(url, headers=self._api_headers())

        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            return None
        else:
            logger.error(f"Error: {response.status_code}")
            return None

    async def get_large_file_upload_url(self):
        url = "https://www.virustotal.com/api/v3/files/upload_url"
        response = await self._client.get(url, headers=self._api_headers())

        if response.status_code == 200:
            try:
                upload_url = response.json()["data"]
                return validate_virustotal_upload_url(upload_url)
            except (KeyError, TypeError, ValueError) as exc:
                logger.error(f"Rejected invalid large file upload URL: {exc}")
                return None
        else:
            logger.error(
                f"Error while getting large file upload url: {response.status_code}"
            )
            logger.debug(response.text)
            return None

    @staticmethod
    def _upload_size_error(file_path, file_size_bytes):
        return FileSizeLimitError(
            f"File '{file_path}' is {file_size_bytes / _MIB:.2f} MB and exceeds "
            f"the VirusTotal upload limit of "
            f"{MAX_VIRUSTOTAL_UPLOAD_BYTES // _MIB} MB."
        )

    async def upload_and_scan_file(self, file_path):
        file_size_bytes = os.path.getsize(file_path)
        file_size_mb = file_size_bytes / _MIB

        logger.debug(f"File size: {file_size_mb:.2f} MB")

        if file_size_bytes > MAX_VIRUSTOTAL_UPLOAD_BYTES:
            error = self._upload_size_error(file_path, file_size_bytes)
            logger.error(f"Error: {error}")
            raise error

        if file_size_bytes > VIRUSTOTAL_LARGE_FILE_THRESHOLD_BYTES:
            logger.debug("File size > 32 MB...")
            upload_url = await self.get_large_file_upload_url()
            if not upload_url:
                return None
            try:
                upload_url = validate_virustotal_upload_url(upload_url)
            except ValueError as exc:
                logger.error(f"Refusing unvalidated upload URL: {exc}")
                return None
            authenticated_upload = False
        else:
            logger.debug("File size < 32 mb...")
            upload_url = "https://www.virustotal.com/api/v3/files"
            authenticated_upload = True

        logger.debug("Starting upload to virustotal...")

        with open(file_path, "rb") as f:
            actual_size = os.fstat(f.fileno()).st_size
            if actual_size > MAX_VIRUSTOTAL_UPLOAD_BYTES:
                error = self._upload_size_error(file_path, actual_size)
                logger.error(f"Error: {error}")
                raise error
            filename = os.path.basename(file_path)
            # Passing the open file lets httpx stream multipart chunks instead
            # of materializing the whole file in memory.
            files = {"file": (filename, f)}
            request_kwargs = {"follow_redirects": False}
            if authenticated_upload:
                request_kwargs["headers"] = self._api_headers()
            response = await self._client.post(
                upload_url, files=files, **request_kwargs
            )

        if response.status_code == 200:
            analysis_data = response.json()
            analysis_id = analysis_data["data"]["id"]
            return analysis_id
        else:
            logger.error(f"Error: {response.status_code}")
            if 300 <= response.status_code < 400:
                logger.error("VirusTotal upload redirect was not followed.")
            logger.debug(response.text)
            return None

    @staticmethod
    def _analysis_incomplete_result(analysis_id, last_status, *, terminal_status=None):
        if terminal_status is not None:
            return {
                "analysis_id": analysis_id,
                "status": terminal_status,
                "last_status": last_status,
                "in_progress": False,
                "timeout": False,
                "error": (
                    f"VirusTotal analysis {analysis_id} ended with status "
                    f"'{terminal_status}'."
                ),
            }
        return {
            "analysis_id": analysis_id,
            "status": "timeout",
            "last_status": last_status,
            "in_progress": True,
            "timeout": True,
            "error": (
                f"VirusTotal analysis {analysis_id} did not complete before the "
                f"polling timeout (last status: {last_status})."
            ),
        }

    async def wait_for_analysis(
        self,
        analysis_id,
        *,
        timeout=None,
        poll_interval=None,
        max_polls=None,
        clock=None,
    ):
        timeout = ANALYSIS_TIMEOUT_SECONDS if timeout is None else timeout
        poll_interval = (
            ANALYSIS_POLL_INTERVAL_SECONDS if poll_interval is None else poll_interval
        )
        max_polls = ANALYSIS_MAX_POLLS if max_polls is None else max_polls
        clock = time.monotonic if clock is None else clock
        url = f"https://www.virustotal.com/api/v3/analyses/{analysis_id}"
        deadline = clock() + timeout
        last_status = "unknown"
        polls = 0

        while True:
            if polls > 0 and clock() >= deadline:
                return self._analysis_incomplete_result(analysis_id, last_status)
            if max_polls is not None and polls >= max_polls:
                return self._analysis_incomplete_result(analysis_id, last_status)

            polls += 1
            response = await self._client.get(url, headers=self._api_headers())
            if response.status_code != 200:
                logger.error(f"Error: {response.status_code}")
                return None

            attributes = response.json()["data"]["attributes"]
            status = attributes.get("status", "unknown")
            if status == "completed":
                logger.debug("Complete!")
                return attributes.get("results", {})

            last_status = status
            if status in ANALYSIS_TERMINAL_FAILURE_STATUSES:
                logger.error(
                    f"VirusTotal analysis {analysis_id} ended with status: {status}"
                )
                return self._analysis_incomplete_result(
                    analysis_id, last_status, terminal_status=status
                )
            if max_polls is not None and polls >= max_polls:
                return self._analysis_incomplete_result(analysis_id, last_status)
            now = clock()
            if now >= deadline:
                return self._analysis_incomplete_result(analysis_id, last_status)
            sleep_for = max(0.0, min(poll_interval, deadline - now))
            await asyncio.sleep(sleep_for)

    def get_virustotal_info(self, hash_value, stats, results=None):
        info = {
            "hash": f"{hash_value[:16]}...",
            "malicious": stats.get("malicious", 0),
            "suspicious": stats.get("suspicious", 0),
            "harmless": stats.get("harmless", 0),
            "undetected": stats.get("undetected", 0),
            "detected": [],
        }
        if results:
            found_threats = False
            for engine, details in results.items():
                category = details.get("category")
                if category in ["malicious", "suspicious"]:
                    found_threats = True
                    result_name = details.get("result", "Unknown Threat")
                    info["detected"].append(
                        f"[{category.upper()}] {engine}: {result_name}"
                    )
            if not found_threats:
                info["detected"] = ["Not found"]
        return info

    async def virustotal_analyze(self, path, upload_if_unknown=True):
        if not os.path.exists(path):
            logger.debug(f"Error: File {path} not found.")
            return {"error": f"File not found: {path}"}

        file_hash = await self._calculate_sha256(path)
        logger.debug(f"SHA-256: {file_hash}")

        report = await self.check_file_by_hash(file_hash)

        if report:
            logger.debug("Found in VirusTotal DB!")
            attributes = report["data"]["attributes"]
            stats = attributes["last_analysis_stats"]
            results = attributes.get("last_analysis_results")
            return self.get_virustotal_info(file_hash, stats, results)

        logger.debug("File not found in VirusTotal DB.")
        if not self.API_KEYS.get("VIRUSTOTAL"):
            return {"error": "VirusTotal API key not configured"}
        if not upload_if_unknown:
            return {"error": "File not found in VirusTotal; upload was not requested"}
        try:
            analysis_id = await self.upload_and_scan_file(path)
        except FileSizeLimitError as exc:
            return {"error": str(exc)}
        if not analysis_id:
            return {"error": "Failed to upload file to VirusTotal"}
        results = await self.wait_for_analysis(analysis_id)
        if not results:
            return {
                "error": "VirusTotal analysis did not complete",
                "analysis_id": analysis_id,
            }
        if (
            isinstance(results, dict)
            and results.get("analysis_id") == analysis_id
            and "error" in results
        ):
            return results
        stats = {
            "malicious": 0,
            "suspicious": 0,
            "harmless": 0,
            "undetected": 0,
        }
        for engine, res in results.items():
            category = res.get("category")
            if category in stats:
                stats[category] += 1
        return self.get_virustotal_info(file_hash, stats)

    def get_file_type(self, path):
        path = Path(path)
        try:
            mime = magic.Magic(mime=True)
            return mime.from_file(str(path))
        except Exception as e:
            return str(e)

    async def _get_file_hashes(self, path: Path) -> dict:
        def _hashes(path):
            md5_hash = hashlib.md5()
            sha256_hash = hashlib.sha256()
            try:
                with open(path, "rb") as f:
                    for byte_block in iter(lambda: f.read(65536), b""):
                        md5_hash.update(byte_block)
                        sha256_hash.update(byte_block)
                return {"md5": md5_hash.hexdigest(), "sha256": sha256_hash.hexdigest()}
            except Exception:
                return {"md5": "Error", "sha256": "Error"}

        return await asyncio.to_thread(_hashes, path)

    async def check_tail_data(self, path):
        def _scan(path):
            file_size = os.path.getsize(path)
            marker = PNG_EOF_MARKER
            overlap = len(marker) - 1
            chunk_size = max(int(TAIL_SCAN_CHUNK_BYTES), 1)
            carry = b""
            total_read = 0
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break
                    data = carry + chunk
                    data_start = total_read - len(carry)
                    idx = data.find(marker)
                    if idx != -1:
                        tail_size = file_size - (data_start + idx + len(marker))
                        if tail_size > 0:
                            return {"hidden_data": True, "tail_size": tail_size}
                        return {"hidden_data": False, "tail_size": 0}
                    total_read += len(chunk)
                    carry = data[-overlap:] if overlap > 0 else b""
            return {"hidden_data": False, "tail_size": 0}

        return await asyncio.to_thread(_scan, path)

    @staticmethod
    def extract_file_info_sync(path: str) -> dict:
        p = Path(path)
        info = {}

        if not p.exists():
            return info

        info["file_size"] = p.stat().st_size

        try:
            mime = magic.Magic(mime=True)
            info["mime_type"] = mime.from_file(str(p))
        except Exception:
            pass

        def _parse(path):
            parser = createParser(str(path))
            if not parser:
                return {}
            try:
                metadata = extractMetadata(parser)
                if not metadata:
                    return {}
                result = {}
                for key in ("width", "height", "duration"):
                    val = metadata.get(key)
                    if val is not None:
                        result[key] = int(val) if key != "duration" else float(val)
                lat = metadata.get("latitude")
                lng = metadata.get("longitude")
                if lat is not None and lng is not None:
                    result["gps_latitude"] = float(lat)
                    result["gps_longitude"] = float(lng)
                return result
            except Exception:
                return {}
            finally:
                parser.stream._input.close()

        info.update(_parse(p))
        return info

    async def get_metadata(self, path):
        path = Path(path)

        if not path.exists():
            return {"error": f"File '{path}' not found."}

        file_stat = path.stat()

        def _ts_to_str(ts):
            return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

        created_time = _ts_to_str(file_stat.st_ctime)
        modified_time = _ts_to_str(file_stat.st_mtime)
        accessed_time = _ts_to_str(file_stat.st_atime)

        file_permissions = stat.filemode(file_stat.st_mode)
        size_kb = file_stat.st_size / 1024

        meta = {
            "File": path.name,
            "Size": f"{size_kb:.2f} KB ({file_stat.st_size} bytes)",
            "Created (OS)": created_time,
            "Modified (OS)": modified_time,
            "Accessed (OS)": accessed_time,
            "Permissions": file_permissions,
        }

        hashes = await self._get_file_hashes(path)
        meta["MD5 Hash"] = hashes["md5"]
        meta["SHA-256 Hash"] = hashes["sha256"]

        try:

            def _mime(path):
                mime = magic.Magic(mime=True)
                return mime.from_file(str(path))

            file_type = await asyncio.to_thread(_mime, path)
            meta["MIME type"] = file_type
        except Exception as e:
            meta["MIME type"] = f"unknown ({e})"

        def _parse_metadata(path):
            parser = createParser(str(path))
            if not parser:
                return None
            try:
                metadata = extractMetadata(parser)
                if metadata:
                    return metadata.exportPlaintext()
                return []
            except Exception:
                raise
            finally:
                parser.stream._input.close()

        try:
            text_data = await asyncio.to_thread(_parse_metadata, path)
            if text_data is None:
                meta["Internal metadata (Hachoir)"] = [
                    "Hachoir could not parse this format."
                ]
            elif text_data:
                meta["Internal metadata (Hachoir)"] = list(text_data)
            else:
                meta["Internal metadata (Hachoir)"] = [
                    "No internal metadata found in file."
                ]
        except Exception as e:
            meta["Internal metadata (Hachoir)"] = [f"Error reading metadata: {e}"]

        return meta

    async def get_gps_coordinates(self, path) -> tuple[float, float] | None:
        def _extract(path):
            parser = createParser(str(path))
            if not parser:
                return None
            try:
                metadata = extractMetadata(parser)
                if not metadata:
                    return None
                lat = metadata.get("latitude")
                lng = metadata.get("longitude")
                if lat is not None and lng is not None:
                    return (float(lat), float(lng))
                return None
            except Exception:
                return None
            finally:
                parser.stream._input.close()

        return await asyncio.to_thread(_extract, path)

    async def get_strings(self, path, min_len=4):
        if not isinstance(min_len, int) or isinstance(min_len, bool) or min_len < 1:
            raise ValueError("min_len must be a positive integer")

        def _extract(path):
            file_size = os.path.getsize(path)
            if file_size > MAX_STRINGS_FILE_BYTES:
                raise FileSizeLimitError(
                    f"File '{path}' is {file_size} bytes and exceeds the "
                    f"{MAX_STRINGS_FILE_BYTES}-byte strings-scan limit."
                )

            pattern = _re.compile(rb"[ -~]{" + str(min_len).encode() + rb",}")
            trailing_printable = _re.compile(rb"[ -~]+\Z")
            results = []
            output_bytes = 0
            pending = b""
            discarding_run = False

            def add_string(raw):
                nonlocal output_bytes
                if len(raw) > MAX_STRING_LENGTH:
                    raw = raw[:MAX_STRING_LENGTH]
                if len(raw) < min_len:
                    return
                if len(results) >= MAX_STRINGS_COUNT:
                    raise FileSizeLimitError(
                        f"Strings extraction for '{path}' exceeded the limit of "
                        f"{MAX_STRINGS_COUNT} results."
                    )
                if output_bytes + len(raw) > MAX_STRINGS_OUTPUT_BYTES:
                    raise FileSizeLimitError(
                        f"Strings extraction for '{path}' exceeded the "
                        f"{MAX_STRINGS_OUTPUT_BYTES}-byte output limit."
                    )
                results.append(raw.decode("ascii"))
                output_bytes += len(raw)

            with open(path, "rb") as f:
                bytes_read = 0
                while True:
                    chunk = f.read(STRING_SCAN_CHUNK_BYTES)
                    if not chunk:
                        break
                    bytes_read += len(chunk)
                    if bytes_read > MAX_STRINGS_FILE_BYTES:
                        raise FileSizeLimitError(
                            f"File '{path}' exceeds the "
                            f"{MAX_STRINGS_FILE_BYTES}-byte strings-scan limit."
                        )

                    data = pending + chunk
                    pending = b""

                    if discarding_run:
                        resume = 0
                        while resume < len(data) and 0x20 <= data[resume] <= 0x7E:
                            resume += 1
                        if resume == len(data):
                            continue
                        data = data[resume:]
                        discarding_run = False
                    if not data:
                        continue

                    match = trailing_printable.search(data)
                    if match:
                        body = data[: match.start()]
                        trailing = data[match.start() :]
                    else:
                        body = data
                        trailing = b""

                    for found in pattern.finditer(body):
                        add_string(found.group(0))

                    if trailing:
                        if len(trailing) > MAX_STRING_LENGTH:
                            add_string(trailing[:MAX_STRING_LENGTH])
                            discarding_run = True
                        else:
                            pending = trailing

                if pending:
                    add_string(pending)

            return results

        return await asyncio.to_thread(_extract, path)
