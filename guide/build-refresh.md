# Reinspect a changing C project

Start with the [build import example](import-project.md). Keep its reviewed
source directory, compilation database and explicit target order. Use a new
report name for each session. The following command runs on Linux with
Clang 17.

```sh
python3 -B workflow.py import-project \
  --root import-lab/archive --database import-lab/compile_commands.json \
  --link import-lab/links.json --target archive --refresh \
  --out import-lab/watch.json
```

After the first report, save your source edits. Press Enter once to generate
`watch.2.json` and compare it with `watch.json`. Enter `q` to finish. Every report
must have a new path outside the source tree. Use a fresh invocation to
export a compatible discovery contract.

1. Check `units` for each compilation of a file. The same source may have
   different active code under different options. Follow `affected_targets`
   from a generated or shared header to each target that needs a rebuild.
2. Read `refresh.reparsed` and `refresh.reused` as one-based **compilation
   record numbers**. The session rechecks Clang, compiler arguments, source
   bytes, preprocessed text and project headers. It retains analysis and
   eligible host objects only within this process. A failed pass clears
   both. Restart the session after toolchain or environment changes.
3. Inspect `refresh.object_hits` and `refresh.object_builds` for actual
   reuse and compilation. For a clean build, read `build.commands` for the
   compile and archive steps and `build.link` for the final link command.
   Each pass rebuilds local archives, cross-compiles any requested QNX
   objects and relinks the selected target. The session retains at most
   64 MiB of host object data. Larger builds may need additional compiles.
   Rerun the command for each affected target.
4. For a clean comparison, repeat the command without `--refresh` and with
   a new output path. Compare the JSON objects after removing only
   `elapsed_seconds` and `refresh`. If they differ, keep the input records
   and investigate the discrepancy before acting on either report.

With a configured QNX SDP 8 environment, `--qnx-link` adds a temporary
x86-64 build. Check `cross_link.commands` and `cross_link.link` for the
compile and link steps. Compare archive inputs, link order and the binary
digest. Both builds leave `execution` at `UNMEASURED`.
Run reviewed applications separately on the intended target before relying
on a behavioral result.

## Read a function-pointer result

A `TRIAL` site can refer to a private function defined earlier in the file
that returns a pointer to `strtod` on every supported branch. Read `binding_chain`
from the called token through local aliases and `static-return` entries.
Each entry records declaration and origin positions. The trial replaces
only the final callee token and keeps the original producer invocation,
including any effects in its arguments.

For a `REVIEW` site, start with the recorded file, caller, location and
reason. Inspect its headers and all participating definitions. A prototype
alone cannot establish what an external function returns. A writable
table, a pointer passed to another function or a different target branch
requires separate analysis. An unrelated direct call can still be eligible.
Check preprocessing on both platforms and capture behavior for each
selected edit. The general importer accepts more build configurations than
the optional discovery contract.

For a function supplied by another translation unit, use the explicit
[linked target inspection](linked.md) path. It preserves the unit-level
review and adds a separate target-level trial when the required evidence
is present. An inspection never grants permission to export.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
