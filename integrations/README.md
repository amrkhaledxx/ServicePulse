# Nexus AI heartbeat on Windows

This optional integration records whether the Qt event loop responds. It does not inspect chats, microphone input, model output or documents. It writes one Unix timestamp in milliseconds every three seconds. No new port is required.

The Step 23 installer prepares the following layout automatically. For a manual integration, put the Windows application and ServicePulse in sibling directories named `Nexus AI Project` and `ServicePulse`. Copy `integrations/nexus_heartbeat.py` into the Nexus directory as `servicepulse_heartbeat.py`. Back up the original main.py and place this inside the primary launch function immediately before its final `return app.exec()`.

```python
    # ServicePulse UI heartbeat (optional)
    try:
        from servicepulse_heartbeat import attach
        pulse_timer = attach(app)
    except Exception:
        pulse_timer = None
```

From the ServicePulse root, enable the local integration. The marker and signal are excluded from Git. This assumes the existing Docker stack is already running.

```powershell
New-Item -ItemType Directory -Force -Path .\runtime\nexus | Out-Null
Set-Content -Path .\runtime\nexus\enabled -Value 1 -Encoding ascii
docker compose up -d --build --no-deps --wait api
```

Restart Nexus normally. The API reads the signal through a read-only directory mount every 10 seconds. A fresh timestamp means UP. Closing writes zero. A missing signal or a timestamp older than 15 seconds means DOWN. After a crash, detection can take about 25 seconds. Keeping the window open while stopping a language model does not necessarily trigger an outage. HTTP latency is intentionally empty for this target.

The local Windows API also registers this optional target on startup when enabled. Run the Windows API and Compose stack separately if you only need one history.

To disconnect, close Nexus, rename `runtime/nexus/enabled` to `disabled`, and restart the API container. The heartbeat publisher checks for the marker before writing. Existing history stays in PostgreSQL. To remove the hook entirely, restore your original launch code after reviewing any newer edits.
