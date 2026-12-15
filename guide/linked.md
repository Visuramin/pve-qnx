# Follow a conversion across a static archive

For a complete two-target exercise, see [Repair one build target and preserve
the behavior of another](linked-build.md). The inspection below leaves your sources unchanged.

A local function pointer can hide an ordinary numeric conversion. The caller
may see only a prototype. If another object supplies the pointer, inspect
both objects in the same link to determine which function the caller can reach.

## Try the included exercise

From the source ZIP root on Linux with Python 3.11+ and Clang 17, run

```sh
python3 -B -m unittest discover -s tests -p 'test_intake14.py' -v
```

Read `CALL` and `IMPL` in [the test source](../tests/test_intake14.py).
Find the declaration, the function that returns the pointer and the actual
call. Which token could you change while keeping every original argument and
the evaluation of the provider? Check the reconstruction test after deciding.
The exercise runs on the host and includes a static archive and unsuccessful
resolutions. It does not boot QNX.

## Inspect your records

Follow [project import](import-project.md) with your own reviewed compiler
transcript. Add `--linked` to the same `workflow.py import-project` invocation,
select exactly one `--target` and supply a new `--out` path. The original
`units` section still gives the file-local evidence. Read the separate
`linked` object for the selected target. Its `units` are one-based compilation
record numbers in link order, expanding the supplied archive list.

1. In `linked.sites`, inspect the consumer file, source token, line, byte
   range and `binding_chain`. Each site ID is local to that unit.
2. In `provider_edge`, check the definition file, parameter type, origin
   positions, definition digest and body lines. The caller declaration and
   provider must agree on the pointer typedef and the single int parameter.
3. A host trial changes only the final callee plus a helper include and
   source mapping. The producer still executes, including its arguments.
   The in-memory `trial_bytes` routine is for reviewed trials. Never apply
   a saved report to new source, headers, flags or a different target.
4. Recheck target preprocessing on both sides of the call and compile and
   run both versions against a fixed behavior contract. A host `TRIAL`
   gives neither an accepted source tree nor an automatic repair. Even
   `--qnx-link` stops at cross-linking. The generic discovery profile
   remains a separate, narrower route.

Only one visible strong definition can satisfy this proof. Supported provider
bodies have an explicit return on every path to the same standard conversion.
A provider can use a local immutable pointer, a const record with one
initialized field, or a fully initialized const table. The declaration must
immediately precede the return. All table entries must name the same
function. For a two-entry table and an `int row` parameter, the
[index check](../portlab/linked.py) accepts `table[0]`, `table[row & 1]`,
and `table[row ? 0 : 1]`. It cannot prove that `table[row]` stays in bounds.

The linked result assumes the recorded
closed executable, ordinary C linkage and unchanged runtime binding.

If the list is empty, inspect the caller's original review reason, each
unit's `link_summary` and the compiler/link records. Resolve missing or
ambiguous dependencies before trying a source change. Mutable callbacks,
unresolved macros, unbounded indexes, symbol interposition, arbitrary
control flow and unknown build options remain outside this profile.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
