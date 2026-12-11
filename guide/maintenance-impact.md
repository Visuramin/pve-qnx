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

Source the licensed SDK as in the codelab and use two new absolute paths on the Linux filesystem. Run the four staged commands and then the single generated arm. Both need the same raw QNX disk. The controller prints the monotonic timestamp when it detects the discrepancy and when it verifies the repair. Capture a start timestamp on the same host to compute elapsed time.

```sh
for stage in build-probes detect build-apps verify; do
  python3 -B guide/maintenance_trial.py --method handwritten --stage "$stage" --disk "$DISK" --out "$MANUAL" || break
done
python3 -B guide/maintenance_trial.py --method generated --disk "$DISK" --out "$AUTO"
```
