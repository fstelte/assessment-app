"""Lightweight Tailwind CSS launcher managed through Poetry.

This module downloads the official Tailwind standalone binary for the current
platform (macOS, Linux, or Windows) and caches it under ``.tailwind/`` inside
this repository. The helper is exposed as the ``tailwind`` Poetry script so you
can run ``poetry run tailwind <args>`` without installing Node.js globally.

A downloaded binary is only run when its SHA-256 matches the one recorded in
``CHECKSUMS``. For another version (``TAILWINDCSS_VERSION``) set
``TAILWINDCSS_SHA256`` to the checksum of the binary for your platform; the release
page on GitHub lists them.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / ".tailwind"
DEFAULT_VERSION = "4.3.5"

# SHA-256 of the binaries of DEFAULT_VERSION, from the GitHub release.
CHECKSUMS = {
    "tailwindcss-linux-arm64": "ffcd0d21dbd7c605dc12743ff0c0b47debc963c86b399674084c1c8f2c96ecad",
    "tailwindcss-linux-arm64-musl": "564dad3028c029b0c69042c66a7a79873ed7289b73fcb7b37973fbf79cb9a32f",
    "tailwindcss-linux-x64": "e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc",
    "tailwindcss-linux-x64-musl": "bb050edd13f15006d872a9bb1772b908618a8df6806d30bf095cba26a09e640b",
    "tailwindcss-macos-arm64": "f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc",
    "tailwindcss-macos-x64": "a63702686a3ed048b3135d84a73be49ea9d47f880c9b20e54b3ef60934ad8cdf",
    "tailwindcss-windows-x64.exe": "2803583268c53f4713e89943e211081fddb186c0a4a7d07b5c342c6ae853ec95",
}


class TailwindCLIError(RuntimeError):
    """Raised when the Tailwind CLI binary cannot be prepared."""


def _requested_version() -> str:
    return (
        os.environ.get("TAILWINDCSS_VERSION")
        or os.environ.get("TAILWIND_VERSION")
        or DEFAULT_VERSION
    )


def _uses_musl() -> bool:
    """Whether this Linux uses musl (Alpine) instead of glibc."""

    return any(Path("/lib").glob("ld-musl-*.so.1"))


def _platform_asset() -> tuple[str, str]:
    """Return the release asset name and desired filename for this platform."""

    system = platform.system().lower()
    machine = platform.machine().lower()

    if system == "darwin":
        arch = "arm64" if "arm" in machine or "aarch64" in machine else "x64"
        return f"tailwindcss-macos-{arch}", "tailwindcss"

    if system == "linux":
        arch = "arm64" if "aarch64" in machine or "arm" in machine else "x64"
        libc = "-musl" if _uses_musl() else ""
        return f"tailwindcss-linux-{arch}{libc}", "tailwindcss"

    if system == "windows":
        # Tailwind only ships a 64-bit Windows build.
        return "tailwindcss-windows-x64.exe", "tailwindcss.exe"

    raise TailwindCLIError(f"Unsupported platform: {system} {machine}")


def _expected_checksum(version: str, asset_name: str) -> str:
    """Return the SHA-256 the binary must have."""

    configured = os.environ.get("TAILWINDCSS_SHA256", "").strip().lower()
    if configured:
        return configured
    if version == DEFAULT_VERSION and asset_name in CHECKSUMS:
        return CHECKSUMS[asset_name]
    raise TailwindCLIError(
        f"No checksum known for {asset_name} v{version}; set TAILWINDCSS_SHA256 to the "
        "SHA-256 of that binary from the Tailwind release page"
    )


def _verify_checksum(path: Path, expected: str) -> None:
    """Raise when the file is not the binary we expect."""

    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != expected:
        raise TailwindCLIError(f"Checksum mismatch for {path.name}: expected {expected}, got {actual}")


def _binary_path(version: str, filename: str) -> Path:
    binary_dir = CACHE_DIR / version
    binary_dir.mkdir(parents=True, exist_ok=True)
    return binary_dir / filename


def _download_binary(version: str) -> Path:
    asset_name, filename = _platform_asset()
    target_path = _binary_path(version, filename)
    if target_path.exists():
        return target_path

    expected = _expected_checksum(version, asset_name)
    asset_url = (
        f"https://github.com/tailwindlabs/tailwindcss/releases/download/v{version}/{asset_name}"
    )
    temp_path = target_path.with_suffix(target_path.suffix + ".download")

    try:
        if not asset_url.startswith("https://"):
            raise TailwindCLIError(f"Refusing to download from non-HTTPS URL: {asset_url}")
        with urllib.request.urlopen(asset_url) as response, open(temp_path, "wb") as handle:  # nosec B310
            shutil.copyfileobj(response, handle)
    except urllib.error.URLError as exc:  # pragma: no cover - network failure path
        raise TailwindCLIError(
            f"Unable to download Tailwind CLI v{version} from {asset_url}: {exc}"
        ) from exc

    try:
        _verify_checksum(temp_path, expected)
    except TailwindCLIError:
        temp_path.unlink(missing_ok=True)
        raise

    temp_path.chmod(temp_path.stat().st_mode | stat.S_IEXEC)
    temp_path.rename(target_path)
    return target_path


def _ensure_binary(version: str) -> Path:
    _, filename = _platform_asset()
    target_path = _binary_path(version, filename)
    if target_path.exists():
        return target_path

    # Download if not cached yet.
    return _download_binary(version)


def cli() -> None:
    """Entry point used by Poetry to run Tailwind."""

    args = sys.argv[1:]
    version = _requested_version()

    try:
        binary = _ensure_binary(version)
    except TailwindCLIError as exc:
        sys.stderr.write(f"Tailwind CLI error: {exc}\n")
        raise SystemExit(1) from exc

    process = subprocess.run([str(binary), *args], check=False)
    raise SystemExit(process.returncode)


if __name__ == "__main__":  # pragma: no cover - manual execution convenience
    cli()
