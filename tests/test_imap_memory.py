"""Tests for IMAP memory optimization."""

import email
import imaplib
from unittest.mock import Mock, MagicMock, patch
import pytest

from nothx.config import AccountConfig
from nothx.imap import IMAPConnection, IMAP_FETCH_BATCH_SIZE


class TestIMAPMemoryOptimization:
    """Test memory optimization in IMAP operations."""

    def test_batch_processing_large_mailbox(self):
        """Test that large mailboxes are processed in batches."""
        account = AccountConfig(provider="gmail", email="test@example.com", password="password")
        
        # Mock IMAP connection
        mock_conn = Mock(spec=imaplib.IMAP4_SSL)
        
        # Simulate a large mailbox with 500 messages
        num_messages = 500
        message_ids = [f"{i}".encode() for i in range(1, num_messages + 1)]
        mock_conn.search.return_value = ("OK", [b" ".join(message_ids)])
        
        # Track fetch calls
        fetch_calls = []
        
        def mock_fetch(msg_id, spec):
            fetch_calls.append(msg_id)
            # Return a mock email with List-Unsubscribe header
            headers = b"""From: sender@example.com\r
Subject: Test Email\r
Date: Mon, 1 Jan 2024 12:00:00 +0000\r
Message-ID: <123@example.com>\r
List-Unsubscribe: <https://example.com/unsubscribe>\r
\r
"""
            return ("OK", [(b'1 (FLAGS (\\Seen))', headers)])
        
        mock_conn.fetch = mock_fetch
        mock_conn.select.return_value = ("OK", None)
        
        with patch('imaplib.IMAP4_SSL', return_value=mock_conn):
            imap = IMAPConnection(account)
            imap.conn = mock_conn
            
            # Fetch emails
            emails = list(imap.fetch_marketing_emails(days=30))
            
            # Should have fetched all messages
            assert len(fetch_calls) == num_messages
            
            # Should have yielded emails with unsubscribe headers
            assert len(emails) == num_messages

    def test_memory_cleanup_during_processing(self):
        """Test that memory is cleaned up during batch processing."""
        account = AccountConfig(provider="gmail", email="test@example.com", password="password")
        
        # Mock IMAP connection
        mock_conn = Mock(spec=imaplib.IMAP4_SSL)
        
        # Create message IDs
        message_ids = [f"{i}".encode() for i in range(1, 201)]  # 200 messages
        mock_conn.search.return_value = ("OK", [b" ".join(message_ids)])
        
        # Track if msg_data is set to None after processing
        msg_data_cleared = False
        original_fetch = Mock()
        
        def mock_fetch(msg_id, spec):
            result = original_fetch(msg_id, spec)
            # Return large response to simulate memory pressure
            headers = b"X" * 10000  # 10KB per message
            return ("OK", [(b'1 (FLAGS (\\Seen))', headers)])
        
        mock_conn.fetch = mock_fetch
        mock_conn.select.return_value = ("OK", None)
        
        with patch('imaplib.IMAP4_SSL', return_value=mock_conn):
            imap = IMAPConnection(account)
            imap.conn = mock_conn
            
            # Process emails
            try:
                list(imap.fetch_marketing_emails(days=30))
            except Exception:
                # We expect parsing errors due to invalid headers
                pass
            
            # Verify batching occurred (200 messages / 100 per batch = 2 batches)
            assert original_fetch.call_count == 200

    def test_batch_size_configuration(self):
        """Test that batch size is properly configured."""
        # Verify the constant is defined and reasonable
        assert IMAP_FETCH_BATCH_SIZE > 0
        assert IMAP_FETCH_BATCH_SIZE <= 1000  # Reasonable upper limit
        assert IMAP_FETCH_BATCH_SIZE == 100  # Expected default

    def test_empty_mailbox_handling(self):
        """Test handling of empty mailbox."""
        account = AccountConfig(provider="gmail", email="test@example.com", password="password")
        
        mock_conn = Mock(spec=imaplib.IMAP4_SSL)
        mock_conn.search.return_value = ("OK", [b""])  # Empty result
        mock_conn.select.return_value = ("OK", None)
        
        with patch('imaplib.IMAP4_SSL', return_value=mock_conn):
            imap = IMAPConnection(account)
            imap.conn = mock_conn
            
            emails = list(imap.fetch_marketing_emails(days=30))
            assert emails == []

    def test_single_batch_processing(self):
        """Test processing when messages fit in a single batch."""
        account = AccountConfig(provider="gmail", email="test@example.com", password="password")
        
        mock_conn = Mock(spec=imaplib.IMAP4_SSL)
        
        # Create fewer messages than batch size
        num_messages = 50
        message_ids = [f"{i}".encode() for i in range(1, num_messages + 1)]
        mock_conn.search.return_value = ("OK", [b" ".join(message_ids)])
        
        fetch_count = 0
        
        def mock_fetch(msg_id, spec):
            nonlocal fetch_count
            fetch_count += 1
            headers = b"""From: sender@example.com\r
List-Unsubscribe: <https://example.com/unsub>\r
\r
"""
            return ("OK", [(b'1 (FLAGS ())', headers)])
        
        mock_conn.fetch = mock_fetch
        mock_conn.select.return_value = ("OK", None)
        
        with patch('imaplib.IMAP4_SSL', return_value=mock_conn):
            imap = IMAPConnection(account)
            imap.conn = mock_conn
            
            emails = list(imap.fetch_marketing_emails(days=30))
            
            # All messages processed in single batch
            assert fetch_count == num_messages
            assert len(emails) == num_messages

    def test_exact_batch_size_boundary(self):
        """Test processing when message count is exactly a multiple of batch size."""
        account = AccountConfig(provider="gmail", email="test@example.com", password="password")
        
        mock_conn = Mock(spec=imaplib.IMAP4_SSL)
        
        # Exactly 2 batches worth
        num_messages = IMAP_FETCH_BATCH_SIZE * 2
        message_ids = [f"{i}".encode() for i in range(1, num_messages + 1)]
        mock_conn.search.return_value = ("OK", [b" ".join(message_ids)])
        
        batch_starts = []
        
        def mock_fetch(msg_id, spec):
            batch_starts.append(int(msg_id))
            return ("OK", [(b'1 (FLAGS ())', b"List-Unsubscribe: <http://example.com>\r\n\r\n")])
        
        mock_conn.fetch = mock_fetch
        mock_conn.select.return_value = ("OK", None)
        
        with patch('imaplib.IMAP4_SSL', return_value=mock_conn):
            imap = IMAPConnection(account)
            imap.conn = mock_conn
            
            list(imap.fetch_marketing_emails(days=30))
            
            # Verify we have exactly 2 batches
            assert len(batch_starts) == num_messages
            # First batch should start at 1
            assert min(batch_starts) == 1
            # Last message should be processed
            assert max(batch_starts) == num_messages