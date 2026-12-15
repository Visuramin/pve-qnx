"""Replay evidence, review a C source unit, or run the complete local QNX experiment."""
import argparse
import json
import os
import secrets
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from portlab.build import ROOT,probes
from portlab.trial import measure,model_at,save
from portlab.sites import adapt_unit
from portlab.emit import header
from portlab.verify import verify,display
from portlab.numeric_trial import evaluate,display_numeric,publish_overlay
from portlab.dashboard import write_page
from portlab.qualification import evaluate_qualification, install_qualified, run_qualification
from portlab.preview import inspect_one as inspect_source
from portlab.fixed_trial import evaluate as evaluate_format, qualify as qualify_format


def review_source(args):
    """Check the active host translation unit before offering a source trial."""
    from portlab import intake, multisite, preview
    from portlab.discover import publish
    from portlab.field import require
    from portlab.source_review import compiler_flags
    from portlab.target import digest
    import re

    path, includes, defines = args.input, args.include_dir, args.define
    require(path.is_file() and not path.is_symlink() and path.suffix == ".c",
            "Select a regular C translation unit.")
    require(all(Path(p).is_dir() for p in includes)
            and all(re.fullmatch(r"[A-Za-z_]\w*(?:=[A-Za-z0-9_]+)?", x, re.ASCII) for x in defines),
            "Check the include directories and use NAME or NAME=value definitions.")
    if getattr(args, "for_profile", False):
        from portlab import project
        require(not (args.out or includes or defines),
                "Use --for-profile with --input alone for a standalone reader.")
        try:
            project.path_ok(path.name)
        except ValueError as exc:
            raise ValueError("Use a simple filename such as my_tank.c for the profile. "
                             "Quote folders with spaces. Keep your original and check any "
                             "use of __FILE__ before renaming a copy.") from exc
    source = path.resolve()
    options = [*compiler_flags(includes, defines), f"-fmacro-prefix-map={source}={source.name}"]

    def context():
        require(not path.is_symlink() and path.resolve() == source, "Source path changed.")
        raw = digest(source.read_bytes())
        active = digest(preview.clang(options, "-E", "-dD", str(source)))
        intake.check_symbols(multisite._ast(source, options))
        # An optimized translation unit can activate another symbol or call site.
        optimized = [*options, "-O2"]
        intake.check_symbols(multisite._ast(source, optimized))
        return raw, active, digest(preview.clang(optimized, "-E", "-dD", str(source)))

    before = context()
    if not args.out:
        fn = inspect_source if args.mode == "inspect" else multisite.analyze
        report = fn(path, includes, defines)
        checksum = report.get("source_sha256", report.get("site", {}).get("source_sha256"))
        require(context() == before and (report["decision"] != "TRIAL" or checksum == before[0]),
                "Source or active headers changed during inspection.")
        return report
    out = args.out
    require(out.parent.is_dir() and not out.exists() and not any(
            p.is_symlink() for p in (out, *out.absolute().parents)), "Choose an unused output directory without links.")
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        trial = Path(scratch) / "trial"
        if args.mode == "inspect":
            report = preview.preview(path, trial, includes, defines)
            checksum = report["site"]["source_sha256"]
        else:
            report = multisite.preview(path, trial, includes, defines, args.site)
            checksum = report["source_sha256"]
        require(checksum == before[0] and context() == before,
                "Source or active headers changed during preview. Review the project again.")
        publish(trial, out)
        return report

def companion(record):
    folder = record.parent / "jansson-record"
    return folder if folder.exists() else None

def review_bundle(record, destination):
    """Publish the report and matching overlay together after a complete replay."""
    if destination.exists() or any(p.is_symlink() for p in (destination, *destination.absolute().parents)):
        raise ValueError("Choose a new review directory. Your existing files are preserved.")
    numeric = record.parent / "numeric-record"
    qualification = record.parent / "qualification-record"
    formatting = record.parent / "format-record"
    for folder in (record, numeric, qualification, formatting):
        if not folder.is_dir():
            raise ValueError(f"Missing evidence directory {folder.name}. Obtain the complete capture or run fresh measurements.")
    calendar_result = verify(record)
    display(calendar_result)
    numbers = evaluate(numeric)
    qualified = evaluate_qualification(qualification)
    formatted = evaluate_format(formatting)
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        bundle = Path(scratch) / "review"
        bundle.mkdir()
        install_qualified(numeric, qualification, bundle / "approved", numbers, format_record=formatting)
        write_page(bundle / "evidence.html", numeric, numbers, qualified, qualification, formatted,
                   jansson_record=companion(record))
        bundle.rename(destination)
    print("Verified recorded QNX results. Open", destination / "evidence.html")
    print("Source overlay:", destination / "approved")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest="mode",required=True)
    from portlab import project
    project.add_cli(cmds)
    from portlab import intake
    intake.add_cli(cmds)
    from portlab import discover
    discover.add_cli(cmds)
    replay=cmds.add_parser("replay",help="check recorded outputs without a QNX SDK")
    replay.add_argument("--record",type=Path,default=ROOT/"record")
    replay.add_argument("--json",action="store_true")
    review = cmds.add_parser("review", help="verify all recorded QNX results and export the matching report and sources together")
    review.add_argument("--record", type=Path, default=ROOT/"record")
    review.add_argument("--out", type=Path, required=True, help="a new directory under an existing parent")
    check=cmds.add_parser("overlay",help="verify both evidence sets and materialize a qualified source overlay")
    check.add_argument("--record",type=Path,default=ROOT/"record")
    check.add_argument("--out",type=Path,required=True,help="new output directory")
    check.add_argument("--try-wide",action="store_true",help="check the recorded wider-float alternative")
    page=cmds.add_parser("report",help="write an offline interactive report from verified records")
    page.add_argument("--record",type=Path,default=ROOT/"record")
    page.add_argument("--out",type=Path,required=True)
    plan=cmds.add_parser("plan",help="inspect direct calls and write a candidate for review")
    plan.add_argument("--input",type=Path,required=True)
    plan.add_argument("--contracts",type=Path,default=ROOT/"apps/contracts.json")
    plan.add_argument("--key",required=True)
    plan.add_argument("--out",type=Path,required=True,help="a new directory")
    run=cmds.add_parser("run",help="build, transfer, run and check on a local QNX guest")
    run.add_argument("--out",type=Path,required=True,help="a new directory on the Linux filesystem")
    run.add_argument("--disk",type=Path,required=True,help="existing QNX x86-64 QEMU raw image")
    run.add_argument("--seed",help="repeat a particular relay input set")
    scan=cmds.add_parser("inspect",help="locate a direct decimal conversion or explain why source needs review")
    scan.add_argument("--input",type=Path,required=True)
    scan.add_argument("--for-profile", action="store_true",
                      help="check a standalone reader before guide init. Quote folders with spaces. "
                           "Use a simple .c filename such as my_tank.c. REVIEW exits with code 2.")
    scan.add_argument("--out",type=Path,help="preview one direct conversion in a new directory and compile both host objects")
    scan.add_argument("-I", "--include-dir", action="append", default=[], help="include directory used by the build")
    scan.add_argument("-D", "--define", action="append", default=[], help="build macro, optionally NAME=value")
    multi=cmds.add_parser("scan",help="review multiple strtod sites, optionally compile a selected preview")
    multi.add_argument("--input",type=Path,required=True)
    multi.add_argument("-I","--include-dir",action="append",default=[])
    multi.add_argument("-D","--define",action="append",default=[])
    multi.add_argument("--site",action="append",type=int,help="one-based site to include, repeat for a subset")
    multi.add_argument("--out",type=Path,help="new preview directory, defaults to all eligible sites")
    field=cmds.add_parser("field",help="measure a reviewed C program on Linux and QNX, or replay its application contract")
    inputs=field.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--input",type=Path,help="one reviewed, self-contained C program")
    inputs.add_argument("--record",type=Path,help="read a complete application capture offline")
    field.add_argument("--contract",type=Path,help="JSON containing source hash, selected sites, defines and expected rows")
    field.add_argument("--disk",type=Path,help="licensed QNX 8.0.0 x86-64 raw guest image")
    field.add_argument("--execute-reviewed",action="store_true",help="run both reviewed builds on this host and a temporary QNX guest")
    field.add_argument("--expect-sha256",help="trusted manifest digest required to export from replay")
    field.add_argument("--out",type=Path,required=True,help="new directory for the decision, evidence and any approved sources")
    jansson = cmds.add_parser("jansson", help="qualify the pinned Jansson 2.14 CLI on Linux and QNX")
    source = jansson.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path, help="pinned upstream archive for a fresh target run (Python 3.12+)")
    source.add_argument("--record", type=Path, help="verify a complete Jansson capture offline")
    jansson.add_argument("--disk", type=Path, help="existing x86-64 QNX 8 raw image for a fresh run")
    jansson.add_argument("--out", type=Path, help="new output directory for a fresh run")
    doctor=cmds.add_parser("doctor",help="show replay availability and local fresh-run prerequisites")
    doctor.add_argument("--disk",type=Path,help="check raw image readability without booting")
    a=p.parse_args()
    try:
        if a.mode=="project":
            if a.action in ("scan", "preview", "verify"):
                intake.check_project_symbols(*project.load_contract(a.contract))
            return project.run(a)
        if a.mode=="import-project":
            return intake.run(a)
        if a.mode == 'confirm':
            # Use the same atomic export as the guided command. Otherwise
            # approved/ exists but verify-export cannot check the handoff.
            from portlab import guide
            a.action = 'confirm'
            try:
                result = guide.process(a, interactive=False)
            except (OSError, ValueError, RuntimeError, IndexError, KeyError,
                    TypeError, AttributeError, OverflowError, subprocess.SubprocessError) as exc:
                return discover.emit(dict(status='REVIEW', reason=str(exc),
                                          next='Keep the original records. Check the paths and use a new --out.'))
            if result.get('stage') == 'confirmation':
                result['stage'] = 'confirm'  # Retain the low-level CLI vocabulary.
            print(json.dumps(result, ensure_ascii=True, allow_nan=False))
            return discover.CODES[result['status']]
        if a.mode in ('discover','proof'):
            if a.mode == 'discover' and (a.plan or a.execute_reviewed) and shutil.which("clang-17"):
                try:
                    base, build = discover.inputs(a.build)
                    units = project.configuration(dict(build, selected={}, rows=[]))
                    intake.check_project_symbols(base, build, units)
                except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as error:
                    return discover.emit(dict(status='REVIEW', reason=str(error),
                                              next='Check the build, headers and linked symbols.'))
            return discover.run(a)
        if a.mode=="field":
            from portlab.field import run as measure_application
            if a.input and a.contract and a.execute_reviewed and a.disk:
                from portlab import field
                plan = field.read(a.contract)
                field.check_plan(plan)
                field.require(a.input.is_file() and not a.input.is_symlink() and a.input.suffix == ".c",
                              "Use a regular C file for a fresh field measurement.")
                raw = a.input.read_bytes()
                field.require(field.digest(raw) == plan["source_sha256"], "Field source differs from the contract.")
                # The field runner compiles one self-contained unit in a clean directory.
                with tempfile.TemporaryDirectory() as temp:
                    base = Path(temp)
                    (base/a.input.name).write_bytes(raw)
                    unit = dict(path=a.input.name, includes=[], defines=plan["defines"])
                    intake.check_project_symbols(base, dict(files={a.input.name: plan["source_sha256"]}, libraries=["m"]),
                                                 [unit])
            return measure_application(a)
        if a.mode=="scan":
            if not shutil.which("clang-17"):raise ValueError("Source analysis needs Clang 17 on Linux or WSL.")
            if a.site and not a.out: raise ValueError("Use --out to preview selected sites.")
            result=review_source(a)
            print(json.dumps(result,indent=2))
            return 0 if result["decision"]=="TRIAL" else 2
        if a.mode=="jansson":
            from portlab.jansson import print_result, qualify, replay
            if a.record:
                if a.out or a.disk:
                    raise ValueError("Offline Jansson review only needs --record.")
                decision = replay(a.record)
                print_result(decision)
                return 0 if decision["decision"] == "ACCEPT" else 2
            if not a.disk or not a.out or sys.platform != "linux" or sys.version_info < (3,12):
                raise ValueError("Fresh Jansson qualification needs Linux, Python 3.12+, --archive, --disk and --out.")
            qualify(a.archive, a.disk, a.out)
        elif a.mode=="review":
            review_bundle(a.record, a.out)
        elif a.mode=="inspect":
            if not shutil.which("clang-17"):raise ValueError("Clang 17 is required for source inspection. Use replay to inspect the bundled results.")
            result=review_source(a)
            print(json.dumps(result,indent=2))
            return 0 if result["decision"] == "TRIAL" else 2
        elif a.mode=="doctor":
            print("Offline replay: Python",sys.version.split()[0])
            for name in ("clang-17","qcc","qemu-img","qemu-system-x86_64","qemu-system-aarch64"):
                print(name, "available" if shutil.which(name) else "unavailable")
            for name in ("QNX_HOST","QNX_TARGET"):
                print(name,"directory available" if os.path.isdir(os.environ.get(name,"")) else "source the SDP environment")
            print("Guest image", "unspecified" if not a.disk else "readable" if a.disk.is_file() and os.access(a.disk,os.R_OK)
                  else "unreadable")
            print("Fresh run: licensed x86-64 QNX 8.0.0 image, Linux and the documented guest utilities.")
        elif a.mode in ("replay","overlay","report"):
            r=verify(a.record)
            numeric=a.record.parent/"numeric-record"
            nr=evaluate(numeric)
            qrec=a.record.parent/"qualification-record"
            qualified=evaluate_qualification(qrec) if qrec.is_dir() else None
            frec=a.record.parent/"format-record"
            formatted=evaluate_format(frec) if frec.is_dir() else None
            if not qualified and a.mode=="overlay":raise ValueError("This older record lacks TOML qualification. Use replay or obtain a fresh run.")
            if a.mode=="report":
                write_page(a.out,numeric,nr,qualified,qrec,formatted,jansson_record=companion(a.record))
                print("Verified report:",a.out)
            elif a.mode=="overlay":
                if not formatted:raise ValueError("Missing format-record. A complete capture is required to approve an overlay.")
                install_qualified(numeric,qrec,a.out,nr,a.try_wide,frec if formatted else None)
                print("ACCEPT | source overlay created")
            elif a.json:
                print(json.dumps(dict(r,decimal=nr,qualification=qualified,formatting=formatted),indent=2))
            else:
                display(r);display_numeric(nr)
                if qualified:print('TOML configuration differences:', {k:len(v) for k,v in qualified['config_differences'].items()})
                else:print('Earlier record: no extended qualification.')
                if formatted:print("Fixed output:",formatted["comparisons_per_system"],"comparisons per OS,",formatted["results"]["qnx"]["candidate_errors"],"candidate differences on QNX")
        elif a.mode=="plan":
            m=model_at(ROOT/"record")
            if a.input.is_symlink() or not a.input.is_file() or a.input.suffix.lower()!=".c":
                raise ValueError("Select a regular C translation unit.")
            if a.out.exists() or any(p.is_symlink() for p in (a.out,*a.out.absolute().parents)):
                raise FileExistsError(a.out)
            unit,report=adapt_unit(a.input.resolve(strict=True),json.loads(a.contracts.read_bytes())[a.key],m)
            with tempfile.TemporaryDirectory(dir=a.out.parent) as temporary:
                stage=Path(temporary)/"plan"
                stage.mkdir()
                (stage/"adapted.c").write_bytes(unit)
                (stage/"generated.h").write_text(header(m))
                save(stage/"sites.json",report)
                stage.rename(a.out)
            for s in report["sites"]:print(f"{s['decision']:5} {s['function']}:{s['line']} {s['api']} {s['format']}")
        else:
            if sys.platform!="linux":raise ValueError("Use Ubuntu or WSL for a fresh target run; replay works on Windows.")
            missing=[n for n in ("qcc","clang-17","qemu-img","qemu-system-x86_64") if not shutil.which(n)]
            if missing:raise ValueError("Missing "+", ".join(missing)+". Source qnxsdp-env.sh and check the codelab prerequisites.")
            if not a.disk.is_file():raise ValueError("Supply an existing local QNX x86-64 raw disk.")
            if not a.seed:a.seed=secrets.token_hex(16)
            if a.out.exists() or any(p.is_symlink() for p in (a.out,*a.out.absolute().parents)):
                raise ValueError("Choose a new measurement directory without links.")
            out=a.out.resolve()
            if "," in str(out):raise ValueError("Choose a directory without commas.")
            out.mkdir()
            then=time.monotonic()
            print("1/5  Building and measuring native Linux and QNX probes.",flush=True)
            probes(out,a.disk)
            print("2/5  Selecting recipes, compiling callers and running QNX checks.",flush=True)
            measure(out,a.disk,a.seed)
            print("3/5  Recalculating application and calendar references.",flush=True)
            display(verify(out/"record"))
            nr=evaluate(out/"numeric-record")
            display_numeric(nr)
            print("4/5  Qualifying TOML source, decimal boundaries and QNX message timings.",flush=True)
            q=run_qualification(out,a.disk,a.seed)
            print("QNX config discrepancies, native and candidate:",len(q["config_differences"]["qnx-told"]),len(q["config_differences"]["qnx-tnew"]))
            print("QNX held-out boundary errors, native / bounded / exact:",q["boundary"]["qnx"]["held_errors"])
            print("5/5  Qualifying fixed decimal output and upstream executables.",flush=True)
            with tempfile.TemporaryDirectory(dir=out) as temporary:
                stage=Path(temporary)/"overlay"
                install_qualified(out/"numeric-record",out/"qualification-record",stage,nr)
                f=qualify_format(out,a.disk,a.seed or secrets.token_hex(16),stage/"tomlc99")
            print("Fixed output qualification:",f,flush=True)
            install_qualified(out/"numeric-record",out/"qualification-record",out/"accepted",nr,format_record=out/"format-record")
            print("ACCEPT | verified source written to accepted/")
            print(f"Completed in {time.monotonic()-then:.1f} s. Evidence: {out/'record'}")
        return 0
    except (OSError,ValueError,KeyError,IndexError,OverflowError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        print("REVIEW |",exc,file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
