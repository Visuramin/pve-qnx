# Qualify a single Lua decimal conversion on QNX 8

The [fixed-point follow-up](fixed/README.md) starts from this exact decimal build and addresses the two remaining printed differences in a separate experiment.

The [unchanged interpreter exercise](README.md) found three discrepancies in eight requests. One involved a stored number. Two involved printed digits. This follow-up targets the stored number in the generic double build of Lua 5.4.8.

## Replay the result

From the PVE source root, use Python 3.11 or newer.

```sh
python3 -B guide/lua/qualify_decimal.py --record guide/lua/decimal-record
```

The command verifies file hashes and rechecks 50 rows per interpreter against the [registered plan](decimal-plan.json). Each row contains an input index, a big-endian binary64 word or `nil`, and a six-place output for the first eight cases. The [Lua probe](decimal-record/inputs) calls `tonumber`, packs the result and prints the bytes. The host computes decimal expectations with integer ratios and nearest-even rounding, then cross-checks with Python's binary64 conversion.

Compare the four program hashes in the [build record](decimal-record/build.json) with the [execution receipts](decimal-record/executions.json). The host checks the Linux executables and obtains QNX binary digests inside the guest. The reviewer checks the exact source patch, license, compiler arguments, source identities and distinct binary hashes, then matches each program to its output. These checks establish consistency of the supplied records. They depend on the integrity of the code and evidence you received.

| Correct observations | Original QNX | Adapted QNX | Original and adapted Linux, each |
|---|---:|---:|---:|
| Decimal words | 28/39 | 39/39 | 39/39 |
| Hexadecimal words | 5/5 | 5/5 | 5/5 |
| Invalid strings returning nil | 6/6 | 6/6 | 6/6 |
| Six-place outputs on the historical inputs | 6/8 | 6/8 | 8/8 |

Compare row 1 of the [original](decimal-record/qnx-original.txt) and [adapted](decimal-record/qnx-adapted.txt) captures. For `384.941`, the last byte changes from `94` to `93`. Both displays say `384.941000`. In rows 2 and 7, the stored values already agree and the original printing discrepancies persist. [Read the full decision](decimal-record/decision.json).

## Why only one branch changes

Two clean runs reproduced all four executable hashes and all four output streams. The [execution receipt](decimal-record/executions.json) pairs each executable digest with its output. Compare it with the [compiler record](decimal-record/build.json). Replay also checks the registered patch, helper, commands and license. Hashes allow comparison with a trusted copy of the record. They do not attest a physical device.

In the selected build, the two macros in `l_str2dloc` resolve to `strtod`. The hexadecimal macro delegates to the decimal macro. Changing the shared macro definition would affect both paths. The [patch](decimal-record/source.patch) changes just the decimal invocation, preserves the end pointer, and checks the configured number type at compile time. The driver requires the exact archive and hashes of `lobject.c` and `luaconf.h`. Ordinary inspection still sends ambiguous macro uses for review.

`ACCEPT_DECIMAL_ONLY` covers the tested Lua decimal input path in the C locale under default rounding on QNX OS 8.0.0 x86-64 in QEMU. Dynamic formatting in `lstrlib.c` remains outside this repair. The independent decimal series includes 24 seeded inputs. These counts describe the registered workload.

## Build and measure again

Use the [codelab's Linux prerequisites](../../CODELAB_EN.md), Python 3.12+, Clang 17, QEMU and a licensed QNX SDP 8 installation. Source the SDK environment and download the [original Lua 5.4.8 archive](https://www.lua.org/ftp/lua-5.4.8.tar.gz). Set `ARCHIVE` to its path and `DISK` to a local raw QNX 8 x86-64 image.

```sh
OUT="$(mktemp -d)/lua"
python3 -B guide/lua/qualify_decimal.py --archive "$ARCHIVE" --disk "$DISK" --out "$OUT"
python3 -B guide/lua/qualify_decimal.py --record "$OUT/record"
```

The runner builds the original CLI and relinks it with one adapted source unit for each platform. On success, inspect `approved/lobject.c`, `approved/exact.h`, the decision and both license notices. Build a separate copy of the same Lua release with those two files under `src/`. Keep the original source tree for rollback. A stopped trial leaves diagnostics in its own output directory. The archive stays external. [Lua copyright and license](decimal-record/LUA-LICENSE) · [PVE license](../../LICENSE)
