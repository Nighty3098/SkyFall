import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from src.modules import file_analyzer as fa_module
from src.modules.file_analyzer import (
    FileAnalyzer,
    FileSizeLimitError,
    validate_virustotal_upload_url,
)


def _response(status_code=200, json_data=None, text=""):
    response = MagicMock()
    response.status_code = status_code
    response.text = text
    response.json.return_value = json_data
    return response


def _analysis_response(status, results=None):
    attributes = {"status": status}
    if results is not None:
        attributes["results"] = results
    return _response(200, {"data": {"attributes": attributes}})


class FileAnalyzerTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def write_file(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return path

    async def new_analyzer(self, key="test-key"):
        analyzer = FileAnalyzer(key)
        await analyzer._client.aclose()
        analyzer._client = AsyncMock()
        self.addAsyncCleanup(analyzer.close)
        return analyzer


class FileSizeLimitTests(FileAnalyzerTestCase):
    async def test_bounded_file_read_enforces_byte_limit(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("data.bin", b"1234567890")

        with patch.object(fa_module, "MAX_IN_MEMORY_READ_BYTES", 10):
            self.assertEqual(await analyzer._read_file_bytes(path), b"1234567890")

        self.write_file("data.bin", b"12345678901")
        with patch.object(fa_module, "MAX_IN_MEMORY_READ_BYTES", 10):
            with self.assertRaisesRegex(FileSizeLimitError, "read limit"):
                await analyzer._read_file_bytes(path)

    async def test_tail_scan_detects_hidden_data_across_chunk_boundary(self):
        analyzer = await self.new_analyzer()
        marker = fa_module.PNG_EOF_MARKER
        path = self.write_file("image.png", b"XY" + marker + b"abc")

        with patch.object(fa_module, "TAIL_SCAN_CHUNK_BYTES", 3):
            result = await analyzer.check_tail_data(path)
        self.assertEqual(result, {"hidden_data": True, "tail_size": 3})

        clean = self.write_file("clean.png", b"data" + marker)
        self.assertEqual(
            await analyzer.check_tail_data(clean),
            {"hidden_data": False, "tail_size": 0},
        )

    async def test_strings_stream_across_chunk_boundaries(self):
        analyzer = await self.new_analyzer()
        path = self.write_file(
            "strings.bin", b"\x00alpha\x01beta string\x00abcdefgh\x00\x00"
        )

        with patch.object(fa_module, "STRING_SCAN_CHUNK_BYTES", 3):
            result = await analyzer.get_strings(path, min_len=4)
        self.assertEqual(result, ["alpha", "beta string", "abcdefgh"])

    async def test_strings_oversized_input_is_rejected_before_opening(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("large.bin", b"abcdefghij")

        with (
            patch.object(fa_module, "MAX_STRINGS_FILE_BYTES", 5),
            patch("builtins.open", wraps=open) as open_mock,
        ):
            with self.assertRaisesRegex(FileSizeLimitError, "strings-scan limit"):
                await analyzer.get_strings(path)
        self.assertFalse(open_mock.called)

    async def test_strings_output_limit_raises_clear_error(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("strings.bin", b"abcd\x00efgh")

        with patch.object(fa_module, "MAX_STRINGS_OUTPUT_BYTES", 4):
            with self.assertRaisesRegex(FileSizeLimitError, "output limit"):
                await analyzer.get_strings(path, min_len=4)

    async def test_upload_rejects_oversized_file_before_network(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("large.bin", b"x" * 11)

        with patch.object(fa_module, "MAX_VIRUSTOTAL_UPLOAD_BYTES", 10):
            with self.assertRaisesRegex(FileSizeLimitError, "upload limit"):
                await analyzer.upload_and_scan_file(str(path))

        analyzer._client.post.assert_not_called()

    async def test_virustotal_analyze_returns_size_limit_error(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("large.bin", b"x" * 11)

        with (
            patch.object(
                analyzer, "_calculate_sha256", AsyncMock(return_value="a" * 64)
            ),
            patch.object(analyzer, "check_file_by_hash", AsyncMock(return_value=None)),
            patch.object(fa_module, "MAX_VIRUSTOTAL_UPLOAD_BYTES", 10),
        ):
            result = await analyzer.virustotal_analyze(str(path))

        self.assertIn("error", result)
        self.assertIn("upload limit", result["error"])


class VirusTotalUploadSecurityTests(FileAnalyzerTestCase):
    def test_upload_url_validation_accepts_only_virustotal_https(self):
        for url in (
            "https://www.virustotal.com/_ah/upload/abc",
            "https://bigfiles.virustotal.com/_ah/upload/abc?token=1",
        ):
            with self.subTest(url=url):
                self.assertEqual(validate_virustotal_upload_url(url), url)

        for url in (
            "http://www.virustotal.com/_ah/upload/abc",
            "http://bigfiles.virustotal.com/_ah/upload/abc",
            "https://evil.example/_ah/upload/abc",
            "https://bigfiles.virustotal.com.evil.example/upload",
            "https://www.virustotal.com@evil.example/upload",
            "https://www.virustotal.com:444/_ah/upload/abc",
            "https://www.virustotal.com\\@evil.example/upload",
            " https://www.virustotal.com/_ah/upload/abc",
            "",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_virustotal_upload_url(url)

    async def test_get_large_file_upload_url_rejects_malicious_url(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.return_value = _response(
            200, {"data": "https://evil.example/upload"}
        )

        self.assertIsNone(await analyzer.get_large_file_upload_url())

    async def test_upload_refuses_malicious_url_without_posting(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("large.bin", b"ab")

        with (
            patch.object(fa_module, "VIRUSTOTAL_LARGE_FILE_THRESHOLD_BYTES", 1),
            patch.object(
                analyzer,
                "get_large_file_upload_url",
                AsyncMock(return_value="https://evil.example/upload"),
            ),
        ):
            result = await analyzer.upload_and_scan_file(str(path))

        self.assertIsNone(result)
        analyzer._client.post.assert_not_called()

    async def test_api_key_is_not_in_default_client_headers(self):
        analyzer = FileAnalyzer("secret-key")
        self.addAsyncCleanup(analyzer.close)
        self.assertNotIn("x-apikey", analyzer._client.headers)

    async def test_small_upload_streams_file_with_authenticated_api_headers(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("sample.bin", b"hello world")
        captured = {}

        async def fake_post(url, files=None, **kwargs):
            filename, file_handle = files["file"]
            captured["url"] = url
            captured["filename"] = filename
            captured["content"] = file_handle.read()
            captured["headers"] = kwargs.get("headers", {})
            return _response(200, {"data": {"id": "analysis-small"}})

        analyzer._client.post.side_effect = fake_post
        analysis_id = await analyzer.upload_and_scan_file(str(path))

        self.assertEqual(analysis_id, "analysis-small")
        self.assertEqual(captured["url"], "https://www.virustotal.com/api/v3/files")
        self.assertEqual(captured["filename"], "sample.bin")
        self.assertEqual(captured["content"], b"hello world")
        self.assertEqual(captured["headers"].get("x-apikey"), "test-key")

    async def test_large_upload_valid_flow_omits_api_key_and_streams(self):
        analyzer = await self.new_analyzer()
        await analyzer._client.aclose()
        requests = []

        async def handler(request):
            await request.aread()
            requests.append(request)
            if request.url.host == "www.virustotal.com":
                return httpx.Response(
                    200,
                    json={"data": ("https://bigfiles.virustotal.com/_ah/upload/token")},
                )
            if request.url.host == "bigfiles.virustotal.com":
                return httpx.Response(200, json={"data": {"id": "analysis-large"}})
            raise AssertionError(f"Unexpected upload host: {request.url}")

        analyzer._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        )
        path = self.write_file("large.bin", b"hello large")

        with patch.object(fa_module, "VIRUSTOTAL_LARGE_FILE_THRESHOLD_BYTES", 1):
            analysis_id = await analyzer.upload_and_scan_file(str(path))

        self.assertEqual(analysis_id, "analysis-large")
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].url.host, "www.virustotal.com")
        self.assertIn("x-apikey", requests[0].headers)
        self.assertEqual(requests[1].url.host, "bigfiles.virustotal.com")
        self.assertNotIn("x-apikey", requests[1].headers)
        self.assertIn(b"hello large", requests[1].content)

    async def test_large_upload_does_not_follow_redirects(self):
        analyzer = await self.new_analyzer()
        await analyzer._client.aclose()
        requests = []

        async def handler(request):
            requests.append(request)
            if request.url.host == "www.virustotal.com":
                return httpx.Response(
                    200,
                    json={"data": ("https://bigfiles.virustotal.com/_ah/upload/token")},
                )
            return httpx.Response(
                307, headers={"Location": "https://evil.example/steal"}
            )

        analyzer._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        )
        path = self.write_file("large.bin", b"ab")

        with patch.object(fa_module, "VIRUSTOTAL_LARGE_FILE_THRESHOLD_BYTES", 1):
            result = await analyzer.upload_and_scan_file(str(path))

        self.assertIsNone(result)
        self.assertEqual(len(requests), 2)
        self.assertTrue(all(request.url.host != "evil.example" for request in requests))


class WaitForAnalysisTests(FileAnalyzerTestCase):
    async def test_completed_analysis_returns_results(self):
        analyzer = await self.new_analyzer()
        results = {"Engine": {"category": "malicious", "result": "Bad"}}
        analyzer._client.get.return_value = _analysis_response("completed", results)

        result = await analyzer.wait_for_analysis(
            "analysis-1", timeout=10, poll_interval=0, max_polls=3
        )

        self.assertEqual(result, results)
        analyzer._client.get.assert_awaited_once()
        headers = analyzer._client.get.await_args.kwargs["headers"]
        self.assertEqual(headers.get("x-apikey"), "test-key")

    async def test_in_progress_then_completed_polls_bounded_times(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.side_effect = [
            _analysis_response("queued"),
            _analysis_response("in-progress"),
            _analysis_response("completed", {"Engine": {"category": "harmless"}}),
        ]

        with patch.object(fa_module.asyncio, "sleep", new=AsyncMock()) as sleep_mock:
            result = await analyzer.wait_for_analysis(
                "analysis-2", timeout=100, poll_interval=30, max_polls=5
            )

        self.assertEqual(result, {"Engine": {"category": "harmless"}})
        self.assertEqual(analyzer._client.get.await_count, 3)
        self.assertEqual(sleep_mock.await_count, 2)

    async def test_in_progress_timeout_returns_analysis_id(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.return_value = _analysis_response("queued")

        with patch.object(fa_module.asyncio, "sleep", new=AsyncMock()) as sleep_mock:
            result = await analyzer.wait_for_analysis(
                "analysis-3", timeout=1000, poll_interval=30, max_polls=3
            )

        self.assertEqual(result["analysis_id"], "analysis-3")
        self.assertEqual(result["status"], "timeout")
        self.assertEqual(result["last_status"], "queued")
        self.assertTrue(result["in_progress"])
        self.assertTrue(result["timeout"])
        self.assertIn("analysis-3", result["error"])
        self.assertEqual(analyzer._client.get.await_count, 3)
        self.assertEqual(sleep_mock.await_count, 2)

    async def test_deadline_timeout_uses_bounded_remaining_sleep(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.return_value = _analysis_response("in-progress")
        now = [0.0]

        def clock():
            return now[0]

        async def fake_sleep(seconds):
            now[0] += seconds

        with patch.object(fa_module.asyncio, "sleep", side_effect=fake_sleep):
            result = await analyzer.wait_for_analysis(
                "analysis-4",
                timeout=5,
                poll_interval=2,
                max_polls=100,
                clock=clock,
            )

        self.assertEqual(result["analysis_id"], "analysis-4")
        self.assertEqual(result["status"], "timeout")
        self.assertEqual(now[0], 5.0)
        self.assertEqual(analyzer._client.get.await_count, 3)

    async def test_terminal_failure_status_returns_immediately(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.return_value = _analysis_response("failed")

        with patch.object(fa_module.asyncio, "sleep", new=AsyncMock()) as sleep_mock:
            result = await analyzer.wait_for_analysis(
                "analysis-5", timeout=100, poll_interval=30, max_polls=5
            )

        self.assertEqual(result["analysis_id"], "analysis-5")
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["in_progress"])
        self.assertFalse(result["timeout"])
        self.assertIn("failed", result["error"])
        sleep_mock.assert_not_awaited()

    async def test_http_error_returns_none(self):
        analyzer = await self.new_analyzer()
        analyzer._client.get.return_value = _response(500, text="error")

        result = await analyzer.wait_for_analysis(
            "analysis-6", timeout=10, poll_interval=0, max_polls=2
        )

        self.assertIsNone(result)
        analyzer._client.get.assert_awaited_once()

    async def test_virustotal_analyze_propagates_in_progress_result(self):
        analyzer = await self.new_analyzer()
        path = self.write_file("sample.bin", b"sample")
        pending = analyzer._analysis_incomplete_result("analysis-7", "in-progress")

        with (
            patch.object(
                analyzer, "_calculate_sha256", AsyncMock(return_value="b" * 64)
            ),
            patch.object(analyzer, "check_file_by_hash", AsyncMock(return_value=None)),
            patch.object(
                analyzer, "upload_and_scan_file", AsyncMock(return_value="analysis-7")
            ),
            patch.object(
                analyzer, "wait_for_analysis", AsyncMock(return_value=pending)
            ),
        ):
            result = await analyzer.virustotal_analyze(str(path))

        self.assertEqual(result, pending)
        self.assertEqual(result["analysis_id"], "analysis-7")
        self.assertEqual(result["status"], "timeout")

    async def test_zero_max_polls_returns_timeout_without_request(self):
        analyzer = await self.new_analyzer()

        result = await analyzer.wait_for_analysis("analysis-8", max_polls=0)

        self.assertEqual(result["analysis_id"], "analysis-8")
        self.assertEqual(result["status"], "timeout")
        analyzer._client.get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
