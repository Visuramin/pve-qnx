# Supported workflows and validation evidence

For imported builds, PVE checks the reviewed translation units for a local definition that redirects the library reader. A declaration can use a different C name yet export the symbol `strtod`. Inspect any external objects separately. Internal Python routines and older study scripts do not provide the same entry checks as the workflow commands.

<a name="application-support-and-evidence"></a>

Start with the task you want to complete. Run commands from the repository root.

- [Check a calculator comparison](threshold/README.md) offline. Generic cursor hints require review. Only the pinned TinyExpr revision supports staging.
- [Replay the recorded YAJL decision](../replay/README.md) offline.
- [Preview a change in one C file](source-preview.md) or [import a project](import-project.md) on Linux.
- [Run a fresh selection and confirmation on QNX](console/README.md) with your own SDK and guest image.
- [See how PVE checks a source edit](qualification-path.png). Compare Linux and QNX results, use Clang to match the call to the source bytes, run the candidate on QNX and check reserved inputs against an independent reference.

All recorded target runs here used QNX OS 8.0.0 x86pc in a local x86-64 QEMU guest. They do not establish physical hardware performance or real-time guarantees. Customer deployments and human usability were outside the evaluation.

**[YAJL 2.1.0 replay](../replay/README.md)** — On QNX, 34 of 48 arrays printed correctly. Of those 34, **25** contained at least one incorrect binary64 value at the formatting call. The patch raised the count passing both checks from 9 to 48. Run `python3 -B replay/check.py --source` to verify the public record and source hashes offline.

**[Archive receiver](decision-path/README.md)** — For the bundled four-unit example, PVE found three reads, checked eight subsets, confirmed the selected patch on 72 separate inputs and rebuilt the delivered source. A separate QNX process compared 104 matching snapshots and eight deliberate changes, then checked eight invalid messages without comparing numeric values. The same inputs count only once across repeat runs.

**[Terminal selection](console/README.md)** — PVE tested 12 YAJL candidates on 24 selection arrays and used 48 separate confirmation arrays. The two edits preserved 48/48 Linux results and all eight expected malformed-input responses. [Read the status before confirming](console/README.md#3-select-without-touching-the-source). Supply reviewed upstream source and a bounded contract for direct `strtod` calls and supported standalone `printf` calls with literal `%f` or `%g` formats.

**[Linked programs](linked-build.md)** — A recorder and a monitor share a static library. The monitor must retain its original output on each platform. The reviewed profile covers two targets and 1–6 verified calls across source files in one configuration.

**[Single-call receipt](cformat/profiles/DECIMAL15.md)** — This opt-in API compares a native `strtod` result with a corrected value and retains the error status and floating-point flags from the same call. The caller decides how to handle a native range error alongside a corrected finite value.

**[Discovery and confirmation](discovery.md)** — The four-unit archive checker improved from 38/48 to 48/48 in selection and from 61/96 to 96/96 on reserved rows. The Jansson CLI improved from 20/38 to 38/38 and from 23/32 to 32/32, respectively. The bundled discovery capture covers the archive checker. For this Jansson trial, the repository provides inputs and expected results, so the two baseline counts require a separate run to reproduce. `workflow.py`, `portlab/discover.py` and `discovery_*.py` cover one reviewed local C11 profile and select decimal calls without user-supplied sites.

**[Import](import-project.md)** — `portlab/intake.py` reads recorded commands, lists configurations and links on the host. It does not run arbitrary builds. Successful import alone cannot establish eligibility for QNX execution.

**Call analysis** — `portlab/bindings.py` extends the [earlier analyzer](project-sites.md) to cover direct calls and selected bindings with a single provable target. Unresolved aliases, changing targets and differing active lines require review. General analysis across functions remains outside scope.

**[C formatting](cformat/README.md)** — On separate QNX validation inputs, exact text matches rose from 8/40 to 40/40 for `toml_cat` fields, from 33/64 to 64/64 for a Jansson library probe and from 228/600 to 600/600 for finite decimal formatting requests. The tests cover selected C `printf` and `snprintf` formats. Matching text does not establish identical floating-point exception flags.

**[Costs and IPC](qnx-cost/README.md)** — With the known edit, incorrect receiver decisions fell from 54 to zero on 120 historical rows in a local QNX messaging test. Timings include process startup and guest scheduling.

**[Earlier selected sites](../examples/archive/README.md)** — This earlier run used explicit edits on 120 rows. The 48 historical discovery rows came from these 120. **Do not count them as independent observations.** `workflow.py project` and `field` remain available.

**[Earlier single-file tasks](../examples/telemetry/README.md)** — `examples/telemetry` checks paired readings. `examples/reading` checks threshold decisions under a separate contract.

**[Earlier upstream documents](jansson/README.md)** — A preselected Jansson repair raised the valid document count from 24/44 to 44/44. The program rejected eight negative controls covering syntax and range errors.

**[Lua](lua/extended/README.md)** — The interpreter studies cover selected Lua 5.4.8 decimal conversions and a bounded output adapter. The [reviewed Lua changes](lua/README.md) do not establish automatic repair of arbitrary Lua programs. C star-width tests do not extend Lua support.

**[Calendar](calendar-lab.md) and [JSON](json-lab.md)** — The date repair reduced 11 differences in 40 cases to zero. Separate exercises cover cJSON, Parson, two TOML libraries and fixed decimals. See `record`, `numeric-record`, `qualification-record` and `format-record` for the inputs and decisions.

## Provenance and use

The application demonstrator combines the project's own archive checker with licensed upstream readers. See [third-party notices](../THIRD_PARTY.md), the license files beside the original C sources and [the project license](../LICENSE). The new diagnostic streams, numerical cases and holdout examples are project-generated. `examples/discovery/capture` stores evidence for the checker with the original sources shared by reference. `examples/discovery/document-checks.json` holds numerical test data. You can reuse the published data to reproduce the exercise. Future evaluations need fresh inputs to test unseen cases.

The added printing adapter reuses the project's own decimal code. Bring the YAJL, Jansson or Lua archive for the relevant upstream exercise. Live QNX runs require your own SDK and guest image. The exercises build the target executables locally. Discovery runs locally and requires no paid AI model, online account, or external service. AI assistance was used in development and review. Candidate ranking and evidence checks are deterministic code.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Replay](../replay/README.md)
