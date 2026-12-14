# Repair a maintenance-routing decision on QNX 8

A maintenance desk handles weekday requests. A separate on-call team handles weekends. Thursday, February 29, 2024, should reach the desk. The original application sends it to the on-call team on our QNX guest, even though its date parser consumes the whole input.

In this lab you will capture the fields returned by the target C library, generate a C source change for a supported caller, cross-build it, and check the resulting routing decisions against an independent calendar. The application is a controlled teaching example.

![On 29 February 2024 the original QNX program routed a Thursday request to ON_CALL. PVE and manual UTC both selected DESK. Across 148,800 date slots, wrong routing or rejection decisions fell from 104,355 to zero with either fix.](routing.png)

## 1. Replay the observation

From the root of this source checkout, with Python 3.11 or later:

```sh
python3 -B pve.py
```

Look for `REVIEW | 11/40 cases differ (80 target rows)`. Query 1 uses `%Y-%m-%d`. Both systems consume ten characters. Linux returns `tm_wday=4` and `tm_yday=59`. QNX returns zero for both. In C, Sunday is 0 and January 1 is day 0. Read the weekend branch in `calendar/dispatch.c` and predict which queue it will select.

Query 26 rejects `09:x` on both platforms. The parsers leave different values in `tm_hour`. The repair below applies only to complete ISO civil dates. A caller that reads fields after a rejected parse needs its own contract.

## 2. Prepare a Linux host and a QNX target

For a fresh measurement you need Bash, Python 3.11+, Clang 17 with Linux C development headers, the licensed QNX SDP 8 toolchain and a writable x86-64 QNX 8.0.0 target. The measured setup used Ubuntu 24.04 under WSL2, Clang 17.0.6, QNX qcc with GCC 12.2.0 and a QEMU 8.2.2 guest. The replay in step 1 uses Python alone.

Install the SDK through QNX Software Center if it is absent and prepare a bootable target for which you have access. Use the environment script in your own installation. The following host commands assume you are in the repository root. [QNX host installation guide](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html)

```sh
source "$HOME/qnx800/qnxsdp-env.sh"
clang-17 --version
qcc --version
RUN=$(mktemp -d)/run
bash calendar/lab.sh probes "$RUN"
```

This builds two native probes, executes them on Linux, and cross-compiles the same sources for QNX using `qcc -Vgcc_ntox86_64`. Expect 80 rows in the Linux observer output. Keep the same host shell and `RUN` for the rest of the lab. The [probe walkthrough](probes.md) shows the individual compiler commands.

## 3. Capture the target

Transfer `facts`, `observer` and `run.sh` from `$RUN/to-target/` to a fresh writable directory on the guest. Use your target's normal binary transfer method. The measured lab used a read-only virtual transfer disk. **On QNX**, from the copied directory:

```sh
chmod u+x facts observer
sh run.sh probes
```

The measured console included:

```text
QNX 8.0.0 x86pc
PVE100_FACTS_V2
OS QNX 8.0.0 x86pc 1 x86_64
80 observer.stdout
```

Return `facts.stdout` and `observer.stdout` byte-for-byte to `$RUN/qnx/` on the host. On the guest, `openssl dgst -sha256 facts.stdout observer.stdout` prints the digests. Compare them with `sha256sum "$RUN"/qnx/*.stdout` on Linux. The pair of rows per input comes from initializing errno to zero or EDOM.

## 4. Generate and inspect the source change

**On Linux**:

```sh
bash calendar/lab.sh apps "$RUN"
diff -u calendar/civil.c "$RUN/fixed.c"
```

A diff exit status of 1 means the files differ. The host script first runs the comparison on your fresh captures. It invokes the following operation, leaving the input intact:

```sh
# Use a new output name if repeating the generator.
python3 -B adapt.py --source "$RUN/linux" --target "$RUN/qnx" \
    --input calendar/civil.c --out "$RUN/inspect.c"
cmp "$RUN/inspect.c" "$RUN/fixed.c"
```

Original caller:

```c
char *end = strptime(input, "%Y-%m-%d", &parsed);
/* Validate complete consumption, year, month and day. */
*result = parsed;
```

The generated source retains native parsing and the validation. Before storing the result, it sums the lengths of completed months, sets the zero-based ordinal and calculates weekday from Saturday, 2000-01-01. It accounts for Gregorian century leap rules. For the reviewed spelling `%F`, it also expands the format. Both input spellings generate the same C bytes.

The reviewed function accepts complete ten-character dates in 2000–2399 in the C locale. The caller reads the fields only on success. The generator checks the source unit, platform facts and both platforms' normalized probe observations. A changed source contract, target version or behavior profile yields `REVIEW` and no candidate. The generator does not run submitted C code.

## 5. Run the original, generated and manual implementations

The host script compiled each implementation with the same dispatch application. Transfer `before`, `after`, `manual`, `short` and `run.sh` from `$RUN/to-target/` to a writable guest directory. Allow about 20 MiB for the uncompressed output. **On QNX**:

```sh
chmod u+x before after manual short
sh run.sh apps
```

The first pair of output lines is from the original, the next from the generated version, the third from the conventional UTC implementation, and the last from the original with `%F`. For the Thursday request:

| Executable | Measured output |
|---|---|
| before | `2024-02-29 ON_CALL 0 0` |
| after | `2024-02-29 DESK 4 59` |
| manual | `2024-02-29 DESK 4 59` |
| short | `2024-02-29 REJECT` |

The manual alternative reads the numeric components, uses noon with `mktime` under `TZ=UTC0`, and checks that normalization preserved the requested date. For an engineering decision, compare it with the generated code on identical outputs. This lab measures functional correctness. It does not measure development time or real-time latency.

## 6. Verify the whole supported calendar

Return the four `*.all` and four `*.edges` files to `$RUN/qnx/`. The filenames start with `before`, `after`, `manual` or `short`. **On Linux**:

```sh
bash calendar/lab.sh check "$RUN"
```

The verifier walks the same Gregorian cycle independently with Python's `datetime.date`. It checks each full line, including the input, queue, C weekday and zero-based ordinal. The sweep includes 400 years × 12 months × 31 slots = **148,800 rows**, including impossible days. Seventeen additional inputs exercise bounds, malformed dates, trailing characters and leap centuries. Counts describe one finite experiment on one target. The eight regression tests cover measurement validation and refusal behavior.

Compare your results with [the recorded verification](../measured/checks.txt) and [QNX edge-case outputs](../measured/qnx-after.edges). For an extra check, find `2100-02-29` and explain its rejection. Then find `2024-03-02`: before and after both choose ON_CALL, but only the adapted output agrees with the calendar fields. Correct routing alone can conceal a remaining field error.

[Compare the prepared handwritten repair with the generated one](maintenance-impact.md) to see which steps PVE automates and what the recorded timings cover.

## Troubleshooting

| Symptom | Action |
|---|---|
| qcc is missing or the target program cannot start | Source the SDK environment in the build shell, inspect `qcc --version`, check the x86-64 compiler variant, and run the binary inside the QNX guest. |
| Capture is missing rows, or an output digest changes in transit | Check both probe exits, use a fresh writable directory and binary transfer, and compare the two SHA-256 outputs. |
| The generator reports an unreviewed profile or source | Run the measurement comparison and inspect the differing fields. Preserve the original and the new capture for review. |
| The output path already exists | Supply a new destination. For a full repeat, choose a new `RUN`. |
| A manual implementation differs | Check `TZ=UTC0`, the target time representation and the normalized input fields. Inspect the first differing raw row before changing the reference. |
| No target is available | Replay the 40 cases and examine the distributed edge transcripts and verification summary. A new target measurement requires executing the target binaries. |

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
