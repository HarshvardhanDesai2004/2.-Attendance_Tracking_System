from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import current_app


def institution_timezone():
    name = current_app.config.get("INSTITUTION_TIMEZONE")
    if not name:
        raise RuntimeError("INSTITUTION_TIMEZONE is not configured.")
    return ZoneInfo(name)


def as_institution_time(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(institution_timezone())


def lecture_datetime(lecture, time_value):
    return datetime.combine(
        lecture.lecture_date,
        time_value,
    ).replace(tzinfo=institution_timezone())
