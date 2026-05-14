import unittest

import qrgen


class TestPublicApi(unittest.TestCase):
    def test_all_matches_expected(self):
        expected = {
            "QrError",
            "QrCode",
            "ErrorCorrection",
            "make_wifi_payload",
            "encode_text",
            "encode_bytes",
            "render_png",
            "render_svg",
            "write_png",
            "write_svg",
            "build_parser",
            "main",
        }
        self.assertEqual(set(qrgen.__all__), expected)

    def test_star_import_surface_is_usable(self):
        ns = {}
        exec("from qrgen import *", {}, ns)

        code = ns["encode_text"]("hello")
        self.assertEqual(code.size, code.version * 4 + 17)

        payload = ns["make_wifi_payload"]("Guest", "", security="nopass")
        self.assertTrue(payload.startswith("WIFI:"))

        png = ns["render_png"](code.matrix, scale=2, border=1)
        svg = ns["render_svg"](code.matrix, scale=2, border=1)
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIn("<svg", svg)


if __name__ == "__main__":
    unittest.main()
