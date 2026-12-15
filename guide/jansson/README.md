# Verify JSON number parsing near the largest finite binary64 value

<a name="qualify-a-json-reader-at-the-largest-finite-binary64-value"></a>

Jansson 2.14 can reject an entire JSON document if a C library conversion reports overflow. Follow one number through three loading APIs, inspect its stored bits and trace it back to JSON. Then compare the original and adapted versions of Jansson’s `json_process` CLI.

On QNX OS 8.0.0 in x86-64 QEMU, the original CLI returned the expected value for 24 of 44 valid documents. It returned a different value for 16 and rejected four. **The adapted CLI and all three adapted loading paths passed all 44 valid documents.** Each adapted loader preserved the value through both serializers. Every tested path rejected all four true overflows and all four syntax errors.

An offline `ACCEPT` reports the original decision in the supplied record. It grants no approval to a new build.

Across two runs with the same toolchain, Linux and QNX each reproduced their own output. All eight executable hashes matched across runs. Inspect the published [decision](../../jansson-record/decision.json) and [executable hashes](../../jansson-record/build.json).

![QNX Jansson CLI on 44 valid documents. Originally 24 correct, 16 wrong values and 4 false rejections. The adapted CLI correctly processed all 44 valid documents and rejected all eight negative controls.](cli-outcomes.png)

## Start with the recorded guest output

From the repository root, run the following with Python 3.11 or later. On Windows, use `py -3` or `python` in place of `python3` if it selects a compatible interpreter.

```sh
python3 -B workflow.py jansson --record jansson-record
```

Open [the original input documents](../../jansson-record/docs), [the Linux transcript](../../jansson-record/linux.txt) and [the QNX transcript](../../jansson-record/qnx.txt). Search for `@@RUN 2 appn` and `@@RUN 2 appc`. Record 2 contains `1.7976931348623157e308`. Under round-to-nearest, ties-to-even, its expected binary64 word is `7fefffffffffffff`. In this run, the original CLI rejected the document during number conversion. The adapted CLI wrote the expected finite JSON real. The record reports a separate process outcome for each document. A missing value is recorded as a rejection, separate from a difference in two observed words.

For the same document, inspect `bitsn` and `bitsc`. Each driver invokes `json_loadf`, `json_loads` and `json_loadb`. For accepted objects it reports the stored word, a string from `json_dumps`, and the stream produced by `json_dumpf`. The verifier checks each output against an exact rational reference and confirms that the fields following the number are preserved. Repeat with `1e309`, which must be rejected as numeric overflow. The [registered cases and criteria](qualification.json) cover 44 finite documents and eight rejection controls.

[Explore two more Jansson experiments](../qnx-impact/README.md). One Jansson program prints a pair of numbers. A separate experiment tests whether a change in a reading triggers a notification.

## Repeat on QNX 8

Use Linux with Python 3.12+, Clang 17, QEMU, licensed QNX SDP 8, and the x86-64 QNX 8.0.0 image and guest utilities listed in [step 2 of the calendar lab](../calendar-lab.md). Download the exact [Jansson source archive](https://codeload.github.com/akheron/jansson/tar.gz/684e18c927e89615c2d501737e90018f4930d6c5). Its SHA-256 is `3c4fce59bd814a9e63b4a98b4d4d031d4689a994afb87cbe9e5a22c7ff846c7c`. Source the SDK environment and point the following variables at the local files.

```sh
ARCHIVE=/path/to/jansson-source.tar.gz
DISK=/path/to/qnx-8-x86-64-raw-disk
OUT="$(mktemp -d)/trial"
python3 -B workflow.py jansson --archive "$ARCHIVE" --disk "$DISK" --out "$OUT"
python3 -B workflow.py jansson --record "$OUT/record"
```

Open `$OUT/record/source.patch`, `$OUT/record/site.json` and `$OUT/record/decision.json`. The original application source is built in a temporary directory. The selected change replaces one direct callee while retaining both original arguments. A successful run places `strconv.c`, `exact.h`, both license notices and the decision receipt in `$OUT/approved/`. To try the overlay in the pinned Jansson build, replace its `src/strconv.c` in a separate source copy and put `exact.h` beside it. To roll back, rebuild the original checkout. If a run stops, retain its diagnostic directory and choose a new output directory for the next run.

If you build twice with the same toolchain, compare the four executable SHA-256 values per platform in `$OUT/record/build.json`. The compiler maps the temporary build and source roots to fixed names in embedded file references.

## Inspect your own source

```sh
python3 -B workflow.py inspect --input /path/to/unit.c -I /path/to/headers -D FEATURE=1
```

The inspector uses the supplied include directories and simple preprocessor definitions to analyze the source. It flags macros, indirect calls, mixed or ambiguous bindings, and incompatible declarations. A trial identifies a source location to measure. The Jansson qualification command accepts only its pinned upstream archive. It does not qualify an arbitrary project or an interposed runtime symbol.

The archive includes Jansson's MIT notice. The QNX driver uses a disposable guest overlay, checks the transferred payload hashes and verifies the received transcript. File hashes detect changes relative to the supplied record. They are not independent platform attestations. Measurements here cover x86-64 QEMU, the C locale and the documented finite-value conversion scope. Native handling in other process contexts can differ.

---

[PVE](../../README.md) · [Other labs](../../CODELAB_EN.md#more-labs) · [Support matrix](../../guide/support.md)
