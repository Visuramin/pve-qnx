# Repair a one-ULP rounding difference in two JSON libraries on QNX

A replay pipeline compares stored binary64 words. It reads the same historical GeoJSON response on Linux and QNX. Both parsers succeed and display familiar decimal values. Will their stored words agree? In this lab you will inspect an actual catalog field, evaluate candidate implementations, build the libraries, run them in a QNX guest and see a plausible alternative rejected.

![Compare binary64 values on Linux and QNX, select a conversion on calibration inputs, then locate the reader with Clang and build with qcc. QNX IPC carries the results for independent checks on held-out inputs.](numeric-workflow.png)

## 1 · Read a real document

Unzip the source package and open a shell in the directory containing `workflow.py`. Windows and Linux can replay the results with Python 3.11 or newer. On Windows, use `py -3` or `python` in place of `python3` if it selects a compatible interpreter. Use a new filename for each report.

```sh
python3 -B workflow.py replay
python3 -B workflow.py report --out evidence.html
```

In your browser, open `evidence.html`. Under **JSON catalog**, select **cJSON → USGS catalog → Different native result**. The 32 events contribute longitude, latitude, depth and magnitude. Find event **us6000m0w6**, depth **384.941**. The binary64 word ends in **1893** on Linux, matching the exact rational reference. On QNX, the original word ends in **1894**. One unit in the last place matters to a bitwise snapshot check. It does not establish a meaningful change in the physical depth.

Repeat with Parson and compare the [original](../numeric-record/pnative-catalog.txt#L3) and [adapted](../numeric-record/pcand-catalog.txt#L3) words for the same depth. The harness parses the entire 23,061-byte upstream response through each library's public API and extracts the fields by event ID. A second path constructs individual JSON objects to test parsing and preserve the following field. For cJSON, compare the [original](../numeric-record/cnative-catalog.txt#L3) and [adapted](../numeric-record/ccand-catalog.txt#L3) catalog results. The source response and extraction order are included. [USGS catalog API](https://earthquake.usgs.gov/fdsnws/event/1/) · [Source data](../decimal/catalog.geojson)

## 2 · Decide what to change

In the console, compare the candidate conversions on the same 110 QNX calibration inputs. Each record includes the returned binary64 word, the number of characters consumed and `errno`. The reference uses Python fractions and integer division, with ties rounded to even. A second calculation checks its result against Python's binary64 conversion.

- **Native conversion (41 errors)** — The port builds, but some binary64 values differ from the reference.
- **Wider intermediate, then cast (8 errors)** — A wider intermediate fixes many cases but can introduce double rounding near a binary64 midpoint.
- **Bounded nearest conversion (0 errors)** — Selected for application tests.

![QNX conversion errors on the same 110 calibration inputs. Native 41, wider intermediate followed by a cast 8, bounded nearest 0. These counts describe calibration only.](numeric-results.png)

Clang finds the direct libc conversion in cJSON's `parse_number` and Parson's `parse_number_value`. Open `numeric-record/c.patch` and `numeric-record/p.patch`. PVE binds each edit to the original bytes and the resolved call. The fix first calls libc for lexical consumption and errno. For small exact operands it uses one rounded operation. Otherwise it tests exact integer midpoints around the returned binary64 value. Outside its bounded normal-number domain the wrapper uses the native result. It checks the rounding mode and the decimal separator. Very long input, extreme exponents, special values, other locales and floating-point exception flags do not carry a general parity guarantee.

## 3 · Reject the tempting alternative

```sh
python3 -B workflow.py overlay --try-wide --out rejected-wide
```

Expect exit status 2 and no `rejected-wide` directory. The wider alternative matched the catalog but failed midpoint cases. Run the next command separately to export the approved overlay.

```sh
python3 -B workflow.py overlay --out approved
```

Expect `ACCEPT`. Inspect `approved/decision.json`, `approved/cJSON/cJSON.c`, `approved/parson/parson.c` and their notices. The original source snapshots remain under `decimal/upstream/`. The JSON portion of each overlay contains both libraries, their public headers, their licenses and the common header one directory above them. The output directory must be new. The recorded-data route uses no compiler.

## 4 · Prepare a fresh Linux host run

The tested host was Ubuntu 24.04 under WSL2 with Clang 17.0.6, libc development headers, QEMU 8.2.2 and QNX SDP 8 qcc/GCC 12.2. Install the licensed SDK using QNX Software Center. Obtain a local raw x86-64 QNX 8.0.0 image. The supplied runner expects a serial shell after `Startup complete`, writable `/data`, the DOS filesystem driver, `mount`, `chmod`, `cp`, `wc`, `base64` and `openssl`. The guest must allow local channels and child processes. The SDK and image are supplied by the reader. Installation from an empty SDK account was outside the test. [QNX host setup](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html)

On Ubuntu, obtain `python3`, `clang-17`, `libc6-dev`, `qemu-system-x86` and `qemu-utils` from the distribution. In the source root, adjust the SDK and image paths to your installation.

```sh
source "$HOME/qnx800/qnxsdp-env.sh"
clang-17 --version
qcc --version
qemu-system-x86_64 --version
DISK="$HOME/cci-qnx-target/output/disk-qemu"
RUN="$(mktemp -d)/run"
python3 -B workflow.py run --disk "$DISK" --out "$RUN" --seed lab-independent-2
python3 -B workflow.py replay --record "$RUN/record"
python3 -B workflow.py report --record "$RUN/record" --out "$RUN/evidence.html"
python3 -B -m unittest discover -s tests -v
```

Four disposable boot overlays protect the original disk. The runner verifies binary transfers on a read-only input drive, checks returned captures, and collects output over a local serial console. The seed changes the held-out numbers and the earlier relay workload. When you omit `--seed`, the host chooses a fresh seed before the first probe. The fixed catalog and calibration counts remain comparable. The native errors on the random holdout may vary.

## 5 · Follow a value across the QNX process boundary

Open `$RUN/numeric-record/ccand-ipc.txt`. The candidate executable sends its parsed values to a separate QNX coordinator. Each reply acknowledges one validated message. The coordinator checks the sending process, sequence, message sizes and the exact returned words. It retains the received stream. The host rechecks that stream against its own oracle. Compare the last line with `ccand-single.txt`. For the same 390 documents, groups of up to 16 use **25 request/reply exchanges**. One result per message uses **390**. The byte counts cover application payloads. Time includes process startup and parsing in this experiment. [QNX synchronous messaging](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html)

**Do the two captures agree?** In the original cJSON runs, the binary64 word for input 306 ends in `7` in the [standalone record](../numeric-record/cnative.txt#L307) and `8` in the [batched IPC record](../numeric-record/cnative-ipc.txt#L307). This is the only word that differs between those two captures. The records do not establish why. With the selected reader, the [standalone](../numeric-record/ccand.txt#L307) and [IPC](../numeric-record/ccand-ipc.txt#L307) words both match the reference, `430acf02fc579d17`.

For each library, compare its seven batch timings in the native and candidate `*-bench.txt` files. Each batch parses eight passes over the same mixed workload. Guest cycles use the measured system-page frequency. The candidate can be slower. Neither guest timing nor ELF size measures worst-case latency or process peak memory.

## 6 · Revisit the earlier calendar problem

Run `python3 -B pve.py`. Eleven of forty native cases differ. In the integrated run, the complete generated repair leaves zero under two errno seeds. The five applications still match 53/53 lines. The generated maintenance caller matches 148,800/148,800 and all 17 edge cases. To inspect the original C change and run the date-only exercises, use the [calendar codelab](calendar-lab.md).

## Troubleshooting

| Symptom | What to inspect |
|---|---|
| qcc or Clang is missing | Source the SDK environment in the same Linux shell and check executable versions. |
| A cJSON build reports a missing math symbol | Use the documented workflow. It links the math library after the sources. |
| A target times out or the DOS mount fails | Check the image architecture, serial shell, startup marker and guest utilities. Run logs stay in the output directory. |
| An unsupported site or changed source gets REVIEW | Inspect the pinned source version, declared caller, exact diff and artifact hashes. Preserve the original. |
| A candidate fails only on the held-out rows | Open the report and compare the first differing word with the exact oracle. Keep the full returned traces. |
| An IPC record disagrees or the worker exits early | Inspect the received per-value stream and summary. Only complete, matching candidate runs can materialize an overlay. |
| An output already exists | Pick a new output path. Replay can inspect the earlier record in place. |

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
