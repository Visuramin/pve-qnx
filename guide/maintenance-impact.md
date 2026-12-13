# A prepared maintenance repair on QNX

The same 40 date inputs under two errno seeds and the same 17 boundary requests were used for both arms. The handwritten solution existed before timing started. The automatic arm generated its solution from the measured pair and the pinned source. Each arm used a fresh working directory, two disposable QNX 8.0.0 x86-64 guests on the same backing image, ten compilations (five per platform), five copied guest executables and five captured command outputs. Both original and alias-only builds matched 13 of 17 destination rows. Both selected repairs matched all 17. Each arm accepted one correct candidate and rejected one incorrect candidate. No unsupported input site was submitted for adaptation in this task.

| One paired run, manual first | Staged with handwritten repair | Automatic with generated repair |
|---|---:|---:|
| Controller invocations | 4 | 1 |
| First confirmed discrepancy, seconds | 28.78 | 27.50 |
| Verified repair, seconds | 59.43 | 55.00 |
| Total elapsed, seconds | 59.47 | 55.01 |
| Guest boots, file transfers, compile calls | 2 / 5 / 10 | 2 / 5 / 10 |

The controller started each staged command programmatically. No human operated either trial. No human development time, onboarding time or person-hours were measured. The timing is descriptive and includes boot variance and fixed run order. PVE reduced explicit invocations for the prepared task. Both arms performed the same amount of target testing.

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
