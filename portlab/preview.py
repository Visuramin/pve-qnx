"""Create a host-compiled decimal conversion trial without executing a user's code."""
import codecs
import difflib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .build import ROOT
from .numeric_trial import save
from .qualification import changed
from .source_review import compiler_flags, inspect_source
from .target import digest


def clang(flags, *args):
    result = subprocess.run(["clang-17", *flags, *args], capture_output=True, timeout=45)
    if result.returncode:
        lines = result.stderr.decode(errors="replace").splitlines()
        message = next((line for line in lines if "error:" in line), "Clang rejected the trial.")
        raise ValueError(message)
    return result.stdout


def active_source(source, flags, logical_name):
    """Compare active lines in the main file, excluding the helper and header bodies."""
    active = False
    lines = []
    for line in clang(flags, "-E", str(source)).splitlines():
        marker = re.fullmatch(rb'# \d+ "(.*)"(?: \d+)*', line)
        if marker:
            active = marker[1] == logical_name
        elif active and line.strip():
            lines.append(line)
    return b"\n".join(lines)


def patch(original, modified):
    lines = difflib.diff_bytes(difflib.unified_diff, original.splitlines(True),
                               modified.splitlines(True), b"original.c", b"adapted.c")
    return b"".join(line if line.endswith(b"\n") else line + b"\n\\ No newline at end of file\n" for line in lines)


def inspect_one(path, includes=(), defines=()):
    """Keep the single-site interface, applying the newer expression checks too."""
    from .multisite import analyze
    result=inspect_source(path, includes=includes, defines=defines)
    if result["decision"]=="TRIAL":
        report=analyze(path, includes, defines)
        eligible=[s["offset"] for s in report["sites"] if s["decision"]=="TRIAL"]
        if eligible!=[result["site"]["offset"]] or report["source_sha256"]!=result["site"]["source_sha256"]:
            return {"decision":"REVIEW", "reason":report["reason"]}
    return result


def preview(path, out, includes=(), defines=()):
    path, out = Path(path), Path(out)
    if out.exists() or any(p.is_symlink() for p in (out, *out.absolute().parents)) or not out.parent.is_dir():
        raise ValueError("Choose a new trial directory under an existing directory without symlinks.")
    if any(value.startswith(("PVE_", "pve_")) for value in defines):
        raise ValueError("The preview helper reserves PVE_ and pve_ names.")
    inspection = inspect_one(path, includes=includes, defines=defines)
    if inspection["decision"] != "TRIAL":
        raise ValueError(inspection["reason"] + " " + inspection.get("diagnostic", ""))
    source = path.resolve()
    raw = source.read_bytes()
    site = inspection["site"]
    if not re.fullmatch(r"[A-Za-z0-9_. +()-]+", source.name):
        raise ValueError("Choose a simple ASCII source name for the #line directive.")
    # Clang's diagnostics and a caller's __LINE__ and __FILE__ should still
    # identify the original call after moving the file and including exact.h.
    candidate = changed(raw, site).replace(b'#include "exact.h"\n',
        f'#include "exact.h"\n#line 1 "{source.name}"\n'.encode(), 1)
    if raw.startswith(codecs.BOM_UTF8):
        # Keep Clang's byte offsets while placing the marker before the new header.
        candidate = codecs.BOM_UTF8 + candidate.replace(codecs.BOM_UTF8, b"", 1)
    flags = compiler_flags(includes, defines)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp).resolve()
        stage = work / "trial"
        stage.mkdir()
        adapted = stage / "adapted.c"
        adapted.write_bytes(candidate)
        shutil.copyfile(ROOT / "qualification/exact.h", stage / "exact.h")
        shutil.copyfile(ROOT / "LICENSE", stage / "PVE-LICENSE")
        # Quoted includes in the relocated copy still need the source's own directory.
        build_flags = [*flags, "-iquote", str(source.parent)]
        original_flags = [*flags, f"-fmacro-prefix-map={source}={source.name}"]
        before = active_source(source, original_flags, bytes(source))
        after = active_source(adapted, build_flags, source.name.encode())
        if re.search(rb"\bpve_exact\b", before):
            raise ValueError("This source already uses the helper name pve_exact.")
        if not any(before[:m.start()] + b"pve_exact" + before[m.end():] == after
                   for m in re.finditer(rb"\bstrtod\b", before)):
            raise ValueError("Preprocessing changed the active source beyond the selected call. Review the header order and macros.")
        from .multisite import _check_trial
        _check_trial(source, original_flags, adapted, build_flags, [site["offset"]+len(candidate)-len(raw)-3])
        clang(original_flags, "-c", str(source), "-o", str(work / "original.o"))
        clang(build_flags, "-c", str(adapted), "-o", str(work / "trial.o"))
        (stage / "source.patch").write_bytes(patch(raw, candidate))
        receipt = {
            **inspection,
            "host": "clang-17 compiled both objects",
            "target": "UNMEASURED",
            "original": source.name,
            "original_flags": original_flags,
            "trial_flags": build_flags,
            "files": {p.name: digest(p.read_bytes()) for p in stage.iterdir()},
            "next": "Review source.patch and measure both builds on your target before using the trial.",
        }
        save(stage / "receipt.json", receipt)
        if path.is_symlink() or path.resolve() != source or path.read_bytes() != raw:
            raise ValueError("Source changed during the trial. Inspect the current file again.")
        from .discover import publish
        publish(stage, out)
    return receipt
