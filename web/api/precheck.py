"""Live mode: run the same agent package on one bundled synthetic file.

GET  /api/precheck              -> {"live": bool}  (is live mode configured?)
POST /api/precheck {"file_id"}  -> the RunResult JSON, same shape as the replay files

Only file IDs from web/samples.json are accepted; nothing is uploaded. Rate limits
(Upstash Redis REST, fixed windows) fail closed: without Redis or an API key, live
mode is off and the page stays on Replay.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "_vendor"
sys.path.insert(0, str(VENDOR))

# "live": false marks replay-only files, whose scans are not bundled with the function
SAMPLES = {s["file_id"] for s in json.loads((HERE.parent / "samples.json").read_text(encoding="utf-8"))
           if s.get("live", True)}
MODEL = "claude-haiku-5-5"
PER_IP_LIMIT = 3
PER_IP_WINDOW_S = 600
DAY_S = 86_400
MAX_BODY = 1_024


def _redis() -> tuple[str, str] | None:
    url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    return (url.rstrip("/"), token) if url and token else None


def _daily_cap() -> int:
    try:
        return max(0, int(os.environ.get("LIVE_DAILY_CAP", "0")))
    except ValueError:
        return 0


def live_enabled() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and _redis() is not None and _daily_cap() > 0


def _count(key: str, ttl_s: int) -> int:
    """INCR a fixed-window counter and set its expiry on first use; returns the new count."""
    url, token = _redis()  # type: ignore[misc]
    body = json.dumps([["INCR", key], ["EXPIRE", key, str(ttl_s), "NX"]]).encode()
    req = urllib.request.Request(f"{url}/pipeline", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return int(json.loads(resp.read())[0]["result"])


def check_limits(ip: str) -> str | None:
    """None if this run may go ahead, else the reason it may not."""
    now = int(time.time())
    if _count(f"precheck:ip:{ip}:{now // PER_IP_WINDOW_S}", PER_IP_WINDOW_S) > PER_IP_LIMIT:
        return f"Live runs are limited to {PER_IP_LIMIT} per {PER_IP_WINDOW_S // 60} minutes per visitor."
    if _count(f"precheck:day:{now // DAY_S}", DAY_S) > _daily_cap():
        return "Today's live-run budget for the demo is used up."
    return None


def run(file_id: str) -> dict:
    import anthropic

    from agent.orchestrator import run_file_async

    async def go() -> dict:
        client = anthropic.AsyncAnthropic(timeout=50, max_retries=1)
        try:
            result = await run_file_async(file_id, MODEL, client=client, data_dir=VENDOR / "data" / "files",
                                          runs_dir=Path("/tmp/runs"))
        finally:
            await client.close()
        out = result.model_dump(mode="json")
        out.pop("log_path", None)
        return out

    return asyncio.run(go())


class handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._send(200, {"live": live_enabled()})

    def do_POST(self) -> None:
        if not live_enabled():
            return self._send(503, {"error": "Live mode is off; showing the saved run instead."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError
            file_id = json.loads(self.rfile.read(length) or b"{}").get("file_id")
        except (ValueError, AttributeError):
            return self._send(400, {"error": "Bad request."})
        if file_id not in SAMPLES:
            return self._send(400, {"error": "Only the bundled sample files can be run."})

        ip = (self.headers.get("x-forwarded-for") or "unknown").split(",")[0].strip()
        try:
            refused = check_limits(ip)
        except Exception:  # Redis unreachable: fail closed
            return self._send(503, {"error": "Live mode is unavailable right now; showing the saved run instead."})
        if refused:
            return self._send(429, {"error": refused})

        try:
            return self._send(200, run(file_id))
        except Exception as exc:  # never a blank page: the UI falls back to Replay
            print(f"live run failed for {file_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return self._send(502, {"error": "The live run failed; showing the saved run instead."})
