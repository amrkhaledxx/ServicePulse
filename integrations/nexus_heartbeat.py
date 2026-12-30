"""Qt event-loop heartbeat. Copy this module next to the Nexus main.py."""
import os
from pathlib import Path
import tempfile
import time


def attach(app, folder=None):
    from PySide6.QtCore import QTimer

    if folder is None:
        folder = Path(__file__).resolve().parents[1] / "ServicePulse" / "runtime" / "nexus"
    folder = Path(folder)
    if folder.is_symlink() or not (folder / "enabled").is_file():
        return None
    destination = folder / "heartbeat"

    def write(value):
        # Keep the previous sample if the shared mount is momentarily busy.
        temp = None
        try:
            if not (folder / "enabled").is_file():
                return
            with tempfile.NamedTemporaryFile(dir=folder, delete=False, prefix="beat-") as f:
                temp = Path(f.name)
                f.write(str(value).encode("ascii"))
            if os.name == "posix":
                temp.chmod(0o644)
            os.replace(temp, destination)
        except OSError:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    timer = QTimer(app)
    timer.setInterval(3000)
    timer.timeout.connect(lambda: write(time.time_ns() // 1_000_000))

    def stop():
        timer.stop()
        write(0)

    app.aboutToQuit.connect(stop)
    timer.start()
    QTimer.singleShot(0, lambda: write(time.time_ns() // 1_000_000) if timer.isActive() else None)
    return timer
