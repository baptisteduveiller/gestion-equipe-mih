"""Heure de Bruxelles sans dépendre de la base de fuseaux horaires du système
(absente sous Windows) : UTC+1, UTC+2 du dernier dimanche de mars au dernier
dimanche d'octobre."""

from datetime import date, datetime, timedelta, timezone


def _last_sunday(year: int, month: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def brussels_now() -> datetime:
    now = datetime.now(timezone.utc)
    start = datetime.combine(_last_sunday(now.year, 3), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=1)
    end = datetime.combine(_last_sunday(now.year, 10), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=1)
    return now + timedelta(hours=2 if start <= now < end else 1)
