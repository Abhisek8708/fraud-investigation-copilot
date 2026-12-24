"""Output and input safeguards around the LLM steps."""

from __future__ import annotations

import json
import re

_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_CARD = re.compile(r"\b\d{12,19}\b")
_EMAIL = re.compile(r"[\w.+-]+@([\w-]+\.[\w.]+)")


def mask_pii(s: str) -> str:
    s = _CARD.sub(lambda m: "**** " + m.group()[-4:], s)
    return _EMAIL.sub(lambda m: "***@" + m.group(1), s)


def as_data_block(obj: dict) -> str:
    """Evidence goes to the model as JSON inside tags, so text in records is treated as data."""
    return "<evidence>\n" + mask_pii(json.dumps(obj, indent=1, default=str)) + "\n</evidence>"


def _numbers(s: str) -> set[str]:
    out = set()
    for raw in _NUM.findall(s):
        n = raw.replace(",", "")
        out.add(n.rstrip("0").rstrip(".") if "." in n else n)
    return out


def ungrounded_numbers(note: str, evidence: dict) -> list[str]:
    """Numbers in the note that never appear in the evidence (dates and small counts allowed)."""
    known = _numbers(json.dumps(evidence, default=str))
    bad = []
    for n in _numbers(note):
        if n in known:
            continue
        try:
            v = float(n)
        except ValueError:
            continue
        if v <= 12 or 1900 <= v <= 2100:  # counts, months, hours, years
            continue
        numeric = [float(k) for k in known if k.replace(".", "", 1).isdigit()]
        if any(abs(v - k) < 0.01 * max(1.0, v) for k in numeric):
            continue  # rounding of a known value
        if any(0 < k <= 1 and abs(v - k * 100) < 0.5 for k in numeric):
            continue  # a known fraction written as a percentage (0.96 -> 96%)
        bad.append(n)
    return sorted(bad)
