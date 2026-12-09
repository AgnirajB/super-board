#!/usr/bin/env python3
"""super-board-wave-dispatch.py — unified multi-host wave dispatcher.

Generalizes super-board-codex-wave.sh to dispatch waves across Claude, Codex,
Gemini/Antigravity, or Hybrid per-lane routing (via super-board-hybrid-router.py).
Matches the exact reconciliation JSON contract of workflows/super-board-wave.js:
  { "cards": [{number, finalStatus, lastLane, column, detail, prUrl, priorFindings, lanesRun, routed}],
    "halted": bool }

Usage:
  super-board-wave-dispatch.py --config <cfg.json> --cards '<JSON array or path>'
                               [--tier low|medium|high] [--output <file>]
                               [--quota-exceeded <host>] [--dry-run]

Host adapter overrides for testing or custom wrappers:
  SB_LANE_CMD_CLAUDE / SB_LANE_CMD_CODEX / SB_LANE_CMD_GEMINI / SB_LANE_CMD_OPENCODE
  Each receives JSON payload on stdin and must print STAGE_SCHEMA JSON on stdout.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading

HERE = Path(__file__).resolve().parent
VERIFICATION_READY = HERE / "super-board-verification-ready.py"
HYBRID_ROUTER = HERE / "super-board-hybrid-router.py"

DEFAULT_ADAPTERS = {
    "claude": ["claude", "-p", "--output-format", "json"],
    "codex": ["codex", "exec"],
    "gemini": ["gemini", "-p"],
    "opencode": ["opencode", "run"],
}

STAGE_COLUMNS = {
    "build": "QA",
    "qa": "Review",
    "review": "Done",
}


def load_router():
    spec = importlib.util.spec_from_file_location("hybrid_router", HYBRID_ROUTER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def labels_of(card: dict) -> list[str]:
    out = []
    for item in card.get("labels") or []:
        name = item.get("name") if isinstance(item, dict) else item
        if isinstance(name, str):
            out.append(name.lower())
    return out


def entry_lane(card: dict) -> str:
    status = card.get("status")
    if status == "Review":
        return "review"
    if status == "QA":
        return "qa"
    if card.get("lane") in ("build", "qa", "review"):
        return card["lane"]
    return "qa" if "qa" in labels_of(card) else "build"


def lane_chain(card: dict) -> list[str]:
    start = entry_lane(card)
    order = ["build", "qa", "review"]
    return order[order.index(start):]


def adapter_cmd(host: str, model: str | None) -> list[str]:
    env_key = f"SB_LANE_CMD_{host.upper()}"
    override = os.environ.get(env_key, "").strip()
    if override:
        return shlex.split(override)
    base = list(DEFAULT_ADAPTERS[host])
    if model and host in ("claude", "codex", "gemini"):
        base += ["--model", model] if host != "codex" else ["-m", model]
    return base


def invoke_adapter(host: str, model: str | None, lane: str, card: dict, config_path: Path) -> dict:
    cmd = adapter_cmd(host, model)
    payload = {
        "lane": lane,
        "host": host,
        "model": model,
        "configPath": str(config_path),
        "card": card,
    }
    try:
        proc = subprocess.run(
            cmd,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as err:
        return {
            "status": "failed",
            "column": card.get("status", "unknown"),
            "detail": f"{host} adapter failed to launch: {err}",
        }

    stdout = (proc.stdout or "").strip()
    if stdout:
        try:
            data = json.loads(stdout.splitlines()[-1])
            if isinstance(data, dict) and data.get("status"):
                return {
                    "status": data["status"],
                    "column": data.get("column") or STAGE_COLUMNS.get(lane, card.get("status", "unknown")),
                    "detail": data.get("detail") or f"{lane} finished on {host}",
                    "prUrl": data.get("prUrl"),
                    "priorFindings": data.get("priorFindings"),
                }
        except json.JSONDecodeError:
            pass

    if proc.returncode == 0:
        return {
            "status": "advanced",
            "column": STAGE_COLUMNS.get(lane, "Done"),
            "detail": f"{lane} completed on {host}:{model}",
        }
    return {
        "status": "halted" if proc.returncode in (9, 10, 79) else "failed",
        "column": card.get("status", "unknown"),
        "detail": (proc.stderr or stdout or f"{host} exited {proc.returncode}").strip()[:240],
    }


def validate_cards(cards: list) -> None:
    if not isinstance(cards, list):
        raise ValueError("cards must be a JSON array")
    seen = set()
    for card in cards:
        if (
            not isinstance(card, dict)
            or type(card.get("number")) is not int
            or card["number"] < 1
            or card.get("status") not in ("Ready", "QA", "Review")
        ):
            raise ValueError("each card needs positive int number and Ready/QA/Review status")
        if card["number"] in seen:
            raise ValueError(f"duplicate card number: {card['number']}")
        seen.add(card["number"])


def emit(obj: dict, output_path: Path | None) -> None:
    text = json.dumps(obj, indent=1)
    if output_path:
        output_path.write_text(text + "\n", encoding="utf-8")
    print(text)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Dispatch one hybrid multi-host super-board wave.")
    ap.add_argument("--config", required=True)
    ap.add_argument("--cards", required=True, help="JSON array string or path to JSON file")
    ap.add_argument("--tier", choices=["low", "medium", "high"])
    ap.add_argument("--output")
    ap.add_argument("--quota-exceeded", dest="quota_exceeded")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    config_path = Path(args.config).resolve()
    output_path = Path(args.output).resolve() if args.output else None
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    raw_cards = args.cards.strip()
    cards = json.loads(raw_cards if raw_cards.startswith("[") else Path(raw_cards).read_text(encoding="utf-8"))
    validate_cards(cards)

    # Gate 1: project verification_commands must be valid before any dispatch
    if subprocess.run([sys.executable, str(VERIFICATION_READY), "--config", str(config_path)], capture_output=True).returncode:
        emit(
            {
                "cards": [
                    {
                        "number": c["number"],
                        "finalStatus": "halted",
                        "lastLane": "none",
                        "column": c["status"],
                        "detail": "verification-readiness: repair verify_commands and restart explicitly",
                        "prUrl": None,
                        "priorFindings": None,
                        "lanesRun": "none:halted",
                        "routed": [],
                    }
                    for c in cards
                ],
                "halted": True,
            },
            output_path,
        )
        return 9

    router = load_router()
    halted = threading.Event()
    max_workers = cfg.get("max_workers") or max(1, min(16, (os.cpu_count() or 2) - 2))

    def process_card(card: dict) -> dict:
        chain = lane_chain(card)
        complexity = card.get("complexity") if card.get("complexity") in ("low", "medium", "high") else "medium"
        history = []
        routed = []
        pr_url = None
        prior_findings = None

        for lane in chain:
            if halted.is_set():
                history.append({
                    "lane": lane,
                    "status": "halted",
                    "column": card["status"],
                    "detail": "wave halted by another lane",
                })
                break

            route = router.route_lane(cfg, lane, complexity=complexity, tier=args.tier, quota_exceeded=args.quota_exceeded)
            routed.append({"lane": lane, "host": route["host"], "model": route["model"], "fallback": route["fallback_used"]})

            if route.get("halted"):
                halted.set()
                history.append({
                    "lane": lane,
                    "status": "halted",
                    "column": card["status"],
                    "detail": route["reason"],
                })
                break

            if args.dry_run:
                history.append({
                    "lane": lane,
                    "status": "planned",
                    "column": STAGE_COLUMNS.get(lane, card["status"]),
                    "detail": f"dry-run: {route['host']}:{route['model']}",
                })
                continue

            res = invoke_adapter(route["host"], route["model"], lane, card, config_path)
            if res.get("prUrl"):
                pr_url = res["prUrl"]
            if res.get("priorFindings") is not None:
                prior_findings = res["priorFindings"]
            history.append({"lane": lane, **res})
            if res["status"] == "halted":
                halted.set()
                break
            if res["status"] != "advanced":
                break

        last = history[-1] if history else {"lane": "none", "status": "failed", "column": card["status"], "detail": "no lane ran"}
        return {
            "number": card["number"],
            "finalStatus": last["status"],
            "lastLane": last["lane"],
            "column": last["column"],
            "detail": last["detail"],
            "prUrl": pr_url,
            "priorFindings": prior_findings,
            "lanesRun": " → ".join(f"{h['lane']}:{h['status']}" for h in history) or "none",
            "routed": routed,
        }

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(cards) or 1))) as pool:
        summaries = list(pool.map(process_card, cards))

    result = {"cards": summaries, "halted": halted.is_set()}
    emit(result, output_path)
    return 11 if halted.is_set() else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
