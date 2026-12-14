# Preview a conversion in your own C file

Use Linux or WSL, Python 3.11+ and Clang 17. This exercise compiles two host objects and creates a source diff. You can inspect both versions without linking or executing your application.

## Start with a complete example

From the repository root, run the following commands. Use a new output directory each time.

```sh
src=decimal/upstream/parson/parson.c
python3 -B workflow.py inspect --input "$src"
python3 -B workflow.py inspect --input "$src" --out parson-trial
cat parson-trial/source.patch
```

Find the call in `parse_number_value`. Compare the two arguments before and after the change. The preview adds the helper include, restores the source basename and line numbers with `#line`, and replaces the callee with `pve_exact`. The original file stays in place.

## Supply your configuration

For a smaller example with measurements, follow the [offset reader](../examples/reading/README.md). Check why a one-step difference in the stored value changes a decision at an inclusive boundary.

Use a regular `.c` file with a simple ASCII filename. Repeat `-I` for header directories and `-D` for simple build definitions. For example, if your build enables its parser with `USE_SENSOR`, use the same switch here.

```sh
python3 -B workflow.py inspect --input /path/to/sensor.c -I /path/to/headers -D USE_SENSOR=1 --out sensor-trial
```

The host uses C11 and `_XOPEN_SOURCE=700`. The inspector considers the active translation unit under those flags. Check skipped conditional branches separately. If your build requires other options, symbol interposition or another dialect, review the result against the actual build.

| Decision | What to check |
|---|---|
| REVIEW | Read the reason. Look for an incompatible declaration, redirected symbol, another conversion in a header, macro expansion or an address taken through a pointer. Check the include directories and build flags before retrying. |
| TRIAL | Open `receipt.json` and compare the caller, original byte range and SHA-256 with your file. The `--out` option also checks active primary-file text after preprocessing and compiles both objects. Review any header interactions in the full project. |

The trial directory contains `adapted.c`, `exact.h`, `source.patch`, `PVE-LICENSE` and `receipt.json`. Keep the original project's notices. The receipt records local include paths and flags. The host uses the source basename for `__FILE__` in both objects. The native conversion determines the token boundary and `errno`. For supported decimal inputs with a dot radix, the helper attempts an exact nearest-even correction.

**Target status remains `UNMEASURED`.** Compare both builds in a separate checkout using your target compiler, representative inputs, expected bits, error cases and performance budget. Keep `exact.h` beside the preview, use the original include path, and link the math library as required. To roll back, select the original translation unit again. See [Jansson qualification](jansson/README.md) for a complete pinned example with guest measurements, process statuses and independent reference checks.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
