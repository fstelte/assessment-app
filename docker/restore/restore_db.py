from __future__ import annotations

import gzip
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import unquote, urlparse, urlsplit, urlunparse, urlunsplit

try:  # docker client optional during linting
    import docker
    from docker.errors import DockerException
except Exception:  # pragma: no cover - docker client optional
    docker = None  # type: ignore[assignment]
    DockerException = Exception  # type: ignore[assignment]

SUPPORTED_EXTENSIONS = {".sql", ".sql.gz", ".dump", ".dump.gz", ".db", ".db.gz", ".db.gz.enc", ".sql.gz.enc"}


def timestamp() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def log(message: str) -> None:
    print(f"[{timestamp()}] [restore] {message}", flush=True)


def load_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except Exception as exc:  # pragma: no cover - defensive
        log(f"failed to read state file {path}: {exc}; starting fresh")
        return {}


def save_state(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2))
    tmp.replace(path)


def get_db_uri() -> Optional[str]:
    return os.getenv("SQLALCHEMY_DATABASE_URI") or os.getenv("DATABASE_URL")


def detect_backend(db_uri: str) -> str:
    head = db_uri.split(":", 1)[0]
    return head.split("+")[0]


def normalize_postgres_uri(db_uri: str) -> str:
    if db_uri.startswith("postgresql+" ):
        return "postgresql://" + db_uri.split("://", 1)[1]
    if db_uri.startswith("postgres+"):
        return "postgresql://" + db_uri.split("://", 1)[1]
    if db_uri.startswith("postgres://"):
        return "postgresql://" + db_uri.split("://", 1)[1]
    return db_uri


def pg_conn(uri: str) -> tuple[str, dict[str, str]]:
    """Return the URI without its password, and an environment with PGPASSWORD for the client tool.

    Keeps the password out of argv, log lines and CalledProcessError text
    (decision 20261125-0753). urlsplit takes the userinfo up to the last '@'.
    """
    parts = urlsplit(uri)
    env = dict(os.environ)
    if parts.password is None:
        return uri, env
    env["PGPASSWORD"] = unquote(parts.password)
    userinfo, _, hostport = parts.netloc.rpartition("@")
    user = userinfo.partition(":")[0]
    netloc = f"{user}@{hostport}" if user else hostport
    return urlunsplit(parts._replace(netloc=netloc)), env


def sqlite_target_path(db_uri: str) -> Path:
    raw = db_uri.split("sqlite://", 1)[1]
    raw = raw.lstrip("/")
    override = os.getenv("RESTORE_SQLITE_PATH")
    if override:
        target = Path(override)
    else:
        base = Path(os.getenv("RESTORE_SQLITE_BASE", "/app"))
        target = (base / raw).resolve()
    return target


def parse_container_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def resolve_docker_client() -> Optional[Any]:
    if docker is None:  # type: ignore[truthy-falsey]
        return None
    combined = ",".join(
        part for part in [os.getenv("RESTORE_STOP_CONTAINERS", ""), os.getenv("RESTORE_START_CONTAINERS", "")] if part
    )
    if not parse_container_list(combined):
        return None
    try:
        return docker.from_env()  # type: ignore[no-any-return]
    except Exception as exc:  # pragma: no cover - runtime dependent
        log(f"warning: could not connect to Docker API: {exc}")
        return None


def stop_containers(client: Optional[Any]) -> list[str]:
    names = parse_container_list(os.getenv("RESTORE_STOP_CONTAINERS", ""))
    stop_timeout = int(os.getenv("RESTORE_STOP_TIMEOUT", "30"))
    wait_after = int(os.getenv("RESTORE_STOP_WAIT_SECONDS", "5"))

    stopped: list[str] = []
    if not names:
        log("no containers configured to stop before restore")
        return stopped

    if client is None:
        log("docker client unavailable; cannot stop containers")
        return stopped

    for name in names:
        try:
            container = client.containers.get(name)
            container.reload()
            status = container.status
            if status not in {"created", "exited", "dead"}:
                log(f"stopping container {name} (status={status})")
                container.stop(timeout=stop_timeout)
                stopped.append(name)
            else:
                log(f"container {name} already stopped (status={status})")
        except DockerException as exc:  # pragma: no cover - runtime environment dependent
            log(f"could not stop container {name}: {exc}")
    if stopped and wait_after > 0:
        log(f"waiting {wait_after}s to drain connections")
        time.sleep(wait_after)
    return stopped


def start_containers(client: Optional[Any], names: Iterable[str]) -> None:
    names = list(names)
    if not names:
        return
    if client is None:
        log("docker client unavailable; cannot start containers")
        return
    wait_after = int(os.getenv("RESTORE_START_WAIT_SECONDS", "5"))
    for name in names:
        try:
            container = client.containers.get(name)
            log(f"starting container {name}")
            container.start()
        except DockerException as exc:  # pragma: no cover - runtime dependent
            log(f"could not start container {name}: {exc}")
    if wait_after > 0:
        log(f"waiting {wait_after}s for services to stabilise")
        time.sleep(wait_after)


def decrypt_if_needed(path: Path) -> Path:
    """
    If file ends in .enc, Fernet-decrypt it (trying BACKUP_ENCRYPTION_KEY env var,
    then .encryption_key file in watch dir parent, then raise).
    Returns path to decrypted temp file (caller must delete) or original path.
    """
    if not str(path).endswith(".enc"):
        return path

    from cryptography.fernet import Fernet, InvalidToken

    data = path.read_bytes()
    keys = []
    env_key = os.getenv("BACKUP_ENCRYPTION_KEY", "").strip()
    if env_key:
        keys.append(env_key)
    key_file = Path(os.getenv("RESTORE_WATCH_DIR", "/restore/incoming")).parent / ".encryption_key"
    if key_file.exists():
        file_key = key_file.read_text().strip()
        if file_key and file_key not in keys:
            keys.append(file_key)

    for key in keys:
        try:
            decrypted = Fernet(key.encode()).decrypt(data)
            # Write to temp file with the .enc extension stripped
            suffix = path.name[:-4]  # strip .enc
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
            tmp.write(decrypted)
            tmp.close()
            log(f"decrypted {path.name} -> {tmp.name}")
            return Path(tmp.name)
        except InvalidToken:
            continue

    raise RuntimeError(f"Could not decrypt {path}: no valid key found")


def decompress_if_needed(path: Path) -> tuple[Path, bool]:
    if path.suffix == ".gz":
        tmp = Path(tempfile.mkstemp(prefix="restore-", suffix=path.with_suffix("").suffix)[1])
        log(f"decompressing {path} -> {tmp}")
        with gzip.open(path, "rb") as source, open(tmp, "wb") as target:
            shutil.copyfileobj(source, target)
        return tmp, True
    return path, False


def run_command(command: list[str], env: Optional[dict] = None) -> None:
    log(f"executing: {' '.join(command)}")
    subprocess.run(command, env=env, check=True)


def sanitize_sql_file(path: Path) -> tuple[Path, bool]:
    """Drop lines containing unsupported settings from plain SQL dumps."""

    if path.suffix.lower() != ".sql":
        return path, False

    removed = False
    with open(path, "r", encoding="utf-8") as source, tempfile.NamedTemporaryFile(
        "w",
        delete=False,
        prefix="restore-sanitized-",
        suffix=".sql",
        encoding="utf-8",
    ) as tmp:
        for line in source:
            if "transaction_timeout" in line:
                removed = True
                continue
            tmp.write(line)
    sanitized_path = Path(tmp.name)
    if not removed:
        sanitized_path.unlink(missing_ok=True)
        return path, False
    return sanitized_path, True


def restore_sqlite(db_uri: str, backup_path: Path) -> None:
    target = sqlite_target_path(db_uri)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path, was_temp = decompress_if_needed(backup_path)
    try:
        log(f"restoring SQLite database from {backup_path} -> {target}")
        shutil.copy2(temp_path, target)
    finally:
        if was_temp:
            temp_path.unlink(missing_ok=True)


def terminate_pg_sessions(pg_admin_uri: str, database: str, env: Optional[dict] = None) -> None:
    sql = (
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = %s AND pid <> pg_backend_pid();"
    )
    run_command([
        "psql",
        pg_admin_uri,
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        sql % (f"'{database}'"),
    ], env=env)


def recreate_pg_database(pg_admin_uri: str, database: str, owner: Optional[str], env: Optional[dict] = None) -> None:
    drop_sql = f'DROP DATABASE IF EXISTS "{database}";'
    create_sql = f'CREATE DATABASE "{database}"'
    if owner:
        create_sql += f' WITH OWNER "{owner}"'
    create_sql += ';'
    run_command(["psql", pg_admin_uri, "-v", "ON_ERROR_STOP=1", "-c", drop_sql], env=env)
    run_command(["psql", pg_admin_uri, "-v", "ON_ERROR_STOP=1", "-c", create_sql], env=env)


def restore_postgres(db_uri: str, backup_path: Path) -> None:
    pg_uri, env = pg_conn(normalize_postgres_uri(db_uri))
    parsed = urlparse(pg_uri)
    database = parsed.path.lstrip("/") or "postgres"
    owner = parsed.username
    admin_path = parsed._replace(path="/postgres")
    pg_admin_uri = urlunparse(admin_path)

    terminate_pg_sessions(pg_admin_uri, database, env)
    recreate_pg_database(pg_admin_uri, database, owner, env)

    temp_path, was_temp = decompress_if_needed(backup_path)
    sanitized_path, was_sanitized = sanitize_sql_file(temp_path)
    try:
        if sanitized_path.suffix == ".dump":
            run_command([
                "pg_restore",
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-privileges",
                "-d",
                pg_uri,
                str(sanitized_path),
            ], env=env)
        else:
            run_command([
                "psql",
                pg_uri,
                "-v",
                "ON_ERROR_STOP=1",
                "-f",
                str(sanitized_path),
            ], env=env)
    finally:
        if was_temp:
            temp_path.unlink(missing_ok=True)
        if was_sanitized:
            sanitized_path.unlink(missing_ok=True)


def psql_scalar(pg_uri: str, sql: str) -> str:
    """Run one SQL statement with psql and return its single value."""
    pg_uri, env = pg_conn(pg_uri)
    result = subprocess.run(
        ["psql", pg_uri, "-v", "ON_ERROR_STOP=1", "-tA", "-c", sql],
        capture_output=True, text=True, check=True, env=env,
    )
    return result.stdout.strip()


_PG_HAS_TOKEN_COLUMN = (
    "SELECT count(*) FROM information_schema.columns WHERE table_schema = current_schema() "
    "AND table_name = 'users' AND column_name = 'session_token'"
)
# gen_random_uuid() uses a cryptographic RNG (built in since PostgreSQL 13); random() does not.
_PG_ROTATE_TOKENS = (
    "WITH u AS (UPDATE users SET session_token = "
    "replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '') RETURNING 1) "
    "SELECT count(*) FROM u"
)


def rotate_session_tokens(db_uri: str) -> dict:
    """Give every user a new session token so no session survives the restore.

    Decision 20261107-0855. Never raises: a failure must not undo a finished
    restore, so it is returned (and logged) for the state file instead.
    """
    try:
        if detect_backend(db_uri).startswith("sqlite"):
            conn = sqlite3.connect(sqlite_target_path(db_uri))
            try:
                if "session_token" not in {row[1] for row in conn.execute("PRAGMA table_info(users)")}:
                    return {"status": "skipped", "reason": "no users.session_token column"}
                ids = [row[0] for row in conn.execute("SELECT id FROM users")]
                with conn:  # one transaction
                    for user_id in ids:
                        conn.execute(
                            "UPDATE users SET session_token = ? WHERE id = ?", (secrets.token_hex(32), user_id)
                        )
                users = len(ids)
            finally:
                conn.close()
        else:
            pg_uri = normalize_postgres_uri(db_uri)
            if psql_scalar(pg_uri, _PG_HAS_TOKEN_COLUMN) == "0":
                return {"status": "skipped", "reason": "no users.session_token column"}
            users = int(psql_scalar(pg_uri, _PG_ROTATE_TOKENS))
        return {"status": "rotated", "users": users}
    except Exception as exc:
        return {"status": "failed", "error": str(exc)}


_PG_HAS_API_TOKENS = (
    "SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() "
    "AND table_name = 'api_tokens'"
)
_PG_REVOKE_API_TOKENS = (
    "WITH t AS (UPDATE api_tokens SET revoked_at = now() WHERE revoked_at IS NULL RETURNING 1) "
    "SELECT count(*) FROM t"
)


def revoke_api_tokens(db_uri: str) -> dict:
    """Revoke every active API token so no token survives the restore.

    Decision 20261222-0930. Never raises, like rotate_session_tokens; a backup
    from before migration 20261222_0001 has no api_tokens table and is skipped.
    """
    try:
        if detect_backend(db_uri).startswith("sqlite"):
            conn = sqlite3.connect(sqlite_target_path(db_uri))
            try:
                if not conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'api_tokens'"
                ).fetchone():
                    return {"status": "skipped", "reason": "no api_tokens table"}
                # The format SQLAlchemy uses for DateTime on SQLite (stored as naive UTC).
                now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
                with conn:
                    tokens = conn.execute(
                        "UPDATE api_tokens SET revoked_at = ? WHERE revoked_at IS NULL", (now,)
                    ).rowcount
            finally:
                conn.close()
        else:
            pg_uri = normalize_postgres_uri(db_uri)
            if psql_scalar(pg_uri, _PG_HAS_API_TOKENS) == "0":
                return {"status": "skipped", "reason": "no api_tokens table"}
            tokens = int(psql_scalar(pg_uri, _PG_REVOKE_API_TOKENS))
        return {"status": "revoked", "tokens": tokens}
    except Exception as exc:
        return {"status": "failed", "error": str(exc)}


def process_backup(db_uri: str, backup_path: Path) -> tuple[dict, dict]:
    backend = detect_backend(db_uri)
    if backend.startswith("sqlite"):
        restore_sqlite(db_uri, backup_path)
    elif backend in {"postgres", "postgresql"}:
        restore_postgres(db_uri, backup_path)
    else:
        raise RuntimeError(f"unsupported database backend '{backend}'")
    # Before the app containers start again: every session from before the restore ends.
    rotation = rotate_session_tokens(db_uri)
    if rotation["status"] == "rotated":
        log(f"session tokens rotated for {rotation['users']} users; everyone must sign in again")
    elif rotation["status"] == "skipped":
        log(f"session token rotation skipped: {rotation['reason']}")
    else:
        log(f"WARNING: session token rotation failed: {rotation['error']}; "
            "rotate tokens manually (docs/deployment.md, 'Sessions after a restore'); a restart does not sign anyone out")
    revocation = revoke_api_tokens(db_uri)
    if revocation["status"] == "revoked":
        log(f"API tokens revoked: {revocation['tokens']}; admins must issue new ones")
    elif revocation["status"] == "skipped":
        log(f"API token revocation skipped: {revocation['reason']}")
    else:
        log(f"WARNING: API token revocation failed: {revocation['error']}; "
            "revoke the tokens on the admin API tokens page")
    return rotation, revocation


def select_candidates(watch_dir: Path) -> list[Path]:
    if not watch_dir.exists():
        watch_dir.mkdir(parents=True, exist_ok=True)
        return []
    files: list[Path] = []
    for path in watch_dir.glob("**/*"):
        if not path.is_file():
            continue
        # Build suffix: up to last 3 suffixes to cover .db.gz.enc / .sql.gz.enc
        all_suffixes = path.suffixes
        if len(all_suffixes) >= 3:
            suffix = ''.join(all_suffixes[-3:])
        elif len(all_suffixes) >= 2:
            suffix = ''.join(all_suffixes[-2:])
        else:
            suffix = path.suffix
        if suffix not in SUPPORTED_EXTENSIONS:
            continue
        files.append(path)
    files.sort(key=lambda item: item.stat().st_mtime)
    return files


def new_backups(files: list[Path], state: dict) -> list[Path]:
    if not files:
        return []
    last = state.get("last_processed", {})
    last_mtime = last.get("mtime")
    last_path = last.get("path")
    fresh: list[Path] = []
    for path in files:
        stat = path.stat()
        if last_mtime is None:
            fresh.append(path)
        elif stat.st_mtime > float(last_mtime) + 1e-6:
            fresh.append(path)
        elif str(path) != last_path:
            fresh.append(path)
    return fresh


def main() -> None:
    watch_dir = Path(os.getenv("RESTORE_WATCH_DIR", "/restore"))
    state_file = Path(os.getenv("RESTORE_STATE_FILE", "/restore-state/restore-state.json"))
    poll_interval = int(os.getenv("RESTORE_POLL_INTERVAL", "30"))

    db_uri = get_db_uri()
    if not db_uri:
        log("No DATABASE_URL or SQLALCHEMY_DATABASE_URI configured; exiting")
        sys.exit(1)

    client = resolve_docker_client()

    state = load_state(state_file)
    log(f"watching directory {watch_dir} for new backups")

    while True:
        try:
            candidates = select_candidates(watch_dir)
            pending = new_backups(candidates, state)
            if pending:
                backup = pending[-1]
                log(f"detected backup file {backup} (pending {len(pending)})")
                stopped = stop_containers(client)
                try:
                    work_path = decrypt_if_needed(backup)
                    try:
                        rotation, revocation = process_backup(db_uri, work_path)
                    finally:
                        if work_path != backup:
                            work_path.unlink(missing_ok=True)
                    state["last_processed"] = {
                        "path": str(backup),
                        "mtime": backup.stat().st_mtime,
                        "completed_at": timestamp(),
                        "session_rotation": rotation,
                        "api_token_revocation": revocation,
                    }
                    try:
                        backup.unlink()
                        log(f"removed processed backup {backup}")
                    except Exception as cleanup_exc:  # pragma: no cover - filesystem dependent
                        log(f"warning: could not remove {backup}: {cleanup_exc}")
                    save_state(state_file, state)
                    log(f"restore completed from {backup}")
                except Exception as exc:
                    log(f"restore failed: {exc}")
                    save_state(state_file, state)
                finally:
                    restart_targets = list(stopped)
                    for name in parse_container_list(os.getenv("RESTORE_START_CONTAINERS", "")):
                        if name not in restart_targets:
                            restart_targets.append(name)
                    start_containers(client, restart_targets)
            time.sleep(poll_interval)
        except KeyboardInterrupt:  # pragma: no cover - manual shutdown
            log("restore watcher interrupted; exiting")
            break
        except Exception as exc:  # pragma: no cover - defensive
            log(f"unexpected error: {exc}")
            time.sleep(max(poll_interval, 10))


if __name__ == "__main__":
    main()
