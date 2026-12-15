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
(cd "$T/meter/build" && make -f ../Makefile PROFILE=Debug) > "$T/make.log"
printf '1.5|-7.25\nbad|0\n' | "$T/meter/build/recorder"
printf '1.5|-7.25\nbad|0\n' | "$T/meter/build/monitor"
python3 -B workflow.py import-project --root "$T/meter" --base "$T/meter/build" \
  --make-log "$T/make.log" --target build/recorder --linked --out "$T/preview.json"
python3 -B guide/linked-case/contracts.py Debug "$T/contracts"
~~~

Check that the two programs use different tags, 11 and 12. The last column
must be 4. It counts evaluations in the provider and argument paths. The second
line must be rejected. Inspect `linked.sites` in `preview.json`. The provider
and caller belong to the selected link. The preview has no guest results.

For CMake, use a fresh copy in a new temporary directory, configure with
`cmake -G "Unix Makefiles" -S "$T/meter" -B "$T/meter/build" -DCMAKE_C_COMPILER=clang-17 -DCMAKE_BUILD_TYPE=Debug`
and run `cmake --build "$T/meter/build" --verbose`. Replace
`--make-log "$T/make.log"` with `--cmake "$T/meter/build"` in both commands.
The importer requires the real compilation database and link records.
For Release, use a fresh copy, change Debug to Release everywhere and regenerate
both contracts. The Release tags are 21 and 22.

### Preview both linked programs without a guest

Use a reviewed pair of build targets with a shared consumer and a unique provider. This step links four programs using Clang 17 and ar. It runs neither application and starts no guest. You can stop here to inspect the proposed source changes.

After creating the Make record in step 1 of the linked build guide, run the following command from the project root in the same shell.

~~~sh
python3 -B -m portlab.linked_build --host-preview \
  --root "$T/meter" --base "$T/meter/build" \
  --make-log "$T/make.log" --target build/recorder --configuration Debug \
  --extra Makefile --extra setup.h.in --extra CMakeLists.txt --extra qnx.cmake \
  --out "$T/host-review"
~~~

For a reviewed CMake build, use `--cmake "$T/meter/build"` in place of the Make log option. Use the same configuration and extras for preview and measurement.

Open `preview.json` and `changes.patch`. A `HOST_PREVIEW` result means that the original and trial versions of both programs linked on Linux. The trial includes every eligible linked call in the selected profile. The preprocessor check compares the neighboring program's active source before and after. Runtime behavior remains unmeasured.

In `profile.json`, inspect the recorded commands, link order, generated headers, consumer locations, target guard and provider. `builds.json` holds the host build commands and binary digests. The original and trial directories contain the inspected files and any requested extras. Keep the original project unchanged.

Save the printed profile digest separately. Add `--preview-sha256` followed by that digest to the existing `--execute-reviewed` command in step 2. The measurement command checks the current profile against your saved digest before building candidates. The confirmation contract still needs its own independent `--confirm-sha256`. A changed project, host compiler, tracked tool or normalized build profile requires a new review.

Only the measured command can choose a subset and export an accepted tree. Read the final `changes.patch` because that subset may differ from the all-sites preview. Continue using the original project if a check fails.

## 2. Measure and confirm

Use your own licensed QNX SDP 8 installation and authorized local QNX 8.0
x86-64 guest with the prerequisites in the main guide. Source the SDP environment.
Set `DISK` to the approved raw image, `LOCK` to a dedicated shared guest lock
outside both trees and `PIN` to the confirmation digest printed in step 1.
Keep that digest independently. This step executes the reviewed C code locally
and boots two disposable guests. Both programs read one line per sample from
standard input and emit one line per sample with no diagnostics.

~~~sh
python3 -B -m portlab.linked_build --root "$T/meter" --base "$T/meter/build" \
  --make-log "$T/make.log" --target build/recorder --configuration Debug \
  --extra Makefile --extra setup.h.in --extra CMakeLists.txt --extra qnx.cmake \
  --selection "$T/contracts/selection.json" --confirmation "$T/contracts/confirmation.json" \
  --confirm-sha256 "$PIN" --disk "$DISK" --lock "$LOCK" \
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
each up to 512 bytes. Use the matching target configuration for every rebuild.
Generated headers are checked as inputs. Add all needed reviewed templates,
build files and notices with `--extra`. The snapshot only contains the
inspected dependencies and requested extras. Only the selected profile has
evidence. Reinspect after any change to the build or application.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
