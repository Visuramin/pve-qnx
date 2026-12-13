# Application support and evidence

All target results here are QNX OS 8.0.0 x86pc on a local x86-64 QEMU guest. No physical-device, real-time latency, customer or human usability result is implied. Run commands from the extracted root. The source distribution is offline first.

| Route | What is measured | Scope and files |
|---|---|---|
| [Discovery and confirmation](discovery.md) | Four-unit archive checker, 38/48 → 48/48 in selection, 61/96 → 96/96 on separately reserved rows. Jansson CLI, 20/38 → 38/38 and 23/32 → 32/32. | `workflow.py`, `portlab/discover.py` and `discovery_*.py`. One reviewed local C11 build profile, no user-selected sites. Decimal call replacement only. |
| [Import](import-project.md) | Host inspection, configuration listing and host linking. | `portlab/intake.py` reads recorded commands. A successful import does not promise eligibility for target execution. No arbitrary build execution. |
| Call analysis | Direct calls and a conservative subset of provable singleton bindings. | `portlab/bindings.py` extends the [earlier analyzer](project-sites.md). Unresolved aliases, changing targets and differing active lines require review. No general interprocedural solution. |
| [C formatting](cformat/README.md) | On a separate reserved batch, upstream toml_cat 8/40 → 40/40, a Jansson library formatting probe 33/64 → 64/64, finite decimal API checks 228/600 → 600/600. | A separate trial and adapter for selected C printf and snprintf forms. A Jansson library probe is distinct from the upstream CLI. No native floating-exception equivalence. |
| [Costs and IPC](qnx-cost/README.md) | On the historical 120 rows, 54 wrong receiver decisions dropped to zero. | Local QNX message exercise with the known edit. Process startup and guest scheduling contribute to times. |
| [Earlier selected sites](../examples/archive/README.md) | A different run on 120 rows with explicit edits. | `workflow.py project` and `field` remain available. The historical 48 rows used for discovery come from these 120. Never add them together as independent samples. |
| [Earlier single-file tasks](../examples/telemetry/README.md) | Paired telemetry and threshold decisions. | `examples/telemetry` and `examples/reading` have their own contracts. |
| [Earlier upstream documents](jansson/README.md) | 24/44 → 44/44 valid documents. Eight negative controls rejected. | Preselected repair with separate syntax and range checks. |
| [Lua](lua/extended/README.md) | Selected 5.4.8 decimal conversions and a bounded output adapter. | Historical interpreter evidence. C star-width tests do not extend Lua. |
| [Earlier trial index](../README.md) | Calendar, five libraries, fixed decimals and numerical reference checks. | `record`, `numeric-record`, `qualification-record`, `format-record` and `jansson-record` contain the recorded inputs and decisions. |

## Provenance and use

The application demonstrator combines the project's own archive checker with licensed upstream readers. See [third-party notices](../THIRD_PARTY.md), the license files beside the original C sources and [the project license](../LICENSE). The new diagnostic streams, numerical cases and holdout examples are project-generated. `examples/discovery/capture` stores evidence for the checker with the original sources shared by reference. `examples/discovery/document-checks.json` holds numerical test data. Its distribution makes this a reproducible exercise, not an unseen evaluation for future development.

The added printing adapter reuses the project's own decimal code. Jansson and Lua archives, the QNX SDK, guest image and target executables are separate prerequisites for the relevant live exercises. No paid model, online account or external service runs during discovery. AI assistance was used in development and review. Candidate ranking and evidence checks are deterministic code.
