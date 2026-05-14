import os
import struct
import tempfile
import unittest

import qrgen


class WifiPayloadTests(unittest.TestCase):
    def test_wifi_payload_escapes_special_characters(self):
        payload = qrgen.make_wifi_payload(
            'Cafe;Net: "5G"',
            r'p\a,s;s:word"',
            security="WPA",
            hidden=True,
        )

        self.assertEqual(
            payload,
            r'WIFI:T:WPA;S:Cafe\;Net\: \"5G\";P:p\\a\,s\;s\:word\";H:true;;',
        )

    def test_open_wifi_payload_uses_nopass(self):
        payload = qrgen.make_wifi_payload("Guest", "", security="nopass")

        self.assertEqual(payload, "WIFI:T:nopass;S:Guest;P:;H:false;;")


class QrGenerationTests(unittest.TestCase):
    def test_text_qr_has_version_one_shape_and_finder_patterns(self):
        code = qrgen.encode_text("hello")

        self.assertEqual(code.version, 1)
        self.assertEqual(code.size, 21)
        self.assertTrue(code.matrix[0][0])
        self.assertTrue(code.matrix[0][6])
        self.assertTrue(code.matrix[6][0])
        self.assertTrue(code.matrix[6][6])
        self.assertFalse(code.matrix[7][7])
        self.assertTrue(code.matrix[20][0])
        self.assertTrue(code.matrix[0][20])

    def test_large_text_automatically_chooses_larger_version(self):
        code = qrgen.encode_text("x" * 120)

        self.assertGreater(code.version, 1)
        self.assertEqual(code.size, code.version * 4 + 17)

    def test_reed_solomon_helpers_are_stable(self):
        self.assertEqual(qrgen.gf_multiply(0x57, 0x83), 0x31)
        divisor = qrgen.rs_compute_divisor(7)

        self.assertEqual(len(divisor), 7)
        self.assertEqual(divisor, [127, 122, 154, 164, 11, 68, 117])
        self.assertEqual(qrgen.rs_compute_remainder(b"hello", divisor), [109, 149, 209, 100, 56, 95, 72])


class RenderingTests(unittest.TestCase):
    def test_png_output_has_valid_signature_and_dimensions(self):
        code = qrgen.encode_text("hello")
        png = qrgen.render_png(code.matrix, scale=3, border=2)

        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn(b"IHDR", png[:40])
        width, height = struct.unpack(">II", png[16:24])
        self.assertEqual(width, (code.size + 4) * 3)
        self.assertEqual(height, (code.size + 4) * 3)
        self.assertTrue(png.endswith(b"IEND\xaeB`\x82"))

    def test_svg_output_contains_vector_modules(self):
        code = qrgen.encode_text("hello")
        svg = qrgen.render_svg(code.matrix, scale=4, border=1)

        self.assertIn('<svg xmlns="http://www.w3.org/2000/svg"', svg)
        self.assertIn('viewBox="0 0 23 23"', svg)
        self.assertIn("<path", svg)
        self.assertIn("h1v1h-1z", svg)


class CliTests(unittest.TestCase):
    def test_text_cli_writes_png_and_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            png_path = os.path.join(tmp, "hello.png")
            svg_path = os.path.join(tmp, "hello.svg")

            status = qrgen.main(["text", "hello", "-o", png_path, "--svg", svg_path])

            self.assertEqual(status, 0)
            self.assertGreater(os.path.getsize(png_path), 100)
            self.assertGreater(os.path.getsize(svg_path), 100)

    def test_wifi_cli_writes_share_qr(self):
        with tempfile.TemporaryDirectory() as tmp:
            png_path = os.path.join(tmp, "wifi.png")

            status = qrgen.main(
                ["wifi", "--ssid", "MyWiFi", "--password", "secret", "-o", png_path]
            )

            self.assertEqual(status, 0)
            self.assertGreater(os.path.getsize(png_path), 100)


if __name__ == "__main__":
    unittest.main()
