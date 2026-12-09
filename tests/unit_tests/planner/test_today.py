import time
from datetime import UTC, date, datetime

from mealie.planner.services import today


class _FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        instant = datetime(2026, 12, 9, 23, 30, tzinfo=UTC)
        return instant.astimezone(tz) if tz else instant.astimezone().replace(tzinfo=None)


def test_planner_today_uses_local_date(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        monkeypatch.setattr(today, "datetime", _FrozenDatetime)
        assert today.planner_today() == date(2026, 12, 10)  # 23:30 UTC is already the next day in Berlin
    finally:
        monkeypatch.undo()
        time.tzset()
