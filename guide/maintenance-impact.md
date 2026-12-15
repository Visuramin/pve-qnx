# A prepared maintenance repair on QNX

This comparison used the same 40 date inputs with two initial `errno` values and the same 17 boundary requests. The handwritten repair was ready before timing began. PVE generated its repair from the paired measurements and pinned source during the automatic trial.

Each trial used a fresh working directory and two disposable QNX 8.0.0 x86-64 guests on the same backing image. The controller compiled five programs per platform, transferred five executables to the guest and captured five command outputs.

The original and alias-only builds each [matched 13 of 17 complete output lines](../measured/checks.txt#L13-L16). Their decisions differed. The original routed or rejected 14 requests correctly and the alias-only build got 13 right. Both selected repairs matched all 17 lines. Each trial accepted one correct candidate and rejected one incorrect candidate. All submitted input sites were supported.

One paired run, with the handwritten repair first and the PVE-generated repair second.

| Metric | Manual | PVE |
| --- | ---: | ---: |
| Controller invocations | 4 | 1 |
| First confirmed discrepancy, seconds | 28.78 | 27.50 |
| Verified repair, seconds | 59.43 | 55.00 |
| Total elapsed, seconds | 59.47 | 55.01 |
| Guest boots, file transfers, compile calls | 2 / 5 / 10 | 2 / 5 / 10 |

The controller ran both trials without human intervention. PVE reduced the number of controller invocations while keeping the same target tests. The timings reflect one fixed run order and include boot variability. They cannot measure development time, onboarding time or person-hours.

## Reproduce the two arms

Activate your licensed QNX SDP 8 environment and check [guest compatibility](calendar-lab.md#guest-compatibility). In Bash, set these variables before running the commands.

- `DISK` — the absolute path to the same raw QNX disk image for both trials.
- `MANUAL` — a new output directory for the four handwritten stages.
- `AUTO` — a different new output directory for the generated repair.

Use absolute paths on the Linux filesystem. Create the parent directories and let the controller create each output directory. For each trial, record the host's `time.monotonic()` just before starting and subtract it from the `DETECTED` and `QUALIFIED` timestamps.

Run all four stages of the handwritten trial.

```sh
for stage in build-probes detect build-apps verify; do
  python3 -B guide/maintenance_trial.py --method handwritten --stage "$stage" --disk "$DISK" --out "$MANUAL" || break
done
```

Continue only if all four stages succeeded. Record a new start time for the generated repair.

```sh
python3 -B guide/maintenance_trial.py --method generated --disk "$DISK" --out "$AUTO"
```

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
