"""Write a self-contained view of the checked YAJL recordings."""
import argparse
import json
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
    payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    template = (check.HERE / "view.html").read_text(encoding="utf-8")
    with dest.open("x", encoding="utf-8") as file:
        file.write(template.replace("/*RECORDS*/null", payload))
    print("Open", dest, "in a browser.")


if __name__ == "__main__":
    main()
