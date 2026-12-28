import unittest
from unittest.mock import Mock, patch

from thumbnails import verify_preview


class PreviewTests(unittest.TestCase):
    @patch("thumbnails.time.sleep")
    @patch("thumbnails.subprocess.check_output", side_effect=["GIF 1x1", "PNG 128x85"])
    def test_waits_for_real_thumbnail(self, identify, sleep):
        canvas = Mock()
        canvas.api.side_effect = [{}, {"thumbnail_url": "a"}, {"thumbnail_url": "b"}]
        verify_preview(canvas, 1, "tmp", "PNG 128x85")
        self.assertEqual(canvas.download.call_count, 2)
        self.assertEqual(sleep.call_count, 2)

    @patch("thumbnails.subprocess.check_output", return_value="JPEG 1920x1080")
    def test_rejects_full_size(self, identify):
        with self.assertRaisesRegex(RuntimeError, "expected JPEG"):
            verify_preview(Mock(), 1, "tmp", "JPEG 128x72")

    @patch("thumbnails.time.monotonic", side_effect=[0, 1, 181])
    @patch("thumbnails.time.sleep")
    @patch("thumbnails.subprocess.check_output", return_value="GIF 1x1")
    def test_placeholder_timeout(self, identify, sleep, clock):
        with self.assertRaisesRegex(RuntimeError, "did not receive"):
            verify_preview(Mock(), 1, "tmp", "PNG 128x85")


if __name__ == "__main__":
    unittest.main()
