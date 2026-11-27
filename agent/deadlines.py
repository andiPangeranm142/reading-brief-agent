"""Deadlines: every paper gets a "read by" date, and the reading queue is
ordered by it. Simple on purpose — a date you can miss is better than a
system you never open.
"""

from __future__ import annotations

from datetime import date, timedelta


def read_by_date(published: str, days: int = 7) -> str:
    try:
        base = date.fromisoformat(published)
    except ValueError:
        base = date.today()
    return (base + timedelta(days=days)).isoformat()


def overdue(queue: list[dict], today: str | None = None) -> list[dict]:
    today = today or date.today().isoformat()
    return [item for item in queue if item["read_by"] < today and item["status"] == "to-read"]


def due_this_week(queue: list[dict], today: str | None = None) -> list[dict]:
    today = today or date.today().isoformat()
    end = (date.fromisoformat(today) + timedelta(days=7)).isoformat()
    return [
        item
        for item in queue
        if item["status"] == "to-read" and today <= item["read_by"] <= end
    ]
