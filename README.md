# PVE · Verify C library behavior on QNX 8

The decimal `384.941` looks the same on screen even when two parsers store adjacent binary64 values. PVE lets a developer trace the difference to a C call, compare repairs on QNX, and collect the sources that passed. The bundled experiment covers JSON event replay, TOML configuration and calendar parsing.

![Explore the captured TOML configuration results](guide/config-replay.png)

## Reproduce the decision

Extract the package and run these commands from the directory containing `workflow.py` with Python 3.11 or newer. Open `first-review/evidence.html`. The verified sources and decision receipt are in `first-review/approved/`. Replay requires no network, compiler or QNX license.

```sh
python -B workflow.py doctor
python -B workflow.py review --out first-review
```

Switch between the current and earlier TOML parsers to see the exact input, reference word, original and adapted QNX words and the changed source. In **JSON catalog**, inspect depth **384.941**. In **Conversion limits** and **QNX messaging**, inspect edge-case behavior and the cost distribution measured in a real QNX OS 8.0.0 x86-64 QEMU guest. The host checks evidence from four disposable guest boots before creating the four-library overlay.

| Workload | Observable result |
|---|---|
| A historical USGS document in cJSON and Parson | 34 of 128 stored fields differed in each original library, zero in either adapted build |
| Jansson 2.14 JSON documents | The upstream CLI correctly reproduced 24 of 44 finite documents on QNX. It wrote a different value for 16 and rejected four as overflow. With the qualified conversion it reproduced all 44 and rejected all eight negative controls. |
| TOML configuration | 69 documents per version, two compiled parsers, upstream programs checked before and after on both systems |
| Calendar | 11 of 40 native cases differed, zero after adaptation under two errno seeds. Five applications matched 53/53 output lines |
| Scheduled maintenance workload | 148,800 generated records and 17 boundary cases matched |
| QNX messaging | A receiver validated actual parsed words. A separate timing experiment measured 3,900 single and 250 grouped round trips after warm-up |
| Fixed output | The same binary64 word printed a different integer digit through native QNX `%f`. Two reviewed calls in tomlc99's `toml_cat` now use exact fixed output. |

The fixed helper supports the dot radix, 0–18 fractional digits, signed zero and four standard rounding modes. The two admitted caller sites use six places. Parson uses a shorter exact midpoint calculation when its operands fit and keeps a multiprecision path for other inputs. cJSON uses its RC3 correction after the comparison found no consistent benefit from applying the new path to both libraries. All three paths use the same target evidence and overlay workflow.

Fresh measurement needs a licensed QNX SDP 8 and raw x86-64 system image on a Linux host with Clang 17 and QEMU. The tutorial includes the guest utilities and command line. Conversion scope and performance depend on the selected helper and the target. The experiment has no field deployment or hardware latency bound.

[Start the English codelab](CODELAB_EN.md) · [Sources and notices](THIRD_PARTY.md) · [PVE MIT license](LICENSE)

[Unmodified Lua 5.4.8 on QNX](guide/lua/README.md) · [Fresh maintenance comparison](guide/maintenance-impact.md)

Jansson is the fifth qualified library alongside cJSON, Parson, tomlc99 and tomlc17. Two clean builds and runs on QNX OS 8.0.0 in x86-64 QEMU produced identical program hashes and outputs. Replay the Jansson result with `python -B workflow.py jansson --record jansson-record`. The original demo illustrates the earlier catalog, calendar and formatting measurements. [Follow the Jansson lab](guide/jansson/README.md) · [Inspect the per-document decision](jansson-record/decision.json)
