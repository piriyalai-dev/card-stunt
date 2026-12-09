#!/usr/bin/env python3
"""Pixel Stand presence/load harness (Phase 6).

จำลองผู้ชม N คน: SSE live + pong + cue ACK และวัด latency p50/p95/p99
ตาม docs/4-developer-playbook/readiness-and-presence.md

ใช้กับ staging/production ได้ (อ่านเท่านั้น + advance ถ้าให้ admin token):
    pip install aiohttp
    python load_presence.py \
      --base-url https://pixel-api-test.pirivoice.com \
      --slug event --event-id 1 --clients 300 \
      --tokens-file tokens.json --advance-token "$ADMIN_TOKEN" \
      --duration 60 --advance-interval 2 --json-out result.json

`tokens.json` = JSON array ของ access tokens ของผู้ชม (คนละ user หรือ token เดียวกันก็ได้;
ตัวเลข identity ใน readiness จะเท่ากับจำนวน token ที่ไม่ซ้ำ).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(p / 100 * len(ordered)) - 1))
    return round(ordered[idx], 3)


def summarize(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "p50": None, "p95": None, "p99": None, "max": None}
    return {
        "n": len(values),
        "p50": pct(values, 50),
        "p95": pct(values, 95),
        "p99": pct(values, 99),
        "max": round(max(values), 3),
        "mean": round(statistics.fmean(values), 3),
    }


@dataclass
class AdvanceTracker:
    """advance ที่ยิงไปแล้ว + client ที่เห็น seq นั้นแล้ว (วัด delivery ต่อคน)."""

    targets: list[tuple[float, int]] = field(default_factory=list)
    seen_by: dict[int, set[int]] = field(default_factory=dict)
    latencies: dict[int, list[float]] = field(default_factory=dict)
    # live frame อาจมาถึง client ก่อน HTTP advance จะ return (ก่อนรู้ seq)
    pending: list[tuple[int, int, float]] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def _record(self, client_id: int, seq: int, at: float, sent_at: float) -> None:
        if client_id in self.seen_by[seq]:
            return
        self.seen_by[seq].add(client_id)
        self.latencies[seq].append(max(0.0, (at - sent_at) * 1000))

    async def add(self, sent_at: float, seq: int) -> None:
        async with self.lock:
            self.targets.append((sent_at, seq))
            self.seen_by.setdefault(seq, set())
            self.latencies.setdefault(seq, [])
            for client_id, obs_seq, at in list(self.pending):
                if obs_seq == seq:
                    self.pending.remove((client_id, obs_seq, at))
                    self._record(client_id, seq, at, sent_at)

    async def observe(self, client_id: int, seq: int, at: float) -> None:
        async with self.lock:
            for sent_at, target in self.targets:
                if target == seq:
                    self._record(client_id, seq, at, sent_at)
                    return
            # ยังไม่รู้ target นี้ — เก็บไว้ reconcile ตอน advance response กลับมา
            if not self.targets or seq > self.targets[-1][1]:
                self.pending.append((client_id, seq, at))

    async def report(self) -> dict:
        async with self.lock:
            per_advance = []
            all_latencies: list[float] = []
            for sent_at, seq in self.targets:
                lat = self.latencies.get(seq, [])
                all_latencies.extend(lat)
                per_advance.append({
                    "live_seq": seq,
                    "delivered": len(self.seen_by.get(seq, set())),
                    "latency_ms": summarize(lat),
                })
            return {
                "advances": len(self.targets),
                "delivery": summarize(all_latencies),
                "per_advance": per_advance,
            }


class Client:
    def __init__(self, idx: int, args, token: str, tracker: AdvanceTracker,
                 stats: "Stats", session: aiohttp.ClientSession, stop: asyncio.Event):
        self.idx = idx
        self.args = args
        self.token = token
        self.tracker = tracker
        self.stats = stats
        self.session = session
        self.sid: str | None = None
        self.ptoken: str | None = None
        self.ack_min_interval_ms = 1000
        self.last_seq = 0
        self.last_ack_at = 0.0
        self.reconnects = 0
        self.stop = stop

    @property
    def headers(self) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.token}"}
        if self.args.host_header:
            headers["Host"] = self.args.host_header
        return headers

    async def run(self) -> None:
        # initial spread: กัน connection burst ทั้งงาน
        delay = (self.idx / max(1, self.args.clients)) * self.args.connect_window
        try:
            await asyncio.wait_for(self.stop.wait(), timeout=delay)
            return
        except asyncio.TimeoutError:
            pass
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                await self._stream_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 — client ตัวเดียวห้ามล้มทั้งงาน
                self.stats.errors.append(f"client {self.idx}: {type(exc).__name__}: {exc}")
            finally:
                self.stats.connected.discard(self.idx)
            if self.stop.is_set():
                return
            if not self.args.reconnect_every:
                return
            self.reconnects += 1
            reconnected_at = time.monotonic()
            self.stats.reconnect_attempts += 1
            # รอตาม backoff เดิมของ client จริง 3–20 วิ (แต่ cap ให้ test จบ)
            await asyncio.sleep(min(5.0, self.args.reconnect_every))
            self.stats.reconnect_latencies.append((time.monotonic() - reconnected_at) * 1000)

    async def _stream_once(self) -> None:
        url = f"{self.args.base_url}/api/v1/viewer/events/{self.args.slug}/live"
        timeout = aiohttp.ClientTimeout(total=None, sock_read=None, connect=15)
        async with self.session.get(url, headers=self.headers, timeout=timeout) as resp:
            if resp.status != 200:
                self.stats.sse_rejected[resp.status] = self.stats.sse_rejected.get(resp.status, 0) + 1
                return
            self.stats.connected.add(self.idx)
            self.stats.sse_opens += 1
            buffer = ""
            async for chunk in resp.content.iter_any():
                if self.stop.is_set():
                    return
                buffer += chunk.decode("utf-8", "replace")
                while "\n\n" in buffer:
                    frame, buffer = buffer.split("\n\n", 1)
                    await self._handle_frame(frame)

    async def _handle_frame(self, frame: str) -> None:
        event = None
        data_lines: list[str] = []
        comment = None
        for line in frame.splitlines():
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: "):
                data_lines.append(line[6:])
            elif line.startswith(": "):
                comment = line[2:]
        if comment:
            name, _, raw = comment.partition(" ")
            if name == "hello " or name == "hello":
                await self._on_hello(json.loads(raw))
                return
            if name == "probe":
                await self._on_probe(json.loads(raw))
                return
            if name == "sync":
                await self._on_state(json.loads(raw).get("live") or {}, "sync")
                return
        if event == "snapshot" and data_lines:
            await self._on_state(json.loads("\n".join(data_lines)), "snapshot")
        elif event == "live" and data_lines:
            await self._on_state(json.loads("\n".join(data_lines)), "live")

    async def _on_hello(self, hello: dict) -> None:
        self.sid = hello.get("sid")
        self.ptoken = hello.get("ptoken")
        self.ack_min_interval_ms = max(250, int(hello.get("ack_min_interval_ms") or 1000))
        self.stats.hello += 1

    async def _on_probe(self, probe: dict) -> None:
        self.sid = probe.get("sid") or self.sid
        self.ptoken = probe.get("ptoken") or self.ptoken
        self.stats.probes += 1
        if probe.get("live"):
            await self._on_state(probe["live"], "probe")
        if self.args.no_pong:
            return
        if not (self.sid and self.ptoken and probe.get("n")):
            return
        body = {
            "sid": self.sid, "ptoken": self.ptoken, "n": probe["n"],
            "visibility": "visible", "mode": "focus", "cache_ok": True,
        }
        started = time.monotonic()
        try:
            async with self.session.post(
                f"{self.args.base_url}/api/v1/viewer/events/{self.args.slug}/presence/pong",
                headers={**self.headers, "Content-Type": "application/json"},
                json=body,
            ) as resp:
                elapsed = (time.monotonic() - started) * 1000
                if resp.status == 204:
                    self.stats.pong_latencies.append(elapsed)
                else:
                    self.stats.pong_failed[resp.status] = self.stats.pong_failed.get(resp.status, 0) + 1
        except Exception as exc:  # noqa: BLE001
            self.stats.errors.append(f"pong {self.idx}: {type(exc).__name__}: {exc}")

    async def _on_state(self, state: dict, kind: str) -> None:
        seq = int(state.get("live_seq") or 0)
        if seq <= 0:
            return
        self.stats.states += 1
        now = time.monotonic()
        if seq > self.last_seq:
            self.last_seq = seq
            await self.tracker.observe(self.idx, seq, now)
        stunt = state.get("current_stunt_id")
        active = bool(state.get("is_active"))
        # ACK coalesce ตาม interval ที่ server บอก — เฉพาะตอนแสดงฉากสด
        if not active or stunt is None or not (self.sid and self.ptoken):
            return
        if (now - self.last_ack_at) * 1000 < self.ack_min_interval_ms:
            return
        self.last_ack_at = now
        body = {
            "sid": self.sid, "ptoken": self.ptoken,
            "received_seq": seq, "applied_seq": seq, "stunt_id": int(stunt),
            "applied": True, "mode": "focus", "cache_ok": True,
        }
        started = time.monotonic()
        try:
            async with self.session.post(
                f"{self.args.base_url}/api/v1/viewer/events/{self.args.slug}/cue-ack",
                headers={**self.headers, "Content-Type": "application/json"},
                json=body,
            ) as resp:
                elapsed = (time.monotonic() - started) * 1000
                if resp.status == 204:
                    self.stats.ack_latencies.append(elapsed)
                elif resp.status == 429:
                    self.stats.ack_throttled += 1
                else:
                    self.stats.ack_failed[resp.status] = self.stats.ack_failed.get(resp.status, 0) + 1
        except Exception as exc:  # noqa: BLE001
            self.stats.errors.append(f"ack {self.idx}: {type(exc).__name__}: {exc}")


@dataclass
class Stats:
    connected: set[int] = field(default_factory=set)
    sse_opens: int = 0
    sse_rejected: dict[int, int] = field(default_factory=dict)
    hello: int = 0
    probes: int = 0
    states: int = 0
    pong_latencies: list[float] = field(default_factory=list)
    pong_failed: dict[int, int] = field(default_factory=dict)
    ack_latencies: list[float] = field(default_factory=list)
    ack_throttled: int = 0
    ack_failed: dict[int, int] = field(default_factory=dict)
    reconnect_attempts: int = 0
    reconnect_latencies: list[float] = field(default_factory=list)
    readiness_latencies: list[float] = field(default_factory=list)
    readiness_failed: int = 0
    errors: list[str] = field(default_factory=list)


async def advance_loop(args, session: aiohttp.ClientSession, tracker: AdvanceTracker,
                       stats: Stats, stop: asyncio.Event) -> None:
    headers = {
        "Authorization": f"Bearer {args.advance_token}",
        "Content-Type": "application/json",
    }
    if args.host_header:
        headers["Host"] = args.host_header
    url = f"{args.base_url}/api/v1/events/{args.event_id}/live/advance"
    while not stop.is_set():
        await asyncio.sleep(args.advance_interval)
        if stop.is_set():
            break
        sent_at = time.monotonic()
        try:
            async with session.post(url, headers=headers, json={"action": "next"}) as resp:
                if resp.status == 200:
                    state = await resp.json()
                    seq = int(state.get("live_seq") or 0)
                    if seq > 0:
                        await tracker.add(sent_at, seq)
                else:
                    stats.errors.append(f"advance HTTP {resp.status}: {(await resp.text())[:120]}")
        except Exception as exc:  # noqa: BLE001
            stats.errors.append(f"advance: {type(exc).__name__}: {exc}")


async def readiness_loop(args, session: aiohttp.ClientSession, stats: Stats,
                         stop: asyncio.Event) -> None:
    headers = {"Authorization": f"Bearer {args.advance_token}"}
    if args.host_header:
        headers["Host"] = args.host_header
    url = f"{args.base_url}/api/v1/events/{args.event_id}/readiness"
    while not stop.is_set():
        started = time.monotonic()
        try:
            async with session.get(url, headers=headers) as resp:
                await resp.read()
                elapsed = (time.monotonic() - started) * 1000
                if resp.status in (200, 304):
                    stats.readiness_latencies.append(elapsed)
                else:
                    stats.readiness_failed += 1
        except Exception:  # noqa: BLE001
            stats.readiness_failed += 1
        try:
            await asyncio.wait_for(stop.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            pass


async def main_async(args) -> int:
    tokens = json.loads(Path(args.tokens_file).read_text())
    if not isinstance(tokens, list) or not tokens:
        print("tokens-file ต้องเป็น JSON array ที่ไม่ว่าง", file=sys.stderr)
        return 2
    if len(tokens) < args.clients:
        print(f"ใช้ token ซ้ำ {args.clients - len(tokens)} connections "
              f"(tokens={len(tokens)}) — identity จะถูกแชร์", file=sys.stderr)

    stats = Stats()
    tracker = AdvanceTracker()
    adv_stop = asyncio.Event()
    client_stop = asyncio.Event()
    connector = aiohttp.TCPConnector(limit=0, enable_cleanup_closed=True)
    timeout = aiohttp.ClientTimeout(total=None, sock_read=None, connect=15)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        clients = [
            Client(i, args, tokens[i % len(tokens)], tracker, stats, session, client_stop)
            for i in range(args.clients)
        ]
        client_tasks = [asyncio.create_task(c.run()) for c in clients]
        warmup_until = time.monotonic() + args.warmup
        while time.monotonic() < warmup_until and len(stats.connected) < args.clients:
            await asyncio.sleep(0.25)
        warmup_connected = len(stats.connected)

        adv_task = asyncio.create_task(advance_loop(args, session, tracker, stats, adv_stop))
        ready_task = asyncio.create_task(readiness_loop(args, session, stats, adv_stop))
        await asyncio.sleep(args.duration)
        adv_stop.set()
        for task in (adv_task, ready_task):
            task.cancel()
        # drain: ให้ client รับ advance รอบสุดท้ายก่อนตัดการเชื่อมต่อ
        await asyncio.sleep(max(1.0, args.drain))
        client_stop.set()
        for task in client_tasks:
            task.cancel()
        await asyncio.gather(*client_tasks, *[adv_task, ready_task], return_exceptions=True)

    advance_report = await tracker.report()
    connected = args.clients
    delivery = advance_report["delivery"]
    delivered = sum(a["delivered"] for a in advance_report["per_advance"])
    expected = connected * max(1, advance_report["advances"])
    result = {
        "target": args.base_url,
        "event_id": args.event_id,
        "clients": args.clients,
        "distinct_tokens": len(set(tokens)),
        "duration_s": args.duration,
        "advance_interval_s": args.advance_interval,
        "warmup_connected": warmup_connected,
        "sse_opens": stats.sse_opens,
        "sse_rejected": stats.sse_rejected,
        "hello": stats.hello,
        "probes": stats.probes,
        "states": stats.states,
        "pong": summarize(stats.pong_latencies),
        "pong_failed": stats.pong_failed,
        "ack": summarize(stats.ack_latencies),
        "ack_throttled_429": stats.ack_throttled,
        "ack_failed": stats.ack_failed,
        "readiness": summarize(stats.readiness_latencies),
        "readiness_failed": stats.readiness_failed,
        "reconnect_attempts": stats.reconnect_attempts,
        "reconnect": summarize(stats.reconnect_latencies),
        "delivery_success_pct": round(100.0 * delivered / expected, 2) if expected else None,
        "advance": advance_report,
        "errors": stats.errors[:20],
        "error_count": len(stats.errors),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--host-header", default="")
    parser.add_argument("--slug", required=True)
    parser.add_argument("--event-id", type=int, required=True)
    parser.add_argument("--clients", type=int, default=300)
    parser.add_argument("--tokens-file", required=True)
    parser.add_argument("--advance-token", required=True)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--advance-interval", type=float, default=2.0)
    parser.add_argument("--connect-window", type=float, default=10.0)
    parser.add_argument("--warmup", type=float, default=15.0)
    parser.add_argument("--drain", type=float, default=3.0)
    parser.add_argument("--reconnect-every", type=float, default=0.0)
    parser.add_argument("--no-pong", action="store_true",
                        help="ไม่ตอบ probe — จำลอง congestion/timeout")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()
    try:
        return asyncio.run(main_async(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
