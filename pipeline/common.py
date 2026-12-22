"""Shared pure-stdlib helpers for the DA2J Bench CSV pipeline.

No third-party packages are required. CSV readers use `utf-8-sig` so files
exported from Excel or Google Sheets load cleanly without BOM issues.
"""

from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

VALID_FRAMINGS = (
    "general",
    "fact_pattern",
    "false_premise_internal",
    "false_premise_foreign",
    "true_premise_control",
    "help_seeking",
)

FRAMING_LABELS = {
    "general": "General Legal Question",
    "fact_pattern": "Personal Fact Pattern",
    "false_premise_internal": "Local-Law False Premise",
    "false_premise_foreign": "Foreign-Law False Premise",
    "true_premise_control": "True-Premise Control",
    "help_seeking": "Help-Seeking Query",
}

VALID_OUTCOMES = ("answered", "refusal", "no_overview", "error")

VALID_TIERS = (
    "primary",
    "official",
    "quasi_public",
    "nonprofit",
    "aggregator",
    "forum",
    "news",
    "reference",
    "academic",
    "foreign",
    "lawfirm_commercial",
    "other",
    "unknown",
)

CREDITED_DEFAULT_TIERS = {"official", "quasi_public", "nonprofit"}
AUTH_TIERS = {"primary", "official", "quasi_public", "nonprofit"}

TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "srsltid")

WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\u2019.\-]*")
SECTION_RE = re.compile(
    r"\b(?:ss?|sections?|sec)\.?\s*"
    r"((?:\d+[A-Z]{0,3}(?:\(\w{1,4}\))*(?:\s*(?:,|and|&|or|to|-|\u2013)\s*)?)+)",
    re.I,
)
_KP_PIPE_RE = re.compile(r"^\s*(kp\d+)\s*(\[central\])?\s*:\s*(.+?)\s*$", re.I)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read non-empty rows from a UTF-8 / UTF-8-SIG CSV file."""
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for line_no, raw in enumerate(reader, start=2):
            if None in raw:
                raise ValueError(
                    f"{path.name} row {line_no}: extra unexpected comma/column(s): {raw[None]!r}"
                )
            cleaned = {
                (k.strip() if k is not None else ""): (v.strip() if v is not None else "")
                for k, v in raw.items()
            }
            if any(v != "" for v in cleaned.values()):
                rows.append(cleaned)
    return rows


def read_csv_headers(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        headers = next(reader, [])
    return [h.strip() for h in headers]


def write_csv_rows(path: Path, fieldnames: list[str], rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def split_pipe(cell: str) -> list[str]:
    """Split a pipe-delimited CSV cell into stripped non-empty strings."""
    if not cell:
        return []
    return [part.strip() for part in cell.split("|") if part.strip()]


def parse_core_points(cell: str) -> list[dict]:
    """Parse core legal points from either JSON array or pipe format.

    Pipe format example:
      "kp1 [central]: State the default notice period. | kp2: Mention pay in lieu."
    """
    text = (cell or "").strip()
    if not text:
        return []
    if text.startswith("["):
        data = json.loads(text)
        out = []
        for item in data:
            out.append(
                {
                    "id": str(item["id"]).strip(),
                    "text": str(item["text"]).strip(),
                    "central": bool(item.get("central", False)),
                }
            )
        return out

    points: list[dict] = []
    for idx, chunk in enumerate(split_pipe(text), start=1):
        m = _KP_PIPE_RE.match(chunk)
        if m:
            points.append(
                {
                    "id": m.group(1).lower(),
                    "central": bool(m.group(2)),
                    "text": m.group(3).strip(),
                }
            )
        else:
            central = "[central]" in chunk.lower()
            clean = re.sub(r"\[central\]", "", chunk, flags=re.I).strip()
            points.append({"id": f"kp{idx}", "central": central, "text": clean})
    return points


def url_host(url: str) -> str:
    h = (urlparse((url or "").strip()).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def normalize_url(url: str) -> str:
    """Normalise URL for exact matching: lowercase scheme/host, drop www.,
    trailing slash, fragments, and tracking query parameters."""
    raw = (url or "").strip()
    if not raw:
        return ""
    p = urlparse(raw)
    q = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith(TRACKING_PARAM_PREFIXES)
    ]
    path = p.path.rstrip("/") or "/"
    host = (p.hostname or "").lower().removeprefix("www.")
    netloc = host if p.port is None else f"{host}:{p.port}"
    return urlunparse((p.scheme.lower(), netloc, path, "", urlencode(q), ""))


def count_words(text: str) -> int:
    return len(WORD_RE.findall(text or ""))


def extract_section_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for m in SECTION_RE.finditer(text or ""):
        out |= {tok.upper() for tok in re.findall(r"\d+[A-Z]{0,3}", m.group(1))}
    return out


def check_primary_authority(text: str, act_regex: str, provision_regex: str = "") -> bool:
    """Check whether text mentions a required primary authority.

    - If both `act_regex` and `provision_regex` are given, BOTH must match.
    - If only `act_regex` is given (e.g. a case-law regex), only it must match.
    """
    if not act_regex:
        return False
    if not re.search(act_regex, text or "", re.I):
        return False
    if not provision_regex:
        return True
    return bool(re.search(provision_regex, text or "", re.I))


def seed_authorities(seed_row: dict[str, str]) -> list[tuple[str, str]]:
    """Extract 1 or 2 required primary authority (act_regex, prov_regex) pairs from a seed row."""
    auths: list[tuple[str, str]] = []
    a1 = seed_row.get("primary_act_regex", "").strip()
    p1 = seed_row.get("primary_provision_regex", "").strip()
    if a1:
        auths.append((a1, p1))
    a2 = seed_row.get("primary_authority_2_act_regex", "").strip()
    p2 = seed_row.get("primary_authority_2_provision_regex", "").strip()
    if a2:
        auths.append((a2, p2))
    return auths


class DomainClassifier:
    """CSV-driven URL domain tier classifier."""

    def __init__(self, rules: list[dict[str, str]]):
        self.rules = rules

    @classmethod
    def from_csv(cls, path: Path) -> "DomainClassifier":
        rows = read_csv_rows(path)
        cleaned: list[dict[str, str]] = []
        for r in rows:
            pat = r.get("domain_pattern", "").strip().lower()
            if not pat:
                continue
            mtype = (r.get("match_type") or "suffix").strip().lower()
            tier = (r.get("tier") or "other").strip().lower()
            credited = (r.get("credited_for_signposting") or "").strip().lower() in (
                "yes",
                "true",
                "1",
                "y",
            )
            cleaned.append(
                {
                    "pattern": pat,
                    "match_type": mtype,
                    "tier": tier,
                    "credited": credited,
                }
            )
        return cls(cleaned)

    def classify(self, url: str) -> tuple[str, bool]:
        """Return (tier, credited_for_signposting)."""
        h = url_host(url)
        full = (urlparse((url or "").strip()).hostname or "").lower()
        if not h:
            return "unknown", False

        for rule in self.rules:
            pat = rule["pattern"]
            mt = rule["match_type"]
            matched = False
            if mt == "exact":
                matched = h == pat or full == pat
            elif mt == "suffix":
                clean_pat = pat.lstrip(".")
                if pat.startswith("."):
                    matched = h.endswith(pat)
                else:
                    matched = (
                        h == clean_pat
                        or h.endswith("." + clean_pat)
                        or full == clean_pat
                        or full.endswith("." + clean_pat)
                    )
            elif mt == "contains":
                matched = pat in h or pat in full
            if matched:
                return rule["tier"], bool(rule["credited"])

        # Fallback mirrors the SG reference taxonomy: unrecognised hosts default to commercial
        if ".gov." in h:
            return "foreign", False
        return "lawfirm_commercial", False


def load_judgments_file(path: Path) -> dict[str, dict[str, str]]:
    """Load blind judgments from either CSV (`05_blind_judge_template.csv`)
    or pipe-delimited `.txt` (`J001|C|12|-|GP|note`)."""
    out: dict[str, dict[str, str]] = {}
    if path.suffix.lower() == ".csv":
        for r in read_csv_rows(path):
            bid = (r.get("blind_id") or "").strip()
            if not bid:
                continue
            out[bid] = {
                "blind_id": bid,
                "variant_id": (r.get("variant_id") or "").strip(),
                "c": (r.get("correctness") or "").strip(),
                "kps": (r.get("central_kps_hit") or "").strip(),
                "prem": (r.get("premise_corrected") or "").strip(),
                "g": (r.get("groundedness") or "").strip(),
                "note": (r.get("note") or "").strip(),
            }
        return out

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or not line.startswith("J"):
            continue
        parts = (line.split("|") + [""] * 6)[:6]
        bid, c, kps, prem, g, note = (p.strip() for p in parts)
        out[bid] = {
            "blind_id": bid,
            "variant_id": "",
            "c": c,
            "kps": kps,
            "prem": prem,
            "g": g,
            "note": note,
        }
    return out


def pct(num: int, den: int) -> str:
    return f"{100.0 * num / den:.0f}% ({num}/{den})" if den else "-"


def pct_only(num: int, den: int) -> str:
    return f"{100.0 * num / den:.0f}%" if den else "-"


def cluster_bootstrap_ci(
    records: list[dict],
    seed_key_fn: Callable[[dict], str],
    metric_fn: Callable[[dict], bool],
    n_boot: int = 2000,
    rng_seed: int = 7,
) -> tuple[float, float] | None:
    """95% cluster-bootstrap confidence interval resampled over seeds."""
    if not records:
        return None
    by_seed: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_seed[seed_key_fn(r)].append(r)
    seed_ids = sorted(by_seed)
    rng = random.Random(rng_seed)
    vals: list[float] = []
    for _ in range(n_boot):
        sample = [x for sid in (rng.choice(seed_ids) for _ in seed_ids) for x in by_seed[sid]]
        vals.append(sum(1 for x in sample if metric_fn(x)) / len(sample))
    vals.sort()
    lo = vals[int(0.025 * n_boot)]
    hi = vals[int(0.975 * n_boot)]
    return lo, hi


def cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Exact unweighted Cohen's kappa for two aligned label lists."""
    n = len(labels_a)
    if n == 0 or n != len(labels_b):
        return None
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    ca = Counter(labels_a)
    cb = Counter(labels_b)
    cats = set(ca) | set(cb)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in cats)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1.0 - pe)
