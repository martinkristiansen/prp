from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import time
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKUP_SCRIPT = PROJECT_ROOT / "scripts" / "backup_db.sh"
VERIFY_RESTORE_SCRIPT = PROJECT_ROOT / "scripts" / "verify_restore.sh"
COMPOSE_PROD = PROJECT_ROOT / "docker-compose.prod.yml"


def _find_posix_sh() -> str | None:
    for candidate in (
        r"C:\Program Files\Git\bin\sh.exe",
        r"C:\Program Files\Git\usr\bin\sh.exe",
        shutil.which("sh"),
        shutil.which("bash"),
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _write_stub(bin_dir: Path, name: str, body: str) -> Path:
    stub = bin_dir / name
    stub.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8", newline="\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    return stub


def _to_posix_path(p: Path) -> str:
    s = p.resolve().as_posix()
    if len(s) >= 2 and s[1] == ":":
        return f"/{s[0].lower()}{s[2:]}"
    return s


def _run_backup_script(
    tmp_path: Path,
    backup_dir: Path,
    bin_dir: Path,
    media_dir: Path | None = None,
    retention_days: int = 14,
) -> subprocess.CompletedProcess[str]:
    sh_exe = _find_posix_sh()
    if not sh_exe:
        pytest.skip("No POSIX sh interpreter available to execute backup_db.sh")

    # Normalize CRLF -> LF into a temporary copy, matching docker-compose.prod.yml entrypoint
    clean_script = tmp_path / "backup_db_clean.sh"
    clean_script.write_text(
        BACKUP_SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n"),
        encoding="utf-8",
        newline="\n",
    )

    env = os.environ.copy()
    sep = ":" if os.name != "nt" else ";"
    # Prepend stub dir in both POSIX and native formats for Git Bash / Linux compatibility
    env["PATH"] = f"{bin_dir}{sep}{env.get('PATH', '')}"
    env["BACKUP_DIR"] = _to_posix_path(backup_dir) if os.name == "nt" else str(backup_dir)
    env["BACKUP_RETENTION_DAYS"] = str(retention_days)
    env["BACKUP_MEDIA_DIR"] = (
        (_to_posix_path(media_dir) if os.name == "nt" else str(media_dir))
        if media_dir is not None
        else ""
    )
    env["POSTGRES_DB"] = "prp_test_db"
    env["POSTGRES_USER"] = "prp"
    env["POSTGRES_PASSWORD"] = "testpass"
    env["POSTGRES_HOST"] = "postgres"

    script_arg = _to_posix_path(clean_script) if os.name == "nt" else str(clean_script)
    return subprocess.run(
        [sh_exe, script_arg, "--once"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_backup_failure_returns_nonzero_and_preserves_old_valid_backups(tmp_path: Path):
    """Simulated pg_dump failure must exit non-zero, publish nothing, and never prune old backups."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    # Create an old valid backup (30 days old) that would normally be pruned on success
    old_valid = backup_dir / "prp_prp_test_db_20250101T000000Z.dump"
    old_valid.write_bytes(b"PGDMP-valid-historical-backup")
    old_mtime = time.time() - (30 * 86400)
    os.utime(old_valid, (old_mtime, old_mtime))

    # Stub pg_dump that writes partial garbage and exits 1
    _write_stub(
        bin_dir,
        "pg_dump",
        'out=""; prev=""; for a in "$@"; do if [ "$prev" = "-f" ]; then out="$a"; fi; prev="$a"; done; '
        'if [ -n "$out" ]; then echo "partial" > "$out"; fi; echo "pg_dump: connection refused" >&2; exit 1',
    )
    _write_stub(bin_dir, "pg_restore", "exit 0")

    res = _run_backup_script(tmp_path, backup_dir, bin_dir, media_dir=None, retention_days=14)
    assert res.returncode != 0
    assert old_valid.exists(), "Old valid backup MUST NOT be pruned after a failed backup run"
    assert list(backup_dir.glob(".tmp_*")) == []
    assert not (backup_dir / ".last_success_epoch").exists()

    status = json.loads((backup_dir / ".last_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed"
    assert status["error"] == "pg_dump_failed"


def test_corrupt_dump_failing_pg_restore_validation_is_never_published(tmp_path: Path):
    """If pg_dump exits 0 but produces an invalid archive, pg_restore --list must block publication."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    old_valid = backup_dir / "prp_prp_test_db_20250101T000000Z.dump"
    old_valid.write_bytes(b"PGDMP-valid-historical-backup")
    old_mtime = time.time() - (30 * 86400)
    os.utime(old_valid, (old_mtime, old_mtime))

    _write_stub(
        bin_dir,
        "pg_dump",
        'out=""; prev=""; for a in "$@"; do if [ "$prev" = "-f" ]; then out="$a"; fi; prev="$a"; done; '
        'echo "corrupt-bytes" > "$out"; exit 0',
    )
    _write_stub(bin_dir, "pg_restore", 'echo "pg_restore: invalid archive" >&2; exit 1')

    res = _run_backup_script(tmp_path, backup_dir, bin_dir, media_dir=None, retention_days=14)
    assert res.returncode != 0
    # Only the pre-existing old backup should remain
    dumps = sorted(p.name for p in backup_dir.glob("prp_*.dump"))
    assert dumps == [old_valid.name]
    assert list(backup_dir.glob(".tmp_*")) == []
    assert not (backup_dir / ".last_success_epoch").exists()

    status = json.loads((backup_dir / ".last_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "failed"
    assert status["error"] == "db_dump_validation_failed"


def test_successful_backup_publishes_db_and_media_updates_health_and_prunes_old(tmp_path: Path):
    """Successful run atomically publishes validated DB + media archives, writes health markers, and prunes expired backups."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    media_dir = tmp_path / "uploads"
    (media_dir / "space-1").mkdir(parents=True)
    (media_dir / "space-1" / "photo.webp").write_bytes(b"RIFF-fake-webp")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    # Old expired backup (30 days old) + recent backup (1 day old)
    old_expired = backup_dir / "prp_prp_test_db_20250101T000000Z.dump"
    old_expired.write_bytes(b"PGDMP-old")
    old_mtime = time.time() - (30 * 86400)
    os.utime(old_expired, (old_mtime, old_mtime))

    recent_valid = backup_dir / "prp_prp_test_db_20261205T000000Z.dump"
    recent_valid.write_bytes(b"PGDMP-recent")

    _write_stub(
        bin_dir,
        "pg_dump",
        'out=""; prev=""; for a in "$@"; do if [ "$prev" = "-f" ]; then out="$a"; fi; prev="$a"; done; '
        'printf "PGDMP-valid-custom-archive\\n" > "$out"; exit 0',
    )
    _write_stub(bin_dir, "pg_restore", 'echo "TOC OK"; exit 0')

    res = _run_backup_script(tmp_path, backup_dir, bin_dir, media_dir=media_dir, retention_days=14)
    assert res.returncode == 0, f"stdout={res.stdout}\nstderr={res.stderr}"

    assert not old_expired.exists(), "Expired backup should be pruned after a verified successful run"
    assert recent_valid.exists(), "Recent backup within retention window must be preserved"

    status = json.loads((backup_dir / ".last_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "ok"
    assert status["error"] == ""
    assert status["db_file"].endswith(".dump")
    assert status["media_file"].endswith(".tar.gz")
    assert (backup_dir / status["db_file"]).is_file()
    assert (backup_dir / status["media_file"]).is_file()

    epoch_text = (backup_dir / ".last_success_epoch").read_text(encoding="utf-8").strip()
    assert int(epoch_text) > 1_700_000_000


def test_verify_restore_script_refuses_non_disposable_database_name(tmp_path: Path):
    """scripts/verify_restore.sh must fail closed when pointed at a production-looking database name."""
    sh_exe = _find_posix_sh()
    if not sh_exe:
        pytest.skip("No POSIX sh interpreter available")

    clean_script = tmp_path / "verify_restore_clean.sh"
    clean_script.write_text(
        VERIFY_RESTORE_SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n"),
        encoding="utf-8",
        newline="\n",
    )
    dummy_dump = tmp_path / "sample.dump"
    dummy_dump.write_bytes(b"PGDMP")

    env = os.environ.copy()
    env["VERIFY_PG_DB"] = "prp_db"  # production DB name -> must be refused!

    script_arg = _to_posix_path(clean_script) if os.name == "nt" else str(clean_script)
    dump_arg = _to_posix_path(dummy_dump) if os.name == "nt" else str(dummy_dump)
    res = subprocess.run([sh_exe, script_arg, dump_arg], env=env, capture_output=True, text=True, timeout=15)
    assert res.returncode == 3
    assert "FATAL SAFETY REFUSAL" in res.stderr


def test_docker_compose_prod_backup_service_mounts_uploads_and_has_healthcheck():
    content = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "prp_uploads_data:/data/uploads:ro" in content
    assert "BACKUP_MEDIA_DIR: /data/uploads" in content
    assert ".last_success_epoch" in content
    assert VERIFY_RESTORE_SCRIPT.is_file()
