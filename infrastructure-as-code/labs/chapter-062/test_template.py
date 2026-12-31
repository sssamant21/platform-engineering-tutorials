"""Test the exact sample grammar independently of the role's input assertions."""

from unittest import TestCase
from roles.service_config.files.validate_config import matches, valid

GOOD = (
    b"# Managed by Chapter 062 role\n"
    b"service_name=chapter062-demo\n"
    b"service_port=18062\n"
    b"service_owner=platform-sre-dbre\n"
)


class TemplateTests(TestCase):
    def test_demo(self):
        self.assertTrue(valid(GOOD))

    def test_port_limits(self):
        for port in (1024, 65535):
            self.assertTrue(valid(GOOD.replace(b"18062", str(port).encode())))

    def test_invalid_ports(self):
        for value in (b"1023", b"65536", b"-1234", b"01234", b"18062.5", b"18062junk"):
            self.assertFalse(valid(GOOD.replace(b"18062", value)))

    def test_name_limit(self):
        self.assertTrue(valid(GOOD.replace(b"chapter062-demo", b"x" * 63)))
        self.assertFalse(valid(GOOD.replace(b"chapter062-demo", b"x" * 64)))

    def test_newline_injection(self):
        self.assertFalse(valid(GOOD.replace(b"demo", b"demo\nother=bad")))

    def test_wrong_owner(self):
        self.assertFalse(valid(GOOD.replace(b"platform-sre-dbre", b"unknown")))

    def test_missing_newline(self):
        self.assertFalse(valid(GOOD.rstrip()))

    def test_repeated_key(self):
        self.assertFalse(valid(GOOD + b"service_port=18062\n"))

    def test_missing_key(self):
        self.assertFalse(valid(GOOD.replace(b"service_port=18062\n", b"")))

    def test_unexpected_encoding(self):
        self.assertFalse(valid(GOOD.replace(b"demo", b"\xff")))

    def test_requested_values(self):
        self.assertTrue(matches(GOOD, "chapter062-demo", "18062"))

    def test_valid_but_unrequested_port(self):
        self.assertFalse(matches(GOOD, "chapter062-demo", "18064"))

    def test_valid_but_unrequested_service(self):
        self.assertFalse(matches(GOOD, "chapter062-other", "18062"))

    def test_matching_values_do_not_excuse_extra_fields(self):
        self.assertFalse(matches(GOOD + b"extra=yes\n", "chapter062-demo", "18062"))
