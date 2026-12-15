# Did the archive really change?

Three decimal readings arrive with a saved snapshot. If any of the three binary64 words differs, an archive checker raises an alert. How many alerts would you trust?

PVE found two direct calls in cJSON and Parson and one call through a constant function pointer in the serial reader. A reviewed build description supplied four C translation units and their link order. It specified no repair sites. The search tried all eight subsets of the three calls.

## Inspect one decision offline

Use a full checkout of this revision and Python 3.11 or later. Start in the repository root. On Windows, use `py -3` if it selects the required version.

~~~sh
python3 -B guide/decision-path/check.py --row 0 --out receiver.html
~~~

Choose an unused filename and open the generated file with JavaScript enabled. The HTML report opens at message 0. To follow the same steps in the terminal, omit `--out receiver.html` and run the command three times with `--row 0`, `--row 104` and `--row 112` in turn.

1. Compare the last hexadecimal digit of each word in message **0**. Does the snapshot match the original reading or the independent reference?
2. Choose **Deliberate change** (ID 104). Would an implementation that always answers MATCH pass?
3. Choose **Invalid input** (ID 112). No numeric comparison takes place for this message.

**What happened.** In message 0, each original word was one representable step from the reference. Only the selected build matched the snapshot. In message 104, both builds raised the intended alert. Both identified message 112 as invalid.

**Why does the replay say `60 unchanged`?** It compares all 120 replies across builds. Of the 104 unchanged snapshots, 44 already matched and 60 triggered false alarms. The patch corrected those 60 alarms. The other 60 replies stayed the same across builds — 44 matches, eight alerts for deliberate changes and eight invalid messages.

## Follow the evidence

![On QNX 8 in QEMU, the original archive raised 60 false alarms on 104 unchanged records. The selected build raised none. Both flagged all eight deliberate changes and identified all eight invalid messages.](receiver-outcomes.png)

| Step | Original | Selected |
| --- | ---: | ---: |
| Selection · mismatched application rows | 28/48 | 0/48 |
| Confirmation · mismatched application rows | 41/72 | 0/72 |
| Receiver · false alarms on matching snapshots | 60/104 | 0/104 |
| Receiver · deliberate changes flagged | 8/8 | 8/8 |
| Receiver · invalid messages reported | 8/8 | 8/8 |

The selected patch changed all three reads. Removing one edit at a time left 14, 22, or 20 mismatches in the confirmation set. On Linux, the original and selected applications produced all 120 expected outputs. Only QNX ran the sender and receiver. These are deliberately constructed cases. The snapshot comparison is an application example, not a field error rate.

**What crossed the process boundary?** Each uninstrumented program wrote its ordinary output to a file. A [QNX sender](../qnx-cost/receiver.c) read that file and sent the message ID, status and three words. For each valid message, a second process compared the words with its own snapshot and returned its decision. For invalid input, it checked that all three words were zero before replying `INVALID`. Both variants rejected a truncated message and timed out on an empty channel.

![A sender reads the archive output file and sends the ID, status and three words. For valid messages the QNX receiver compares those words with its snapshot and replies. For message 0, the last bytes change from 15, 15 and 71 to 14, 14 and 72 in hexadecimal. The reply changes from CHANGED to MATCH.](receiver-path.png)

The independent check derives the nearest binary64 word from each decimal using exact fractions and adjacent values. It compares the receiver trace with the ordinary output and the reference. The [record](record.json) links the phases to the selected diff, the delivered source inventory, and four clean executable digests. The offline check reconstructs the ordinary streams and validates the saved decision counts. It does not recompile, exercise IPC, or issue approval.

The QNX executable grew from **73,784 to 82,096 bytes**. Across 18 paired runs in QEMU, the median ratio of patched to original batch time was 1.22 (range 0.82–1.96). Timing included process startup and file I/O but excluded message exchange. These measurements do not establish a speedup. The [earlier fixed-patch study](../qnx-cost/README.md) and the [YAJL replay](../../replay/README.md) use different programs or inputs. Keep their counts separate.

## Repeat the experiment on QNX

Use the [QNX prerequisites](../../CODELAB_EN.md#4-run-on-qnx-8), a licensed SDK and an authorized local disk with the same read-only transfer setup. This example includes the reviewed source. It needs no YAJL download. Use Bash on x86-64 Linux. Set `DISK` to the absolute path of your raw guest disk and `LOCK` to the existing lock file shared by every user of that disk.

~~~sh
T=$(mktemp -d)
LAB=guide/decision-path
python3 -B "$LAB/prepare.py" "$T/cases" --seed 2026121504 > "$T/freeze"
python3 -B -m portlab.guide init "$T/cases/archive" \
  --database "$T/cases/archive-database.json" --link "$T/cases/archive-link.json" \
  --target archive --kind text --cases "$T/cases/search.json" --out "$T/profile"
python3 -B -m portlab.guide preview --profile "$T/profile" --out "$T/preview"
~~~

Review the source, contract, and `preview/preview.patch`. Only proceed if you trust the programs and the toolchain. Keep the freeze digest separately. The following commands use the same profile in a new directory. Do not run other workloads against the disk.

~~~sh
(
  set -eu
  test -f "$LOCK"
  exec 8>>"$LOCK"
  flock -w 1200 8
  python3 -B -m portlab.guide check --disk "$DISK"
  python3 -B -m portlab.guide verify --profile "$T/profile" --project "$T/cases/archive"
  rc=0
  python3 -B -m portlab.guide search --profile "$T/profile" --disk "$DISK" \
    --execute-reviewed --out "$T/search" > "$T/proposal.json" || rc=$?
  test "$rc" = 11
  cat "$T/proposal.json"
)
~~~

For this discovery command, exit **11** means a proposal. Stop on any other result. Review the proposal, the chosen changes and the selection digest. Use separate confirmation inputs only after accepting the proposed experiment.

~~~sh
S=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["seal"])' "$T/proposal.json")
(
  set -eu
  exec 8>>"$LOCK"
  flock -w 1200 8
  python3 -B -m portlab.guide confirm --record "$T/search" --expect-sha256 "$S" \
    --cases "$T/cases/confirm.json" --out "$T/confirm" --disk "$DISK" \
    --execute-reviewed > "$T/decision.json"
  cat "$T/decision.json"
)
~~~

Require fresh `ACCEPT` with both approval flags true. Save the confirmation digest separately. The following read-only export check reports the recorded decision and issues no new approval.

~~~sh
C=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["seal"])' "$T/decision.json")
python3 -B -m portlab.guide verify-export --record "$T/confirm" --expect-sha256 "$C"
~~~

Inspect the exported source in `$T/confirm/approved` and the receiver and batch programs. The final step takes the shared lock itself. It only runs the reviewed archive profile, with the three-site patch, a verified handoff and matching clean builds.

~~~sh
python3 -B "$LAB/bridge.py" --seed 2026121504 --record "$T/confirm" \
  --pin "$C" --selection-pin "$S" --freeze "$(cat "$T/freeze")" \
  --disk "$DISK" --lock "$LOCK" --out "$T/receiver" --execute-reviewed
~~~

Check `receiver/summary.json`, `receiver/ipc` and `receiver/timing`. A failure stops the exercise. Retain the records, use a new directory for another attempt and leave the original source intact. This seed reproduces a known experiment. It cannot provide unseen validation data a second time.
