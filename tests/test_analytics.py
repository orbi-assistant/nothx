"""Tests for the analytics module."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from nothx import db
from nothx.analytics import Analytics, EmailStats, get_sender_insights
from nothx.models import SenderStatus, UnsubMethod


class TestAnalytics:
    """Test analytics functionality."""

    @pytest.fixture
    def analytics(self):
        """Create an Analytics instance."""
        return Analytics(console=Mock())

    @pytest.fixture
    def sample_data(self):
        """Set up sample data in the database."""
        db.init_db()
        
        # Add some senders with different statuses
        senders = [
            ("newsletter.example.com", 50, 10, SenderStatus.UNSUBSCRIBED, True),
            ("promo.shop.com", 100, 5, SenderStatus.BLOCKED, True),
            ("updates.service.com", 30, 25, SenderStatus.KEEP, True),
            ("spam.sender.com", 200, 0, SenderStatus.UNKNOWN, False),
            ("daily.news.com", 365, 100, SenderStatus.UNSUBSCRIBED, True),
        ]
        
        base_date = datetime.now()
        for i, (domain, total, seen, status, has_unsub) in enumerate(senders):
            first_seen = base_date - timedelta(days=30-i)
            last_seen = base_date - timedelta(days=i)
            
            db.upsert_sender(
                domain=domain,
                total_emails=total,
                seen_emails=seen,
                sample_subjects=[f"Subject {j}" for j in range(3)],
                has_unsubscribe=has_unsub,
                first_seen=first_seen,
                last_seen=last_seen
            )
            db.update_sender_status(domain, status)
            
            # Add some unsubscribe attempts
            if status in (SenderStatus.UNSUBSCRIBED, SenderStatus.BLOCKED):
                db.log_unsub_attempt(
                    domain=domain,
                    success=True,
                    method=UnsubMethod.ONE_CLICK,
                    http_status=200,
                    error=None,
                    response_snippet="Successfully unsubscribed"
                )

    def test_get_email_stats(self, analytics, sample_data):
        """Test getting email statistics."""
        stats = analytics.get_email_stats(days=30)
        
        assert isinstance(stats, dict)
        assert stats['total_senders'] == 5
        assert stats['total_emails'] == 745  # 50+100+30+200+365
        assert stats['unsubscribed'] == 2
        assert stats['blocked'] == 1
        assert stats['kept'] == 1
        assert stats['pending_review'] == 1
        assert stats['success_rate'] > 0
        assert len(stats['top_senders']) == 5
        assert stats['top_senders'][0]['domain'] == 'daily.news.com'  # Highest volume

    def test_get_email_stats_empty_db(self, analytics):
        """Test getting stats with no data."""
        db.init_db()
        stats = analytics.get_email_stats(days=30)
        
        assert stats['total_senders'] == 0
        assert stats['total_emails'] == 0
        assert stats['success_rate'] == 0
        assert len(stats['top_senders']) == 0

    def test_print_dashboard(self, analytics, sample_data):
        """Test printing the dashboard."""
        # Should not raise any errors
        analytics.print_dashboard(days=30)
        
        # Verify console was called
        assert analytics.console.print.called

    def test_generate_json_report(self, analytics, sample_data, tmp_path):
        """Test generating a JSON report."""
        output_path = tmp_path / "report.json"
        analytics.generate_report(output_path, days=30, format='json')
        
        assert output_path.exists()
        
        # Verify JSON structure
        with open(output_path) as f:
            data = json.load(f)
        
        assert 'generated_at' in data
        assert 'summary' in data
        assert data['summary']['total_senders'] == 5
        assert 'top_senders' in data
        assert 'volume_by_day' in data

    def test_generate_html_report(self, analytics, sample_data, tmp_path):
        """Test generating an HTML report."""
        output_path = tmp_path / "report.html"
        analytics.generate_report(output_path, days=30, format='html')
        
        assert output_path.exists()
        
        # Verify HTML content
        content = output_path.read_text()
        assert '<title>nothx Analytics Report</title>' in content
        assert 'Total Senders' in content
        assert 'chart.js' in content  # Chart library
        assert 'volumeChart' in content  # Volume chart
        assert 'statusChart' in content  # Status distribution chart

    def test_generate_report_invalid_format(self, analytics):
        """Test generating report with invalid format."""
        with pytest.raises(ValueError, match="Unsupported format"):
            analytics.generate_report(Path("report.txt"), format='txt')

    def test_get_sender_insights(self, sample_data):
        """Test getting detailed insights for a sender."""
        insights = get_sender_insights("newsletter.example.com")
        
        assert insights['domain'] == "newsletter.example.com"
        assert insights['total_emails'] == 50
        assert insights['seen_emails'] == 10
        assert insights['status'] == SenderStatus.UNSUBSCRIBED.value
        assert insights['has_unsubscribe_link'] is True
        assert insights['unsubscribe_attempts'] == 1
        assert insights['successful_unsubscribes'] == 1
        assert insights['unsubscribe_success_rate'] == 100.0
        assert insights['days_active'] > 0
        assert insights['emails_per_day'] > 0

    def test_get_sender_insights_not_found(self):
        """Test getting insights for non-existent sender."""
        insights = get_sender_insights("nonexistent.com")
        assert insights == {}

    def test_volume_chart_generation(self, analytics, sample_data):
        """Test volume chart data generation."""
        stats = analytics.get_email_stats(days=30)
        
        # Should have volume data
        assert 'volume_by_day' in stats
        assert isinstance(stats['volume_by_day'], dict)

    def test_unsubscribe_methods_breakdown(self, analytics, sample_data):
        """Test unsubscribe methods statistics."""
        # Add varied unsubscribe attempts
        db.log_unsub_attempt("test1.com", True, UnsubMethod.ONE_CLICK, 200, None, "Success")
        db.log_unsub_attempt("test2.com", True, UnsubMethod.GET, 200, None, "Success")
        db.log_unsub_attempt("test3.com", True, UnsubMethod.MAILTO, None, None, "Email sent")
        
        stats = analytics.get_email_stats(days=30)
        
        assert 'unsubscribe_methods' in stats
        assert len(stats['unsubscribe_methods']) >= 3
        assert stats['unsubscribe_methods'].get('one_click', 0) >= 1

    def test_status_style_mapping(self, analytics):
        """Test status style mapping."""
        assert analytics._get_status_style(SenderStatus.UNSUBSCRIBED.value) == "green"
        assert analytics._get_status_style(SenderStatus.BLOCKED.value) == "red"
        assert analytics._get_status_style(SenderStatus.KEEP.value) == "blue"
        assert analytics._get_status_style(SenderStatus.UNKNOWN.value) == "yellow"
        assert analytics._get_status_style(SenderStatus.FAILED.value) == "magenta"