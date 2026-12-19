import os
import runpy
import ssl
import unittest
from pathlib import Path
from unittest.mock import patch

HOOK = Path(__file__).resolve().parents[1] / "packaging" / "system_ca.py"


class ReleaseTLS(unittest.TestCase):
    def test_missing_build_host_ca_uses_linux_bundle(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("ssl.get_default_verify_paths") as paths:
                paths.return_value.cafile = None
                runpy.run_path(str(HOOK))
            self.assertIn("SSL_CERT_FILE", os.environ)
            ctx = ssl.create_default_context()
            self.assertTrue(ctx.get_ca_certs())
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

    def test_explicit_trust_settings_are_not_replaced(self):
        for key in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
            with (
                self.subTest(key=key),
                patch.dict(os.environ, {key: "/custom"}, clear=True),
            ):
                with patch("ssl.get_default_verify_paths") as paths:
                    paths.return_value.cafile = None
                    runpy.run_path(str(HOOK))
                self.assertEqual(dict(os.environ), {key: "/custom"})
