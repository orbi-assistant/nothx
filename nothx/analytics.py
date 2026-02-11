"""Analytics and reporting module for nothx."""

import json
import logging
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import db
from .models import SenderStatus
from .theme import console as default_console

logger = logging.getLogger(__name__)


class EmailStats(TypedDict):
    """Type definition for email statistics."""
    total_senders: int
    total_emails: int
    unsubscribed: int
    blocked: int
    kept: int
    pending_review: int
    success_rate: float
    volume_by_day: dict[str, int]
    top_senders: list[dict[str, Any]]
    unsubscribe_methods: dict[str, int]
    recent_activity: list[dict[str, Any]]


class Analytics:
    """Analytics engine for email statistics and reporting."""

    def __init__(self, console: Console | None = None):
        self.console = console or default_console

    def get_email_stats(self, days: int = 30) -> EmailStats:
        """Get comprehensive email statistics for the specified time period."""
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # Get sender counts by status
        cursor.execute("""
            SELECT status, COUNT(*) as count 
            FROM senders 
            GROUP BY status
        """)
        status_counts = {row['status']: row['count'] for row in cursor.fetchall()}
        
        # Get total email count
        cursor.execute("SELECT SUM(total_emails) as total FROM senders")
        total_emails = cursor.fetchone()['total'] or 0
        
        # Get success rate
        success, total = db.get_unsub_success_rate()
        success_rate = (success / total * 100) if total > 0 else 0
        
        # Get volume by day (last 30 days)
        cursor.execute("""
            SELECT DATE(last_seen) as day, SUM(total_emails) as count
            FROM senders
            WHERE last_seen >= ?
            GROUP BY DATE(last_seen)
            ORDER BY day
        """, (start_date.isoformat(),))
        
        volume_by_day = {row['day']: row['count'] for row in cursor.fetchall()}
        
        # Get top senders by volume
        cursor.execute("""
            SELECT domain, total_emails, status, 
                   DATE(first_seen) as first_seen, 
                   DATE(last_seen) as last_seen
            FROM senders
            ORDER BY total_emails DESC
            LIMIT 10
        """)
        top_senders = [dict(row) for row in cursor.fetchall()]
        
        # Get unsubscribe method breakdown
        cursor.execute("""
            SELECT method, COUNT(*) as count
            FROM unsub_log
            WHERE success = 1
            GROUP BY method
        """)
        unsubscribe_methods = {row['method']: row['count'] for row in cursor.fetchall()}
        
        # Get recent activity
        recent_activity = db.get_activity_log(limit=20)
        
        return EmailStats(
            total_senders=sum(status_counts.values()),
            total_emails=total_emails,
            unsubscribed=status_counts.get(SenderStatus.UNSUBSCRIBED.value, 0),
            blocked=status_counts.get(SenderStatus.BLOCKED.value, 0),
            kept=status_counts.get(SenderStatus.KEEP.value, 0),
            pending_review=status_counts.get(SenderStatus.UNKNOWN.value, 0),
            success_rate=success_rate,
            volume_by_day=volume_by_day,
            top_senders=top_senders,
            unsubscribe_methods=unsubscribe_methods,
            recent_activity=recent_activity
        )

    def print_dashboard(self, days: int = 30) -> None:
        """Print an analytics dashboard to the console."""
        stats = self.get_email_stats(days)
        
        # Header
        self.console.print()
        self.console.print(f"[bold]📊 Email Analytics Dashboard[/bold] (Last {days} days)", 
                          style="bold cyan")
        self.console.print()
        
        # Summary Panel
        summary_content = f"""[bold]Total Senders:[/bold] {stats['total_senders']:,}
[bold]Total Emails:[/bold] {stats['total_emails']:,}

[bold green]✓ Unsubscribed:[/bold green] {stats['unsubscribed']}
[bold red]⛔ Blocked:[/bold red] {stats['blocked']}
[bold blue]📌 Kept:[/bold blue] {stats['kept']}
[bold yellow]⏳ Pending Review:[/bold yellow] {stats['pending_review']}

[bold]Success Rate:[/bold] {stats['success_rate']:.1f}%"""
        
        self.console.print(Panel(summary_content, title="Summary", border_style="cyan"))
        self.console.print()
        
        # Top Senders Table
        if stats['top_senders']:
            table = Table(title="Top 10 Senders by Volume", border_style="cyan")
            table.add_column("Domain", style="cyan")
            table.add_column("Emails", justify="right", style="yellow")
            table.add_column("Status", style="green")
            table.add_column("First Seen")
            table.add_column("Last Seen")
            
            for sender in stats['top_senders']:
                status_style = self._get_status_style(sender['status'])
                table.add_row(
                    sender['domain'],
                    str(sender['total_emails']),
                    f"[{status_style}]{sender['status']}[/{status_style}]",
                    sender['first_seen'] or "Unknown",
                    sender['last_seen'] or "Unknown"
                )
            
            self.console.print(table)
            self.console.print()
        
        # Unsubscribe Methods
        if stats['unsubscribe_methods']:
            methods_table = Table(title="Unsubscribe Methods Used", border_style="cyan")
            methods_table.add_column("Method", style="cyan")
            methods_table.add_column("Count", justify="right", style="yellow")
            methods_table.add_column("Percentage", justify="right")
            
            total_methods = sum(stats['unsubscribe_methods'].values())
            for method, count in sorted(stats['unsubscribe_methods'].items(), 
                                       key=lambda x: x[1], reverse=True):
                percentage = (count / total_methods * 100) if total_methods > 0 else 0
                methods_table.add_row(
                    method or "Unknown",
                    str(count),
                    f"{percentage:.1f}%"
                )
            
            self.console.print(methods_table)
            self.console.print()
        
        # Volume Chart (simplified ASCII)
        if stats['volume_by_day']:
            self._print_volume_chart(stats['volume_by_day'])

    def _print_volume_chart(self, volume_by_day: dict[str, int]) -> None:
        """Print a simple ASCII volume chart."""
        if not volume_by_day:
            return
            
        self.console.print("[bold]Email Volume Trend[/bold]", style="cyan")
        
        # Get last 14 days for a readable chart
        dates = sorted(volume_by_day.keys())[-14:]
        max_volume = max(volume_by_day.get(d, 0) for d in dates) or 1
        
        # Scale factor for bar height (max 20 chars)
        scale = min(20 / max_volume, 1)
        
        # Print bars
        for date in dates:
            volume = volume_by_day.get(date, 0)
            bar_length = int(volume * scale)
            bar = "█" * bar_length
            
            # Format date (MM/DD)
            date_obj = datetime.fromisoformat(date)
            date_str = date_obj.strftime("%m/%d")
            
            self.console.print(f"{date_str} │ {bar} {volume}")
        
        self.console.print()

    def _get_status_style(self, status: str) -> str:
        """Get console style for status."""
        styles = {
            SenderStatus.UNSUBSCRIBED.value: "green",
            SenderStatus.BLOCKED.value: "red",
            SenderStatus.KEEP.value: "blue",
            SenderStatus.UNKNOWN.value: "yellow",
            SenderStatus.FAILED.value: "magenta"
        }
        return styles.get(status, "white")

    def generate_report(self, output_path: Path, days: int = 30, format: str = "json") -> None:
        """Generate a detailed report in the specified format."""
        stats = self.get_email_stats(days)
        
        if format == "json":
            self._generate_json_report(output_path, stats)
        elif format == "html":
            self._generate_html_report(output_path, stats, days)
        else:
            raise ValueError(f"Unsupported format: {format}")
        
        self.console.print(f"[green]✓[/green] Report generated: {output_path}")

    def _generate_json_report(self, output_path: Path, stats: EmailStats) -> None:
        """Generate a JSON report."""
        # Convert dates to strings for JSON serialization
        report_data = {
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_senders": stats["total_senders"],
                "total_emails": stats["total_emails"],
                "unsubscribed": stats["unsubscribed"],
                "blocked": stats["blocked"],
                "kept": stats["kept"],
                "pending_review": stats["pending_review"],
                "success_rate": stats["success_rate"]
            },
            "volume_by_day": stats["volume_by_day"],
            "top_senders": stats["top_senders"],
            "unsubscribe_methods": stats["unsubscribe_methods"],
            "recent_activity": stats["recent_activity"]
        }
        
        with open(output_path, 'w') as f:
            json.dump(report_data, f, indent=2, default=str)

    def _generate_html_report(self, output_path: Path, stats: EmailStats, days: int) -> None:
        """Generate an HTML report with charts."""
        html_template = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>nothx Analytics Report</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1, h2 {{
            color: #333;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}
        .stat-box {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
            border: 1px solid #e0e0e0;
        }}
        .stat-value {{
            font-size: 32px;
            font-weight: bold;
            color: #333;
            margin: 10px 0;
        }}
        .stat-label {{
            color: #666;
            font-size: 14px;
        }}
        .chart-container {{
            position: relative;
            height: 300px;
            margin: 30px 0;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background-color: #f8f9fa;
            font-weight: 600;
        }}
        .status-unsubscribed {{ color: #28a745; }}
        .status-blocked {{ color: #dc3545; }}
        .status-kept {{ color: #007bff; }}
        .status-pending {{ color: #ffc107; }}
        .generated-at {{
            text-align: center;
            color: #666;
            font-size: 12px;
            margin-top: 30px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 nothx Analytics Report</h1>
        <p>Email analysis for the last {days} days</p>
        
        <div class="stats-grid">
            <div class="stat-box">
                <div class="stat-label">Total Senders</div>
                <div class="stat-value">{total_senders:,}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Total Emails</div>
                <div class="stat-value">{total_emails:,}</div>
            </div>
            <div class="stat-box" style="border-color: #28a745;">
                <div class="stat-label">Unsubscribed</div>
                <div class="stat-value status-unsubscribed">{unsubscribed}</div>
            </div>
            <div class="stat-box" style="border-color: #dc3545;">
                <div class="stat-label">Blocked</div>
                <div class="stat-value status-blocked">{blocked}</div>
            </div>
            <div class="stat-box" style="border-color: #007bff;">
                <div class="stat-label">Kept</div>
                <div class="stat-value status-kept">{kept}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Success Rate</div>
                <div class="stat-value">{success_rate:.1f}%</div>
            </div>
        </div>

        <h2>Email Volume Trend</h2>
        <div class="chart-container">
            <canvas id="volumeChart"></canvas>
        </div>

        <h2>Sender Status Distribution</h2>
        <div class="chart-container" style="max-width: 400px; margin: 30px auto;">
            <canvas id="statusChart"></canvas>
        </div>

        <h2>Top Senders by Volume</h2>
        <table>
            <tr>
                <th>Domain</th>
                <th>Email Count</th>
                <th>Status</th>
                <th>First Seen</th>
                <th>Last Seen</th>
            </tr>
            {top_senders_rows}
        </table>

        <div class="generated-at">
            Generated at {generated_at}
        </div>
    </div>

    <script>
        // Volume Chart
        const volumeCtx = document.getElementById('volumeChart').getContext('2d');
        new Chart(volumeCtx, {{
            type: 'line',
            data: {{
                labels: {volume_labels},
                datasets: [{{
                    label: 'Email Volume',
                    data: {volume_data},
                    borderColor: '#007bff',
                    backgroundColor: 'rgba(0, 123, 255, 0.1)',
                    tension: 0.1
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                scales: {{
                    y: {{
                        beginAtZero: true
                    }}
                }}
            }}
        }});

        // Status Distribution Chart
        const statusCtx = document.getElementById('statusChart').getContext('2d');
        new Chart(statusCtx, {{
            type: 'doughnut',
            data: {{
                labels: ['Unsubscribed', 'Blocked', 'Kept', 'Pending'],
                datasets: [{{
                    data: [{unsubscribed}, {blocked}, {kept}, {pending_review}],
                    backgroundColor: ['#28a745', '#dc3545', '#007bff', '#ffc107']
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false
            }}
        }});
    </script>
</body>
</html>"""
        
        # Prepare data for the template
        volume_labels = []
        volume_data = []
        for date in sorted(stats["volume_by_day"].keys())[-14:]:  # Last 14 days
            volume_labels.append(f'"{date}"')
            volume_data.append(stats["volume_by_day"][date])
        
        # Generate table rows for top senders
        top_senders_rows = ""
        for sender in stats["top_senders"]:
            status_class = f"status-{sender['status'].lower()}"
            top_senders_rows += f"""
            <tr>
                <td>{sender['domain']}</td>
                <td>{sender['total_emails']:,}</td>
                <td class="{status_class}">{sender['status']}</td>
                <td>{sender['first_seen'] or 'Unknown'}</td>
                <td>{sender['last_seen'] or 'Unknown'}</td>
            </tr>"""
        
        # Fill in the template
        html_content = html_template.format(
            days=days,
            total_senders=stats["total_senders"],
            total_emails=stats["total_emails"],
            unsubscribed=stats["unsubscribed"],
            blocked=stats["blocked"],
            kept=stats["kept"],
            pending_review=stats["pending_review"],
            success_rate=stats["success_rate"],
            volume_labels=f"[{','.join(volume_labels)}]",
            volume_data=f"[{','.join(map(str, volume_data))}]",
            top_senders_rows=top_senders_rows,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        
        with open(output_path, 'w') as f:
            f.write(html_content)


def get_sender_insights(domain: str) -> dict[str, Any]:
    """Get detailed insights for a specific sender."""
    conn = db.get_connection()
    cursor = conn.cursor()
    
    # Get sender info
    sender = db.get_sender(domain)
    if not sender:
        return {}
    
    # Get unsubscribe attempts
    cursor.execute("""
        SELECT method, success, error, attempted_at as timestamp
        FROM unsub_log
        WHERE domain = ?
        ORDER BY attempted_at DESC
    """, (domain,))
    attempts = [dict(row) for row in cursor.fetchall()]
    
    # Get user actions
    cursor.execute("""
        SELECT action, timestamp
        FROM user_actions
        WHERE domain = ?
        ORDER BY timestamp DESC
    """, (domain,))
    actions = [dict(row) for row in cursor.fetchall()]
    
    # Calculate insights
    total_attempts = len(attempts)
    successful_attempts = sum(1 for a in attempts if a['success'])
    success_rate = (successful_attempts / total_attempts * 100) if total_attempts > 0 else 0
    
    # Email frequency analysis
    if sender['first_seen'] and sender['last_seen']:
        first_seen = datetime.fromisoformat(sender['first_seen'])
        last_seen = datetime.fromisoformat(sender['last_seen'])
        days_active = (last_seen - first_seen).days + 1
        emails_per_day = sender['total_emails'] / days_active if days_active > 0 else 0
    else:
        days_active = 0
        emails_per_day = 0
    
    return {
        "domain": domain,
        "status": sender['status'],
        "total_emails": sender['total_emails'],
        "seen_emails": sender['seen_emails'],
        "first_seen": sender['first_seen'],
        "last_seen": sender['last_seen'],
        "days_active": days_active,
        "emails_per_day": round(emails_per_day, 2),
        "unsubscribe_attempts": total_attempts,
        "successful_unsubscribes": successful_attempts,
        "unsubscribe_success_rate": success_rate,
        "recent_attempts": attempts[:5],
        "user_actions": actions[:5],
        "has_unsubscribe_link": sender['has_unsubscribe']
    }