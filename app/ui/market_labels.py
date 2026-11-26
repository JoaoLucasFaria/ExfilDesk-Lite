"""Common Flea price and quote age formatting."""

from datetime import datetime, timedelta, timezone


QUOTE_AGING = timedelta(minutes=30)
QUOTE_OLD = timedelta(hours=2)
DASH = "—"


def _rub(value):
    return f"{value:,.0f} ₽" if value is not None else DASH


def _utc(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _quote_age(scan, now):
    """Describe the age of a source observation in UTC."""
    try:
        observed = datetime.fromisoformat(scan)
        if observed.tzinfo is None:
            return "Age unknown", ""
        timestamp = _utc(observed)
        age = now - observed
        if age < timedelta(0):
            return "Age unknown", ""
    except (TypeError, ValueError, OverflowError):
        return "Age unknown", ""

    minutes = int(age.total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        label = f"{hours} h {minutes} min ago" if minutes else f"{hours} h ago"
    else:
        label = f"{minutes} min ago" if minutes else "Just now"
    if age > QUOTE_OLD:
        return f"{timestamp}\n{label} · Old quote", "color: #f0a47d; font-weight: bold;"
    if age > QUOTE_AGING:
        return f"{timestamp}\n{label} · May be stale", "color: #e3c580;"
    return f"{timestamp}\n{label}", ""
