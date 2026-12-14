# How does PVE choose a function pointer call?

In this example, the reader calls `strtod` through a local function pointer. Clang can inspect the initializer and every use of the pointer in this function.

```c
#include <stdlib.h>

double read_field(const char *text, char **end)
{
    double (*const read_number)(const char *, char **) = strtod;
    return read_number(text, end);
}
```

In `project scan`, locate the source file and the `indirect` entry with token `read_number`. Its `binding_chain` traces the call to the `strtod` initializer. PVE uses the initializer as evidence. When you select this call, `project preview` changes only the identifier on the **return** line within the function.

```diff
-    return read_number(text, end);
+    return pve_exact(text, end);
```

The full file also gains the helper include and a line mapping. The pointer declaration, argument expressions and error handling stay in place. The omitted read of a local nonvolatile constant pointer has no observable side effect. In a multi-file program, inspect each file under the exact configuration that will be built.

## Read the evidence

- Site IDs start at one **within a file and build configuration**. Pair an ID with its unit path, source digest and build options. Rescan after any change, including header edits.
- Lines and byte columns start at one. The original byte interval is zero-based, includes `offset` and excludes `end`. Declaration positions may be absent for declarations outside the main source.
- `targets` reports the proven target for a trial. `initializer_mentions` lists names that appear in the initializer, which alone cannot prove the value. Empty `targets` means the proof did not succeed.
- A source-level `TRIAL` only qualifies an edit for review. Inspect the patch and the complete link. Check the tested contract on both systems before adopting a change. The preprocessor and compiler may expose different code on QNX.

## Why did the tool stop?

| Source pattern | How to proceed |
|---|---|
| Local, automatic, nonvolatile const pointer initialized from the standard function or its address | Inspect the supported signature, token and origin in the report. |
| A chain of local const aliases, including compatible typedefs | Follow each declaration back to the original function. Each link must have a single use. |
| Mutable pointer, multiple reads, escaping address or conditional target | Inspect every assignment and use. A successful runtime observation cannot prove the other paths. |
| Parameter callback, structure member, dispatch table or external pointer | Review all producers and possible targets manually. |
| Function with jumps, switch dispatch or inline assembly | The pointer check conservatively declines the function because initialization might be bypassed. |
| Active feature-test macro, helper name collision or an included header call | Inspect header order and binding manually. A header body is outside the editable source. |

Try removing the pointer's `const` qualifier in a **separate copy** and updating its reviewed source digest. Even if the call text stays identical, PVE should withhold the automatic edit. A local declaration alone cannot exclude subsequent reassignment of a mutable pointer.

The host check uses Clang 17 and C11. It is a deliberately limited source-local proof, with separate checks for compilation and measurements. It does not infer all possible callback targets, dynamic linking behavior or runtime coverage. To return to the starting point, build the untouched original project. [Single-unit selection](multisite.md) · [English codelab](../CODELAB_EN.md)

---

[PVE](../README.md) · [Support matrix](../guide/support.md)
