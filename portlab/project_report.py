"""Render one self-contained multi-file report from a verified project run."""
import json
from pathlib import Path
import re

from .field_report import BUILDS, _fields, _numbered

TEMPLATE = Path(__file__).resolve().parents[1] / "decimal" / "project-report.html"
MARKER = "__PVE_PROJECT_DATA__"


def _check(ok, message):
    if not ok:
        raise ValueError("Project report: " + message)


def _digest(value):
    _check(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value),
           "expected a SHA-256 digest")
    return value


def _strings(values):
    _check(isinstance(values, list) and all(isinstance(v, str) and v for v in values),
           "invalid compile options or dependencies")
    return values


def _file(source):
    unit = _fields(source, ("path", "sha256", "patch"))
    _check(unit["path"].strip(), "missing file name")
    _digest(unit["sha256"])
    for name in ("includes", "defines", "header_dependencies"):
        if name in source:
            unit[name] = _strings(source[name])

    raw = source.get("sites")
    _check(isinstance(raw, list), "missing site inventory")
    unit["sites"] = []
    if raw:
        fields = ("kind", "token", "caller", "decision", "reason")
        for item, site in zip(raw, _numbered(raw, fields)):
            _check(site["kind"] in ("direct", "indirect") and site["decision"] in ("TRIAL", "REVIEW"),
                   "unknown call-site classification")
            for pos in ("line", "column"):
                value = item.get(pos)
                _check((type(value) is int and 0 < value < 2**53)
                       or (value is None and site["decision"] == "REVIEW"),
                       "invalid source position")
                site[pos] = value
            if site["kind"] == "indirect" and site["decision"] == "TRIAL" and "binding_chain" in item:
                # Show only the selected token and initializer names. Raw AST
                # nodes can contain compiler metadata specific to the host.
                chain = item["binding_chain"]
                _check(isinstance(chain, list) and chain, "missing pointer trail")
                edges = [_fields(edge, ("name", "initializer")) for edge in chain]
                _check([edge["name"] for edge in edges] + ["strtod"] ==
                       [site["token"]] + [edge["initializer"] for edge in edges],
                       "inconsistent pointer trail")
                site["bindings"] = [edge["initializer"] for edge in edges]
            unit["sites"].append(site)

    selected = source.get("selected")
    eligible = {s["id"] for s in unit["sites"] if s["decision"] == "TRIAL"}
    _check(isinstance(selected, list) and all(type(n) is int and n in eligible for n in selected)
           and len(set(selected)) == len(selected), "unknown, duplicate or ineligible selection")
    _check(bool(selected) == bool(unit["patch"].strip()), "selection and patch disagree")
    unit["selected"] = selected
    return unit


def _payload(data):
    # Only pass documented report fields through to the HTML. The project
    # verifier checks their provenance and links them to the underlying files.
    page = _fields(data, ("title", "identity", "decision", "manifest_sha256", "project_sha256"))
    _check(page["title"].strip() and page["identity"] == "QNX 8.0.0 x86pc", "missing title or unknown target")
    _digest(page["manifest_sha256"])
    _digest(page["project_sha256"])
    if "mode" in data:
        _check(data["mode"] in ("OFFLINE_REPLAY_VERIFIED", "QNX_EXECUTED"), "invalid report mode")
        page["mode"] = data["mode"]
    if "link_order" in data:
        page["link_order"] = _strings(data["link_order"])
    _check(isinstance(data.get("binaries"), dict), "missing build identities")
    page["binaries"] = {k: _digest(data["binaries"].get(k)) for k in BUILDS}
    _check(isinstance(data.get("files"), list), "missing source inventory")
    files = [_file(entry) for entry in data["files"]]
    _check(len({f["path"] for f in files}) == len(files), "repeated project path")
    if "link_order" in page:
        _check(sorted(page["link_order"]) == sorted(f["path"] for f in files if f["path"].endswith(".c")),
               "link order does not cover source units")
    _check(any(f["selected"] for f in files), "no selected calls")
    rows = list(_numbered(data.get("rows"), ("group", "input", "expected", *BUILDS)))
    _check(all(row["input"] and row["expected"] and row["group"] for row in rows),
           "missing contract field")
    _check(len({row["input"] for row in rows}) == len(rows), "duplicate test input")
    errors = {key for key in BUILDS if any(row[key] != row["expected"] for row in rows)}
    verdict = "KEEP" if not errors else "ACCEPT" if errors == {"qnx_native"} else "REJECT"
    _check(verdict == page["decision"], "decision contradicts the output lines")
    regressions = [row["id"] for row in rows if row["qnx_native"] == row["expected"] != row["qnx_trial"]]
    ids = data.get("regressions")
    _check(isinstance(ids, list) and all(type(i) is int for i in ids)
           and sorted(ids) == sorted(regressions), "regressions contradict the output lines")
    exported = data.get("exported")
    _check(type(exported) is bool and (not exported or verdict == "ACCEPT"), "invalid export status")
    return dict(page, rows=rows, files=files, regressions=regressions, exported=exported)


def write_page(path, data):
    """Create a new report. Never overwrite a prior run or include extra session files."""
    template = TEMPLATE.read_text(encoding="utf-8")
    _check(template.count(MARKER) == 1, "unexpected template")
    payload = json.dumps(_payload(data), ensure_ascii=True, separators=(",", ":"))
    # A literal less-than sign can close an inert JSON script block in HTML.
    raw = template.replace(MARKER, payload.replace("<", "\\u003c")).encode("utf-8")
    out = Path(path)
    stream = out.open("xb")
    try:
        with stream:
            stream.write(raw)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
