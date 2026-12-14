# Supported workflows and validation evidence

<a name="application-support-and-evidence"></a>

All target results here are QNX OS 8.0.0 x86pc on a local x86-64 QEMU guest. These experiments establish neither physical hardware performance nor real-time guarantees. Customer deployments and human usability were not evaluated. Run commands from the extracted root. You can start offline. [See how PVE checks a source edit](qualification-path.png) before trying the exercises below.

[Replay the recorded YAJL decision](../replay/README.md) offline. The C formatting and receiver studies include instructions for reproducing the measurements in your own QNX environment.

| Route | What is measured | Scope and files |
|---|---|---|
| [YAJL 2.1.0 replay](../replay/README.md) | The original QNX build printed both numbers correctly for 34 of 48 arrays. In 25 of those 34, at least one binary64 value passed to the display routine was wrong. The selected patch raised the number of arrays passing both checks from 9 to 48. | Run `python3 -B replay/check.py --source` from the repository root to check the public record and source hashes offline. |
| [Terminal selection](console/README.md) | 12 YAJL combinations on 24 selection arrays, then 48 separate confirmation arrays. Both edits preserved 48/48 Linux results and all eight expected malformed-input responses. | Direct `strtod` and selected standalone `printf` calls with a literal `%f` or `%g` format. A fresh run requires the reviewed upstream source, a bounded contract and a QNX guest. |
| [Linked programs](linked-build.md) | A recorder and a monitor share a static library. Confirmation requires the monitor to retain its original output on each platform. | Two linked targets, 1–6 verified calls across source files and a reviewed build profile. Only the selected configuration is covered. |
| [Single-call receipt](cformat/profiles/DECIMAL15.md) | Compare a native `strtod` result with a corrected value while keeping the error status and floating-point flags from the same call. | Opt-in decimal API. Callers decide how to handle a native range error alongside a corrected finite value. |
| [Discovery and confirmation](discovery.md) | Four-unit archive checker, 38/48 → 48/48 in selection, 61/96 → 96/96 on separately reserved rows. Jansson CLI, 20/38 → 38/38 and 23/32 → 32/32. | `workflow.py`, `portlab/discover.py` and `discovery_*.py`. One reviewed local C11 build profile, no user-selected sites. Decimal call replacement only. |
| [Import](import-project.md) | Host inspection, configuration listing and host linking. | `portlab/intake.py` reads recorded commands. Successful import does not establish eligibility for execution on the QNX target. No arbitrary build execution. |
| Call analysis | Direct calls and a conservative subset of provable singleton bindings. | `portlab/bindings.py` extends the [earlier analyzer](project-sites.md). Unresolved aliases, changing targets and differing active lines require review. No general interprocedural solution. |
| [C formatting](cformat/README.md) | Exact text matches on separate QNX validation inputs rose from 8/40 to 40/40 for `toml_cat` fields, from 33/64 to 64/64 for a Jansson formatting probe and from 228/600 to 600/600 for finite decimal formatting requests. | These tests cover selected C `printf` and `snprintf` formats. The Jansson probe calls a library function. Matching text does not establish identical floating-point exception flags. |
| [Costs and IPC](qnx-cost/README.md) | On the historical 120 rows, 54 wrong receiver decisions dropped to zero. | Local QNX message exercise with the known edit. Process startup and guest scheduling contribute to times. |
| [Earlier selected sites](../examples/archive/README.md) | A different run on 120 rows with explicit edits. | `workflow.py project` and `field` remain available. The historical 48 rows used for discovery come from these 120. Do not count these overlapping rows as independent observations. |
| [Earlier single-file tasks](../examples/telemetry/README.md) | Paired telemetry and threshold decisions. | `examples/telemetry` and `examples/reading` have their own contracts. |
| [Earlier upstream documents](jansson/README.md) | 24/44 → 44/44 valid documents. Eight negative controls rejected. | Preselected repair with separate syntax and range checks. |
| [Lua](lua/extended/README.md) | Selected 5.4.8 decimal conversions and a bounded output adapter. | Historical interpreter evidence. C star-width tests do not extend Lua. |
| [Calendar](calendar-lab.md) and [JSON](json-lab.md) | The date repair reduced 11 differences in 40 cases to zero. Separate exercises cover cJSON, Parson, two TOML libraries and fixed decimals. | `record`, `numeric-record`, `qualification-record` and `format-record` contain the recorded inputs and decisions. |

## Provenance and use

The application demonstrator combines the project's own archive checker with licensed upstream readers. See [third-party notices](../THIRD_PARTY.md), the license files beside the original C sources and [the project license](../LICENSE). The new diagnostic streams, numerical cases and holdout examples are project-generated. `examples/discovery/capture` stores evidence for the checker with the original sources shared by reference. `examples/discovery/document-checks.json` holds numerical test data. Its distribution makes this a reproducible exercise, not an unseen evaluation for future development.

The added printing adapter reuses the project's own decimal code. Bring the YAJL, Jansson or Lua archive for the relevant upstream exercise. Live QNX runs require your own SDK and guest image. The exercises build the target executables locally. Discovery runs locally and requires no paid AI model, online account, or external service. AI assistance was used in development and review. Candidate ranking and evidence checks are deterministic code.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Replay](../replay/README.md)
