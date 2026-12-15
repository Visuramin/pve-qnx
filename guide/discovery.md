# Find and verify a decimal conversion fix

<a name="discover-and-check-a-decimal-repair"></a>

[Step 3 of the codelab](../CODELAB_EN.md#3-inspect-a-c-file) shows how to preview a change with `portlab.guide`. This guide covers that interface and the underlying `workflow.py` commands. Both use the same decision logic. For the YAJL experiment in step 4, follow the [terminal guide](console/README.md).

For a guided session, run `python3 -B -m portlab.guide` from the repository root. Choose **1** to inspect a recorded example offline, or **2** to prepare a project. Use a new output directory. The recorded example cannot authorize an export.

See [the mixed-contract lab](mixed/README.md) for decimal pairs, classified negative controls and export checks. Replay applies the original policy to V12 and V13 captures. A recorded `ACCEPT` describes the earlier run. To authorize an export, repeat selection and confirmation. Only fresh confirmation can set both `approval_issued` and `usable_for_export` in the machine-readable result.

The record budget covers 512 source-tree files, 11 fixed entries and two outputs per build for 128 production and three trace builds. Each source is still limited to 4 MiB. Large build receipts have a separate 64 MiB ceiling. A preview provides a size estimate. Actual output and diagnostics may still exceed the stream budget. Reduce the number of cases or split the project when asked.

## Choose a build

The guide accepts a standalone C file, a source directory, or a compilation database with `--root`. Use `init --list` with the project path, optional `--database` and a version 1 `--link` map to inspect configurations. Only a single C file without a database gets a default build. The fallback is Clang 17 C11 at `-O2` with libm. For several targets, pass an exact `--target` name. See the [build importer](import-project.md) for static libraries, Make transcripts, CMake metadata, host linking and exporting a narrower build contract.

A measured profile requires 1–64 compilation units, one configuration per file, a source snapshot of up to 512 files (4 MiB each), supported root-relative Clang 17 flags, explicit link order and optional final `-lm`. Use simple ASCII path components within the project. The enclosing folder may contain spaces and Turkish characters. Keep reviewed metadata, output directories and other builds outside the source tree. Do not use links. Discovery sets `_XOPEN_SOURCE=700` and adds `_QNX_SOURCE` on QNX. Check the recorded commands for the actual flags.

The guide saves original hashes and a selected snapshot. A changed source or header calls for a new profile. `verify` compares the supplied project and snapshot with the saved inventories. It does not authenticate an externally modified profile. Review the copied sources, every target assumption, the generated contract and the effective arguments before running anything.

<a name="state-behavior-independently"></a>

## Define expected behavior independently

Use distinct printable ASCII lines of 1–2,048 characters, up to 4,096 rows in one case array, partitioned into batches of up to 512 for execution. Each JSON case contains `input`, `expected` and `group`. The runner supplies a final LF on input. Each case launches a new process in a shared directory. Use a deterministic program with no dependence on prior files. The environment includes the C locale, UTC0, JSON_REAL_PRECISION=17 and HASHSEED=1. For each build on each platform, limit the combined capture to 640,000 bytes per batch. This includes standard output, diagnostics, captured file contents and record delimiters.

| Kind | Meaning of the expected string |
|---|---|
| `text` | One complete line. Omit the final LF. Include the business outcome if it is part of the contract. |
| `bytes-text` | Exact decoded UTF-8 text, including line breaks. |
| `json-real-array` | A single JSON real in an array. Supply its 16 lowercase hexadecimal binary64 digits. |
| `json-tree` | A complete JSON document. Objects ignore member order. Arrays preserve order. Duplicate keys are refused. Integer spelling and real type are distinct, signed real zero is preserved, and finite reals are compared as binary64 words. Different decimal spellings can agree. |
| `decimal-pair` | For two valid decimal fields, supply two comma-separated binary64 words in hexadecimal. For an empty field or `?`, expect empty standard output, `invalid pair\n` on standard error and exit status 2. See the [two-field example](mixed/README.md#try-a-two-field-sensor-line). |

The default is stdin to stdout with no arguments. For `--input file` read `sample`. For `--output file` write `answer`. Supply one literal `--arg` per argument, for example `--arg=--env`. Set `exit` and `stderr` for expected errors. Defaults are 0 and empty. File output can also specify exact `stdout`. The program must produce the configured output channel. Reserved frame delimiters and NUL are excluded.

For nested round trips, [prepare a JSON Lines draft](../portlab/roundtrip.py). Try one document from the repository root in Bash.

~~~sh
D=$(mktemp -d)
printf '%s\n' '{"reading":384.941}' > "$D/input.jsonl"
python3 -B -m portlab.roundtrip "$D/input.jsonl" --out "$D/draft"
python3 -B -m portlab.roundtrip "$D/draft" --check
~~~

Expect `DRAFT verified`. No application runs in this exercise. A draft assumes the output must preserve typed input. Validate this assumption before use. `--generate` varies real fields while retaining document shape. Inspect ranges, stored random seed and every batch. `--compare-to` checks a previous draft for overlap. `--check` validates the ordered cases and their field manifests. A passing batch covers only its own cases.

Define the reference calculation independently. PVE assumes no tolerance, and agreement with Linux alone cannot establish the expected result.

Reserve a separate set for confirmation. PVE rejects overlap in input strings, decimal spellings of real numbers, exact rational values or binary64 words. JSON integers count as structural metadata. The numeric check recognizes valid JSON real fields, bare decimal text and decimal fields followed by a pipe-separated hexadecimal snapshot. Other inputs can yield partial coverage, which blocks approval. Inputs that overflow the finite binary64 domain require a different contract.

## Understand selection and confirmation

The repair replaces eligible `strtod` callee tokens with the [decimal helper](../qualification/exact.h). The supported path needs nearest rounding and a period radix. Unsupported forms use the native result. Inspect the caller's error and floating-point requirements separately. The discovery path makes no universal exception-flag or performance guarantee.

1. Clang classifies calls. Mutable or ambiguous bindings can leave eligible neighbors in a preview while still blocking approval. Inspect `plan.json` and `preview.patch`. These show all eligible edits, including edits that might be unnecessary.
2. Search measures the unchanged original and all subsets for 1–6 calls. For 7–15 calls, it starts with the original, singletons, full set and individual deletions. For 16–63 calls, it starts with the original and the full set of edits. Each group contains sites that changed a conversion on the same failed input. A small active projection is enumerated if affordable. A missing witness blocks approval. A trace cannot rule out unobserved paths. The budget is 128 clean variants and at most three diagnostic builds per platform. Inspect `explored`, `space`, `unmeasured` and `waves` in the decision. An untested subset has no measured outcome.
3. A matching trial must pass Linux and QNX. Ties prefer fewer edits, fewer affected files, a smaller unified patch and a lower subset number. The common helper and license accompany every nonempty export. Timing does not break ties. Exhaustive minimality is limited to the configured calls, transformation, build and selection data. An adaptive result is the best observed trial unless every subset ran.
4. Confirmation rebuilds the locked production variants. A changed build, shared numeric data or missing witness blocks approval. On **each** dataset, each selected edit needs a production failure after removing that edit and a changed target conversion on the same row. Diagnostic builds must agree with production output. Traces identify the observed call, consumed extent and errno.
5. Fresh guided acceptance writes `approved/`, `REBUILD.md` and `handoff.json`. Use clean copies to rebuild and keep all notices. Roll back by rebuilding from the original with its original settings. A replay supplies read-only evidence and a patch for inspection.

The bundled V12 checker has a pinned historical replay exception. It measured removals during selection only. Its 96 confirmation records cannot establish that a fresh run meets the V13 requirements. The [earlier Jansson exercise](jansson/README.md) and [new typed document study](qnx-documents/README.md) have separate scopes.

## Existing CLI and exit codes

| Guided action | Existing interface or artifact |
|---|---|
| `example` | `workflow.py proof --example` with a new `--out`. The guide adds `findings.json`. |
| `init` | `workflow.py import-project` remains available for detailed import and host linking. A guide profile contains `build.json`, `io.json` and `cases.json` for discovery. |
| `preview` | `workflow.py discover --plan` with `--build`, `--io`, `--cases` and `--out`. |
| `search` | The same discovery inputs, omitting `--plan` and adding `--disk` and `--execute-reviewed`. |
| `confirm` | `workflow.py confirm` with the complete `--record`, independently retained `--expect-sha256`, separate `--cases`, `--disk`, `--execute-reviewed` and new `--out`. |
| Recheck | `workflow.py proof` takes `--record`, a new `--out` and an optional trusted `--expect-sha256`. An unpinned replay verifies consistency only. |

- **Exit 0 · PLAN or ACCEPT** — Inspect status, stage and origin. Only a fresh confirmation can issue the accepted source.
- **Exit 10 · KEEP** — Preserve the unchanged program.
- **Exit 11 · PROPOSED** — Store the seal independently and review before confirmation.
- **Exit 12 · REJECT** — Inspect the failed rows. No source is approved.
- **Exit 13 · REVIEW** — Resolve the reported path, source, comparison, evidence or search limitation. Retry with a new output directory.
- **Exit 14 · ENVIRONMENT** — Load the required tools or use offline replay.
- **Exit 2 · Command syntax error** — Check the relevant subcommand help. Historical commands may use their own status conventions.

Run from the extracted root. The guide prints one JSON decision on stdout and progress on stderr. Keep the original evidence and its independent seal together with your review notes. Anyone able to replace all inputs and their digests can create a new, internally consistent history.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
