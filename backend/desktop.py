"""Local Windows notifications. Run python -m backend.desktop for a preview."""
import logging
import os
from pathlib import Path
import queue
import subprocess
import threading

log = logging.getLogger("uvicorn.error")
_pending = queue.Queue(maxsize=32)
_lock = threading.Lock()
_worker = None

# The program text is fixed. Titles and messages are data, never executable input.
_BALLOON = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$icon = New-Object System.Windows.Forms.NotifyIcon
try {
    $icon.Icon = [System.Drawing.SystemIcons]::Information
    $icon.Text = 'ServicePulse'
    $icon.Visible = $true
    $severity = [System.Windows.Forms.ToolTipIcon]::Info
    if ($env:SP_LEVEL -eq 'DOWN') { $severity = [System.Windows.Forms.ToolTipIcon]::Error }
    if ($env:SP_LEVEL -eq 'SLOW') { $severity = [System.Windows.Forms.ToolTipIcon]::Warning }
    $icon.ShowBalloonTip(5000, $env:SP_HEADING, $env:SP_MESSAGE, $severity)
    for ($i=0; $i -lt 60; $i++) {
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 100
    }
} finally {
    $icon.Visible = $false
    $icon.Dispose()
}
"""


def enabled():
    return os.name == "nt" and os.getenv("SERVICEPULSE_DESKTOP", "1") != "0"


def show(level, title, message):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = {key: os.environ[key] for key in
           ("SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE", "APPDATA",
            "LOCALAPPDATA", "ProgramFiles", "ProgramData", "PATH", "COMSPEC")
           if key in os.environ}
    env.update(SP_HEADING=title[:60], SP_MESSAGE=message[:230], SP_LEVEL=level)
    subprocess.run(
        [str(exe), "-NoProfile", "-NonInteractive", "-STA", "-Command", _BALLOON],
        env=env, cwd=exe.parent, timeout=18, check=True,
        stdin=subprocess.DEVNULL, capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def _deliver():
    while True:
        item = _pending.get()
        try:
            show(*item)
        except Exception as exc:
            log.warning("Desktop alert unavailable (%s). See /monitor/alerts.", type(exc).__name__)
        finally:
            _pending.task_done()


def publish(events):
    """Call only after the database transaction commits."""
    global _worker
    for kind, name, message in events:
        log.warning("ALERT | %s | %s | %s", name, kind, message)
        if not enabled():
            continue
        try:
            with _lock:
                if _worker is None or not _worker.is_alive():
                    _worker = threading.Thread(target=_deliver, name="local-alerts", daemon=True)
                    _worker.start()
            _pending.put_nowait((kind, f"ServicePulse | {name}", message))
        except (queue.Full, RuntimeError):
            log.warning("Desktop delivery skipped. See /monitor/alerts.")


if __name__ == "__main__":
    if not enabled():
        raise SystemExit("Windows desktop notifications are disabled or unavailable.")
    print("Sending a local preview. No incident will be created.")
    try:
        show("TEST", "ServicePulse | Test", "Desktop notifications are working.")
    except Exception as exc:
        raise SystemExit(f"Desktop preview failed ({type(exc).__name__}).") from exc
    print("Preview sent to Windows. Notification settings control visibility.")
