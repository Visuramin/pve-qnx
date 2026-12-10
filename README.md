# PVE · Date portability on QNX 8

A date parser can compile on QNX and return a different weekday from the same call on Linux. PVE is a command-line tool for porting engineers. It compares the return position, error number and nine calendar fields from fixed `strptime` probes, then lists each input that needs review.

## Try the recorded QNX experiment

Run this from the repository root using Python 3.11 or later. The command verifies the SHA-256 digests of the included observations and recomputes the report offline.

```sh
python -B pve.py
```

The measured QEMU guest ran **QNX OS 8.0.0 on x86-64**. Of 40 cases tested with two initial error values each, **11 differed** from Linux. For `2024-02-29`, Linux consumed ten characters with `%F`. The guest returned a null pointer. Expanding the format to `%Y-%m-%d` consumed all ten characters on both platforms. Linux set the weekday and day of year to 4 and 59, while QNX left both fields at zero.

## Measure another build

Use the [English codelab](CODELAB_EN.md) to cross-build the probes, run them in your QNX guest, and collect a matching Linux reference. Pass those two directories to the same command. Each directory holds `facts.stdout` and `observer.stdout`.

```sh
python -B pve.py --source path/to/linux --target path/to/qnx
python -B pve.py --source path/to/linux --target path/to/qnx --json
python -B -m unittest discover -s tests -v
```

`REVIEW` means at least one case differs. Use the printed query, error seed and field values to reproduce it. `MATCHED_OBSERVATIONS` means every included row agreed. Both are completed comparisons and exit 0. Invalid or incomplete captures exit 2. A SHA-256 digest identifies the input bytes. The capture's origin depends on the operator's build and target session.

The comparison covers the C locale and little-endian x86-64 Linux/QNX 8.0 captures from the included probes. The public component measures and explains behavior. The repository contains its complete source, the query set, recorded measurements and tests.
