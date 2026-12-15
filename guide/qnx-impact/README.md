# How numerical discrepancies affect output and notifications

<a name="two-different-failures-in-a-numbers-journey"></a>

This optional study uses two upstream programs from the pinned Jansson 2.14 archive. It requires an inspected local archive and never downloads one. Keep Jansson's MIT license and the original source notices with both programs.

* **Display.** Feed an array of two decimal reals to the interactive `examples/simple_parse.c`. Check the complete transcript, including prompts, and a separate malformed input. A candidate succeeds only if each intermediate binary64 word and each printed line agree with the reference on Linux and QNX. One correct-looking line can hide a wrong word.
* **Notification.** Run `test/bin/json_process.c --env` at precision 17 on arrays of five readings. Pass the actual QNX output files to two PVE senders. The receiver compares each record with a previous five-word snapshot. Half the records must signal a change, by exactly one adjacent binary64 value in one field. This is a separate consumer experiment. The interactive display does not drive the senders.

The study uses the PVE decimal reader and one additional Clang AST check for a direct, standalone `printf` with a restricted literal prefix and exactly one `%f` followed by a newline. It considers the four subsets of the two eligible operations, with trace-free and instrumented builds. It preserves the argument expressions. No input supplies call offsets, masks or the preferred operation. These are purpose-built contracts for two reviewed entry points. The result cannot authorize export from the general project workflow.

## Two-scale result

The table counts documents whose printed output on QNX matched the reference. The [record](observations.json) lists binary64 mismatches separately. To [qualify](referee.py#L166-L170), a candidate had to get every value and every output right on both Linux and QNX. The two-scale generator is `wide.py`.

| Edits | Correct output · selection → confirmation |
| --- | ---: |
| None | 0/24 → 0/48 |
| Reader only | 0/24 → 0/48 |
| Formatting only | 7/24 → 19/48 |
| Both | 24/24 → 48/48 |

Removing the reader edit cost 29 output matches in confirmation. Removing the formatting edit cost all 48.

In a separate trial with smaller magnitudes, the selected reader-only candidate failed on four of 48 reserved documents. PVE rejected it. The two-scale trial used a separate reserve.

The separate notification experiment detected all 24 true changes and eliminated 24 false alarms among 24 unchanged inputs. These records come from the other upstream executable and the PVE message adapter.

## Repeat locally

Use the source root on Linux x86-64, Python 3.12, Clang 17, Git, QNX SDP 8 with the qcc environment active, QEMU and a reviewed QNX 8 x86-64 raw base image. Provide paths in `ARCHIVE` and `PVE_DISK`. The archive digest is in [the Jansson plan](../jansson/qualification.json). Use fresh directories for every attempt. Serialize guest access with other users of that disk. Run the programs only after reviewing their sources.

```sh
T=$(mktemp -d)
python3 -B guide/qnx-impact/wide.py "$T/corpus"
python3 -B guide/qnx-impact/stage.py --archive "$ARCHIVE" --disk "$PVE_DISK" --corpus "$T/corpus" --stage selection --out "$T/discovery" --execute-reviewed
```

Check `$T/discovery/lock.json`. Continue only if the status is `PROPOSED`. Save the selection digest separately. Keep the same shell open for the reserve and rebuild steps.

```sh
pin=$(sha256sum "$T/discovery/lock.json" | cut -c1-64)
python3 -B guide/qnx-impact/stage.py --archive "$ARCHIVE" --disk "$PVE_DISK" --corpus "$T/corpus" --stage reserve --out "$T/measured" --selection "$T/discovery" --pin "$pin" --execute-reviewed
python3 -IB guide/qnx-impact/referee.py "$T/measured" "$T/discovery"
```

The corpus generator writes new random seeds before the search. Once you inspect the reserved inputs, use them only for regression testing. A normal command exit reports successful data collection. Read the actual decision in `lock.json`. A failed run can leave diagnostic files without a lock. Discard that output directory as a result. Never mix two experiments.

If a candidate printed every selection row correctly but later failed the display check, inspect the rejected measurement with `python3 -IB guide/qnx-impact/diagnose.py "$T/discovery" "$T/measured" "$T/corpus" "$pin"`. This requires complete raw captures and the absence of a confirmation lock. It reports the first failing row under the original selection. Another variant that happens to pass on those same inputs must not be promoted from this diagnostic.

**Which magnitudes are covered?** The `wide.py` command above pairs a signed input near a rounding boundary with a decimal whose fixed expansion can span over 60 digits. For an independent trial at smaller magnitudes, repeat the steps in a fresh temporary directory with `reserve.py` in place of `wide.py`. Both use the same two-field schema and four production variants. Look at `observations.qnx` in each `review.json`. A nonzero `read_mismatches` signals a problem before printing. Correct reading with remaining `error_rows` signals a problem in the transcript. Compare a candidate with one operation removed to establish which operation mattered.

Run the optional TinyExpr control by adding `--tiny PATH` to **both** stages. Supply the pinned LF versions of `repl.c`, `tinyexpr.c`, `tinyexpr.h` and `LICENSE` from ba2e32b. The upstream REPL uses its own number parser. This control observes output only. For a separate test of a reader edit, see the [TinyExpr calculator study](../threshold/README.md). See [third-party notices](../../THIRD_PARTY.md).

## Rebuild independently

For a `MEASURED` result, inspect the source differences and retain the measurement digest separately. This optional check uses no PVE Python imports. It verifies the upstream archive, applies the reported changes to a disposable copy and then reverses them in another directory. It recompiles all three trees on both platforms and runs only the Linux builds. All three trees are temporary.

```sh
accepted=$(sha256sum "$T/measured/lock.json" | cut -c1-64)
python3 -IB guide/qnx-impact/replay.py "$T/discovery" "$T/measured" "$T/corpus" "$accepted"
python3 -IB guide/qnx-impact/rebuild.py "$ARCHIVE" "$T/measured" "$accepted" --execute-reviewed
```

The fixed-decimal console study covers bounded finite normal values, C locale, nearest-even and an output path that ignores the return value and floating-point exception flags. The QNX message check covers one local node, two concurrent senders, one receiver, one tightly constrained input schema and deliberate protocol errors. It measures no physical hardware latency, maximum throughput or field impact. Data hashes support consistency checks and carry no external attestation.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
