"""Publish a complete offline report without replacing an existing path."""
import json
import os
from pathlib import Path
import tempfile


def publish(template, output, assignment, data):
    """Require the matching data slot, then publish only after closing the file."""
    if output.suffix.lower() != ".html":
        raise ValueError("Choose a new .html file.")
    if not output.parent.is_dir():
        raise ValueError("Choose an existing folder for the report.")
    page = template.read_text(encoding="utf-8")
    marker = assignment.split("=", 1)[1]
    if (page.count(marker) != 1 or page.count(assignment) != 1
            or not page.startswith("<!doctype html>")
            or not page.rstrip().endswith("</html>") or "</script>" not in page):
        raise ValueError(f"Restore {template.name} from the same checkout and retry.")
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    content = page.replace(marker, payload).encode("utf-8")
    staging = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".pve-", delete=False) as f:
            staging = Path(f.name)
            if f.write(content) != len(content):
                raise OSError("Incomplete report write")
            f.flush()
            os.fsync(f.fileno())
        # A concurrent writer may have created output since the CLI check.
        # Both operations below fail if the destination is occupied.
        try:
            if os.name == "nt":
                os.rename(staging, output)
                staging = None
            else:
                os.link(staging, output)
        except FileExistsError as exc:
            raise FileExistsError("Use an unused report filename. Existing files are preserved.") from exc
        except OSError as exc:
            raise OSError("Cannot publish here. Choose a writable local folder "
                          "that supports exclusive file creation.") from exc
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)
