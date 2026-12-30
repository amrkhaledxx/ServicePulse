"""Run once before the first Compose startup. Never replace existing secrets."""
from pathlib import Path
import secrets
import os


def ensure(base):
    folder = base / "docker" / ".secrets"
    if folder.is_symlink() or folder.resolve() != folder:
        raise SystemExit("Unexpected secrets path.")
    folder.mkdir(exist_ok=True, mode=0o700)
    paths = [folder / name for name in ("admin_pw", "pulse_pw", "store_pw", "store_jwt")]
    for path in paths:
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_size < 32)):
            raise SystemExit("Invalid secret file. Restore the original from your backup.")
    if any(path.exists() for path in paths) and not all(path.exists() for path in paths):
        raise SystemExit("Incomplete secrets. Restore the missing files before continuing.")
    for path in paths:
        if not path.exists():
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(secrets.token_hex(32))
            if os.name == "posix":
                # Native Linux Compose bind mounts retain source permissions.
                path.chmod(0o444)


if __name__ == "__main__":
    ensure(Path(__file__).resolve().parents[1])
    print("Compose secrets ready.")
