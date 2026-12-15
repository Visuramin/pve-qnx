# When a reading at the boundary lands in the wrong group

The small [C reader](reading.c) sorts signed offsets into three groups. Values from −384.941 mm to +384.941 mm, including both limits, belong in **IN**. Each other valid reading goes to **LOW** or **HIGH**. We chose this example because the PVE catalog exercise had already identified a one-step rounding difference at 384.941. These [15 lines](cases.txt) demonstrate the consequence for one decision rule. They do not estimate how often this happens in field data.

## Check the captures

Run these commands from the repository root with Python 3.11 or later.

```sh
d=examples/reading
python3 -B "$d/check.py" "$d/record/linux-native.txt" "$d/record/linux-trial.txt"
python3 -B "$d/check.py" "$d/record/qnx-native.txt" "$d/record/qnx-trial.txt"
```

Each row reports the decision, the stored binary64 word in hexadecimal, the number of characters consumed and the saved errno. The [checker](check.py) computes the sample classes from exact decimal fractions. It converts each rational to binary64 separately, preserving negative zero. Compare rows 2 and 5 in the [original](record/qnx-native.txt) and [trial](record/qnx-trial.txt) outputs.

On QNX OS 8.0.0 in x86-64 QEMU, the generated trial moved both boundary readings into the inclusive range.

| Offset and reader | Decision and stored word |
| --- | ---: |
| 384.941 mm · Original | HIGH · `40780f0e56041894` |
| 384.941 mm · Trial | IN · `40780f0e56041893` |
| −384.941 mm · Original | LOW · `c0780f0e56041894` |
| −384.941 mm · Trial | IN · `c0780f0e56041893` |

Correct classifications with matching words rose from **8/10 to 10/10**. Both QNX builds rejected **5/5** invalid readings.

Both Linux builds matched all ten valid inputs and rejected all five controls. On each system, the original and trial agreed on consumed lengths and `errno` for all 15 lines. The controls cover overflow, wrong or incomplete units, extra text and missing digits.

**Does the stored value matter for a rejected reading?** Compare line 12 in the [original](record/qnx-native.txt#L12) and [adapted](record/qnx-trial.txt#L12) QNX captures. Both reject `384.941 cm` because the unit is wrong. The reader prints the stored word even on rejection. The checker ignores that word for invalid input.

## Generate the trial and compare it yourself

Use Linux with Clang 17. The output directory must be new.

```sh
d=examples/reading
work=$(mktemp -d)
python3 -B workflow.py inspect --input "$d/reading.c" --out "$work/draft"
cat "$work/draft/source.patch"
clang-17 -std=c11 -O2 -D_XOPEN_SOURCE=700 "$d/reading.c" -lm -o "$work/native"
clang-17 -std=c11 -O2 -D_XOPEN_SOURCE=700 "$work/draft/adapted.c" -lm -o "$work/trial"
LC_ALL=C "$work/native" < "$d/cases.txt" > "$work/native.txt"
LC_ALL=C "$work/trial" < "$d/cases.txt" > "$work/trial.txt"
python3 -B "$d/check.py" "$work/native.txt" "$work/trial.txt"
```

The [preview](../../guide/source-preview.md) reports **TRIAL** and **UNMEASURED** at generation time. We then built and ran the two programs separately on the target. With the licensed QNX SDP 8 environment sourced on the host, keep the shell variables from above and run the following.

```sh
qcc -Vgcc_ntox86_64 -D_QNX_SOURCE -std=c11 -O2 -D_XOPEN_SOURCE=700 "$d/reading.c" -lm -o "$work/qnx-native"
qcc -Vgcc_ntox86_64 -D_QNX_SOURCE -std=c11 -O2 -D_XOPEN_SOURCE=700 "$work/draft/adapted.c" -lm -o "$work/qnx-trial"
```

Transfer the two QNX programs and `cases.txt` to a writable directory on your QNX 8 x86-64 target. Make the programs executable and run these commands there.

```sh
LC_ALL=C ./qnx-native < cases.txt > qnx-native.txt
LC_ALL=C ./qnx-trial < cases.txt > qnx-trial.txt
```

Return both text files to the repository root on the host. Run `python3 -B examples/reading/check.py qnx-native.txt qnx-trial.txt`. Check the trial and the original independently. A different target may already place both limits in the intended group.

[Recorded plan](record/reading-plan.json) · [Source change](record/source.patch) · [Preview receipt with local paths replaced](record/receipt-portable.json) · [Compiler commands and hashes](record/build.json) · [Guest identity](record/identity.txt)

---

[PVE](../../README.md) · [Back to step 3](../../CODELAB_EN.md#3-inspect-a-c-file) · [Support matrix](../../guide/support.md)
