#!/usr/bin/env python3
"""Demo script to showcase the analytics feature."""

from datetime import datetime, timedelta
from pathlib import Path

from nothx import db
from nothx.analytics import Analytics
from nothx.models import SenderStatus, UnsubMethod

def setup_demo_data():
    """Create sample data for demonstration."""
    print("Setting up demo data...")
    db.init_db()
    
    # Define some sample senders with realistic data
    base_date = datetime.now()
    senders = [
        ("newsletter.techcrunch.com", 120, 45, SenderStatus.UNSUBSCRIBED, True, 30),
        ("promo.amazon.com", 200, 10, SenderStatus.BLOCKED, True, 45),  
        ("updates.github.com", 50, 48, SenderStatus.KEEP, True, 60),
        ("deals.groupon.com", 300, 5, SenderStatus.UNSUBSCRIBED, True, 90),
        ("hello.dropbox.com", 25, 20, SenderStatus.KEEP, True, 20),
        ("marketing.uber.com", 150, 0, SenderStatus.BLOCKED, True, 40),
        ("news.medium.com", 365, 100, SenderStatus.UNSUBSCRIBED, True, 365),
        ("noreply.linkedin.com", 80, 30, SenderStatus.UNKNOWN, False, 25),
        ("team.slack.com", 40, 38, SenderStatus.KEEP, True, 30),
        ("no-reply.spotify.com", 90, 5, SenderStatus.UNSUBSCRIBED, True, 50),
    ]
    
    for domain, total, seen, status, has_unsub, days_active in senders:
        # Distribute emails over time
        emails_per_day = total / days_active
        
        # Create realistic first/last seen dates
        first_seen = base_date - timedelta(days=days_active)
        last_seen = base_date - timedelta(days=1)  # Most recent email yesterday
        
        db.upsert_sender(
            domain=domain,
            total_emails=total,
            seen_emails=seen,
            sample_subjects=[
                f"Weekly Newsletter - {domain}",
                f"Special Offer from {domain.split('.')[0].title()}",
                f"Updates and News"
            ],
            has_unsubscribe=has_unsub,
            first_seen=first_seen,
            last_seen=last_seen
        )
        db.update_sender_status(domain, status)
        
        # Add unsubscribe attempts for unsubscribed/blocked senders
        if status in (SenderStatus.UNSUBSCRIBED, SenderStatus.BLOCKED):
            # Successful attempt
            db.log_unsub_attempt(
                domain=domain,
                success=True,
                method=UnsubMethod.ONE_CLICK if total % 3 == 0 else UnsubMethod.GET,
                http_status=200,
                error=None,
                response_snippet="Successfully unsubscribed"
            )
            
            # Add a failed attempt for some
            if total > 100:
                db.log_unsub_attempt(
                    domain=domain,
                    success=False,
                    method=UnsubMethod.GET,
                    http_status=404,
                    error="Unsubscribe link not found",
                    response_snippet=None
                )

def run_demo():
    """Run the analytics demo."""
    # Setup demo data
    setup_demo_data()
    
    # Create analytics instance
    analytics = Analytics()
    
    print("\n" + "="*60)
    print("NOTHX ANALYTICS DEMO")
    print("="*60)
    
    # Show dashboard
    print("\n📊 Analytics Dashboard:")
    analytics.print_dashboard(days=30)
    
    # Export reports
    reports_dir = Path("/tmp/nothx_reports")
    reports_dir.mkdir(exist_ok=True)
    
    # Generate JSON report
    json_path = reports_dir / "analytics_report.json"
    analytics.generate_report(json_path, days=30, format='json')
    print(f"\n✅ JSON report exported to: {json_path}")
    
    # Generate HTML report  
    html_path = reports_dir / "analytics_report.html"
    analytics.generate_report(html_path, days=30, format='html')
    print(f"✅ HTML report exported to: {html_path}")
    print("\nOpen the HTML report in your browser to see interactive charts!")
    
    # Show insights for a specific sender
    print("\n" + "="*60)
    print("📈 Detailed Insights for newsletter.techcrunch.com:")
    from nothx.analytics import get_sender_insights
    insights = get_sender_insights("newsletter.techcrunch.com")
    
    if insights:
        print(f"  Status: {insights['status']}")
        print(f"  Total Emails: {insights['total_emails']}")
        print(f"  Open Rate: {(insights['seen_emails']/insights['total_emails']*100):.1f}%")
        print(f"  Active Days: {insights['days_active']}")
        print(f"  Email Frequency: {insights['emails_per_day']:.1f} per day")
        print(f"  Unsubscribe Success Rate: {insights['unsubscribe_success_rate']:.0f}%")

if __name__ == "__main__":
    run_demo()