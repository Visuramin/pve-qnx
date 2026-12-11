# Third-party notices and data provenance

The MIT license in the repository root covers the PVE code and original teaching materials. The upstream copies retain their original copyright and license files. Generated overlays preserve those notices and headers.

| Component | Source snapshot | Files and notice |
|---|---|---|
| cJSON 1.7.19 | [DaveGamble/cJSON, c859b25](https://github.com/DaveGamble/cJSON/tree/c859b25da02955fef659d658b8f324b5cde87be3) | cJSON.c, cJSON.h and the [original MIT license](decimal/upstream/cJSON/LICENSE), copyright 2009–2017 Dave Gamble and cJSON contributors. |
| Parson | [kgabis/parson, ec53fb6](https://github.com/kgabis/parson/tree/ec53fb6528b45811df9db0db22cab96a94a96a11) | parson.c, parson.h and the [original MIT license](decimal/upstream/parson/LICENSE), copyright 2012–2026 Krzysztof Gabis. |

The complete GeoJSON input is a factual response from the [USGS Earthquake Catalog](https://earthquake.usgs.gov/fdsnws/event/1/). It retains its original event identifiers, contributor attributions and links. The experiment reads longitude, latitude, depth and magnitude from 32 events. [Query, field order, decimal tokens and original response digest](decimal/catalog.json) · [Original response bytes](decimal/catalog.geojson)

The LLVM/Clang compiler, QNX SDK, QNX guest and QEMU are external prerequisites for fresh builds. The independent numerical oracle uses the Python standard library. No external service is required for replay. [Project license](LICENSE) · [Upstream source digests](decimal/upstream.json)

## Configuration qualification sources

| Upstream project | Pinned commit and notice | Use |
|---|---|---|
| tomlc99 | [cktan/tomlc99 at 62ce93c](https://github.com/cktan/tomlc99/tree/62ce93ceb713dc49909d0fef1411f9d37bef83f2), [original MIT license](qualification/upstream/tomlc99/LICENSE) | Original parser, header, sample and configuration. Generated adapter marks the change. |
| tomlc17 | [cktan/tomlc17 at 93f6a3e](https://github.com/cktan/tomlc17/tree/93f6a3eedeaeba594cd6b8831222e1e036823142), [original MIT license](qualification/upstream/tomlc17/LICENSE) | Successor from the same maintainer, including original example and its configuration. |
| TinyExpr | [codeplea/tinyexpr at ba2e32b](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0), [original zlib license](qualification/upstream/tinyexpr/LICENSE) | Unmodified source and header for a source-inspection control. |

[Individual upstream SHA-256 digests](qualification/upstream.json). The optional Linux cross-check uses the host MPFR shared library. This package distributes no MPFR, QNX SDK, QNX image or compiler binaries.

The tomlc99 snapshot also includes its unmodified `toml_cat.c`, `toml_json.c` and two original `stdex` inputs under the same MIT notice. The generated `toml_cat.c` identifies its PVE edits. The exact fixed-point helper is original PVE source.

The optional Lua exercise uses the separately acquired MIT-licensed Lua 5.4.8 interpreter. Its source and binaries remain external. The exercise distributes PVE's input, host runner and measured output. [Lua license](https://www.lua.org/license.html).

The Jansson exercise includes the unmodified conversion source in its evidence record and a patch for that file. Both the record and generated overlay carry the upstream MIT license, copyright 2009–2020 Petri Lehtinen. Other Jansson sources come from the separately acquired, pinned archive. [Jansson 2.14 snapshot](https://github.com/akheron/jansson/tree/684e18c927e89615c2d501737e90018f4930d6c5) · [Original Jansson notice](jansson-record/JANSSON-LICENSE)
