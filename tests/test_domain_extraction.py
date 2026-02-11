"""Tests for EmailHeader domain extraction to ensure security."""

from datetime import datetime
import pytest

from nothx.models import EmailHeader


class TestDomainExtraction:
    """Test domain extraction from email addresses."""

    def test_simple_email(self):
        """Test basic email format."""
        header = EmailHeader(
            sender="user@example.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "example.com"

    def test_display_name_format(self):
        """Test email with display name."""
        header = EmailHeader(
            sender="John Doe <john@example.com>",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "example.com"

    def test_multiple_at_symbols(self):
        """Test email with multiple @ symbols (invalid)."""
        header = EmailHeader(
            sender="user@@example.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_missing_at_symbol(self):
        """Test email without @ symbol."""
        header = EmailHeader(
            sender="userexample.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_domain_starting_with_dot(self):
        """Test domain starting with dot (invalid)."""
        header = EmailHeader(
            sender="user@.example.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_domain_ending_with_dot(self):
        """Test domain ending with dot (invalid)."""
        header = EmailHeader(
            sender="user@example.com.",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_consecutive_dots(self):
        """Test domain with consecutive dots (invalid)."""
        header = EmailHeader(
            sender="user@example..com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_domain_with_spaces(self):
        """Test domain with spaces (invalid)."""
        header = EmailHeader(
            sender="user@example .com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_domain_with_invalid_chars(self):
        """Test domain with invalid characters."""
        invalid_chars = ["<", ">", "(", ")", "[", "]", "\\", ",", ";", ":", '"']
        for char in invalid_chars:
            header = EmailHeader(
                sender=f"user@exam{char}ple.com",
                subject="Test",
                date=datetime.now(),
                message_id="123",
            )
            assert header.domain == "unknown"

    def test_very_long_domain(self):
        """Test domain exceeding maximum length."""
        # Domain names are limited to 253 characters
        long_domain = "a" * 250 + ".com"
        header = EmailHeader(
            sender=f"user@{long_domain}",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_long_domain_label(self):
        """Test domain with label exceeding 63 characters."""
        # Each label (part between dots) is limited to 63 characters
        long_label = "a" * 64
        header = EmailHeader(
            sender=f"user@{long_label}.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "unknown"

    def test_malformed_display_name(self):
        """Test various malformed display name formats."""
        test_cases = [
            "John Doe <user@example.com",  # Missing closing >
            "John Doe user@example.com>",  # Missing opening <
            "<user@example.com> Extra",     # Text after >
            "<<user@example.com>>",         # Double brackets
        ]
        
        for sender in test_cases:
            header = EmailHeader(
                sender=sender,
                subject="Test",
                date=datetime.now(),
                message_id="123",
            )
            # Should either extract correctly or return unknown
            assert header.domain in ["example.com", "unknown"]

    def test_international_domain(self):
        """Test internationalized domain names."""
        header = EmailHeader(
            sender="user@münchen.de",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        # Should handle IDN domains gracefully
        assert header.domain == "münchen.de"

    def test_subdomain(self):
        """Test email with subdomain."""
        header = EmailHeader(
            sender="user@mail.example.com",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "mail.example.com"

    def test_case_insensitive(self):
        """Test that domains are case-insensitive."""
        header = EmailHeader(
            sender="user@Example.COM",
            subject="Test",
            date=datetime.now(),
            message_id="123",
        )
        assert header.domain == "example.com"