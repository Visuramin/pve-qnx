"""Render a verified application comparison without copying other session files."""
import json
from pathlib import Path
import re


TEMPLATE = Path(__file__).resolve().parents[1] / "decimal" / "field-report.html"
MARKER = "__PVE_APPLICATION_DATA__"
BUILDS = ("linux_native", "linux_trial", "qnx_native", "qnx_trial")


def _require(condition, message):
    if not condition:
        raise ValueError("Application report: " + message)


def _fields(item, names):
    _require(isinstance(item, dict), "expected a record")
    _require(all(isinstance(item.get(name), str) for name in names),
             "missing or invalid text field in " + ", ".join(names))
    return {name: item[name] for name in names}


def _numbered(items, fields):
    _require(isinstance(items, list) and items, "expected a nonempty list")
    ids = set()
    for item in items:
        entry = _fields(item, fields)
        key = item.get("id")
        _require(type(key) is int and 0 <= key < 2**53 and key not in ids,
                 "missing, invalid or duplicate ID")
        ids.add(key)
        yield {"id": key, **entry}


def _payload(data):
    # The caller checks digests and recomputes the decision. Keep only display
    # fields, excluding any extra host paths or compiler arguments.
    page = _fields(data, ("title", "source", "source_sha256", "manifest_sha256",
                          "identity", "decision", "patch"))
    _require(page["decision"] in {"ACCEPT", "REJECT", "KEEP"}, "unknown decision")
    for key in ("source_sha256", "manifest_sha256"):
        _require(re.fullmatch(r"[0-9a-f]{64}", page[key]), "invalid " + key)
    sites = list(_numbered(data.get("sites"), ("caller", "decision", "reason")))
    for entry, site in zip(sites, data["sites"]):
        _require((type(site.get("line")) is int and 0 < site["line"] < 2**53)
                 or (site["decision"] == "REVIEW" and site.get("line", -1) is None),
                 "invalid source line")
        entry["line"] = site["line"]
    selected = data.get("selected")
    site_ids = {site["id"] for site in sites if site["decision"] == "TRIAL"}
    _require(isinstance(selected, list) and selected and
             all(type(key) is int and key in site_ids for key in selected) and
             len(set(selected)) == len(selected), "invalid call-site selection")
    rows = list(_numbered(data.get("rows"), ("group", "input", "expected", *BUILDS)))
    errors = {key for key in BUILDS if any(row[key] != row["expected"] for row in rows)}
    verdict = "KEEP" if not errors else "ACCEPT" if errors == {"qnx_native"} else "REJECT"
    _require(page["decision"] == verdict, "decision contradicts the measured output")
    if "exported" in data:
        _require(type(data["exported"]) is bool and (not data["exported"] or verdict == "ACCEPT"),
                 "invalid overlay status")
        page["exported"] = data["exported"]
    return dict(page, sites=sites, selected=selected, rows=rows)


def write_page(path, data):
    """Write one new self-contained file from an already verified payload."""
    template = TEMPLATE.read_text(encoding="utf-8")
    _require(template.count(MARKER) == 1, "unexpected template")
    # Literal '<' can terminate even an inert JSON script block. Visible
    # source code, diffs and input values are set as text by the reader.
    payload = json.dumps(_payload(data), ensure_ascii=True, separators=(",", ":"))
    text = template.replace(MARKER, payload.replace("<", "\\u003c"))
    out = Path(path)
    stream = out.open("xb")
    try:
        with stream:
            stream.write(text.encode("utf-8"))
    except BaseException:
        out.unlink(missing_ok=True)
        raise
