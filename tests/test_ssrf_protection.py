"""Tests for SSRF protection in unsubscriber."""

import pytest
from unittest.mock import patch, MagicMock
import socket

from nothx.unsubscriber import _is_safe_url


class TestSSRFProtection:
    """Test SSRF protection in URL validation."""

    def test_valid_urls(self):
        """Test that valid external URLs are allowed."""
        valid_urls = [
            "https://example.com/unsubscribe",
            "http://mail.example.com/unsub?token=abc123",
            "https://newsletter.company.org/preferences",
            "https://subdomain.example.co.uk/unsubscribe",
        ]
        
        # Mock DNS resolution to return public IPs
        with patch('socket.gethostbyname') as mock_dns:
            mock_dns.return_value = "93.184.216.34"  # example.com's IP
            
            for url in valid_urls:
                assert _is_safe_url(url), f"URL should be allowed: {url}"

    def test_private_ip_ranges(self):
        """Test that private IP ranges are blocked."""
        private_ips = [
            # 10.0.0.0/8
            ("http://10.0.0.1/admin", "10.0.0.1"),
            ("http://10.255.255.255/", "10.255.255.255"),
            # 172.16.0.0/12
            ("http://172.16.0.1/", "172.16.0.1"),
            ("http://172.31.255.255/", "172.31.255.255"),
            # 192.168.0.0/16
            ("http://192.168.0.1/", "192.168.0.1"),
            ("http://192.168.255.255/", "192.168.255.255"),
        ]
        
        with patch('socket.gethostbyname') as mock_dns:
            for url, ip in private_ips:
                mock_dns.return_value = ip
                assert not _is_safe_url(url), f"Private IP should be blocked: {url}"

    def test_loopback_addresses(self):
        """Test that loopback addresses are blocked."""
        loopback_urls = [
            ("http://127.0.0.1/", "127.0.0.1"),
            ("http://127.255.255.255/", "127.255.255.255"),
            ("http://localhost/admin", "127.0.0.1"),
            ("http://localhost.localdomain/", "127.0.0.1"),
        ]
        
        with patch('socket.gethostbyname') as mock_dns:
            for url, ip in loopback_urls:
                mock_dns.return_value = ip
                assert not _is_safe_url(url), f"Loopback should be blocked: {url}"

    def test_localhost_variations(self):
        """Test that localhost variations are blocked even without DNS lookup."""
        localhost_urls = [
            "http://localhost/",
            "http://LOCALHOST/",
            "http://localhost.localdomain/",
            "http://localhost.LOCALDOMAIN/",
        ]
        
        for url in localhost_urls:
            assert not _is_safe_url(url), f"Localhost variant should be blocked: {url}"

    def test_link_local_addresses(self):
        """Test that link-local addresses are blocked."""
        with patch('socket.gethostbyname') as mock_dns:
            # 169.254.0.0/16
            mock_dns.return_value = "169.254.1.1"
            assert not _is_safe_url("http://link-local.example/")

    def test_non_http_protocols(self):
        """Test that non-HTTP protocols are blocked."""
        invalid_protocols = [
            "file:///etc/passwd",
            "ftp://example.com/file",
            "gopher://example.com/",
            "javascript:alert(1)",
            "data:text/html,<h1>test</h1>",
            "dict://example.com/",
            "sftp://example.com/",
            "tftp://example.com/",
            "ldap://example.com/",
        ]
        
        for url in invalid_protocols:
            assert not _is_safe_url(url), f"Non-HTTP protocol should be blocked: {url}"

    def test_special_addresses(self):
        """Test that special/reserved addresses are blocked."""
        special_ips = [
            ("http://0.0.0.0/", "0.0.0.0"),  # Current network
            ("http://255.255.255.255/", "255.255.255.255"),  # Broadcast
            ("http://224.0.0.1/", "224.0.0.1"),  # Multicast
        ]
        
        with patch('socket.gethostbyname') as mock_dns:
            for url, ip in special_ips:
                mock_dns.return_value = ip
                assert not _is_safe_url(url), f"Special address should be blocked: {url}"

    def test_dns_resolution_failure(self):
        """Test that URLs with unresolvable hosts are blocked."""
        with patch('socket.gethostbyname') as mock_dns:
            # Simulate DNS resolution failure
            mock_dns.side_effect = socket.gaierror("Name or service not known")
            
            assert not _is_safe_url("http://non-existent-domain-xyz123.com/")

    def test_ipv6_addresses(self):
        """Test IPv6 address handling."""
        with patch('socket.gethostbyname') as mock_dns:
            # IPv6 loopback
            mock_dns.return_value = "::1"
            assert not _is_safe_url("http://ipv6-loopback.example/")
            
            # IPv6 private (ULA)
            mock_dns.return_value = "fc00::1"
            assert not _is_safe_url("http://ipv6-private.example/")

    def test_url_parsing_errors(self):
        """Test that malformed URLs are blocked."""
        malformed_urls = [
            "http://[invalid",
            "https://example.com:99999/",  # Invalid port
            "http:///no-host",
            "//no-scheme.com/",
            "http://",
        ]
        
        for url in malformed_urls:
            assert not _is_safe_url(url), f"Malformed URL should be blocked: {url}"

    def test_dns_rebinding_protection(self):
        """Test protection against DNS rebinding attacks."""
        # Even if a domain initially resolves to a public IP,
        # we check at request time
        with patch('socket.gethostbyname') as mock_dns:
            # First lookup returns public IP, but actual connection
            # would go to private IP (DNS rebinding)
            mock_dns.return_value = "192.168.1.1"
            assert not _is_safe_url("http://rebinding-attack.example/")

    def test_cloud_metadata_endpoints(self):
        """Test that cloud metadata endpoints are blocked."""
        metadata_urls = [
            ("http://169.254.169.254/latest/meta-data/", "169.254.169.254"),  # AWS
            ("http://metadata.google.internal/", "169.254.169.254"),  # GCP
        ]
        
        with patch('socket.gethostbyname') as mock_dns:
            for url, ip in metadata_urls:
                mock_dns.return_value = ip
                assert not _is_safe_url(url), f"Cloud metadata endpoint should be blocked: {url}"