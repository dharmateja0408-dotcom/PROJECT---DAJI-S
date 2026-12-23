"""Private configuration kept outside the checkout."""
import os
import sys
from pathlib import Path


def config_directory() -> Path:
    if os.environ.get("DAJIS_CONFIG_DIR"):
        return Path(os.environ["DAJIS_CONFIG_DIR"]).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/DAJIS"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "DAJIS"


def persist_configuration(checkout: Path, initial: str) -> Path:
    directory = config_directory()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.chmod(0o700)
    target = directory / "local.env"
    local = checkout / ".env"
    if not target.exists():
        content = local.read_bytes() if local.exists() else initial.encode()
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
    target.chmod(0o600)
    if local.exists():
        if local.read_bytes() != target.read_bytes():
            raise RuntimeError("Local and persistent DAJIS configurations differ. Reconcile them securely before starting.")
    elif not local.is_symlink():
        local.symlink_to(target.resolve())
    else:
        raise RuntimeError("The checkout .env is a broken link. Repair it before starting.")
    return target.resolve()
