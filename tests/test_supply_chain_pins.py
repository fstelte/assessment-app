"""Everything an image is built from is pinned to a release and checked."""

import hashlib
import importlib.util
import re
from pathlib import Path

import pytest
import tomllib

from scaffold import tailwind_cli

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILES = [ROOT / "docker" / name for name in ("Dockerfile", "backup/Dockerfile", "restore/Dockerfile")]
BASE = re.compile(r"python:\d+\.\d+\.\d+-alpine\d+\.\d+@sha256:[0-9a-f]{64}")


def test_all_images_use_the_same_pinned_alpine_release():
    bases = set()
    for path in DOCKERFILES:
        images = re.findall(r"^FROM (\S+)", path.read_text(encoding="utf-8"), re.M)
        bases |= {image for image in images if image not in ("base", "build")}
    assert len(bases) == 1
    assert BASE.fullmatch(bases.pop())


def test_the_app_image_does_not_run_as_root():
    final = DOCKERFILES[0].read_text(encoding="utf-8").rsplit("\nFROM ", 1)[1]
    assert re.search(r"^USER app$", final, re.M)
    assert "apk add" not in final and "poetry" not in final


def test_dependabot_watches_every_dockerfile():
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    for path in DOCKERFILES:
        assert f"- /{path.parent.relative_to(ROOT)}\n" in text


@pytest.mark.parametrize(
    "name", ["build-requirements.txt", "backup/requirements.txt", "restore/requirements.txt"]
)
def test_python_packages_of_the_images_have_hashes(name):
    text = (ROOT / "docker" / name).read_text(encoding="utf-8").replace("\\\n", " ")
    packages = [line for line in text.splitlines() if line and not line.startswith((" ", "#"))]
    assert packages
    assert all("==" in line and "--hash=sha256:" in line for line in packages)


def test_no_browser_among_the_dependencies():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = project["tool"]["poetry"]["dependencies"]
    assert re.fullmatch(r"\d+\.\d+", dependencies["weasyprint"])  # exact: see scaffold/core/pdf/widths.py
    for name in ("poetry.lock", "uv.lock"):
        assert 'name = "playwright"' not in (ROOT / name).read_text(encoding="utf-8")


def test_a_tailwind_binary_with_another_checksum_is_refused(monkeypatch, tmp_path):
    assert set(map(len, tailwind_cli.CHECKSUMS.values())) == {64}
    assert hashlib.sha256(b"x").hexdigest() not in tailwind_cli.CHECKSUMS.values()
    monkeypatch.setattr(tailwind_cli, "CACHE_DIR", tmp_path)
    monkeypatch.delenv("TAILWINDCSS_VERSION", raising=False)
    monkeypatch.delenv("TAILWINDCSS_SHA256", raising=False)

    class Answer:
        def __init__(self):
            self.data = [b"something else", b""]

        def read(self, *_):
            return self.data.pop(0) if self.data else b""

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(tailwind_cli.urllib.request, "urlopen", lambda *a, **k: Answer())
    with pytest.raises(tailwind_cli.TailwindCLIError, match="(?i)checksum|sha-256"):
        tailwind_cli._ensure_binary(tailwind_cli.DEFAULT_VERSION)


# -- docker/check_folders.py ---------------------------------------------------------------


@pytest.fixture
def check_folders():
    spec = importlib.util.spec_from_file_location("check_folders", ROOT / "docker" / "check_folders.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def folders(tmp_path):
    for name in ("instance", "backups", "restore", "maintenance", "logging"):
        (tmp_path / name).mkdir()
    environ = {
        "BACKUP_DIR": str(tmp_path / "backups"),
        "RESTORE_WATCH_DIR": str(tmp_path / "restore" / "incoming"),
        "MAINTENANCE_SHARED_OUTPUT": str(tmp_path / "maintenance" / "maintenance.html"),
        "AUDIT_LOG_PATH": str(tmp_path / "logging" / "logs" / "audit.log"),
    }
    yield tmp_path, environ
    for path in tmp_path.rglob("*"):
        path.chmod(0o755)


def test_folders_the_app_can_write_to_are_fine(check_folders, folders):
    root, environ = folders
    assert check_folders.find_problems(environ, root / "instance") == ([], [])


def test_folders_and_files_of_another_owner_are_named(check_folders, folders):
    root, environ = folders
    (root / "maintenance" / "maintenance.html").write_text("", encoding="utf-8")
    (root / "maintenance" / "maintenance.html").chmod(0o444)
    (root / "restore").chmod(0o555)
    assert check_folders.find_problems(environ, root / "instance") == (
        [root / "restore", root / "maintenance"],
        [],
    )


def test_a_folder_that_cannot_be_made_is_not_a_reason_to_change_the_owner_of_the_root(
    check_folders, folders, monkeypatch
):
    root, environ = folders
    environ["AUDIT_LOG_PATH"] = "/no-such-folder/audit.log"
    monkeypatch.setattr(check_folders, "_writable", lambda folder: folder != Path("/"))
    assert check_folders.find_problems(environ, root / "instance") == ([], [Path("/no-such-folder")])
