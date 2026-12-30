"""Single-worker fan-out of committed check events for the local dashboard."""
import asyncio
from contextlib import suppress
from threading import Lock
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
_subscribers = {}
_lock = Lock()


def _offer(queue, data):
    # The browser reads the complete snapshot on notification. Keep just the
    # latest event per waiting client instead of accumulating a slow backlog.
    if queue.full():
        queue.get_nowait()
    queue.put_nowait(data)


def publish(result):
    """Called from either a scheduler thread or a manual-check worker."""
    data = {
        "type": "check",
        "service": result["service"],
        "check_id": result["check_id"],
        "status": result["status"],
        "checked_at": result["checked_at"],
    }
    with _lock:
        listeners = list(_subscribers.items())
    for queue, loop in listeners:
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(_offer, queue, data)


def same_site(ws):
    try:
        origin = urlsplit(ws.headers.get("origin", ""))
        expected = "https" if ws.url.scheme == "wss" else "http"
        return (origin.scheme == expected
                and origin.hostname in {"localhost", "127.0.0.1", "::1"}
                and origin.netloc.lower() == ws.headers.get("host", "").lower())
    except ValueError:
        return False


async def _send(ws, queue):
    while True:
        try:
            data = await asyncio.wait_for(queue.get(), timeout=15)
        except TimeoutError:
            data = {"type": "heartbeat"}
        await asyncio.wait_for(ws.send_json(data), timeout=8)


@router.websocket("/ws/live")
async def live(ws: WebSocket):
    if not same_site(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    queue = asyncio.Queue(maxsize=1)
    with _lock:
        _subscribers[queue] = asyncio.get_running_loop()
    tasks = []
    try:
        await ws.send_json({"type": "ready"})
        # This socket is read-only. Nothing sent by a client initiates a check.
        tasks = [asyncio.create_task(_send(ws, queue)), asyncio.create_task(ws.receive())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            if task.result().get("type") == "websocket.receive":
                await ws.close(code=1008)
    except (WebSocketDisconnect, TimeoutError, OSError, RuntimeError):
        pass
    finally:
        with _lock:
            _subscribers.pop(queue, None)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
