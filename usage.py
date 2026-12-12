"""Owner-local resource accounting. Not an invoice or subscription system."""
import sqlite3
import math
import secrets
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path

class QuotaExceeded(ValueError):
    pass

def limit_from_env(value):
    if value is None or value=="":
        return None
    if not isinstance(value,str) or not value.isascii() or not value.isdecimal() or len(value)>9:
        raise ValueError("Monthly render seconds must be a nonnegative integer")
    return int(value)

class Ledger:
    def __init__(self, root, limit=None):
        self.path=Path(root)/"usage.sqlite3"
        self.limit=limit
        with closing(self.connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS renders (
                id TEXT PRIMARY KEY, project TEXT NOT NULL, month TEXT NOT NULL,
                kind TEXT NOT NULL, seconds INTEGER NOT NULL,
                status TEXT NOT NULL, created TEXT NOT NULL)""")
            conn.execute("CREATE INDEX IF NOT EXISTS renders_month ON renders(month)")
            # Keep one export per project, in the same transaction as its quota.
            # Only a waiting job has a snapshot. A claimed attempt is never replayed.
            conn.execute("""CREATE TABLE IF NOT EXISTS main_exports (
                project TEXT PRIMARY KEY, render_id TEXT UNIQUE NOT NULL,
                snapshot TEXT, captions INTEGER NOT NULL)""")
            conn.execute("""UPDATE renders SET status='interrupted'
                WHERE status='accepted' AND id NOT IN
                (SELECT render_id FROM main_exports WHERE snapshot IS NOT NULL)""")

    def connect(self):
        return sqlite3.connect(self.path,timeout=5)

    def effective_limit(self, request_limit=None):
        if request_limit is not None and (type(request_limit) is not int or not 0<=request_limit<=999999999):
            raise ValueError("Invalid request quota")
        limits=[n for n in (self.limit,request_limit) if n is not None]
        return min(limits) if limits else None

    def reserve(self, project, kind, duration, request_limit=None, *, snapshot=None, captions=False):
        limit=self.effective_limit(request_limit)
        if kind not in {"main","clipper"} or type(duration) not in (int,float) or not math.isfinite(duration) or not 0<duration<=600:
            raise ValueError("Invalid render usage")
        seconds=math.ceil(duration)
        now=datetime.now(timezone.utc)
        month=now.strftime("%Y-%m")
        ident=secrets.token_hex(16)
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            used=conn.execute("SELECT COALESCE(SUM(seconds),0) FROM renders WHERE month=? AND status!='rejected'",(month,)).fetchone()[0]
            if limit is not None and used+seconds>limit:
                raise QuotaExceeded("Monthly render-attempt quota exceeded")
            conn.execute("INSERT INTO renders VALUES(?,?,?,?,?,?,?)",(ident,project,month,kind,seconds,"accepted",now.isoformat()))
            if snapshot is not None:
                if kind != "main" or not isinstance(snapshot, str) or len(snapshot.encode()) > 1048576:
                    raise ValueError("Invalid render snapshot")
                conn.execute("""INSERT INTO main_exports VALUES(?,?,?,?)
                    ON CONFLICT(project) DO UPDATE SET render_id=excluded.render_id,
                    snapshot=excluded.snapshot,captions=excluded.captions""",
                    (project, ident, snapshot, int(captions)))
        return ident

    def waiting(self):
        with closing(self.connect()) as conn:
            return conn.execute("""SELECT r.created, r.id, r.project, r.seconds, e.snapshot
                FROM main_exports e JOIN renders r ON r.id=e.render_id AND r.project=e.project
                WHERE r.status='accepted' AND e.snapshot IS NOT NULL ORDER BY r.created, r.rowid""").fetchall()

    def claim(self, ident):
        with closing(self.connect()) as conn, conn:
            claimed = conn.execute("""UPDATE main_exports SET snapshot=NULL
                WHERE render_id=? AND snapshot IS NOT NULL""", (ident,))
            if claimed.rowcount != 1:
                raise ValueError("Export no longer queued")

    def last_export(self, ident):
        with closing(self.connect()) as conn:
            return conn.execute("""SELECT r.project, r.status, e.captions
                FROM main_exports e JOIN renders r ON r.id=e.render_id AND r.project=e.project
                WHERE r.id=?""", (ident,)).fetchone()

    def export_statuses(self):
        with closing(self.connect()) as conn:
            return dict(conn.execute("""SELECT r.project, r.status
                FROM main_exports e JOIN renders r ON r.id=e.render_id AND r.project=e.project"""))

    def forget_export(self, project):
        with closing(self.connect()) as conn, conn:
            conn.execute("DELETE FROM main_exports WHERE project=?", (project,))

    def finish(self, ident, status):
        if status not in {"completed","cancelled","failed","rejected"}:
            raise ValueError("Invalid usage outcome")
        with closing(self.connect()) as conn, conn:
            conn.execute("UPDATE renders SET status=? WHERE id=? AND status='accepted'",(status,ident))
            conn.execute("UPDATE main_exports SET snapshot=NULL WHERE render_id=?", (ident,))

    def summary(self, request_limit=None):
        limit=self.effective_limit(request_limit)
        month=datetime.now(timezone.utc).strftime("%Y-%m")
        with closing(self.connect()) as conn:
            rows=conn.execute("SELECT status,COUNT(*),SUM(seconds) FROM renders WHERE month=? AND status!='rejected' GROUP BY status",(month,)).fetchall()
        outcomes={status:{"attempts":count,"seconds":seconds} for status,count,seconds in rows}
        used=sum(r["seconds"] for r in outcomes.values())
        return {"month":month,"limit_seconds":limit,"attempted_seconds":used,
                "remaining_seconds":None if limit is None else max(0,limit-used),
                "outcomes":outcomes,"unit":"rounded requested output seconds; not a monetary charge"}
