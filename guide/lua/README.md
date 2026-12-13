# Reproduce an unchanged application's result

This page preserves the original observation. The [separate follow-up](decimal.md) qualifies a change to the decimal branch and measures the two outstanding display differences.

The protocol fixed Lua 5.4.8 and eight literal inputs before fetching or building the interpreter. The inputs cover known behaviours and controls. Lua was new to this evaluation. The operating systems used the same C sources, C locale and default rounding. The script calls tonumber, serializes the stored double in big-endian form, then requests six fractional places. Python float/fromhex, struct.pack and format provide the reference.

Download the [original Lua 5.4.8 tarball](https://www.lua.org/ftp/lua-5.4.8.tar.gz). Its [published SHA-256](https://www.lua.org/ftp/) is `4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae`. On the Linux host from the codelab, with the SDK sourced, run from the repository root using Python 3.12 or newer.

```sh
python3 -B guide/lua/repeat.py --archive /path/to/lua-5.4.8.tar.gz --disk "$DISK" --out /var/tmp/new-lua-check
```

Compare [all Linux rows](lua-linux.txt) with [all QNX rows](lua-qnx.txt) and the [exact input](cases.lua). Seven QNX words and six fixed strings matched across eight inputs. All sixteen Linux observations matched. For 384.941 six-place formatting hid a one-step word difference. For 5e+22 and 9007199254740993.0 the word matched and the fixed text differed. The other five inputs agreed on both observations.

In this generic double build, lobject.c lines 230 and 231 select hex and decimal conversion macros that resolve to strtod. PVE's source inspector counted both calls and returned REVIEW for the unit. In lstrlib.c the fixed floating output shares a dynamic format with e/E/g/G at line 1330 (locate l_sprintf following addlenmod). The pinned TOML format transform does not support that site. The decimal inspector also returned zero direct strtod calls in lstrlib.c and lbaselib.c. Of three relevant conversion/output locations, two were counted as parsing calls, one required manual tracing, zero were automatically changed, and zero repairs were verified. Integer hex formatting used to display the packed bytes is instrumentation. This inventory covers the tested decimal/hex-to-double and fixed-output path, not all Lua functions.

Kernels differ, compiler families differ, and three of these eight inputs exposed discrepancies under this setup. The experiment establishes that the unchanged application observes the differences. It gives no prevalence estimate for other inputs or applications.
