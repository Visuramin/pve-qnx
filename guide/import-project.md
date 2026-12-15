# Import an existing C build

Use Linux, Python 3.12 and Clang 17. Local static archives also need GNU ar.
Review the sources, headers and configuration first. The importer reads POSIX command
records as data. It never launches Make, CMake, recorded executables or the resulting
program. A normal scan invokes the host compiler and linker in temporary output space.
Use `--list` to inspect records without invoking either.

## Try a small application

Start in a fresh copy of this source package. Pick a new folder name if
`import-lab` exists. The example prepares the sources and build records. First,
list the compilation records. Then supply the link order and inspect the target.

```sh
python3 -B examples/archive/prepare.py import-lab
python3 -B workflow.py import-project --root import-lab/archive --database import-lab/compile_commands.json --list --out import-lab/records.json
printf '%s\n' '{"version":1,"targets":{"archive":["src/archive.c","vendor/cJSON/cJSON.c","vendor/parson/parson.c","src/serial.c","-lm"]}}' > import-lab/links.json
python3 -B workflow.py import-project --root import-lab/archive --database import-lab/compile_commands.json --link import-lab/links.json --target archive --out import-lab/inspection.json --contract import-lab/build.json
```

Expect `LISTED` and then `HOST_LINKED`. Open `inspection.json` and compare
`recorded`, `normalized`, `headers`, `sites` and `affected_targets`. The database alone
cannot tell you link order. Copy the exact order from a trusted link record.
An entry can name a source, a unique object output, or a one-based `row:N` from
the list. Different flags for the same source remain separate rows. For a local
static library add an `archives` map such as `{"libmath.a":["rate.o","tax.o"]}`
at the top level and name that archive in the target order. The archive is rebuilt.

The optional `build.json` specifies a build. It contains no selected calls or
expected results. Supply a separate application contract for discovery. Exporting
the build requires a root-relative clang-17 C11 O2 record for every C file,
simple paths, one configuration and optional trailing libm. Discovery also
defines `_XOPEN_SOURCE=700` and the QNX compiler defines `_QNX_SOURCE`.
Recheck preprocessing and behavior under those settings. Omit `--contract` when
inspecting other builds. Successful host linking does not establish correctness on the QNX target.

## Your records

* Put source, generated headers and build folders under one reviewed root.
  Set `--base` for relative database directories or a Make transcript from
  another working directory. Each file and include path resolves from the
  recorded directory. Absolute POSIX paths are supported within the root.
  Quoted spaces are supported. A shared report replaces the root with `$ROOT`.
  Inspect project names and macro values separately before sharing.
* Use `--database` plus `--link`, or use `--make-log` with one plain compiler,
  archive or link command per line. The Make transcript must include the
  target link command and every input object. Select its exact `-o` name.
* For CMake Makefile exports, `--cmake BUILD` reads `BUILD/compile_commands.json`.
  It looks for `CMakeFiles/*.dir/link.txt` in `BUILD` and in the compiler working
  directories recorded under it. A relative `output` field starts at `BUILD`.
  A relative `-o` argument starts at the compiler’s working directory.
  Both must identify the same object. Tests used reconstructed CMake metadata.
  For other generators, provide the database and explicit ordered links.
* The importer keeps recorded optimization and language options, simple
  definitions and undefinitions, project `-I`, `-iquote`, `-isystem` and separate
  `-include file.h` arguments in order. It uses Clang 17 even for cc or gcc
  records. Compiler defaults, system headers and implementation extensions
  can differ from the original build.
* Imported records must be reviewed. The tool is not a sandbox. Unsupported
  flags, response files, unresolved dependencies, ambiguous links or path
  escapes stop the import. Resolve the missing inputs or inspect manually.
  Keep every required option. No shared header is automatically changed.

The importer analyzes all listed configurations and links one named target.
Rerun every affected target after changing a shared header. Limits include
512 records, 8 MiB per source and 8,192 distinct project files. The scale
experiment covered 64 units and 512 files. Trial sites from local pointer
analysis still require linkage checks, execution and behavioral evidence.
Removing the new report files and temporary example tree leaves the original
project untouched.

After a source or header change, [reinspect the project](build-refresh.md) to identify which build records need a fresh review.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
