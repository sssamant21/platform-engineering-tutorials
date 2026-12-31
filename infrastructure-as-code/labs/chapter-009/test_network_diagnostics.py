import unittest
import ssl
from unittest.mock import MagicMock, Mock
from network_diagnostics import valid_host, diagnose

class NetworkTests(unittest.TestCase):
    def test_valid_hostname(self):
        self.assertTrue(valid_host("registry.terraform.io"))

    def test_invalid_hostname(self):
        self.assertFalse(valid_host("https://registry.terraform.io/path"))
        self.assertFalse(valid_host("-bad.example"))

    def test_invalid_host_skips_network(self):
        ok, msg = diagnose("not/a/hostname", resolver=lambda *a, **kw: self.fail("network should not run"))
        self.assertFalse(ok)
        self.assertEqual(msg, "invalid hostname")

    def test_dns_error(self):
        def fail(*args, **kwargs):
            raise OSError("simulated DNS failure")
        ok, msg = diagnose("registry.terraform.io", resolver=fail)
        self.assertFalse(ok)
        self.assertIn("OSError", msg)

    def test_invalid_names(self):
        for host in ("", "bad..example", "bad.example-", "a"*64+".example",
                     "127.0.0.1", "example.org:443", "é.example", None):
            self.assertFalse(valid_host(host))

    def test_empty_dns(self):
        connector = Mock()
        self.assertFalse(diagnose("registry.example", resolver=Mock(return_value=[]),
                                  connector=connector)[0])
        connector.assert_not_called()

    def test_timeout(self):
        result = diagnose("registry.example", resolver=Mock(return_value=[object()]),
                          connector=Mock(side_effect=TimeoutError()))
        self.assertEqual(result, (False, "TimeoutError"))

    def test_certificate_failure(self):
        context = Mock()
        context.wrap_socket.side_effect = ssl.SSLCertVerificationError()
        ok, detail = diagnose("registry.example", Mock(return_value=[object()]),
                              MagicMock(), lambda: context)
        self.assertFalse(ok)
        self.assertIn("CertVerification", detail)

    def test_tls_hostname(self):
        context = MagicMock()
        context.wrap_socket.return_value.__enter__.return_value.version.return_value = "TLSv1.3"
        connector = MagicMock()
        host = "registry.example"
        ok, _ = diagnose(host, Mock(return_value=[object()]), connector, lambda: context)
        self.assertTrue(ok)
        connector.assert_called_once_with((host, 443), timeout=5)
        context.wrap_socket.assert_called_once_with(
            connector.return_value.__enter__.return_value, server_hostname=host)

if __name__ == "__main__":
    unittest.main()
