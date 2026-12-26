"""Local owner-controlled admission for a frozen hidden benchmark."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


def _digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass(frozen=True)
class SubmissionBudget:
    """Admission is charged before scoring. This first profile withholds all feedback."""

    path: Path
    benchmark_sha256: str
    owner_input_sha256: str
    limit: int
    cooldown_seconds: int

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path).resolve())
        for digest in (self.benchmark_sha256, self.owner_input_sha256):
            if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
                raise ValueError("Invalid benchmark or owner input digest")
        if type(self.limit) is not int or not 1 <= self.limit <= 1_000_000:
            raise ValueError("Submission limit must be a positive bounded integer")
        if type(self.cooldown_seconds) is not int or self.cooldown_seconds < 0:
            raise ValueError("Invalid submission cooldown")

    def _policy(self):
        return _digest(
            [
                "submission-budget/v1",
                self.benchmark_sha256,
                self.owner_input_sha256,
                self.limit,
                self.cooldown_seconds,
                "owner_only_no_feedback",
            ]
        )

    def initialize(self):
        """Explicitly provision once. Reopening never creates a missing budget."""
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE policy (id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT NOT NULL)"
            )
            db.execute("INSERT INTO policy VALUES (1, ?)", (self._policy(),))
            db.execute("""CREATE TABLE attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, participant TEXT NOT NULL,
                submission TEXT NOT NULL, model TEXT NOT NULL, predictions TEXT NOT NULL,
                recorded INTEGER NOT NULL, accepted INTEGER NOT NULL CHECK(accepted IN (0,1)))""")
            db.execute(
                "CREATE INDEX by_participant ON attempts(participant, accepted, recorded)"
            )

    def _connect(self):
        db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=30)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=EXTRA")
        return db

    def reserve(self, *, participant, identity, provenance):
        """Caller authenticates the participant. Manifest identity is untrusted."""
        if not isinstance(participant, str) or not re.fullmatch(
            "[A-Za-z0-9_.-]{1,128}", participant
        ):
            raise ValueError("An authenticated local participant ID is required")
        if (
            provenance["benchmark_spec_sha256"] != self.benchmark_sha256
            or provenance["owner_input_sha256"] != self.owner_input_sha256
        ):
            raise ValueError("Hidden benchmark revision differs from budget policy")
        participant = _digest(participant)
        submission = _digest(identity["id"])
        model = _digest(identity["model"])
        predictions = identity["artifact_sha256"]
        try:
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT digest FROM policy").fetchall() != [
                    (self._policy(),)
                ]:
                    raise ValueError("Submission budget policy differs")
                now = int(time.time())
                count, latest, duplicate = db.execute(
                    """SELECT count(*), max(recorded),
                       max(submission=? OR model=? OR predictions=?)
                       FROM attempts WHERE participant=? AND accepted=1""",
                    (submission, model, predictions, participant),
                ).fetchone()
                accepted = (
                    count < self.limit
                    and not duplicate
                    and (latest is None or now >= latest + self.cooldown_seconds)
                )
                db.execute(
                    """INSERT INTO attempts
                       (participant, submission, model, predictions, recorded, accepted)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (participant, submission, model, predictions, now, int(accepted)),
                )
        except sqlite3.Error as exc:
            raise ValueError("Submission budget unavailable") from exc
        if not accepted:
            raise ValueError("Submission rejected by owner policy")
