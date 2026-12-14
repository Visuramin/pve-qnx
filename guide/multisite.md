# Choose decimal calls in your own C file

When a record has two numeric fields, correcting just the first conversion can still leave the second value wrong. Use `scan` to locate both calls, compare a single edit with a full trial, and decide what to measure.

## Try a pair of readings

From the repository root on Linux or WSL, use Python 3.11+ and `clang-17`. Choose a new output directory for each trial.

```sh
src=examples/telemetry/pairs.c
python3 -B workflow.py scan --input "$src"
python3 -B workflow.py scan --input "$src" --site 2 --out trial-finish
python3 -B workflow.py scan --input "$src" --site 1 --site 2 --out trial-both
cat trial-both/source.patch
```

In `record`, site 1 reads `start` and advances `comma`. Site 2 reads `finish` and advances `end`. Compare the two patches. Check that each original argument, validation branch and trend comparison remains in place. Omitting `--site` with `--out` selects all eligible sites.

## Interpret the result

| Field | Meaning |
|---|---|
| `source_sha256` | SHA-256 of the original C file, including any byte-order mark and original line endings. Check this before reusing a selection. |
| `sites` | References ordered by original source position. Line numbers start at 1. A byte range starts at `offset` and ends just before `end`. |
| `TRIAL` | A direct call is eligible for a proposed edit. With `--out`, Clang also preprocesses and compiles both host objects. |
| `REVIEW` | Read the reason. Examples include macro expansions, indirect references, unsupported declarations and unevaluated expressions. A macro position can refer to its invocation. |
| `header_references` | Calls or references outside the main unit remain untouched. Inspect these files separately. |
| `UNMEASURED` | The preview executes no application code. Compare real outputs before using the changes. |

## Use project headers and build switches

For your own project, substitute your C file, include directory and feature definition in the following example.

```sh
python3 -B workflow.py scan --input sensor.c -I include -D ENABLE_SENSOR=1
python3 -B workflow.py scan --input sensor.c -I include -D ENABLE_SENSOR=1 --site 1 --out sensor-trial
```

Repeat `-I` and `-D` for additional directories or simple macro definitions. The host uses C11 and `_XOPEN_SOURCE=700`. Scan again after editing the source, headers or build options. IDs apply to the selected configuration only. Conditional compilation can change both the list and the numbering.

Use a regular `.c` file with a simple ASCII filename. Keep headers and sources stable until the command finishes. The trial preserves the source basename for `__FILE__` and restores line numbers with `#line`. A file that already supplies line mappings needs manual review. Existing output paths and attempts to reapply the adapter are refused.

The scanner follows direct calls, including parentheses and nested arguments. It does not infer runtime reachability, trace function pointers or prove the identity of symbols in a final linked executable. It skips some obvious inactive branches. A successful trial checks selected token ranges, active preprocessed user text including local headers, helper binding and object compilation. Check the real target build separately, especially when system headers or compiler options differ.

An active feature-test switch such as `#define _GNU_SOURCE` inside your unit or a local header can change system declarations when the trial includes `exact.h` first. The tool requests review in that case. It also reserves the `pve_` and `PVE_` name prefixes to avoid silently rebinding unrelated functions and treats incompatible pointer arguments as compile errors.

## Review, measure and roll back

Open `receipt.json` for selected IDs, local build paths, compiler flags and hashes. Keep these paths private when sharing a report. Inspect `source.patch` and keep `adapted.c` beside `exact.h` and `PVE-LICENSE`. Preserve all original source notices. Use the original include paths and link the math library as needed.

The helper uses libc for token boundaries and error reporting. It attempts nearest-even correction for supported decimal inputs under the dot radix. Measure both versions against independent expectations, including rounding boundaries, control inputs, end positions and application decisions. To roll back, build the untouched original unit again.

For the earlier single-call command, see [the original preview guide](source-preview.md). The [two-reading source](../examples/telemetry/pairs.c) shows why a paired record needs both positions reviewed.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
