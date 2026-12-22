#!/usr/bin/env python3
"""Check outbound link health and save text copies of qualifying secondary pages.

Design principles:
- Honest identification: requires an explicit --user-agent string.
- Polite pacing: one worker per host, waiting --delay seconds (default 1.5s)
  between requests to the same host.
- Conservative lower bound: WAF blocks (403, etc.) and empty JS shells are
  recorded as `blocked` / unreadable, never bypassed.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DomainClassifier, normalize_url, read_csv_rows, split_pipe, url_host  # noqa: E402

SOFT_404_RE = re.compile(
    r"page (?:not|cannot be) found|404 not found|page you (?:are|were) looking for",
    re.I,
)


def html_to_text(raw: bytes) -> str:
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fetch_one(
    url: str,
    ua: str,
    ctx: ssl.SSLContext,
    classifier: DomainClassifier,
    pages_dir: Path,
    timeout: int,
) -> dict:
    scheme = (urlparse((url or "").strip()).scheme or "").lower()
    if scheme not in ("http", "https"):
        return {"status": None, "verdict": "skipped_scheme"}
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": ua,
                "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.5",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read(3_000_000)
            ctype = resp.headers.get("Content-Type", "")
            rec = {
                "status": resp.status,
                "final": resp.geturl(),
                "ctype": ctype,
                "verdict": "ok",
            }
            tier, credited = classifier.classify(url)
            if credited:
                digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
                if "html" in ctype.lower():
                    fn = f"{digest}.txt"
                    (pages_dir / fn).write_text(
                        url + "\n" + html_to_text(body)[:60000], encoding="utf-8"
                    )
                    rec["page"] = fn
                elif "pdf" in ctype.lower():
                    fn = f"{digest}.pdf"
                    (pages_dir / fn).write_bytes(body)
                    rec["page"] = fn
            if "html" in ctype.lower() and SOFT_404_RE.search(html_to_text(body[:200000])[:3000]):
                rec["verdict"] = "soft404"
            return rec
    except urllib.error.HTTPError as exc:
        return {
            "status": exc.code,
            "verdict": "broken" if exc.code in (404, 410) else "blocked",
        }
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        is_dns = any(k in msg for k in ("getaddrinfo", "Name or service", "No address"))
        return {
            "status": None,
            "error": f"{type(exc).__name__}: {msg[:120]}",
            "verdict": "broken" if is_dns else "error",
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Check cited URLs and save qualifying pages locally.")
    ap.add_argument("--responses", required=True, type=Path)
    ap.add_argument("--taxonomy", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument(
        "--user-agent",
        required=True,
        help="Honest User-Agent identifying your project and contact email.",
    )
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between requests per host.")
    ap.add_argument("--workers", type=int, default=6, help="Concurrent hosts (one request/host).")
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument(
        "--skip-hosts",
        default="sso.agc.gov.sg,elitigation.sg",
        help="Comma-separated hosts to skip (e.g. portals that block automated checks).",
    )
    args = ap.parse_args()

    if len(args.user_agent.strip()) < 10:
        print("[ERROR] Please provide an honest, descriptive --user-agent string.")
        return 1
    if args.delay < 1.0:
        print("[WARN] --delay < 1.0s may burden public websites; consider >= 1.5s.")

    classifier = DomainClassifier.from_csv(args.taxonomy)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = args.out_dir / "pages"
    pages_dir.mkdir(exist_ok=True)
    out_json = args.out_dir / "linkcheck.json"

    results: dict[str, dict] = json.loads(out_json.read_text("utf-8")) if out_json.exists() else {}
    skip_hosts = {h.strip().lower().removeprefix("www.") for h in args.skip_hosts.split(",") if h.strip()}

    url_map: dict[str, str] = {}
    for r in read_csv_rows(args.responses):
        for raw_u in split_pipe(r.get("source_urls_pipe", "")) + split_pipe(r.get("inline_urls_pipe", "")):
            nu = normalize_url(raw_u)
            if nu and nu not in url_map:
                url_map[nu] = raw_u.strip()

    by_host: dict[str, list[str]] = defaultdict(list)
    skipped = 0
    for nu, raw_u in url_map.items():
        if nu in results:
            continue
        if (urlparse(raw_u).scheme or "").lower() not in ("http", "https"):
            results[nu] = {"status": None, "verdict": "skipped_scheme"}
            skipped += 1
            continue
        h = url_host(raw_u)
        if not h or h in skip_hosts or any(h.endswith("." + sh) for sh in skip_hosts):
            skipped += 1
            continue
        by_host[h].append(nu)

    print(
        f"Unique URLs: {len(url_map)} | already cached: {len(results)} | "
        f"skipped hosts: {skipped} | to check: {sum(len(v) for v in by_host.values())} across {len(by_host)} hosts"
    )

    ctx = ssl.create_default_context()
    lock = threading.Lock()

    def run_host(host_name: str) -> None:
        for nu in by_host[host_name]:
            rec = fetch_one(url_map[nu], args.user_agent, ctx, classifier, pages_dir, args.timeout)
            with lock:
                results[nu] = rec
            time.sleep(args.delay)

    if by_host:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            list(ex.map(run_host, list(by_host)))

    out_json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    counts = Counter(v.get("verdict", "unknown") for v in results.values())
    print(f"Saved {out_json} | verdicts: {dict(counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
