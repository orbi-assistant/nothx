# Analytics Dashboard Feature

## Overview

The Analytics Dashboard is a new high-impact feature for nothx that provides comprehensive insights into email patterns, sender behavior, and unsubscribe effectiveness. Users can now visualize their email data, track trends, and measure the success of their unsubscribe efforts.

## Features

### 1. Interactive CLI Dashboard
```bash
nothx analytics
```

Displays:
- **Summary Statistics**: Total senders, emails, status breakdown
- **Success Rate**: Percentage of successful unsubscribes
- **Top Senders**: Domains sending the most emails
- **Unsubscribe Methods**: Breakdown of methods used (one-click, GET, mailto)
- **Volume Trends**: ASCII chart showing email volume over time

### 2. Detailed Sender Insights
```bash
nothx analytics --sender example.com
```

Get specific insights for any sender:
- Current status and email volume
- Open/read rate
- Email frequency (per day)
- Unsubscribe attempt history
- Success rate for that specific sender

### 3. Export Reports

#### JSON Export
```bash
nothx analytics --export report.json
```
Structured data export for programmatic analysis or backup.

#### HTML Export  
```bash
nothx analytics --export report.html
```
Beautiful HTML report with interactive charts using Chart.js:
- Email volume line chart
- Status distribution pie chart
- Sortable tables
- Mobile-responsive design

### 4. Time Range Analysis
```bash
nothx analytics --days 90
```
Analyze data for custom time periods (default: 30 days).

## Implementation Details

### New Module: `nothx/analytics.py`

The analytics module provides:

1. **EmailStats** TypedDict for type-safe statistics
2. **Analytics** class with methods:
   - `get_email_stats()`: Gather comprehensive statistics
   - `print_dashboard()`: Rich console output
   - `generate_report()`: Export to JSON/HTML
3. **get_sender_insights()**: Detailed analysis for specific senders

### Database Integration

Leverages existing database tables:
- `senders`: Domain statistics
- `unsub_log`: Unsubscribe attempts and results  
- `user_actions`: User decisions for learning

### CLI Integration

New command added to `cli.py`:
```python
@main.command()
@click.option("--days", "-d", default=30, help="Number of days to analyze")
@click.option("--export", "-e", type=click.Path(), help="Export report to file")
@click.option("--sender", "-s", help="Get detailed insights for a specific sender")
def analytics(days, export, sender):
    """View email analytics and insights."""
```

## Benefits

1. **Visibility**: Users can now see the impact of nothx on their inbox
2. **Accountability**: Track which unsubscribes succeed or fail
3. **Trends**: Identify aggressive senders and email patterns
4. **Reporting**: Export data for records or sharing
5. **Decision Making**: Data-driven insights for better email management

## Future Enhancements

1. **Predictive Analytics**: Forecast future email volume
2. **Comparison Periods**: Compare this month vs last month
3. **Custom Metrics**: User-defined KPIs
4. **API Endpoint**: Expose analytics via REST API
5. **Real-time Updates**: Live dashboard during scans

## Testing

Comprehensive test suite in `tests/test_analytics.py` covers:
- Statistics calculation
- Empty database handling
- Report generation (JSON/HTML)
- Sender insights
- Status style mapping

## Demo

Run the demo script to see the feature in action:
```bash
python demo_analytics.py
```

This creates sample data and demonstrates all analytics capabilities.