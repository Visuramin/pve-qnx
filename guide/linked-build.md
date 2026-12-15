# Repair one build target and preserve the behavior of another

<a name="repair-one-target-and-preserve-its-neighbor"></a>

Use this exercise when two programs share the same source, but only one
program should change. The recorder stores a pair of binary64 words. The monitor
retains the platform's original conversion behavior. Both use an external
function in a static archive. A generated header identifies Debug and Release.

This exercise uses a dedicated mode for a limited class of linked programs.
PVE does not execute arbitrary build recipes.
Review the application and build commands before running them.

## 1. Build a copy on Linux

Use Linux with Python 3.11+, Clang 17, GNU Make and `ar`. The optional CMake
route requires CMake 3.20 or later and the Unix Makefiles generator. Keep the
working tree on a Linux filesystem. Run these commands from the project root
in one shell.

~~~sh
T=$(mktemp -d)
cp -r guide/linked-case "$T/meter"
mkdir "$T/meter/build"
LC_ALL=C make -C "$T/meter/build" -f ../Makefile PROFILE=Debug > "$T/make.log"
printf '1.5|-7.25\nbad|0\n' | "$T/meter/build/recorder"
printf '1.5|-7.25\nbad|0\n' | "$T/meter/build/monitor"
python3 -B workflow.py import-project --root "$T/meter" \
  --make-log "$T/make.log" --target build/recorder --linked --out "$T/preview.json"
python3 -B guide/linked-case/contracts.py Debug "$T/contracts"
~~~

Check that the two programs use different tags, 11 and 12. The last column
must be 4. It counts evaluations in the provider and argument paths. The second
line must be rejected. Inspect `linked.sites` in `$T/preview.json`. The provider
and caller belong to the selected link. The preview has no guest results.

For CMake, use a fresh copy in a new temporary directory, configure with
`cmake -G "Unix Makefiles" -S "$T/meter" -B "$T/meter/build" -DCMAKE_C_COMPILER=clang-17 -DCMAKE_BUILD_TYPE=Debug`
and run `cmake --build "$T/meter/build" --verbose`. Replace
`--make-log "$T/make.log"` with `--cmake "$T/meter/build"` throughout this guide.
The importer reads the compilation database and link records. The linked
runner also reads the configuration from `CMakeCache.txt`. You can omit
`--configuration Debug` for CMake. An explicit name must match the cache.
For Release, use a fresh copy, change Debug to Release everywhere and regenerate
both contracts. The Release tags are 21 and 22.

### Preview both linked programs without a guest

Use a reviewed pair of build targets with a shared consumer and a unique provider. This step links four programs using Clang 17 and ar. It runs neither application and starts no guest. You can stop here to inspect the proposed source changes.

After step 1, stay in the same shell. Run this command from the project root, using the substitution above if you chose CMake.

~~~sh
python3 -B -m portlab.linked_build --host-preview \
  --root "$T/meter" \
  --make-log "$T/make.log" --target build/recorder --configuration Debug \
  --extra Makefile --extra setup.h.in --extra CMakeLists.txt --extra qnx.cmake \
  --out "$T/host-review"
~~~

GNU Make prints its working directory at the start and end of this log.
For a plain list of commands without those lines, supply
`--base "$T/meter/build"`. Nested or incomplete directory records require
review. For Make, check the profile name against the flags and generated
header yourself. The transcript alone cannot prove the name of the profile.
Use the same configuration and extras for preview and measurement.

In `$T/host-review/`, open `preview.json` and `changes.patch`. A `HOST_PREVIEW` result means that the original and trial versions of both programs linked on Linux. The trial includes every eligible linked call in the selected profile. The preprocessor check compares the neighboring program's active source before and after. Runtime behavior remains unmeasured.

In `profile.json`, inspect the recorded commands, link order, generated headers, consumer locations, target guard and provider. `builds.json` holds the host build commands and binary digests. The original and trial directories contain the inspected files and any requested extras. Keep the original project unchanged.

Save the digest printed after `--preview-sha256` and set `PROFILE_PIN` to that value for step 2. The measurement command checks the current profile against your saved digest before building candidates. The confirmation contract still needs its own independent `--confirm-sha256`. A changed project, host compiler, tracked tool or normalized build profile requires a new review.

Only the measured command can choose a subset and export an accepted tree. Read the final `changes.patch` because that subset may differ from the all-sites preview. Continue using the original project if a check fails.

## 2. Measure and confirm

Use your own licensed QNX SDP 8 installation and authorized local QNX 8.0
x86-64 guest with the prerequisites in the main guide. Source the SDP environment.
Set `DISK` to the approved raw image and `PIN` to the confirmation digest printed in step 1.
For `LOCK`, use the same dedicated path for every runner sharing this guest.
Choose an existing directory outside the source and output trees. The lock file itself
may be absent or an empty regular file. A symbolic link is rejected.
Keep that digest independently. This step executes the reviewed C code locally
and boots two disposable guests. Both programs read one line per sample from
standard input and emit one line per sample with no diagnostics.

~~~sh
python3 -B -m portlab.linked_build --root "$T/meter" \
  --make-log "$T/make.log" --target build/recorder --configuration Debug \
  --extra Makefile --extra setup.h.in --extra CMakeLists.txt --extra qnx.cmake \
  --selection "$T/contracts/selection.json" --confirmation "$T/contracts/confirmation.json" \
  --preview-sha256 "$PROFILE_PIN" --confirm-sha256 "$PIN" \
  --disk "$DISK" --lock "$LOCK" \
  --execute-reviewed --out "$T/proof"
~~~

The selection covers every subset of the proven calls. The locked proposal
is rebuilt before confirmation. Each single removal must reintroduce a
problem on both datasets. A diagnostic build must reproduce production output.
The monitor must preserve its original output on each system, even when that
output differs between systems. Each target gets a separate link. The runner
rebuilds using the recorded host options and an explicit QNX compiler mapping.
It never invokes the project's Makefile, scripts or CMake during selection.

## 3. Inspect and rebuild

Read `decision.json`, `profile.json`, `changes.patch` and the results for each variant in
`search` and `confirm`. The selected mask is local to this profile. Bit zero
refers to the first recorded site. Exit 0 with ACCEPT produces `export`. KEEP
returns 10 and REVIEW returns 13. A stopped run may report only a reason.
A wrong confirmation digest, reused input, incomplete output, changed
monitor output or ambiguous provider must never produce an accepted source tree.
Each measured run preserves separate `.out` and `.err` files, including empty
diagnostics. Before scoring a phase, PVE compares these files with the bytes
captured during that run. Reopening a saved folder cannot issue a new approval.

Only after ACCEPT, rebuild a copy of the export. Avoid changing sealed evidence.

~~~sh
cp -r "$T/proof/export" "$T/rebuild"
(cd "$T/rebuild/build" && make -f ../Makefile PROFILE=Debug)
printf '1.5|-7.25\nbad|0\n' | "$T/rebuild/build/recorder"
~~~

The exported example also supports a separate CMake cross-build. Configure
a fresh copy with `-DCMAKE_TOOLCHAIN_FILE=./qnx.cmake` instead of the host
compiler switch. A cross-build alone cannot establish target behavior.

To recover, keep using your unchanged source. You can also verify the reverse
patch in a new copy when Git is available.

~~~sh
cp -r "$T/proof/export" "$T/restored"
(cd "$T/restored" && git apply --reverse "$T/proof/changes.patch")
diff -r "$T/proof/original" "$T/restored"
~~~

## Scope

Use two links, one shared consumer, a distinct numeric target definition,
1–6 verified cross-unit calls, unambiguous providers, stable Clang 17 recipes
without debug symbols and a C-locale nearest-rounding conversion. Each batch
contains 1–512 unique printable ASCII input lines and exact expected lines,
each up to 512 bytes. For the [sample meter](linked-case/meter.c#L25-L26),
limit each input to 510 bytes so the line feed and terminating null byte
fit in its 512-byte buffer. Use the matching target configuration for every rebuild.
Generated headers are checked as inputs. Add all needed reviewed templates,
build files and notices with `--extra`. The snapshot only contains the
inspected dependencies and requested extras. Only the selected profile has
evidence. Reinspect after any change to the build or application.

An external provider can return a pointer from a fully initialized local
constant table. Every entry must name the same standard `strtod` declaration.
For example, with an `int row` parameter and a two-entry table, PVE can
verify `table[row & 1]` and `table[row ? 0 : 1]`. A bare `table[row]`, a
missing slot or a second possible function requires review. The provider
and its argument still execute. Only the later call through the pointer changes.

Keep the selection and confirmation inputs distinct. In this pipe-delimited
example, PVE checks each complete decimal field across both sets by spelling,
exact value and binary64 representation. Rewriting `1.0` as `10e-1` does
not make it independent. For nondecimal text, only whole-line reuse is checked.
Inspect the separation counts and unrecognized field counts in the decision.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
