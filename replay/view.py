"""Write a self-contained view of the checked YAJL recordings."""
import argparse
from pathlib import Path
import subprocess
import sys
import check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New .html file")
    dest = parser.parse_args().out
    if dest.suffix.lower() != ".html" or dest.exists():
        parser.error("Choose a new .html file. Existing files will be preserved.")
    if subprocess.run([sys.executable, "-IB", str(check.HERE / "check.py"), "--source"]).returncode:
        sys.exit("Report withheld. Check the message above and use a clean copy of this revision.")
    sheet = check.load("confirm")
    rows, _ = check.expected(sheet["contract"], 48)
    samples = {key: sheet["measurements"][sheet["streams"]["qnx"][key]["sample"]]
               for key in check.LABELS}
    data = dict(ref=rows, builds=samples, names=check.LABELS,
                inputs=[r["input"] for r in sheet["contract"]["rows"]])
    sys.path.insert(0, str(check.HERE.parent))
    from portlab.offline_report import publish
    publish(check.HERE / "view.html", dest, "const data=/*RECORDS*/null", data)
    print("Open", dest, "in a browser.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Report withheld. {exc}")
