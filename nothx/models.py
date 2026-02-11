"""Data models for nothx."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class EmailType(Enum):
    """Types of emails that can be classified."""

    MARKETING = "marketing"
    TRANSACTIONAL = "transactional"
    SECURITY = "security"
    NEWSLETTER = "newsletter"
    COLD_OUTREACH = "cold_outreach"
    UNKNOWN = "unknown"


class Action(Enum):
    """Actions that can be taken on an email sender."""

    KEEP = "keep"
    UNSUB = "unsub"
    BLOCK = "block"
    REVIEW = "review"


class SenderStatus(Enum):
    """Status of a sender in the database."""

    UNKNOWN = "unknown"
    KEEP = "keep"
    UNSUBSCRIBED = "unsubscribed"
    BLOCKED = "blocked"
    FAILED = "failed"


class UnsubMethod(Enum):
    """Methods for unsubscribing."""

    ONE_CLICK = "one-click"
    GET = "get"
    MAILTO = "mailto"


@dataclass
class EmailHeader:
    """Represents email header information."""

    sender: str
    subject: str
    date: datetime
    message_id: str
    list_unsubscribe: str | None = None
    list_unsubscribe_post: str | None = None
    x_mailer: str | None = None
    is_seen: bool = False
    account_name: str | None = None  # Track which account this email came from

    @property
    def domain(self) -> str:
        """Extract domain from sender email.

        Returns the domain part of the email address, or 'unknown' if invalid.
        """
        try:
            # Extract email from display name format: "Name <email@domain.com>"
            if "<" in self.sender and ">" in self.sender:
                start = self.sender.find("<")
                end = self.sender.find(">", start)
                if start < end:
                    email = self.sender[start + 1:end].strip()
                else:
                    return "unknown"
            else:
                email = self.sender.strip()

            # Validate email format
            if not email or email.count("@") != 1:
                return "unknown"

            local_part, domain = email.rsplit("@", 1)
            domain = domain.lower().strip()

            # Validate domain format
            # - Must not be empty
            # - Must contain at least one dot
            # - Must not start or end with dot
            # - Must not contain consecutive dots
            # - Must not contain spaces or invalid characters
            if (
                not domain
                or "." not in domain
                or domain.startswith(".")
                or domain.endswith(".")
                or ".." in domain
                or " " in domain
                or any(c in domain for c in "<>()[]\\,;:\"")
            ):
                return "unknown"

            # Basic length validation (domain names have limits)
            if len(domain) > 253 or any(len(part) > 63 for part in domain.split(".")):
                return "unknown"

            return domain
        except (IndexError, AttributeError, ValueError):
            return "unknown"

    @property
    def list_unsubscribe_url(self) -> str | None:
        """Extract HTTPS URL from List-Unsubscribe header."""
        if not self.list_unsubscribe:
            return None
        for part in self.list_unsubscribe.split(","):
            part = part.strip().strip("<>")
            if part.startswith("https://") or part.startswith("http://"):
                return part
        return None

    @property
    def list_unsubscribe_mailto(self) -> str | None:
        """Extract mailto from List-Unsubscribe header."""
        if not self.list_unsubscribe:
            return None
        for part in self.list_unsubscribe.split(","):
            part = part.strip().strip("<>")
            if part.startswith("mailto:"):
                return part
        return None


@dataclass
class SenderStats:
    """Statistics about a sender."""

    domain: str
    total_emails: int = 0
    seen_emails: int = 0
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    sample_subjects: list[str] = field(default_factory=list)
    has_unsubscribe: bool = False

    @property
    def open_rate(self) -> float:
        """Calculate open rate as percentage."""
        if self.total_emails == 0:
            return 0.0
        return (self.seen_emails / self.total_emails) * 100


@dataclass
class Classification:
    """Result of classifying an email/sender."""

    email_type: EmailType
    action: Action
    confidence: float
    reasoning: str
    source: str  # "user_rule", "preset", "ai", "heuristics", "uncertain"


@dataclass
class UnsubResult:
    """Result of an unsubscribe attempt."""

    success: bool
    method: UnsubMethod | None
    http_status: int | None = None
    error: str | None = None
    response_snippet: str | None = None


@dataclass
class RunStats:
    """Statistics from a single run."""

    ran_at: datetime
    mode: str
    emails_scanned: int = 0
    unique_senders: int = 0
    auto_unsubbed: int = 0
    kept: int = 0
    review_queued: int = 0
    failed: int = 0


@dataclass
class UserAction:
    """A user's decision on a sender, used for learning."""

    domain: str
    action: Action
    timestamp: datetime
    ai_recommendation: Action | None = None
    heuristic_score: int | None = None
    open_rate: float | None = None
    email_count: int | None = None

    @property
    def was_correction(self) -> bool:
        """Check if this action differed from AI recommendation."""
        return self.ai_recommendation is not None and self.action != self.ai_recommendation


@dataclass
class UserPreference:
    """A learned user preference for classification."""

    feature: str  # e.g., "open_rate_weight", "keyword:bank", "volume_threshold"
    value: float
    confidence: float
    sample_count: int
    last_updated: datetime
    source: str = "learned"  # "learned", "ai", "default"
