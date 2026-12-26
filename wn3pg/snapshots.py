"""Private, local archive of Santa Barbara WeatherNext 3 point forecasts."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .wn3 import iter_forecasts


def _now():
    return datetime.now(UTC)


def _stamp(t):
    if t.utcoffset() is None:
        raise ValueError("An offset-aware issue time is required")
    # Fixed precision makes comparisons in SQLite chronological.
    return t.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def capture(database, export):
    """Store an observed revision. Never backdate a file to its initialization."""
    rows = list(iter_forecasts(export))
    observed = _now()
    init, mode = rows[0]["init_utc"], rows[0]["mode"]
    if datetime.fromisoformat(init) > observed:
        raise ValueError("Run initialized after the observation time")
    stamp = _stamp(observed)
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), allow_nan=False)
    database = Path(database)
    database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(os.open(database, os.O_CREAT | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                init TEXT, mode TEXT, observed TEXT, payload TEXT,
                PRIMARY KEY (init, mode, observed)
            )
        """)
        prior = conn.execute(
            """
            SELECT observed, payload FROM snapshots WHERE init=? AND mode=?
            ORDER BY observed DESC LIMIT 1
        """,
            (init, mode),
        ).fetchone()
        changed = prior is None or prior[1] != payload
        if changed:
            if prior and stamp <= prior[0]:
                raise ValueError("Observation clock did not advance")
            conn.execute(
                "INSERT INTO snapshots VALUES (?, ?, ?, ?)",
                (init, mode, stamp, payload),
            )
        else:
            stamp = prior[0]
    return {
        "init_utc": init,
        "mode": mode,
        "retrieved_utc": stamp,
        "inserted": changed,
        "rows": len(rows),
    }


def iter_as_of(database, issue):
    """Latest revision per run and mode available at issue, only for future targets."""
    cutoff = _stamp(issue)
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        revisions = conn.execute(
            """
            SELECT s.observed, s.payload FROM snapshots s
            JOIN (SELECT init, mode, MAX(observed) AS observed FROM snapshots
                  WHERE observed <= ? GROUP BY init, mode)
            USING (init, mode, observed) ORDER BY init, mode
        """,
            (cutoff,),
        )
        for observed, payload in revisions:
            for row in json.loads(payload):
                if datetime.fromisoformat(row["valid_utc"]) > issue:
                    yield dict(row, retrieved_utc=observed)


def coverage(database, issue):
    """Report prospective sample coverage per mode at an issue time."""
    modes = {}
    for row in iter_as_of(database, issue):
        group = modes.setdefault(
            row["mode"], {"rows": 0, "runs": set(), "dates": set(), "leads": set()}
        )
        group["rows"] += 1
        group["runs"].add(row["init_utc"])
        group["dates"].add(row["date"])
        group["leads"].add(row["lead_hours"])
    return {
        "issue_utc": _stamp(issue),
        "modes": {
            mode: {
                "rows": g["rows"],
                "runs": len(g["runs"]),
                "dates": sorted(g["dates"]),
                "lead_hours": sorted(g["leads"]),
            }
            for mode, g in modes.items()
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="data/wn3.sqlite3")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("capture").add_argument("export", type=Path)
    for cmd in ("coverage", "as-of"):
        commands.add_parser(cmd).add_argument("issue", type=datetime.fromisoformat)
    args = parser.parse_args(argv)
    try:
        if args.action == "capture":
            result = capture(args.db, args.export)
        elif args.action == "coverage":
            result = coverage(args.db, args.issue)
        else:
            result = list(iter_as_of(args.db, args.issue))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
