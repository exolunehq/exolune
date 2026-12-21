"""The world seed scopes each navigation chart. A visit is one confirmed touchdown."""

from collections import deque
import json
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager


def quoted_by_pilot(quote, utterance):
    """Compare complete words, independent of punctuation and recognition accents."""
    def words(text):
        folded = unicodedata.normalize("NFKD", text.casefold())
        return re.findall(r"\w+", "".join(ch for ch in folded if not unicodedata.combining(ch)))

    supplied, heard = words(quote), words(utterance)
    return bool(supplied) and any(heard[i:i+len(supplied)] == supplied for i in range(len(heard)))


class Logbook:
    def __init__(self, directory):
        self.pending_place = None
        self.survey_pins = deque(maxlen=12)
        self.last_survey = (None, [])
        self.recent_courses = deque(maxlen=12)
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "navigation.sqlite3"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS landings(id INTEGER PRIMARY KEY,seed INTEGER NOT NULL,
                    body INTEGER NOT NULL,lat REAL NOT NULL,lon REAL NOT NULL,ground REAL NOT NULL,
                    altitude REAL NOT NULL,utc INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS bookmarks(seed INTEGER, name TEXT COLLATE NOCASE,
                    body INTEGER, lat REAL, lon REAL, ground REAL, altitude REAL, utc INTEGER,
                    PRIMARY KEY(seed,name));
                CREATE TABLE IF NOT EXISTS routes(seed INTEGER, name TEXT COLLATE NOCASE, points TEXT,
                    PRIMARY KEY(seed,name));
                CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY, utc INTEGER, kind TEXT, entry TEXT);
                CREATE VIEW IF NOT EXISTS places AS
                    SELECT seed,name,body,lat,lon,ground AS ground_m,altitude AS altitude_m,utc,'bookmark' AS source FROM bookmarks
                    UNION ALL SELECT seed,'visit-'||id,body,lat,lon,ground,altitude,utc,'touchdown' FROM landings;
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=4)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def log(self, kind, entry):
        with self.connect() as db:
            db.execute(
                "INSERT INTO journal(utc,kind,entry) VALUES(?,?,?)",
                (int(time.time()), kind, json.dumps(entry, ensure_ascii=False)),
            )

    def recent(self, query="", limit=20):
        with self.connect() as db:
            rows = db.execute(
                "SELECT utc,kind,entry FROM journal WHERE instr(lower(entry),lower(?))>0 "
                "ORDER BY id DESC LIMIT ?",
                (query, limit),
            )
            return [{**row, "entry": json.loads(row["entry"])} for row in rows]

    @staticmethod
    def name(value):
        value = value.strip()
        if not 1 <= len(value) <= 80 or any(ord(c) < 32 for c in value):
            raise ValueError("Nom attendu entre 1 et 80 caractères.")
        return value

    def bookmark(self, name, state):
        name = self.name(name)
        if name.casefold().startswith("visit-"):
            raise ValueError("Le préfixe visit- identifie les atterrissages.")
        with self.connect() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO bookmarks VALUES(?,?,?,?,?,?,?,?)",
                (
                    state["seed"],
                    name,
                    state["body"],
                    state["lat"],
                    state["lon"],
                    state["ground_m"],
                    state["altitude_m"],
                    int(time.time()),
                ),
            )
            return {"name": name, "created": bool(cursor.rowcount)}

    def mark(self, state, name, pilot_text, use_pending=False):
        """A naming turn fixes the original observer position, even in flight."""
        now = time.monotonic()
        if use_pending:
            pending = self.pending_place
            if not pending or pending[0] < now or pending[1]["seed"] != state["seed"]:
                raise ValueError("Aucun point en attente de nom sur cette planète.")
            state = pending[1]

        # A model-generated name must never reach the pilot's list.
        if not quoted_by_pilot(name, pilot_text):
            self.pending_place = (now + 180., dict(state))
            return {"created": False, "needs_name": True, "question": "Quel nom veux-tu donner à cet endroit ?"}
        result = self.bookmark(name, state)
        if result["created"]:
            self.pending_place = None
        else:
            self.pending_place = (now + 180., dict(state))
            result.update(needs_name=True, question="Ce nom existe déjà. Quel autre nom veux-tu utiliser ?")
        return result

    def places(self, seed, query="", offset=0, include_visits=False):
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM places WHERE seed=? AND (source='bookmark' OR ?) AND instr(lower(name),lower(?))>0 "
                    "ORDER BY utc DESC,name LIMIT 40 OFFSET ?",
                    (seed, include_visits, query, max(0, offset)),
                )
            ]

    def place(self, seed, name):
        name = self.name(name)
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM places WHERE seed=? AND name=? COLLATE NOCASE", (seed, name)
            ).fetchone()
            visit = re.fullmatch(r"visite?[\s-]*([0-9]+)", name, re.IGNORECASE)
            if row is None and visit:
                row = db.execute(
                    "SELECT * FROM places WHERE seed=? AND name=?",
                    (seed, "visit-" + str(int(visit[1]))),
                ).fetchone()
            if row is None:
                raise ValueError("Lieu inconnu sur cette planète : " + name)
            return dict(row)

    def save_route(self, seed, name, points):
        name = self.name(name)
        with self.connect() as db:
            db.execute(
                "INSERT INTO routes VALUES(?,?,?) ON CONFLICT(seed,name) DO UPDATE SET points=excluded.points",
                (seed, name, json.dumps(points)),
            )
        return {"name": name, "waypoints": len(points)}

    def route(self, seed, name):
        with self.connect() as db:
            row = db.execute("SELECT points FROM routes WHERE seed=? AND name=?", (seed, name)).fetchone()
            if row is None:
                raise ValueError("Itinéraire inconnu : " + name)
            return json.loads(row[0])

    def routes(self, seed):
        with self.connect() as db:
            return [
                row[0] for row in db.execute("SELECT name FROM routes WHERE seed=? ORDER BY name", (seed,))
            ]
