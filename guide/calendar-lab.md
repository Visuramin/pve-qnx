# Find the field that sends a Thursday to the weekend queue

You are moving a maintenance dispatcher from Linux to QNX. Both systems parse February 29, 2024, with the explicit ISO format. Will they send the request to the same queue?

Start with the recorded results. With a QNX setup, you can also inspect a generated repair, run it on the target and check a full Gregorian cycle. The standalone C examples cover service logs, shift updates, event exports and packet identifiers.

![Compare Linux and QNX date fields, choose a rule, locate the declared caller with Clang, then check it on QNX against an independent calendar. Investigate unexplained results or undeclared calls.](workflow.png)

## 1 · See the original observation

Extract the source package or clone the repository. Open a terminal in the directory containing `workflow.py`. Use Python 3.11 or later for the offline steps. On Windows, use `py -3` or `python` in place of `python3` if it selects a compatible interpreter.

```sh
python3 -B pve.py
python3 -B workflow.py replay
```

`pve.py` reads the original 40 cases. `workflow.py replay` verifies the supplied record and recomputes the expected application results. Use `python3 -B workflow.py replay --json` for machine-readable results.

Find query 1. Both libraries consumed ten bytes. Linux reports Thursday (4) and a zero-based day of the year of 59. On the measured QNX guest, both fields are zero. Open `calendar/dispatch.c` and predict which branch the original program takes. Then compare your prediction with the recorded guest output.

```text
qnx$ ./old 2024-02-29
2024-02-29 ON_CALL 0 0
qnx$ ./civil 2024-02-29
2024-02-29 DESK 4 59
```

Now inspect query 26. Both libraries reject `09:x`, but one changes the hour before returning. Checking only the return pointer would miss that difference.

**What if we only expand the date alias?** In the replay, `alias-only` increases the number of cases that differ from Linux from 11 to 13. The complete repair reduces it to zero. Each case counts once across two initial error states.

![Of 40 date cases, 11 differed from Linux on native QNX, 13 with alias expansion alone and zero with all selected repairs. Each case counted once across two initial errno values.](results.png)

## 2 · Prepare a host for fresh measurements

The tested configuration was Ubuntu 24.04 under WSL2, Clang 17.0.6 with the libc development headers, QEMU 8.2.2, QNX SDP 8 with qcc/GCC 12.2, and a QNX OS 8.0.0 x86-64 guest. Use QNX Software Center under your own license to install the SDK and its x86-64 toolchain. The AArch64 toolchain adds optional cross-link checks. Supply your own raw x86-64 QEMU disk. The source package includes neither the SDK nor the guest image. [QNX host installation](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html) · [QNX porting guide](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/about.html)

On a new Ubuntu host, obtain `python3`, `clang-17`, `libc6-dev`, `qemu-system-x86` and `qemu-utils` from your distribution. Start a Bash shell and use the SDK location from your installation. Set the two paths for your machine:

```sh
source "$HOME/qnx800/qnxsdp-env.sh"
clang-17 --version
qcc --version
qemu-system-x86_64 --version
DISK="$HOME/cci-qnx-target/output/disk-qemu"
RUN="$(mktemp -d)/run"
```

The disk path above is an example. The guest boots from a temporary overlay, receives binaries on a read-only transfer drive and has no network adapter. KVM was tested. QEMU can select software emulation if KVM is unavailable. That path may take longer.

### Guest compatibility

Before a live run, compare your image with the [target runner](../portlab/target.py). These requirements apply to the runner used in this project. You can skip them for offline replay.

| Check | What the runner expects |
|---|---|
| Startup | The serial console prints `Startup complete` and provides an interactive shell. |
| Identity | `uname -srm` prints exactly `QNX 8.0.0 x86pc`. A different identity stops the run before transfer. |
| Transfer | QEMU attaches a second IDE drive. The guest needs a DOS filesystem driver and permission to mount `/dev/hd1t6` read-only at `/tmp/pve-in`. |
| Workspace | The runner creates `/tmp/pve-in` and `/data/pve`. Both must be new. Their parent directories must be writable. Programs run from `/data/pve`. |
| Utilities | Provide `sh` with `printf` and `echo`, plus `uname`, `mkdir`, `mount`, `cp`, `chmod`, `cat`, `rm`, `base64`, `wc` and `openssl` with SHA-256 support. |

If either directory already exists, preserve its contents and use a clean compatible guest image. The runner creates the directories and mounts the drive itself.

## 3 · Ask for a source candidate

The operator declares the function and literal API sites in `apps/contracts.json`. The current contract assumes the C locale, measured failure semantics and native fallback with a per-translation-unit review counter. Compare the service logger before and after the proposed change:

```sh
LAB="$(mktemp -d)"
python3 -B workflow.py plan --input apps/service_log.c --key service_log --out "$LAB/service"
diff -u apps/service_log.c "$LAB/service/adapted.c"
cat "$LAB/service/sites.json"
```

Expect `ADAPT classify:10 strptime %D`. A diff exit status of 1 indicates the expected source change. Open the generated header and find `pve_parse_2`. It parses into a temporary structure. On accepted canonical dates, it computes the weekday and ordinal. On a measured rejection, the selected recipe determines which fields are committed. For inputs outside its bounded repair it calls the original parser and increments `pve_review_calls`. A runtime fallback can retain a platform difference. The compiled caller still needs its output contract tested.

## 4 · Build, execute and verify

```sh
python3 -B workflow.py run --disk "$DISK" --out "$RUN"
python3 -B workflow.py replay --record "$RUN/record"
python3 -B -m unittest discover -s tests -v
```

The first guest measures the native C libraries. The host selects the smallest recipe that explains all observed fields under both error seeds for each literal format. Clang locates calls in the declared functions. qcc builds the original, generated and conventional alternatives. The second guest executes them. The integrated run also uses two more temporary guests for the TOML and fixed-decimal exercises. The excerpt below covers the calendar checks. The host compares complete lines with the declared application outputs and Python's calendar calculations. The runner checks each transfer by SHA-256. The test suite includes changed evidence, indirect or undeclared calls and refusal conditions.

```text
Different strptime cases / 40: native=11  alias-only=13  full=0
Remove calendar repair: 8 differ. Remove failure rollback: 5 differ.
strftime: 12 matching observations
snprintf: 6 matching length and full-buffer observations
Calendar: 148800/148800 exact, 17/17 edges | generated and manual
```

Open `$RUN/record/qnx/shift_window-native.out` beside `shift_window-generated.out`. Which edit changed the previously scheduled hour on failure? Now compare `frame_log-native.out` with `frame_log-generated.out`. The `snprintf` control verifies the return length and all 16 bytes at three capacities including zero. Every output format control matched, so the packet caller keeps its original code.

## 5 · Try an unreviewed input and a fresh caller

Replace the service logger's literal format with a computed expression in a separate file. This syntax is legal C. The tool cannot establish its format contract statically.

```sh
sed 's/strptime(entry,"%D"/strptime(entry,entry/' apps/service_log.c > "$LAB/computed.c"
python3 -B workflow.py plan --input "$LAB/computed.c" --key service_log --out "$LAB/unknown"
```

Expect exit status 2 and `REVIEW | REVIEW: a single direct format literal is required`. The review directory is created only after a supported plan. The runtime fallback for a noncanonical input is independently exercised in `record/guard.txt`.

Each fresh run sets a seed before the first probe, records hashes of the recipe and source-analysis implementation and generates a relay function with new identifiers and 32 date/time messages. Open `$RUN/generated/relay.c`, its candidate and `$RUN/record/fixture.json`. The independent expected values use Python's date arithmetic. To repeat the same input set across two runs, pass `--seed tutorial-repeat` to both and use a new directory each time. The fixture generator is available to the authors. This is a controlled holdout.

## 6 · Interpret an engineering comparison

| Question | Evidence |
|---|---|
| Does a shorter format substitution solve the issue? | No. Differences rise from 11 to 13 cases. Removing only the calendar repair leaves eight differences. Removing only the failure rollback leaves five. The effects overlap. |
| Would a conventional implementation work? | Yes. The UTC/mktime comparison and PVE both produce 53/53 expected application rows and 148,800/148,800 exact maintenance rows. |
| What did automation remove? | Once the image and toolchain are ready, one command handles compilation, all four guest boots, binary transfers, capture collection and checks. The earlier hands-on workflow had four operator transfer batches. |
| What does the timing measure? | Nine alternating batches of 20,000 date parses per implementation after warm-up. QNX ClockCycles and the system-page frequency convert guest counter deltas to nanoseconds per call. Use the median and range. VM scheduling, workload and the chosen manual algorithm influence the result. |
| Which domains did we exercise? | Eight literal input-date/time formats, four output-time formats and two bounded text formats in the C locale. Only the parsing family received repairs. The strict 400-year validation belongs to the separate maintenance caller. |

The experiment was run by the project team on one target architecture. Human time savings, field reliability and real-time deadlines require different experiments. [QNX cycle counter](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/clockcycles.html) · [Original single-caller lab](maintenance.md)

## Troubleshooting

| Symptom | Next action |
|---|---|
| A prerequisite is missing | Source the licensed SDK in the same Linux shell. Verify Clang 17 and both QEMU commands are on PATH. |
| Disk not found, guest timeout or DOS mount error | Check the raw image path, console startup message and image utilities listed in step 2. Inspect the private log in the run directory. |
| Clang returns REVIEW | Compare the caller list with the source. Macros, conditionals, computed formats, indirect references and undeclared sites require manual review. |
| The reference profile or any expected row changes | Keep the run directory. Compare the first differing line with the corresponding raw reference. An unfamiliar profile must be investigated. |
| The output directory exists | Use a new directory for a new experiment. Use `replay --record` to inspect an existing one. |
| Your computer lacks an SDK or image | Start with step 1. On Linux with Clang 17, you can also run step 3 and the source inspection in step 5. Fresh target execution requires the licensed environment. |

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
