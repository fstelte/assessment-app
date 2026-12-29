"""Stop the start with a clear message when the app user cannot write where it must.

Up to 2026.12.4 the app ran as root, so mounted folders of older installations belong to
root. Run by docker/entrypoint.sh before anything else touches these folders.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _nearest_existing(path: Path) -> Path:
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def _writable(folder: Path) -> bool:
    return os.access(folder, os.W_OK | os.X_OK)


def find_problems(environ: dict[str, str], instance: Path = Path("/app/instance")) -> tuple[list[Path], list[Path]]:
    """Return the folders with the wrong owner and the folders that cannot be made."""

    maintenance = Path(environ.get("MAINTENANCE_SHARED_OUTPUT") or "/maintenance/maintenance.html")
    backups = Path(environ.get("BACKUP_DIR") or "/backups")
    audit_log = Path(environ.get("AUDIT_LOG_PATH") or backups / "logs" / "audit.log")
    if not audit_log.is_absolute():
        audit_log = Path("/app") / audit_log
    # Folder, and the files in it that the app must be able to change. Other files may
    # belong to root: the backup and restore containers write there too.
    wanted: list[tuple[Path, list[Path]]] = [
        (instance, [path for path in instance.glob("*") if path.is_file()]),
        (backups, [backups / ".encryption_key"]),
        (Path(environ.get("RESTORE_WATCH_DIR") or "/restore/incoming"), []),
        (maintenance.parent, [maintenance]),
        (audit_log.parent, [audit_log]),
    ]

    wrong_owner: list[Path] = []
    impossible: list[Path] = []
    for folder, files in wanted:
        existing = _nearest_existing(folder)
        if existing == Path(existing.anchor) and folder != existing and not _writable(existing):
            impossible.append(folder)
        elif not _writable(existing) or any(path.exists() and not os.access(path, os.W_OK) for path in files):
            wrong_owner.append(existing)
    return list(dict.fromkeys(wrong_owner)), list(dict.fromkeys(impossible))


def main() -> int:
    wrong_owner, impossible = find_problems(dict(os.environ))
    if not wrong_owner and not impossible:
        return 0
    user, group = os.getuid(), os.getgid()
    print(f"The app runs as user {user} and cannot start:", file=sys.stderr)
    for folder in wrong_owner:
        print(f"  - it cannot write to {folder}", file=sys.stderr)
    for folder in impossible:
        print(f"  - it cannot create {folder}; mount a folder there or change the setting", file=sys.stderr)
    if wrong_owner:
        folders = " ".join(str(folder) for folder in wrong_owner)
        print(
            "Change the owner once, with the same compose files and options as usual:\n"
            f"  docker compose run --rm --user 0 web chown -R {user}:{group} {folders}\n"
            'See docker/README.md, "Folders and the app user".',
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
