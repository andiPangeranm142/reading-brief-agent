"""Library: sqlite store of papers already seen. Dedupe lives here.

One row per paper. A paper is "seen" the moment its brief is filed, so a
second run never briefs the same paper twice.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    arxiv_id   TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    authors    TEXT NOT NULL,
    published  TEXT NOT NULL,
    categories TEXT NOT NULL,
    url        TEXT NOT NULL,
    read_by    TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'to-read',
    brief_path TEXT,
    seen_at    TEXT NOT NULL
);
"""


class Library:
    def __init__(self, root: Path):
        self.dir = root / "library"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "library.db"
        self.conn = sqlite3.connect(self.path)
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def seen(self, arxiv_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM papers WHERE arxiv_id = ?", (arxiv_id,)
        ).fetchone()
        return row is not None

    def add(self, paper: dict, read_by: str, brief_path: str, seen_at: str) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO papers
               (arxiv_id, title, authors, published, categories, url,
                read_by, status, brief_path, seen_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'to-read', ?, ?)""",
            (
                paper["arxiv_id"],
                paper["title"],
                ", ".join(paper["authors"]),
                paper["published"],
                ",".join(paper["categories"]),
                paper["url"],
                read_by,
                brief_path,
                seen_at,
            ),
        )
        self.conn.commit()

    def queue(self) -> list[dict]:
        """Reading queue, soonest deadline first."""
        rows = self.conn.execute(
            """SELECT arxiv_id, title, authors, published, read_by, status
               FROM papers ORDER BY read_by ASC, published DESC"""
        ).fetchall()
        return [
            {
                "arxiv_id": r[0],
                "title": r[1],
                "authors": r[2],
                "published": r[3],
                "read_by": r[4],
                "status": r[5],
            }
            for r in rows
        ]

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]

    def close(self) -> None:
        self.conn.close()
