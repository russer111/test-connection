"""Stub-based regression tests for scripts/restore_postgres.sh (no database needed)."""

import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "restore_postgres.sh"
# Larger than a pipe buffer, so a streaming implementation would hit SIGPIPE.
PAYLOAD_BYTES = 4 * 1024 * 1024


class Harness:
    def __init__(self, root: Path):
        self.bin = root / "bin"
        self.tmp = root / "tmp"
        self.pg_log = root / "pg_restore.log"
        self.ready = root / "ready"
        self.bin.mkdir()
        self.tmp.mkdir()
        backup = root / "backup.dump.age"
        identity = root / "identity.txt"
        backup.write_text("not a real backup")
        identity.write_text("not a real identity")
        self.env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "TMPDIR": str(self.tmp),
            "BACKUP_FILE": str(backup),
            "AGE_IDENTITY_FILE": str(identity),
            "RESTORE_DATABASE_URL": "postgresql://unused.invalid/unused",
            "RESTORE_CONFIRMATION": "RESTORE_TO_TARGET_DATABASE",
            "PG_LOG": str(self.pg_log),
            "READY": str(self.ready),
        }
        self.stub("age", f"head -c {PAYLOAD_BYTES} /dev/zero")
        self.stub("pg_restore", self.record() + "cat >/dev/null")

    @staticmethod
    def record() -> str:
        return 'echo "$(stat -L -c "%a %s" /dev/stdin) $*" > "$PG_LOG"\n'

    def stub(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/usr/bin/env bash\n{body}\n")
        path.chmod(0o755)

    def run(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(SCRIPT)], env=self.env, capture_output=True, text=True, timeout=30
        )


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def test_success_uses_complete_private_file_and_single_transaction(harness):
    result = harness.run()

    assert result.returncode == 0, result.stderr
    mode, size, args = harness.pg_log.read_text().split(" ", 2)
    assert (mode, int(size)) == ("600", PAYLOAD_BYTES)
    assert "--single-transaction" in args.split()
    assert list(harness.tmp.iterdir()) == []


@pytest.mark.parametrize("status", [0, 3])
def test_early_exiting_pg_restore_reports_its_status_not_sigpipe(harness, status):
    harness.stub("pg_restore", f"exit {status}")

    result = harness.run()

    assert result.returncode == status, result.stderr
    assert ("Restore command completed" in result.stdout) == (status == 0)
    assert list(harness.tmp.iterdir()) == []


def test_age_partial_output_failure_never_invokes_pg_restore(harness):
    harness.stub("age", "echo partial-plaintext; exit 1")

    result = harness.run()

    assert result.returncode != 0
    assert "target database was not changed" in result.stderr
    assert not harness.pg_log.exists()
    assert list(harness.tmp.iterdir()) == []


@pytest.mark.parametrize("confirmation", ["", "yes"])
def test_missing_or_wrong_confirmation_invokes_nothing(harness, confirmation):
    harness.env["RESTORE_CONFIRMATION"] = confirmation
    harness.stub("age", 'touch "$READY"')

    result = harness.run()

    assert result.returncode != 0
    assert not harness.ready.exists()
    assert not harness.pg_log.exists()
    assert list(harness.tmp.iterdir()) == []


@pytest.mark.parametrize("stage", ["age", "pg_restore"])
@pytest.mark.parametrize("signum", [signal.SIGHUP, signal.SIGINT, signal.SIGTERM])
def test_signal_removes_plaintext(harness, stage, signum):
    harness.stub(stage, 'echo partial; touch "$READY"; exec sleep 30')
    process = subprocess.Popen(
        ["bash", str(SCRIPT)],
        env=harness.env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        # A shell cannot trap a signal that was already ignored when it started.
        preexec_fn=lambda: signal.signal(signum, signal.SIG_DFL),
    )
    try:
        deadline = time.monotonic() + 10
        while not harness.ready.exists():
            assert time.monotonic() < deadline, "stub never started"
            time.sleep(0.02)
        assert len(list(harness.tmp.iterdir())) == 1
        os.killpg(process.pid, signum)
        assert process.wait(timeout=10) == 128 + signum
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()

    assert list(harness.tmp.iterdir()) == []
    if stage == "age":
        assert not harness.pg_log.exists()
