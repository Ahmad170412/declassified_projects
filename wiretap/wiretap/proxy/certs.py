"""macOS certificate authority helpers for HTTPS interception."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

CA_BASENAME = "mitmproxy"


class CertError(RuntimeError):
    pass


def ca_cert_path(confdir: Path) -> Path:
    return Path(confdir).expanduser() / f"{CA_BASENAME}-ca-cert.pem"


def ensure_ca(confdir: Path) -> Path:
    """Create the mitmproxy CA in confdir if it does not exist, return cert path."""
    confdir = Path(confdir).expanduser()
    cert_path = ca_cert_path(confdir)
    if cert_path.exists():
        return cert_path
    try:
        from mitmproxy.certs import CertStore

        confdir.mkdir(parents=True, exist_ok=True)
        CertStore.from_store(path=confdir, basename=CA_BASENAME, key_size=2048)
    except Exception as exc:
        raise CertError(
            f"could not generate proxy CA: {type(exc).__name__}: {exc}"
        ) from exc
    if not cert_path.exists():
        raise CertError(f"proxy CA was not created at {cert_path}")
    return cert_path


def is_ca_trusted(cert_path: Path) -> bool:
    """Return True if macOS trusts this CA for SSL."""
    if sys.platform != "darwin":
        return False
    try:
        result = subprocess.run(
            [
                "security",
                "verify-cert",
                "-c",
                str(cert_path),
                "-p",
                "ssl",
                "-l",
                "-L",
                "-q",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def setup_ca(confdir: Path) -> tuple[Path, bool, bool]:
    """Generate the CA and add it to the user's trust settings.

    Returns (cert_path, newly_trusted, already_trusted).
    """
    cert_path = ensure_ca(confdir)
    if is_ca_trusted(cert_path):
        return cert_path, False, True
    if sys.platform != "darwin":
        raise CertError("automatic trust installation is only supported on macOS")

    keychain = Path.home() / "Library" / "Keychains" / "login.keychain-db"
    command = [
        "security",
        "add-trusted-cert",
        "-r",
        "trustRoot",
        "-p",
        "ssl",
        "-k",
        str(keychain),
        str(cert_path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except FileNotFoundError as exc:
        raise CertError("macOS 'security' tool was not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise CertError("timed out waiting for macOS to trust the proxy CA") from exc
    except OSError as exc:
        raise CertError(f"could not run 'security': {exc}") from exc

    if result.returncode != 0:
        stderr = (result.stderr or result.stdout or "").strip()
        raise CertError(
            "could not add the proxy CA to your keychain trust settings"
            + (f": {stderr}" if stderr else "")
            + f"\nYou can trust it manually in Keychain Access: {cert_path}"
        )
    return cert_path, True, False
