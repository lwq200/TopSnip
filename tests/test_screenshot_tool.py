import unittest

from PIL import Image

from screenshot_tool import image_to_dib_bytes, normalize_rect


class TestNormalizeRect(unittest.TestCase):
    def test_normalize_rect_orders_points(self) -> None:
        """normalize_rect 应保证 left<=right 且 top<=bottom。"""
        self.assertEqual(normalize_rect(10, 20, 30, 40), (10, 20, 30, 40))
        self.assertEqual(normalize_rect(30, 40, 10, 20), (10, 20, 30, 40))
        self.assertEqual(normalize_rect(30, 20, 10, 40), (10, 20, 30, 40))


class TestClipboardDibBytes(unittest.TestCase):
    def test_image_to_dib_bytes_has_bi_size(self) -> None:
        """image_to_dib_bytes 返回的 DIB 头部应以 BITMAPINFOHEADER 的 biSize=40 开头。"""
        img = Image.new("RGB", (10, 10), (255, 0, 0))
        dib = image_to_dib_bytes(img)
        self.assertGreater(len(dib), 40)
        self.assertEqual(int.from_bytes(dib[0:4], "little"), 40)


if __name__ == "__main__":
    unittest.main()
