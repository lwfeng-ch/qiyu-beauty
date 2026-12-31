# -*- coding: utf-8 -*-
"""Small sequential performance smoke for the synthetic local demo.

The script intentionally avoids appointment confirmation, publishing, and any
external channel. It creates at most one temporary quote because the endpoint
is a write-backed preview API. Results are written to runtime/performance-smoke.json.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx


BASE = os.getenv("QIYU_PERF_BASE", os.getenv("DEMO_BASE", "http://127.0.0.1:8030")).rstrip("/")
OUT = Path(os.getenv("QIYU_PERF_OUT", "runtime/performance-smoke.json"))
ITERATIONS = max(1, min(int(os.getenv("QIYU_PERF_ITERATIONS", "3")), 10))


def percentile(values: list[float], fraction: float = 0.95) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int((len(ordered) * fraction + 0.999999) - 1)))
    return round(ordered[index], 2)


def login(client: httpx.Client, account: str) -> dict[str, str]:
    response = client.post("/dev/login", json={"account": account, "password": "qiyu-demo"})
    response.raise_for_status()
    return {"Authorization": "Bearer " + response.json()["token"]}


def timed_call(client: httpx.Client, method: str, path: str, *, headers=None, json_body=None) -> dict:
    started = time.perf_counter()
    response = client.request(method, path, headers=headers, json=json_body)
    elapsed_ms = (time.perf_counter() - started) * 1000
    return {"status": response.status_code, "elapsedMs": round(elapsed_ms, 2), "ok": response.is_success}


def measure(name: str, fn, iterations: int) -> dict:
    samples = []
    statuses = []
    errors = []
    for _ in range(iterations):
        try:
            result = fn()
            samples.append(float(result["elapsedMs"]))
            statuses.append(int(result["status"]))
        except Exception as exc:  # smoke output should preserve the failure context
            errors.append(type(exc).__name__ + ": " + str(exc)[:240])
    return {
        "name": name,
        "iterations": len(samples),
        "statusCodes": statuses,
        "avgMs": round(statistics.mean(samples), 2) if samples else None,
        "p95Ms": percentile(samples),
        "maxMs": round(max(samples), 2) if samples else None,
        "errors": errors,
        "ok": bool(samples) and not errors and all(code < 400 for code in statuses),
    }


def main() -> int:
    started_at = datetime.now(timezone.utc).isoformat()
    report = {
        "startedAt": started_at,
        "base": BASE,
        "iterations": ITERATIONS,
        "dataMode": "synthetic",
        "externalWrites": False,
        "measurements": [],
        "notes": [
            "Sequential smoke only. No appointment confirmation or external publishing.",
            "The quotes probe creates a non-confirmed preview quote for the synthetic customer.",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.Client(base_url=BASE, timeout=30, trust_env=False) as client:
            health = client.get("/health")
            health.raise_for_status()
            health_data = health.json()
            report["mode"] = health_data.get("mode")
            report["assistantMode"] = health_data.get("assistant")
            manager = login(client, "DEMO_M1")
            customer = login(client, "DEMO_C1")
            frontdesk = login(client, "DEMO_F1")

            report["measurements"].append(measure(
                "copilot.home", lambda: timed_call(client, "GET", "/copilot/home", headers=manager), ITERATIONS
            ))
            report["measurements"].append(measure(
                "copilot.turn.read_only",
                lambda: timed_call(
                    client, "POST", "/copilot/turn", headers=manager,
                    json_body={"text": "只看昨天两家店的净收。", "requestKey": "perf-" + uuid.uuid4().hex},
                ),
                ITERATIONS,
            ))

            workspace = client.get("/workspace", headers=customer)
            workspace.raise_for_status()
            snapshot = workspace.json()
            options = snapshot.get("options") or {}
            services = options.get("services") or []
            staff = options.get("staff") or []
            if not services or not staff:
                raise RuntimeError("synthetic workspace has no service or staff option")
            service_id = services[0].get("id")
            staff_id = staff[0].get("id")
            target_day = (datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=1)).isoformat()
            slots_body = {
                "service": service_id,
                "day": target_day,
                "earliest": "09:00",
                "latest": "21:00",
                "allowExistingCard": True,
                "budgetFen": None,
            }
            report["measurements"].append(measure(
                "concierge.slots", lambda: timed_call(client, "POST", "/concierge/slots", headers=customer, json_body=slots_body), ITERATIONS
            ))

            slots = client.post("/concierge/slots", headers=customer, json=slots_body)
            slots.raise_for_status()
            available = slots.json().get("slots") or []
            if available:
                slot = available[0]
                quote_body = {
                    "customer": "DEMO_C1",
                    "service": service_id,
                    "staff": slot.get("staff", staff_id),
                    "start": slot["start"],
                    "allowExistingCard": True,
                }
                report["measurements"].append(measure(
                    "quotes.preview", lambda: timed_call(client, "POST", "/quotes", headers=customer, json_body=quote_body), 1
                ))
            else:
                report["measurements"].append({
                    "name": "quotes.preview", "iterations": 0, "statusCodes": [], "avgMs": None,
                    "p95Ms": 0.0, "maxMs": None, "errors": ["no synthetic slot available"], "ok": False,
                })
            report["measurements"].append(measure(
                "growth.attribution", lambda: timed_call(client, "GET", "/growth/attribution", headers=manager), ITERATIONS
            ))
            report["measurements"].append(measure(
                "frontdesk.preview",
                lambda: timed_call(
                    client, "POST", "/frontdesk/preview", headers=frontdesk,
                    json_body={"text": "顾客到了，做眼周护理"},
                ),
                ITERATIONS,
            ))
            report["measurements"].append(measure(
                "reception.sla",
                lambda: timed_call(client, "GET", "/reception/sla", headers=manager), ITERATIONS
            ))
            report["measurements"].append(measure(
                "retention.recall_candidates",
                lambda: timed_call(client, "GET", "/retention/recall-candidates", headers=manager), ITERATIONS
            ))
            report["measurements"].append(measure(
                "channel_policy.check",
                lambda: timed_call(
                    client, "POST", "/channel-policy/check", headers=manager,
                    json_body={"operation": "read", "channel": "mock"},
                ),
                ITERATIONS,
            ))
    except Exception as exc:
        report["fatalError"] = type(exc).__name__ + ": " + str(exc)[:300]
    report["finishedAt"] = datetime.now(timezone.utc).isoformat()
    report["ok"] = not report.get("fatalError") and all(item.get("ok") for item in report["measurements"])
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "out": str(OUT), "measurements": report["measurements"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
