#!/usr/bin/env python3
"""Read every outside channel as a visitor and report where each hub in hubs.yaml is listed.

Read-only. Writes status/channels.json (state) and status/CHANNELS.md (report).
Exit 1 when a listing seen on an earlier run is gone, or a hub's MCP endpoint does not answer.
A channel that cannot be read is "unknown", never "missing".
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
OWNER = "aihlp"
RAW = "https://raw.githubusercontent.com"
http = requests.Session()
http.headers["User-Agent"] = "hub-channel-report"


def page(url: str) -> bool | None:
    code = http.get(url, timeout=30).status_code
    return True if code == 200 else False if code in (404, 410) else None


def in_text(url: str, needle: str) -> bool | None:
    r = http.get(url, timeout=60)
    return needle in r.text if r.status_code == 200 else None


def registry(hub: str, domain: str) -> bool | None:
    name = f"io.github.{OWNER}/{hub}"
    r = http.get("https://registry.modelcontextprotocol.io/v0/servers",
                 params={"search": name, "version": "latest", "limit": 100}, timeout=30)
    if r.status_code != 200:
        return None
    return any(s["server"]["name"] == name for s in r.json().get("servers") or [])


def answers(hub: str, domain: str) -> bool | None:
    r = http.post(f"https://api.{domain}/@/mcp", timeout=30,
                  headers={"Accept": "application/json, text/event-stream"},
                  json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    return r.status_code == 200 and '"order.create"' in r.text


CHANNELS = {
    "MCP endpoint answers": answers,
    "MCP Registry": registry,
    "Glama": lambda h, d: page(f"https://glama.ai/mcp/connectors/io.github.{OWNER}/{h}"),
    "GitHub": lambda h, d: page(f"https://github.com/{OWNER}/{h}"),
    "Hugging Face": lambda h, d: page(f"https://huggingface.co/spaces/vlruso/{h}-agents"),
    "TensorBlock": lambda h, d: in_text(f"{RAW}/TensorBlock/awesome-mcp-servers/main/docs/search.md", f"github.com/{OWNER}/{h})"),
    "punkpeye remote MCP": lambda h, d: in_text(f"{RAW}/punkpeye/awesome-remote-mcp-servers/main/README.md", f"api.{d}/"),
    "pab1it0 awesome-a2a": lambda h, d: in_text(f"{RAW}/pab1it0/awesome-a2a/main/README.md", d),
    "ai-boost awesome-a2a": lambda h, d: in_text(f"{RAW}/ai-boost/awesome-a2a/main/README.md", d),
}
WORD = {True: "listed", False: "missing", None: "unknown"}


def main() -> int:
    domains = [h["domain"] for h in yaml.safe_load((ROOT / "hubs.yaml").read_text(encoding="utf-8"))["hubs"]]
    path = ROOT / "status" / "channels.json"
    path.parent.mkdir(exist_ok=True)
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    alarms, rows = [], []
    for channel, check in CHANNELS.items():
        cells = []
        for domain in domains:
            try:
                seen = check(domain.split(".")[0], domain)
            except requests.RequestException:
                seen = None
            entry = state.setdefault(domain, {}).setdefault(channel, {})
            if seen:
                entry.setdefault("first_seen", now)
                entry["last_seen"] = now
            elif seen is False and (entry.get("first_seen") or check is answers):
                alarms.append(f"{domain}: {channel} is gone (last seen {entry.get('last_seen', 'never')})")
            entry["state"] = WORD[seen]
            cells.append(WORD[seen])
        rows.append(f"| {channel} | " + " | ".join(cells) + " |")
    report = "\n".join([f"# Where the hubs are listed, {now}", "", "| Channel | " + " | ".join(domains) + " |",
                        "|---|" + "---|" * len(domains), *rows, "", *(f"- ALARM {a}" for a in alarms)]) + "\n"
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    (path.parent / "CHANNELS.md").write_text(report, encoding="utf-8")
    print(report)
    return 1 if alarms else 0


if __name__ == "__main__":
    sys.exit(main())
