# Trace a configuration value from text to QNX memory

**Audience** · A C developer porting a parser or comparing serialized results. **Time** · Allow 10–15 minutes for replay. Fresh execution additionally requires a configured Linux/QNX host. **Outcome** · Read a binary64 mismatch, reject a failed candidate and produce a source overlay you can inspect.

## 1. Read the same value on two systems

Extract the package into a new directory. Open a shell beside `workflow.py`. Use Python 3.11 or newer. On Windows, `py` may replace `python`.

```sh
python -B workflow.py doctor
python -B workflow.py review --out first-review
```

Open **first-review/evidence.html**. The sibling **approved** directory contains the matching source overlay. Both outputs become visible together after the checks finish. Under **TOML configuration**, select **tomlc17**. Enter **384.941** in the search box. Read the original and adapted hexadecimal words. If the box is empty, clear the differences-only filter. Change the library to **tomlc99**. Both versions parse entire configuration documents. The additional 64 generated values use different seeds for each version. In **JSON catalog**, find the same decimal in the depth field of event **us6000m0w6**. Its reference ends in **1893** and the original QNX word ends in **1894**. The difference matters to byte-for-byte replay. Its geophysical impact was not measured.

![The interactive configuration evidence](guide/config-replay.png)

## 2. Ask the source what it calls

On a Linux host with Clang 17, run the following commands. Offline learners can open `qualification-record/trial.json` for the saved decisions and `qualification-record/modern.patch` for the exact edit.

```sh
python3 -B workflow.py inspect --input qualification/upstream/tomlc17/src/tomlc17.c
python3 -B workflow.py inspect --input qualification/upstream/tinyexpr/tinyexpr.c
```

The first command yields **TRIAL**, the containing function, a byte range and the source digest. The second yields **REVIEW**. Predict what an automatic text replacement might do to a different parser. PVE changes only admitted calls in the supported pinned sources. The original arguments including the end pointer stay in place.

![How observation and source acceptance fit together](guide/qualification-path.png)

## 3. Make the tempting repair fail

```sh
python -B workflow.py overlay --try-wide --out rejected-wide
python -B workflow.py overlay --out approved
```

The first command exits 2. Check that the output directory was never created. Doubling the conversion precision still missed eight of 110 JSON calibration inputs. The second command prints **ACCEPT**. Open `approved/decision.json`, `approved/tomlc17/tomlc17.c` and the corresponding original. Check that the four library directories carry their licenses. To compile the changed TOML source, include the overlay root in your header search path. The TOML and JSON helpers have different validated domains.

## 4. Test the numerical contract

In **Conversion limits**, compare the native, earlier bounded and integer-ratio results on 128 held-out strings. The six selection inputs were separate. The integer path rounds to nearest, ties to even, for supported decimal tokens, including subnormals. The probe captures the consumed prefix, errno and flags. Other rounding modes, an unsupported radix or an unsupported token use the native result. Up to 800 coefficient digits and the bounded token length apply. Read `qualification/exact.h` for its guards. Separate libc calls can differ in raw flag bits. Inspect the same-call measurements to see what the wrapper changed. In Linux with Clang 17 and the MPFR runtime, optionally cross-check the conversion and host oracle:

```sh
python3 -B -m qualification.crosscheck --count 4096
```

## 5. Boot the target and reproduce the decision

Use a licensed QNX OS 8.0.0 x86-64 raw disk, QNX SDP 8 and Ubuntu with Clang 17, Linux development headers, qemu-img and qemu-system-x86_64. See the [guest setup and baseline exercises](guide/calendar-lab.md). The image must boot to the documented serial shell and provide the required utilities. Use a new output directory on the Linux filesystem.

```sh
. "$HOME/qnx800/qnxsdp-env.sh"
DISK="$HOME/cci-qnx-target/output/disk-qemu"
RUN="$(mktemp -d)/run"
python3 -B workflow.py run --disk "$DISK" --out "$RUN" --seed lab-independent-2
python3 -B workflow.py replay --record "$RUN/record"
python3 -B workflow.py report --record "$RUN/record" --out "$RUN/report.html"
python3 -B -m unittest discover -s tests -v
```

The runner builds for both systems and boots four disposable overlays. It decides among calendar recipes, tries numerical candidates and tests library calls, then qualifies the TOML programs and measures messaging. Only a successful run creates `accepted/`. Remove the seed option to obtain new held-out data. Counts for the generated inputs and timings can change. The archived USGS inputs stay fixed.

## 6. Interpret the QNX timing

Open **QNX messaging**. Compare median, p95 and p99 round-trip latency with throughput in values per second. Batching 390 values requires 25 exchanges at up to 16 per message. This is 93.6% fewer exchanges. The timing experiment alternates batch order, discards the first pair, validates payloads in another process, and tests an empty-channel timeout. The guest scheduler and host affect the tails.

**Knowledge check** · Why can a candidate match the whole catalog and still fail? The catalog does not span the midpoint cases. Why does a successful Clang discovery say TRIAL? Only execution and independent comparisons can admit the resulting source. How would you test safety on a different architecture? Rebuild both variants, run the same target and application controls, then compare the actual records.

## 7. Return to the original and clean up

If you compiled a separate application with the overlay, select the original upstream source and include paths in its build configuration and rebuild. PVE leaves those originals in the package. Before reclaiming space, keep the run's four evidence directories together: `record/`, `numeric-record/`, `qualification-record/` and `format-record/`. To check the saved copy, run `python3 -B workflow.py review --record /path/to/saved/record --out restored-review` from the project root. Open `restored-review/evidence.html` before removing any original captures. The run directory contains generated builds and captures. Once you have checked its path and retained the evidence you need, you can remove that experiment's directory and the offline report you created. The licensed SDK and original QNX disk are separate.

The calendar rollback rule comes from the scheduling caller. A rejected update must retain its previously accepted shift. In that test the expected times are 07:45 and 17:30:00. A different caller can have a different contract. The QNX and Linux observations alone do not establish a C or POSIX standards violation.

## 8. Reproduce a fixed-output difference

Open **Fixed output** in the report. The same binary64 bits for `5e+22` produce different native `%f` text. The original QNX result ends in 5695. The exact integer encoded by the bits ends in 5696. The native `%e` and `%g` columns provide supplementary controls.

```sh
python3 -B workflow.py overlay --out fixed-overlay
clang-17 -std=c11 -D_XOPEN_SOURCE=700 -Ifixed-overlay -Ifixed-overlay/tomlc99 fixed-overlay/tomlc99/toml_cat.c fixed-overlay/tomlc99/toml.c -lm -o fixed-cat
./fixed-cat qualification/upstream/tomlc99/stdex/float1.toml
```

The line for `flt4` should contain `49999999999999995805696.000000`. The fourth QNX guest repeats this check. Inspect `format-record/qnx-fixed.txt` for candidate and native strings. The exact reference reconstructs each finite value as a rational and rounds it once at the requested precision. The helper handles up to 18 places and a dot radix. The two adapted sites use six places. Infinity and NaN use lowercase spellings and retain the sign bit. Other call sites keep their original behavior.

| Symptom | Next action |
|---|---|
| Output path exists | Choose a fresh path. Retain the earlier output for comparison. |
| Source or record digest disagrees | Recover the pinned copy and examine the difference before running again. |
| Clang, qcc or QEMU missing | Run doctor in the same Linux shell after sourcing the SDK. Offline replay works independently. |
| Serial boot times out | Check image architecture, startup marker and guest utilities in the calendar lab. Retain the serial log. |
| No row appears | Clear the text search or differences-only checkbox. Use the fixed USGS document for a deterministic example. |

[JSON and source exercises](guide/json-lab.md) · [Calendar exercises and guest prerequisites](guide/calendar-lab.md) · [Upstream licenses](THIRD_PARTY.md)


## Read a fresh target result and know when to stop

Obtain the licensed [QNX SDP and target image through QNX Everywhere](https://qnx.software/en/developers/get-started/qnx-everywhere). Follow the [QNX SDP 8 quick start](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/about.html) before the fresh-run exercise.

In **Fixed output**, compare the Linux and QNX rows for `5e+22`. Check the stored word, then the last integer digit. In the newer **Lua experiment**, the same input also prints a different last digit. Follow the [eight-input exercise](guide/lua/README.md) and inspect all rows. Which discrepancy disappears when reading only the printed six-place value?

Use this sequence when reviewing a result. **REVIEW** keeps unsupported code for manual analysis. **TRIAL** identifies a source location. A generated overlay or diff identifies the change. Build records identify compiler success. The QNX capture, independent expected output and acceptance receipt together establish target qualification. A rejected alternative leaves the original source available. Work in a new directory for each run. To roll back, point your build back to the original tree. If a fresh run is interrupted, retain its partial directory for diagnosis and retry in a new directory. An incomplete run cannot supply a complete review bundle.

The three-command replay, report and overlay workflow and the single review command produced identical bytes in 19 files across three paired runs. The medians were 2.05 and 0.76 seconds on the same Linux host. Both paths used existing QNX observations. Neither ran a compiler or transferred files. [Individual measurements and output digests](guide/review-comparison.json).

## Follow one JSON number through the original application

Use the [Jansson exercise](guide/jansson/README.md) to trace the largest finite binary64 value. Compare the upstream process exit code, the word stored by each loading API and the decimals emitted by each serializer. The exercise includes the capture, the exact upstream revision, instructions for a new guest run, and the accepted one-call source change.

Run `python -B workflow.py jansson --record jansson-record`. In the QNX output, find the 16 finite documents for which the original CLI wrote an incorrect value and the four for which it returned a parse error. The qualified CLI produces the expected value for all 44 finite documents. To check the other eight cases, open the [decision record](jansson-record/decision.json) and find `cli_overflow_rejected` and `cli_syntax_rejected` under the QNX candidate. Each count is four. Compare the CLI rows with the values stored by the file, string and buffer loaders in the [guest transcript](jansson-record/qnx.txt).
