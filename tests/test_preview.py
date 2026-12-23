import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

from streamguard.capture import WindowCapture, fit_frame, select_window
from streamguard.preview import preview, report


class FrameTests(unittest.TestCase):
    def test_portrait_has_centered_image_and_black_sides(self):
        pixels = np.full((1440, 720, 4), [5, 10, 15, 0], dtype=np.uint8)
        result = fit_frame(pixels, "720p")
        pixels.fill(0)
        self.assertEqual(result.shape, (720, 1280, 3))
        self.assertFalse(result[:, :460].any())
        self.assertTrue((result[:, 460:820] == [5, 10, 15]).all())
        self.assertFalse(result[:, 820:].any())

    def test_wide_source_has_black_bars(self):
        result = fit_frame(np.ones((400, 1600, 4), np.uint8), "720p")
        self.assertFalse(result[:200].any())
        self.assertTrue(result[200:520].all())
        self.assertFalse(result[520:].any())

    def test_bad_frames(self):
        for pixels in (None, np.empty((0, 1, 4), np.uint8),
                       np.ones((2, 2, 3), np.uint8), np.ones((1, 1, 4))):
            with self.assertRaises(ValueError):
                fit_frame(pixels)

    @patch("streamguard.capture.WindowsCapture")
    def test_only_latest_frame_survives(self, source):
        capture = WindowCapture(1)
        with patch("streamguard.capture.perf_counter", side_effect=[1, 1.001, 2, 2.002]):
            for value in (2, 7):
                frame = SimpleNamespace(frame_buffer=np.full((4, 4, 4), value, np.uint8))
                capture.on_frame_arrived(frame, Mock())
        image, ms = capture.take()
        self.assertEqual(image[0, 0, 0], 7)
        self.assertEqual(capture.count, 2)
        self.assertAlmostEqual(ms, 2)
        self.assertIsNone(capture.take())

    @patch("streamguard.capture.WindowsCapture")
    def test_bad_frame_stops_capture(self, source):
        capture = WindowCapture(1)
        control = Mock()
        capture.on_frame_arrived(SimpleNamespace(frame_buffer=None), control)
        control.stop.assert_called_once()
        self.assertTrue(capture.error)

    @patch("streamguard.capture.cv2.resize")
    def test_native_and_smaller_frames_are_never_resampled(self, resize):
        pixels = np.full((200, 300, 4), 77, np.uint8)
        native = fit_frame(pixels)
        self.assertEqual(native.shape, (200, 300, 3))
        native.fill(0)
        self.assertTrue((pixels == 77).all())
        padded = fit_frame(pixels, "1080p")
        self.assertEqual(padded.shape, (1080, 1920, 3))
        self.assertEqual(np.count_nonzero(padded), 200 * 300 * 3)
        resize.assert_not_called()

    @patch("streamguard.capture.cv2.resize", wraps=cv2.resize)
    def test_downscale_once(self, resize):
        fit_frame(np.ones((1080, 1920, 4), np.uint8), "720p")
        resize.assert_called_once()
        self.assertEqual(resize.call_args.kwargs["interpolation"], cv2.INTER_AREA)

    @patch("streamguard.capture.WindowsCapture")
    def test_duplicate_after_take_and_reused_native_memory(self, source):
        capture = WindowCapture(1)
        pixels = np.ones((3, 2, 4), np.uint8)
        frame = SimpleNamespace(frame_buffer=pixels)
        with patch("streamguard.capture.perf_counter", side_effect=[1, 1.001, 2]):
            capture.on_frame_arrived(frame, Mock())
            original, _ = capture.take()
            capture.on_frame_arrived(frame, Mock())
        pixels.fill(9)
        self.assertTrue((original == 1).all())
        self.assertIsNone(capture.take())
        self.assertEqual(capture.count, 1)

    @patch("streamguard.capture.WindowsCapture")
    def test_limits_recover_from_jitter(self, source):
        for fps in (30, 60):
            capture = WindowCapture(1, fps)
            for i, tick in enumerate((0, 0.5, 1.2, 2.05)):
                with patch("streamguard.capture.perf_counter", return_value=1 + tick / fps):
                    capture.on_frame_arrived(SimpleNamespace(
                        frame_buffer=np.full((2, 3, 4), i, np.uint8)), Mock())
            self.assertEqual(capture.count, 3)


class PreviewTests(unittest.TestCase):
    def test_empty_title_rejected(self):
        with self.assertRaises(ValueError):
            select_window("  ")

    @patch("builtins.print")
    def test_benchmark_metrics(self, output):
        report(2, 10, [1, 2, 3, 4])
        output.assert_called_once_with("2.00 s | average capture 5.00 FPS | average preview 2.00 FPS | "
                                       "processing mean 2.50 ms | P95 3.85 ms")

    @patch("streamguard.preview.draw_overlay")
    @patch("streamguard.preview.cv2.pollKey")
    def test_quit_keys_release_capture_even_without_frames(self, wait, draw):
        for key in (27, ord("q"), ord("Q")):
            capture = Mock(error=None)
            capture.closed.is_set.return_value = False
            capture.take.return_value = None
            control = capture.source.start_free_threaded.return_value
            control.is_finished.return_value = False
            wait.return_value = key
            preview(capture)
            control.stop.assert_called_once()
