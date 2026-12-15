# When two corrected readers still leave twenty false alarms

The program reads two JSON numbers and one serial reading, then compares all three stored binary64 words to an archived snapshot. A difference in **any** channel triggers `CHANGED`. The checker was written for this experiment. The JSON readers are upstream cJSON and Parson. The final channel calls a local constant function pointer.

**Two experiments use different sets of 104 unchanged snapshots.** This exercise checks the program’s output. The original raised 54 false alarms, two edits left 20 and all three edits eliminated them. The [QNX receiver experiment](../../guide/decision-path/README.md) measured the decision in another process, where false alarms fell from 60 to zero.

## Check the decision offline

Start beside `workflow.py` with Python 3.11 or newer. On Windows, use `py -3` in place of `python3` for the offline steps. Each destination must be new. Run each line separately, especially the deliberate rejection.

```sh
python3 -B workflow.py project replay --record examples/archive/record --out project-review
python3 -B examples/archive/restore.py variants
python3 -B workflow.py project replay --record variants/partial --out two-readers
python3 -B workflow.py project replay --record variants/controls --out controls-only
```

Open `project-review/evidence.html` locally, search for `481.38859531109` and select case 82. The [screenshot of case 82](../../guide/archive-comparison.png) shows the same comparison. The three words each moved by one representable step. Compare the last digits, the label and the expected line. In **Source & diff**, find the calls in [the combined patch](record/project.patch). In **Receipt**, compare the executable identities with [the build record](record/build.json). Restore reconstructs two captures using shared bytes and verifies their hashes. Replay checks the recordings without running the C programs.

<details>
<summary>Case 82 · Read the QNX words as text</summary>

Check the final digit of each word. How many readers needed a change?

**[Original](record/qnx_native.txt#L82) · CHANGED**

1. `c181f400f6d53262`
2. `407e1637afb7882a`
3. `4235a0a08e643be8`

**[All three edits](record/qnx_trial.txt#L82) · MATCH**

1. `c181f400f6d53261`
2. `407e1637afb7882b`
3. `4235a0a08e643be7`

</details>

Compare the number of matching QNX rows before and after each trial.

- **`REJECT` (exit 2)** · `two-readers/evidence.html` improved from 66 to 100 of 120 matches. Filter the remaining errors. All twenty are in the serial channel.
- **`ACCEPT` (exit 0)** · `project-review/evidence.html` improved from 66 to 120 of 120 matches. Inspect the third edit. Both Linux programs matched all rows.
- **`KEEP` (exit 0)** · `controls-only/evidence.html` stayed at 24 of 24 matches. These controls are part of the 120. Keep the original.

The 96 other rows were generated separately from development inputs. The [generator](prepare.py) derives the expected words before executing either application. Eight deliberately different snapshots must still raise alerts. Eight malformed records must remain invalid. A matching label alone cannot admit incorrect words.

## Build a trial on Ubuntu or WSL

Use a Linux filesystem with Python 3.11+, Clang 17 and C development headers. Read the code before building. No target installation is required for these steps.

```sh
python3 -B examples/archive/prepare.py lab-data
python3 -B workflow.py project init --root lab-data/archive --database lab-data/compile_commands.json --out lab-data/draft.json
python3 -B workflow.py project scan --contract lab-data/draft.json
python3 -B workflow.py project preview --contract lab-data/full.json --out trial-build
python3 -B workflow.py project preview --contract lab-data/upstream.json --out toml-build
```

Compare the draft with `lab-data/full.json`. Look for the selected site IDs, link order, libm and expected outputs. Check `trial-build/record/project.patch`, `units.json` and `build.json` in that record. The host builds and links two variants without running either. The upstream preview links the unmodified tomlc17 simple program and a parser trial. That program reads a file and requires a separate execution harness.

The [pointer proof](../../guide/project-sites.md) for `src/serial.c` traces `read_number` back to `strtod`. Its declaration remains intact. Try this negative control separately.

```sh
python3 -B workflow.py project preview --contract lab-data/ambiguous.json --out uncertain
```

Expect an inspection error and exit 2 with no output directory. The changed macro permits a mutable binding. Review its assignment paths manually. A missing header or failed link also stops the operation. A review stop has no measured trial result.

## Bring a project

1. Place a trusted source-only folder next to the intended draft. Repeat `project init` with your folder, compilation database and a fresh sibling JSON path. Keep the database outside the folder. Make a separate copy with one build configuration and one executable including its entry point. Include every local header, C unit and required notice. Avoid generated build steps, links and absolute paths. Limits are 64 units, 512 files, 4 MiB per file and simple relative ASCII paths.
2. Use a portable compilation database. Each entry has `"directory":"."`, `file` and either `arguments` or `command`. For example, `["clang-17","-std=c11","-O2","-Iinclude","-DMODE=1","-c","src/main.c"]`. The compiler token may be cc, gcc, clang or clang-17. The tool interprets data, runs fixed compilers and never executes a build recipe. Use project-relative include directories, simple definitions and optional relative object output. Resolve absolute directories, `-U`, forced includes, system include options and conflicting recipes by reviewing the actual build first. Do not silently drop required flags.
3. Set `link_order` to the exact list of all C files in the intended order. Set `libraries` to `[]` or `["m"]`. PVE uses C11, O2 and `_XOPEN_SOURCE=700`. The guest build uses qcc with `-Vgcc_ntox86_64` and `_QNX_SOURCE`. Edited units also search the root for `exact.h`. Check both compile recipes. Preprocessing checks complement host analysis. They cannot establish arbitrary target bindings.
4. Scan the draft. Review each `TRIAL` and its binding. Use `selected` to map unit paths to sorted local site IDs, for example `{"src/serial.c":[1]}`. A `REVIEW` needs investigation. Recreate the inventory and scan again after any source or configuration change. Build the preview before authorizing execution.
5. Supply 1–512 rows with unique inputs and independently established exact results. Each row has `group`, `input` and `expected`, each a single printable ASCII line of 1–240 characters. Both programs read the same ordered lines from stdin, print one result per line and exit zero. Include invalid inputs, unchanged values and real decision changes. Use [the full contract](record/contract.json) as a model. Avoid unsupported runtime dependencies. Only trusted code should run on the host and guest.

## Verify, export and undo

With a licensed QNX SDP 8 environment and QEMU, set `DISK` to the compatible raw QNX 8.0.0 x86-64 image described in the [guest setup](../../guide/calendar-lab.md). Review both variants and the contract before proceeding. The tool uses a temporary disk layer. A timeout or missing evidence stops approval.

```sh
python3 -B workflow.py project verify --contract lab-data/full.json --disk "$DISK" --execute-reviewed --out archive-measured
```

A successful repair writes `archive-measured/approved`, `archive-measured/record` and `archive-measured/evidence.html`. Check the exact inputs, four outputs and executable digests. Use the complete approved source tree including `exact.h` and `PVE-LICENSE` with the recorded build options. The diff alone covers edits to C files. Retain upstream notices. **Roll back** by building the original folder with the original options. PVE never overwrites it. Choose a new destination on every attempt.

An offline replay exports nothing by default. If you independently trust this release and its recorded manifest digest, try the pinned export below. For your own measurements, store the trusted digest separately at capture time. Recomputing a digest from untrusted files cannot establish provenance.

```sh
python3 -B workflow.py project replay --record examples/archive/record --expect-sha256 3416f6a884621a46d04e47d7b2e2a7ab1e639ac2e461bbd94cd4057df884a7e8 --out verified-project
```

**Self-check** · Which of the four C files stayed unchanged? `src/archive.c`. Would changing the two vendor files suffice? See the remaining twenty failures in the partial report. Can you approve a changed configuration from the old record? Capture it again.

[Return to the codelab](../../CODELAB_EN.md) · [Source notices](../../THIRD_PARTY.md)

---

[PVE](../../README.md) · [Support matrix](../../guide/support.md)
