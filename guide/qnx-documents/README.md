# Did the whole document survive?

A configuration can still parse after a real-valued field changes. In this example a nested `scale` arrived as `843.72247931069586002195137552917003631591796875`. The original QNX CLI read `408a5dc7a33b9bcf`. A nearest-even binary64 reference gives `408a5dc7a33b9bce`. PVE changed one conversion. The other fields, JSON types and document structure remain part of the test.

## Recompute the evidence offline

From the source root, use Python 3.11 or newer. On Windows use `py -3` in place of `python3`.

```sh
python3 -B guide/qnx-documents/fields.py
```

The [record](nested.json) contains the input and all four real program outputs for each document. The [independent checker](referee.py) rounds integer ratios with quotient, remainder and a ties-to-even decision. It checks every field and distinguishes integers, real numbers, strings, booleans and signed zero. Object order and whitespace have no significance. This is a replay of captured data. It neither boots QNX nor signs the evidence.

| Matching documents | Selection → confirmation |
| --- | ---: |
| QNX original | 2/24 → 3/48 |
| QNX adapted | 24/24 → 48/48 |
| Linux, each build | 24/24 → 48/48 |

A single document can contain several incorrect fields. On QNX, the edit reduced the number of incorrect real fields from **52 of 120 to zero** in selection and from **103 of 240 to zero** in separate confirmation.

The confirmation set has 192 distinct real values. One real occurs twice in each document. No real word overlaps selection. A different shape uses a nested device, a readings array, a factor and metadata. The CLI is the unmodified entry point of Jansson 2.14, built with its library as 13 C units. This extends the earlier one-real array exercise in the same program. The inputs are generated test documents. No customer deployments were evaluated.

## Prepare your own typed contract

Use this only for a program expected to preserve a complete JSON document. Review every assumption. A converter that intentionally rounds, filters or renames fields needs its own contract.

```sh
T=$(mktemp -d)
printf '%s\n' '[1.25, -0.0, 7]' > "$T/sample.ndjson"
python3 -B -m portlab.roundtrip "$T/sample.ndjson" --out "$T/draft"
python3 -B -m portlab.roundtrip "$T/sample.ndjson" --generate 20 --compare-to "$T/draft" --out "$T/other"
python3 -B -m portlab.roundtrip "$T/other" --check
```

Inspect `$T/draft/index.json` for field pointers, exact words, the seed, chunk order and hashes. Each `cases-0000.json` is a case file. Supply `--kind json-tree` to the guide when importing an application. The generator varies decimal values, preserves integer metadata and repeats equal tokens within a document. Generated values may exceed a business limit. Check them before use. Use a fresh, separate process to prepare independent acceptance data and freeze its digest before selecting a patch. Batches are verified separately. No automatic approval spans multiple batches.

## Fresh nested CLI exercise

Use a licensed x86-64 QNX OS 8.0.0 QEMU disk, QNX SDP 8 and Clang 17 on Linux. Review the [execution boundary](../discovery.md). Use the [pinned Jansson sources and notices](../jansson/README.md). Supply `PVE_JANSSON` and `PVE_DISK` as local file paths. Run only reviewed programs and use new output directories.

```sh
python3 -B examples/discovery/challenge.py nested-input --archive "$PVE_JANSSON"
python3 -B workflow.py discover --build nested-input/documents-build.json --io nested-input/documents-io.json --cases nested-input/documents-cases.json --plan --out nested-plan
```

Review the calls and patch. The first execution should return 11, meaning PROPOSED. Save its printed seal separately. This command runs the application on both systems.

```sh
python3 -B workflow.py discover --build nested-input/documents-build.json --io nested-input/documents-io.json --cases nested-input/documents-cases.json --disk "$PVE_DISK" --execute-reviewed --out nested-search
```

To reproduce the published input set, prepare `nested-confirm.json` in a fresh temporary directory. These values are now visible, so a repeated test cannot establish new independence. Set `PIN` to the exact selection seal retained from your own run.

```sh
C=$(mktemp -d)
python3 -B -c "import json; from pathlib import Path; rows=json.loads(Path('guide/qnx-documents/nested.json').read_bytes())['confirmation']['rows']; print(json.dumps([dict(input=x['input'],expected=x['input'],group='nested-reserve') for x in rows]))" > "$C/nested-confirm.json"
python3 -B workflow.py confirm --record nested-search --expect-sha256 "$PIN" --cases "$C/nested-confirm.json" --disk "$PVE_DISK" --execute-reviewed --out nested-check
python3 -B guide/qnx-documents/referee.py nested-search nested-check
```

Check both the selection and the fresh confirmation result. Only a fresh accepted confirmation exports source. Reverting the single edit restores the original conversion call. Keep your original tree and rebuild it for rollback. The checker requires the original guest serial logs. A logged duplicate byte is reported separately and requires the original socket output and matching guest digest.

## Two senders and a receiver

The optional QNX exercise below runs only on the pinned nested selection fixture and a reviewed toolchain. It rebuilds the CLI and checks the binary digests, compares a wider floating-point intermediate, transfers the clean CLI output through two local QNX sender processes and checks the five-word snapshot at the receiver. The adapter reads only the known fixture schema. Native Jansson does not contain this messaging code.

```sh
python3 -B guide/qnx-documents/measure.py nested-search "$PIN" "$PVE_DISK" nested-impact --execute-reviewed
```

Read `review.json` for the frame counts, refusal controls, paired process timings and input hashes. The timing includes launching the CLI and file I/O. Use the local guest only as a development target. This exercise does not establish a real-time deadline, physical hardware latency or a guarantee for arbitrary JSON values.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
