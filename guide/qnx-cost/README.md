# Follow an archive decision across two QNX processes

Start with the [reviewed four-unit application](../../examples/archive/README.md). The input is a line with three decimal fields and a binary snapshot. A single changed bit can turn a correct `MATCH` into `CHANGED`. This exercise measures the original and fully adapted application on the same 120 historical rows. It does not select a repair.

## Inspect the offline checks

From the repository root with Python 3.11 or newer, run

```sh
python3 -B -m unittest discover -s tests -p 'test_cost12.py' -v
```

These are synthetic counterexamples for the reviewer. They exercise broken return codes, missing samples, altered serial output, changed message contents and two statistics that can diverge.

## Run on a reviewed local guest

Use the project's Linux x86-64 toolchain with Clang 17, binutils, QEMU and a licensed QNX SDP 8 environment. The local QNX 8.0.0 raw disk must support the serial and transfer steps in [target.py](../../portlab/target.py). Set `DISK` to that file and `WORK` to an existing empty directory outside the source tree. Keep the host lightly loaded. Review all application and probe sources first. Each capture starts one disposable guest. The output and scratch directories must be new.

```sh
python3 -B guide/qnx-cost/observe.py --execute-reviewed --disk "$DISK" --output "$WORK/run01" --scratch "$WORK/build01"
python3 -B guide/qnx-cost/supplement.py --execute-reviewed --disk "$DISK" --prior "$WORK/run01" --output "$WORK/context01" --scratch "$WORK/build02"
python3 -B guide/qnx-cost/review.py "$WORK/run01" "$WORK/context01"
```

1. `observe.py` builds the original and adapted application for each OS. It checks the fixed compiler arguments against the original build record and generates separate stack estimates.
2. `supplement.py` rebuilds the QNX binaries and requires matching digests. It calls the platform’s `strtod` directly and samples the clean application at input milestones.
3. `review.py` reads local evidence using the same reviewed source tree. It compares both captures with historical application output.

A different toolchain, header or ABI may require a new baseline review. Keep a failed run’s directory for diagnosis and choose a new one for each attempt.

## Read the evidence

* In `$WORK/run01`, find the first line where `qnx_native.txt` and `qnx_trial.txt` differ. Read the same line in [`examples/archive/record/inputs`](../../examples/archive/record/inputs). The expected snapshot follows the last pipe. Line 1 corresponds to receiver ID 0 in `qnx-receiver.txt`.
* In `qnx-receiver.txt`, each sender reads the actual clean CLI output. A separate process receives three 64-bit words, reads the snapshot from its own input file, recomputes the decision and replies. For an invalid row, the receiver checks that all three words are zero before replying `INVALID`. The reviewer checks it against the recorded contract. A truncated frame must return `EINVAL`. An empty channel must time out with `ETIMEDOUT`. This is a local ABI demonstration. It measures no network or IPC latency.
* In `qnx-context.txt` and `linux-context.txt`, compare locale, type widths, rounding and consumed token length. Each `OBS` line records row, column, word, byte count, errno and finite status. The reviewer checks finite numeric rows against the original CLI words and an independent Python rational conversion.
* Inspect `observations.json` for source and binary digests, compiler and linker calls, stage durations and host load. The reviewer checks the serial payload against captured result bytes. It relies on the integrity of the review package and provides no external attestation.
* Timings in each `*-batch.txt` span fork through wait, including execution and redirected I/O. Each child handles the same 120 lines. A warmup precedes 18 alternating pairs. Every result must match its clean reference byte for byte. The primary overhead is `100 * (median(adapted_i / original_i) - 1)`. The ratio of separate medians is secondary. Treat differences smaller than the reported clock resolution with caution.
* Memory is sampled separately before EOF. `ASINFO` reports QNX process RSS. `PAGES` reports mapped pages. Mapped stack includes pages the platform may preallocate. Compiler estimates describe individual functions. A measured sample maximum, a true peak and stack high-water usage answer different questions. A zero QNX `wait4` memory counter with positive process RSS leaves peak usage unknown.

The x86-64 QNX guest runs locally in QEMU. These observations cannot establish hardware latency or a worst-case bound. No library optimization is accepted from this exercise.

## Origin

These probes, the capture and review scripts, this guide and `tests/test_cost12.py` were written for this repository under its [MIT license](../../LICENSE). They reuse the archive's existing source and data, whose third-party notices remain with those files. No SDK headers, disk images or guest executables are bundled.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
