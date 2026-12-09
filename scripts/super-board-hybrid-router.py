#!/usr/bin/env python3
"""super-board-hybrid-router.py — resolve {host, model} for a lane across hybrid hosts.

Deterministic, stdlib-only router used by hybrid/multi-host wave dispatchers.
Reads `hybrid_routing` and `models` from a super-board config JSON and returns
the target `{host, model, fallback_used, reason}` for a given lane, card
complexity, and run tier.

Usage:
    super-board-hybrid-router.py --config <cfg.json> --lane <preflight|classify|build|qa|review>
                                 [--complexity low|medium|high] [--tier low|medium|high]
                                 [--quota-exceeded <host>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

VALID_HOSTS = ("claude", "codex", "gemini", "opencode")
VALID_LANES = ("preflight", "classify", "build", "qa", "review")
VALID_LEVELS = ("low", "medium", "high")

DEFAULT_MODELS = {
    "claude": {
        "low": {"low": "haiku", "medium": "sonnet", "high": "opus"},
        "medium": {"low": "sonnet", "medium": "opus", "high": "opus"},
        "high": {"low": "opus", "medium": "opus", "high": "opus"},
    },
    "codex": {
        "low": {"low": "gpt-6-luna", "medium": "gpt-6.1-sol", "high": "gpt-6.1-sol"},
        "medium": {"low": "gpt-6.1-sol", "medium": "gpt-6.1-sol", "high": "gpt-6-astra"},
        "high": {"low": "gpt-6-astra", "medium": "gpt-6-astra", "high": "gpt-6-astra"},
    },
    "gemini": {
        "low": {"low": "gemini-flash", "medium": "gemini-flash", "high": "gemini-pro"},
        "medium": {"low": "gemini-flash", "medium": "gemini-pro", "high": "gemini-pro"},
        "high": {"low": "gemini-pro", "medium": "gemini-pro", "high": "gemini-pro"},
    },
    "opencode": {
        "low": {"low": "default", "medium": "default", "high": "default"},
        "medium": {"low": "default", "medium": "default", "high": "default"},
        "high": {"low": "default", "medium": "default", "high": "default"},
    },
}


def resolve_model(cfg: dict, host: str, tier: str, complexity: str) -> str:
    models_cfg = (cfg.get("models") or {}).get(host)
    if isinstance(models_cfg, dict):
        # Support either flat {low, medium, high} or nested {tier: {complexity: model}}
        tier_entry = models_cfg.get(tier)
        if isinstance(tier_entry, dict) and isinstance(tier_entry.get(complexity), str):
            return tier_entry[complexity]
        if isinstance(models_cfg.get(complexity), str):
            return models_cfg[complexity]
    return DEFAULT_MODELS[host][tier][complexity]


def route_lane(
    cfg: dict,
    lane: str,
    complexity: str = "medium",
    tier: str | None = None,
    quota_exceeded: str | None = None,
) -> dict:
    if lane not in VALID_LANES:
        raise ValueError(f"invalid lane: {lane}")
    if complexity not in VALID_LEVELS:
        raise ValueError(f"invalid complexity: {complexity}")

    active_tier = tier or cfg.get("model_tier") or "medium"
    if active_tier not in VALID_LEVELS:
        raise ValueError(f"invalid tier: {active_tier}")

    routing = cfg.get("hybrid_routing") or {}
    lane_cfg = (routing.get("lanes") or {}).get(lane) or {}
    cfg_host = cfg.get("host")
    default_host = routing.get("default_host") or (cfg_host if cfg_host in VALID_HOSTS else "claude")
    fallback_host = routing.get("fallback_host")

    host = lane_cfg.get("host") or default_host
    if host not in VALID_HOSTS:
        raise ValueError(f"invalid host for lane {lane}: {host}")

    fallback_used = False
    reason = "configured"
    if quota_exceeded and host == quota_exceeded:
        if fallback_host and fallback_host in VALID_HOSTS and fallback_host != quota_exceeded:
            host = fallback_host
            fallback_used = True
            reason = f"quota-fallback from {quota_exceeded} to {fallback_host}"
        else:
            return {
                "lane": lane,
                "host": host,
                "model": None,
                "fallback_used": False,
                "halted": True,
                "reason": f"quota exceeded on {quota_exceeded} with no alternate fallback_host",
            }

    pinned_model = None if fallback_used else lane_cfg.get("model")
    lane_tier = lane_cfg.get("tier") or active_tier
    if lane_tier not in VALID_LEVELS:
        raise ValueError(f"invalid lane tier for {lane}: {lane_tier}")

    if pinned_model:
        model = pinned_model
    elif lane in ("preflight", "classify") and not lane_cfg.get("tier"):
        # Cheap router default unless overridden
        model = resolve_model(cfg, host, "low", "low")
    else:
        model = resolve_model(cfg, host, lane_tier, complexity)

    return {
        "lane": lane,
        "host": host,
        "model": model,
        "fallback_used": fallback_used,
        "halted": False,
        "reason": reason,
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Resolve hybrid host + model for a super-board lane.")
    ap.add_argument("--config", required=True)
    ap.add_argument("--lane", required=True, choices=VALID_LANES)
    ap.add_argument("--complexity", default="medium", choices=VALID_LEVELS)
    ap.add_argument("--tier", choices=VALID_LEVELS)
    ap.add_argument("--quota-exceeded", dest="quota_exceeded")
    args = ap.parse_args(argv)

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    res = route_lane(cfg, args.lane, args.complexity, args.tier, args.quota_exceeded)
    print(json.dumps(res, indent=1))
    return 11 if res.get("halted") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
