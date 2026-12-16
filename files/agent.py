"""Run an operator-supplied local probe and deliver one bounded HTTPS report."""

import argparse
import json
import runpy
import sys
from datetime import datetime, timezone
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent


def send(settings: dict, body: bytes) -> None:
    url = urlsplit(settings["url"])
    if url.scheme != "https" or not url.hostname or url.username or url.query or url.fragment:
        raise ValueError("Invalid endpoint")
    if len(body) > 65536:
        raise ValueError("Report too large")
    # A direct connection never forwards credentials on redirects.
    source_ip = settings.get("source_ip")
    conn = HTTPSConnection(url.hostname, url.port, timeout=15,
                           source_address=(source_ip, 0) if source_ip else None)
    try:
        conn.request("POST", url.path, body, {
            "Authorization": "Bearer " + settings["token"],
            "Content-Type": "application/json",
        })
        status = conn.getresponse().status
        if not 200 <= status < 300:
            print(f"push: HTTP {status}", file=sys.stderr)
            raise SystemExit(1)
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Preview without probing or sending")
    args = parser.parse_args()
    try:
        settings = json.loads((ROOT / "settings.json").read_text())
        if args.dry_run:
            print(f"Would probe {settings['host']} and send one HTTPS report")
            return
        probe = runpy.run_path(str(ROOT / "probe.py"))["probe"]
        report = {"host": settings["host"], "revision": settings["revision"],
                  "at": datetime.now(timezone.utc).isoformat(), "facts": probe(settings["plan"])}
        send(settings, json.dumps(report, ensure_ascii=False, allow_nan=False).encode())
    except Exception:
        # Exceptions can contain headers, configuration values or command output.
        sys.exit("Infrastructure probe or delivery failed")


if __name__ == "__main__":
    main()
