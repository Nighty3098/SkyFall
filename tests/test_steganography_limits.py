import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from src.modules import steganography
from src.modules.steganography import SteganographyAnalyzer


class _FakeImage:
    def __init__(self, size, mode="RGB"):
        self.size = size
        self.mode = mode
        self.convert_calls = []
        self.load_calls = 0
        self.closed = False

    def convert(self, mode):
        self.convert_calls.append(mode)
        raise AssertionError("image decode/convert must not run for rejected input")

    def load(self):
        self.load_calls += 1
        raise AssertionError("image load must not run for rejected input")

    def __array__(self, *args, **kwargs):
        self.load_calls += 1
        raise AssertionError("NumPy decode must not run for rejected input")

    def close(self):
        self.closed = True


class SteganographyLimitTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.analyzer = SteganographyAnalyzer()

    def _pattern_image(self, size=(16, 16)):
        width, height = size
        y, x = np.indices((height, width), dtype=np.int32)
        channels = [
            ((x * 17 + y * 7) % 256).astype(np.uint8),
            ((y * 29 + x * 5) % 256).astype(np.uint8),
            ((x * 11 + y * 3) % 256).astype(np.uint8),
        ]
        data = np.stack(channels, axis=-1)
        return Image.fromarray(data)

    def _write_png(self, name, size=(16, 16), mode="RGB"):
        image = self._pattern_image(size)
        if mode == "RGBA":
            alpha = np.full((size[1], size[0]), 255, dtype=np.uint8)
            data = np.dstack([np.asarray(image), alpha])
            image = Image.fromarray(data)
        path = self.root / name
        image.save(path, format="PNG")
        return path

    def _write_animated_gif(self, name, size=(16, 16)):
        path = self.root / name
        frame1 = self._pattern_image(size).convert("P")
        frame2 = (
            self._pattern_image(size).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        ).convert("P")
        frame1.save(
            path,
            format="GIF",
            save_all=True,
            append_images=[frame2],
            duration=50,
            loop=0,
        )
        return path

    def test_lsb_rejects_pixel_limit_before_decode(self):
        fake = _FakeImage((2000, 1000))
        path = self.root / "huge.png"
        with (
            patch.object(steganography, "MAX_ANALYSIS_PIXELS", 1_000_000),
            patch.object(steganography.Image, "open", return_value=fake),
        ):
            result = asyncio.run(self.analyzer.analyze_lsb(str(path)))

        self.assertIn("LSB analysis failed", result)
        self.assertIn("2,000,000 pixels", result)
        self.assertIn("1,000,000 pixel limit", result)
        self.assertEqual(fake.convert_calls, [])
        self.assertEqual(fake.load_calls, 0)
        self.assertTrue(fake.closed)

    def test_spectral_rejects_working_set_before_decode_or_fft(self):
        fake = _FakeImage((1000, 1000))
        path = self.root / "large.png"
        with (
            patch.object(steganography, "MAX_WORKING_SET_BYTES", 100_000),
            patch.object(steganography.Image, "open", return_value=fake),
            patch.object(
                steganography.np.fft,
                "fft2",
                side_effect=AssertionError("FFT must not run for rejected input"),
            ) as fft2,
        ):
            result = asyncio.run(self.analyzer.analyze_spectral(str(path)))

        self.assertIn("Spectral analysis failed", result)
        self.assertIn("128,000,000 bytes of working memory", result)
        self.assertIn("100,000 byte budget", result)
        self.assertEqual(fake.convert_calls, [])
        self.assertEqual(fake.load_calls, 0)
        self.assertTrue(fake.closed)
        fft2.assert_not_called()

    def test_optional_parameter_rejections_use_callable_limits(self):
        fake = _FakeImage((500, 500))
        path = self.root / "huge.png"
        with patch.object(steganography.Image, "open", return_value=fake):
            result = asyncio.run(
                self.analyzer.analyze_spectral(str(path), max_pixels=100_000)
            )
        self.assertIn("Spectral analysis failed", result)
        self.assertIn("250,000 pixels", result)
        self.assertIn("100,000 pixel limit", result)
        self.assertEqual(fake.load_calls, 0)

        fake_mem = _FakeImage((100, 100))
        with patch.object(steganography.Image, "open", return_value=fake_mem):
            result = asyncio.run(
                self.analyzer.analyze_lsb(str(path), max_working_set_bytes=10_000)
            )
        self.assertIn("LSB analysis failed", result)
        self.assertIn("240,000 bytes of working memory", result)
        self.assertIn("10,000 byte budget", result)
        self.assertEqual(fake_mem.load_calls, 0)

    def test_lsb_accepts_tiny_image_at_exact_budget_boundary(self):
        path = self._write_png("tiny_rgba.png", (16, 16), mode="RGBA")
        pixels = 16 * 16
        exact_budget = pixels * steganography.LSB_WORKING_SET_BYTES_PER_PIXEL

        result = asyncio.run(
            self.analyzer.analyze_lsb(
                str(path),
                max_pixels=pixels,
                max_working_set_bytes=exact_budget,
            )
        )
        self.assertNotIn("analysis failed", result)
        self.assertIn("Channel R:", result)
        self.assertIn("Channel A:", result)
        self.assertIn("Alpha channel check:", result)
        self.assertIn("Uniform alpha", result)
        self.assertIn("Chi-squared test on LSB plane:", result)
        self.assertIn("16x16", result)
        self.assertIn("Max hidden data (all LSBs)", result)

        rejected_pixels = asyncio.run(
            self.analyzer.analyze_lsb(str(path), max_pixels=pixels - 1)
        )
        self.assertIn("LSB analysis failed", rejected_pixels)
        self.assertIn("256 pixels", rejected_pixels)
        self.assertIn("255 pixel limit", rejected_pixels)

        rejected_memory = asyncio.run(
            self.analyzer.analyze_lsb(str(path), max_working_set_bytes=exact_budget - 1)
        )
        self.assertIn("LSB analysis failed", rejected_memory)
        self.assertIn("6,144 bytes of working memory", rejected_memory)
        self.assertIn("6,143 byte budget", rejected_memory)

    def test_spectral_accepts_tiny_image_at_exact_budget_boundary(self):
        path = self._write_png("tiny_rgb.png", (16, 16))
        pixels = 16 * 16
        exact_budget = pixels * steganography.SPECTRAL_WORKING_SET_BYTES_PER_PIXEL

        result = asyncio.run(
            self.analyzer.analyze_spectral(
                str(path),
                max_pixels=pixels,
                max_working_set_bytes=exact_budget,
            )
        )
        self.assertNotIn("analysis failed", result)
        self.assertIn("FFT Magnitude Statistics:", result)
        self.assertIn("Frequency Band Energy:", result)
        self.assertIn("Anomaly Detection:", result)
        self.assertIn("16x16", result)

        rejected_pixels = asyncio.run(
            self.analyzer.analyze_spectral(str(path), max_pixels=pixels - 1)
        )
        self.assertIn("Spectral analysis failed", rejected_pixels)
        self.assertIn("256 pixels", rejected_pixels)
        self.assertIn("255 pixel limit", rejected_pixels)

        rejected_memory = asyncio.run(
            self.analyzer.analyze_spectral(
                str(path), max_working_set_bytes=exact_budget - 1
            )
        )
        self.assertIn("Spectral analysis failed", rejected_memory)
        self.assertIn("32,768 bytes of working memory", rejected_memory)
        self.assertIn("32,767 byte budget", rejected_memory)

    def test_pillow_decompression_bomb_error_is_reported_clearly(self):
        path = self._write_png("tiny_rgb.png", (16, 16))
        with patch.object(steganography.Image, "MAX_IMAGE_PIXELS", 100):
            result = asyncio.run(self.analyzer.analyze_lsb(str(path)))

        self.assertIn("LSB analysis failed", result)
        self.assertIn("Pillow decompression-bomb protection", result)

    def test_pillow_decompression_bomb_warning_is_treated_as_rejection(self):
        path = self._write_png("small_rgb.png", (12, 12))
        with patch.object(steganography.Image, "MAX_IMAGE_PIXELS", 100):
            result = asyncio.run(self.analyzer.analyze_spectral(str(path)))

        self.assertIn("Spectral analysis failed", result)
        self.assertIn("Pillow decompression-bomb protection", result)

    def test_mocked_dimensions_respect_pillow_limit_without_decode(self):
        fake = _FakeImage((11, 10))
        with (
            patch.object(steganography.Image, "MAX_IMAGE_PIXELS", 100),
            patch.object(steganography.Image, "open", return_value=fake),
        ):
            result = asyncio.run(
                self.analyzer.analyze_spectral(str(self.root / "mocked.png"))
            )

        self.assertIn("Spectral analysis failed", result)
        self.assertIn("110 pixels", result)
        self.assertIn("100 pixel limit", result)
        self.assertEqual(fake.convert_calls, [])
        self.assertEqual(fake.load_calls, 0)
        self.assertTrue(fake.closed)

    def test_invalid_dimensions_rejected_before_decode(self):
        for size in ((0, 10), (-1, 10), (10, 0), (None, 10)):
            with self.subTest(size=size):
                fake = _FakeImage(size)
                with patch.object(steganography.Image, "open", return_value=fake):
                    result = asyncio.run(
                        self.analyzer.analyze_lsb(str(self.root / "invalid.png"))
                    )
                self.assertIn("LSB analysis failed", result)
                self.assertIn("invalid dimensions", result)
                self.assertEqual(fake.load_calls, 0)
                self.assertTrue(fake.closed)

    def test_animated_gif_first_frame_analyzed_within_budget(self):
        path = self._write_animated_gif("animated.gif", (16, 16))
        with Image.open(path) as check:
            self.assertGreater(getattr(check, "n_frames", 1), 1)

        lsb = asyncio.run(
            self.analyzer.analyze_lsb(
                str(path), max_pixels=16 * 16, max_working_set_bytes=16 * 16 * 24
            )
        )
        spectral = asyncio.run(
            self.analyzer.analyze_spectral(
                str(path),
                max_pixels=16 * 16,
                max_working_set_bytes=16 * 16 * 128,
            )
        )
        self.assertNotIn("analysis failed", lsb)
        self.assertIn("Channel R:", lsb)
        self.assertNotIn("analysis failed", spectral)
        self.assertIn("FFT Magnitude Statistics:", spectral)

    def test_ela_rejects_oversized_image_before_decode(self):
        fake = _FakeImage((500, 500))
        with patch.object(steganography.Image, "open", return_value=fake):
            result = asyncio.run(
                self.analyzer.analyze_ela(
                    str(self.root / "huge.png"), max_pixels=100_000
                )
            )

        self.assertIn("ELA analysis failed", result)
        self.assertIn("250,000 pixels", result)
        self.assertEqual(fake.convert_calls, [])
        self.assertEqual(fake.load_calls, 0)
        self.assertTrue(fake.closed)

    def test_run_full_analysis_propagates_limits_to_pixel_analyses(self):
        path = self._write_png("tiny_rgb.png", (16, 16))
        results = asyncio.run(self.analyzer.run_full_analysis(str(path), max_pixels=10))

        self.assertEqual(set(results), {"lsb", "spectral", "eoi", "tail", "ela"})
        for key in ("lsb", "spectral", "ela"):
            self.assertIn("analysis failed", results[key])
            self.assertIn("256 pixels", results[key])
            self.assertIn("10 pixel limit", results[key])
        self.assertIn("PNG IEND", results["eoi"])
        self.assertIn("Tail Data Detection", results["tail"])


if __name__ == "__main__":
    unittest.main()
