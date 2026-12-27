from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

APPLICATION_TIMEZONE = ZoneInfo("Asia/Kolkata")


def local_exchange_start_to_utc(session_date: date, start_time: time) -> datetime:
    local_time = start_time.replace(tzinfo=None)
    return datetime.combine(session_date, local_time, tzinfo=APPLICATION_TIMEZONE).astimezone(timezone.utc)


def exchange_start_utc(session) -> datetime | None:
    if session.starts_at_utc:
        value = session.starts_at_utc
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if not session.session_date or not session.start_time:
        return None
    return local_exchange_start_to_utc(session.session_date, session.start_time)
