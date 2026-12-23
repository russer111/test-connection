"""Real age + PostgreSQL restore tests against disposable local databases.

Databases are created and dropped on the server named by TEST_DATABASE_URL, which must be
on loopback. Set RESTORE_INTEGRATION_REQUIRED=1 (CI) to fail instead of skip.
"""

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "restore_postgres.sh"
TOOLS = ("age", "age-keygen", "pg_dump", "pg_restore", "psql")


def _unavailable(reason: str):
    if os.getenv("RESTORE_INTEGRATION_REQUIRED") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


def _run(*args: str, env: dict | None = None) -> str:
    return subprocess.run(
        args, check=True, capture_output=True, text=True, env=env, timeout=60
    ).stdout.strip()


def _sql(url: str, statement: str) -> str:
    return _run("psql", "-X", "-v", "ON_ERROR_STOP=1", "-Atq", "-d", url, "-c", statement)


@pytest.fixture
def server_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        _unavailable("TEST_DATABASE_URL is not configured")
    url = url.replace("+asyncpg", "").replace("+psycopg", "")
    parts = urlsplit(url)
    # Query parameters such as ?host= could redirect libpq away from loopback.
    if parts.hostname not in {"localhost", "127.0.0.1", "::1"} or parts.query:
        _unavailable("restore integration tests only run against a loopback PostgreSQL")
    missing = [tool for tool in TOOLS if not shutil.which(tool)]
    if missing:
        _unavailable(f"missing tools: {', '.join(missing)}")
    return url


class Restore:
    def __init__(self, root: Path, source: str, target: str):
        self.source, self.target = source, target
        self.tmp = root / "tmp"
        self.tmp.mkdir()
        self.identity = root / "identity.txt"
        _run("age-keygen", "-o", str(self.identity))
        dump = root / "source.dump"
        self.backup = root / "source.dump.age"
        _run("pg_dump", "--format=custom", "--no-owner", "--file", str(dump), source)
        recipient = _run("age-keygen", "-y", str(self.identity))
        _run("age", "-r", recipient, "-o", str(self.backup), str(dump))
        # Record every pg_restore invocation, then hand over to the real one.
        self.invoked = root / "pg_restore.invoked"
        shim_dir = root / "bin"
        shim_dir.mkdir()
        shim = shim_dir / "pg_restore"
        shim.write_text(
            f'#!/usr/bin/env bash\ntouch "{self.invoked}"\n'
            f'exec "{shutil.which("pg_restore")}" "$@"\n'
        )
        shim.chmod(0o755)
        self.path = f"{shim_dir}:{os.environ['PATH']}"

    def run(self) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "PATH": self.path,
            "TMPDIR": str(self.tmp),
            "BACKUP_FILE": str(self.backup),
            "AGE_IDENTITY_FILE": str(self.identity),
            "RESTORE_DATABASE_URL": self.target,
            "RESTORE_CONFIRMATION": "RESTORE_TO_TARGET_DATABASE",
        }
        return subprocess.run(
            ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60
        )

    def target_rows(self) -> str:
        return _sql(self.target, "SELECT id, note FROM items ORDER BY id")


@pytest.fixture
def restore(server_url: str, tmp_path: Path):
    suffix = uuid4().hex[:12]
    names = [f"restore_test_source_{suffix}", f"restore_test_target_{suffix}"]
    urls = [urlunsplit(urlsplit(server_url)._replace(path=f"/{name}")) for name in names]
    try:
        for name in names:
            _sql(server_url, f'CREATE DATABASE "{name}"')
        source, target = urls
        _sql(
            source,
            "CREATE TABLE items (id int PRIMARY KEY, note text NOT NULL);"
            "CREATE INDEX items_note_idx ON items (note);"
            # Enough data for age to emit several chunks before a truncation is detected.
            "INSERT INTO items SELECT g, md5(g::text) FROM generate_series(1, 10000) g",
        )
        _sql(
            target,
            "CREATE TABLE items (id int PRIMARY KEY, note text NOT NULL);"
            "INSERT INTO items VALUES (-1, 'pre-existing target row')",
        )
        yield Restore(tmp_path, source, target)
    finally:
        for name in names:
            _sql(server_url, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


UNCHANGED = "-1|pre-existing target row"


def test_valid_backup_restores(restore):
    result = restore.run()

    assert result.returncode == 0, result.stderr
    assert restore.invoked.exists()
    assert _sql(restore.target, "SELECT count(*), min(id), max(id) FROM items") == "10000|1|10000"
    assert list(restore.tmp.iterdir()) == []


def test_wrong_key_leaves_target_unchanged(restore, tmp_path):
    restore.identity = tmp_path / "other-identity.txt"
    _run("age-keygen", "-o", str(restore.identity))

    result = restore.run()

    assert result.returncode != 0
    assert not restore.invoked.exists()
    assert restore.target_rows() == UNCHANGED
    assert list(restore.tmp.iterdir()) == []


def test_truncated_backup_leaves_target_unchanged(restore):
    data = restore.backup.read_bytes()
    assert len(data) > 128 * 1024, "need more than one age chunk"
    restore.backup.write_bytes(data[:-100])

    result = restore.run()

    assert result.returncode != 0
    assert not restore.invoked.exists()
    assert restore.target_rows() == UNCHANGED
    assert list(restore.tmp.iterdir()) == []


def test_restore_failure_rolls_back_everything(restore):
    # Fail at CREATE INDEX: after pg_restore has dropped, recreated and loaded the table.
    # Event triggers require the test role to be a superuser.
    _sql(
        restore.target,
        "CREATE FUNCTION block_index() RETURNS event_trigger LANGUAGE plpgsql AS "
        "$$ BEGIN RAISE EXCEPTION 'injected restore failure'; END $$;"
        "CREATE EVENT TRIGGER block_index ON ddl_command_start "
        "WHEN TAG IN ('CREATE INDEX') EXECUTE FUNCTION block_index()",
    )

    result = restore.run()

    assert result.returncode != 0
    assert "injected restore failure" in result.stderr
    assert restore.target_rows() == UNCHANGED
    assert list(restore.tmp.iterdir()) == []
