"""Atomic print reservations and anonymous, submission-only aggregates."""
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date

DEFAULT_ADS = [
    {
        "id": "ad-1",
        "title": "Robotics Club Expo",
        "tagline": "Build the future with us",
        "desc": "Join our autonomous drone demonstration this Friday @ Lab 204. Free boba & stickers!",
        "contact": "@school_robotics",
        "badge": "Student Club"
    },
    {
        "id": "ad-2",
        "title": "Peer Tutoring & Coffee",
        "tagline": "AP Calculus & Physics Mechanics",
        "desc": "Stuck on problem sets? Drop in Tuesday evenings at the library. Coffee provided!",
        "contact": "tutoring@campus.edu",
        "badge": "Academic Hub"
    },
    {
        "id": "ad-3",
        "title": "Eco-Ink Fundraiser",
        "tagline": "Help keep campus printing free",
        "desc": "Love the InkYard portal? Buy the dev team a coffee or sponsor organic soybean toner!",
        "contact": "Support InkYard",
        "badge": "Community"
    }
]


@contextmanager
def database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, day TEXT, state TEXT,
                pages INTEGER, sheets INTEGER, duplex INTEGER, ink REAL);
            CREATE TABLE IF NOT EXISTS ads(id INTEGER PRIMARY KEY, body TEXT);
        """)
        with db:
            yield db


def reserve(path, job_id, pages, sheets, duplex, ink):
    """Claim a job ID once, including on databases with a legacy owner column."""
    with database(path) as db:
        result = db.execute("""
            INSERT INTO jobs(id, day, state, pages, sheets, duplex, ink)
            VALUES(?, ?, 'pending', ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
        """, (job_id, date.today().isoformat(), pages, sheets, duplex, ink))
        return result.rowcount == 1


def finish(path, job_id, state):
    with database(path) as db:
        db.execute("UPDATE jobs SET state=? WHERE id=?", (state, job_id))


def stats(path):
    with database(path) as db:
        jobs, pages, sheets, ink, duplex = db.execute("""
            SELECT count(*),coalesce(sum(pages),0),coalesce(sum(sheets),0),
                   coalesce(sum(ink),0),coalesce(sum(duplex),0)
            FROM jobs WHERE state='submitted'""").fetchone()
    saved = pages - sheets
    return dict(total_jobs=jobs, total_pages=pages, total_sheets_used=sheets,
                total_sheets_saved=saved, total_ink_saved_ml=round(ink, 3),
                trees_saved=round(saved / 8333, 4),
                duplex_adoption_rate=round(100 * duplex / max(1, jobs), 1))


def notices(path, item=None):
    with database(path) as db:
        if item:
            db.execute("INSERT INTO ads(body) VALUES(?)", (json.dumps(item),))
            db.execute("DELETE FROM ads WHERE id NOT IN (SELECT id FROM ads ORDER BY id DESC LIMIT 15)")
            return item
        rows = db.execute("SELECT body FROM ads ORDER BY id DESC").fetchall()
        return ([json.loads(row[0]) for row in rows] + DEFAULT_ADS)[:15]
