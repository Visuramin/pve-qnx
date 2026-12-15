# Reproduce an unchanged application's result

This page preserves the original observation. The [separate follow-up](decimal.md) qualifies a change to the decimal branch and measures the two outstanding display differences.

Before downloading or building the interpreter, the team fixed the version at Lua 5.4.8 and chose eight inputs covering known behaviors and controls. This was the first Lua evaluation. Both systems used the same C sources, C locale and default rounding. The script calls `tonumber`, serializes the stored double in big-endian order and requests six fractional digits. Python’s `float`, `float.fromhex`, `struct.pack` and `format` provide the reference.

Download the [original Lua 5.4.8 tarball](https://www.lua.org/ftp/lua-5.4.8.tar.gz). Its [published SHA-256](https://www.lua.org/ftp/) is `4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae`. Use the [Linux and QNX setup](../../CODELAB_EN.md#4-run-on-qnx-8) with Python 3.12 or later. Set `DISK` to your authorized raw guest image. From the repository root, substitute the local archive path below and choose a new output directory.

```sh
python3 -B guide/lua/repeat.py --archive /path/to/lua-5.4.8.tar.gz --disk "$DISK" --out /var/tmp/new-lua-check
```

Compare [all Linux rows](lua-linux.txt) with [all QNX rows](lua-qnx.txt) and the [exact input](cases.lua). On QNX, seven of eight stored words and six of eight fixed-point strings matched the reference. All sixteen Linux observations matched.

- For `384.941`, six-place formatting hid a one-step difference in the stored word.
- For `5e+22` and `9007199254740993.0`, the stored word matched but the printed digits differed.
- The other five inputs matched on both checks.

In this generic double build, lines 230 and 231 of `lobject.c` select hexadecimal and decimal conversion macros that resolve to `strtod`. PVE identified both parsing calls and returned `REVIEW` for the unit. It found no direct `strtod` calls in `lstrlib.c` or `lbaselib.c`.

The third location required manual tracing. In `lstrlib.c` at line 1330, find `l_sprintf` after `addlenmod`. Fixed-point output shares a dynamic format with `e/E/g/G`. The pinned TOML formatting change does not support that site. PVE changed none of these three locations automatically and verified no repair in this experiment. The integer hexadecimal output only displays the packed bytes for inspection. This inventory covers the tested decimal and hexadecimal input paths and fixed-point output.

The kernels and compiler families differed. Three of eight inputs exposed discrepancies in this unchanged application. The experiment cannot estimate how often other inputs or applications would encounter them.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Support matrix](../../guide/support.md)
