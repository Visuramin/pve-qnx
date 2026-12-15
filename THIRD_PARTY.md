# Third-party notices and data provenance

The archive checker copies the pinned cJSON and Parson sources below. Both original and edited trees in [the capture](examples/archive/record) retain their upstream notices. [The patch](examples/archive/record/project.patch) identifies changes to the numeric calls. The [extended Lua exercise](guide/lua/extended/README.md) uses the same licensed Lua 5.4.8 sources as the earlier exercise.

The MIT license in the repository root covers the PVE code and original teaching materials. The upstream copies retain their original copyright and license files. Generated overlays preserve those notices and headers.

| Component | Source snapshot, files and notice |
|---|---|
| **cJSON 1.7.19** | [DaveGamble/cJSON, c859b25](https://github.com/DaveGamble/cJSON/tree/c859b25da02955fef659d658b8f324b5cde87be3)<br>cJSON.c, cJSON.h and the [original MIT license](decimal/upstream/cJSON/LICENSE), copyright 2009–2017 Dave Gamble and cJSON contributors. |
| **Parson** | [kgabis/parson, ec53fb6](https://github.com/kgabis/parson/tree/ec53fb6528b45811df9db0db22cab96a94a96a11)<br>parson.c, parson.h and the [original MIT license](decimal/upstream/parson/LICENSE), copyright 2012–2026 Krzysztof Gabis. |

The complete GeoJSON input is a factual response from the [USGS Earthquake Catalog](https://earthquake.usgs.gov/fdsnws/event/1/). It retains its original event identifiers, contributor attributions and links. The experiment reads longitude, latitude, depth and magnitude from 32 events. [Query, field order, decimal tokens and original response digest](decimal/catalog.json) · [Original response bytes](decimal/catalog.geojson)

The LLVM/Clang compiler, QNX SDK, QNX guest and QEMU are external prerequisites for fresh builds. The independent numerical oracle uses the Python standard library. No external service is required for replay. [Project license](LICENSE) · [Upstream source digests](decimal/upstream.json)

## Configuration qualification sources

| Upstream project, pinned commit and notice | Use |
|---|---|
| **tomlc99**<br>[cktan/tomlc99 at 62ce93c](https://github.com/cktan/tomlc99/tree/62ce93ceb713dc49909d0fef1411f9d37bef83f2), [original MIT license](qualification/upstream/tomlc99/LICENSE) | Original parser, header, sample and configuration. Generated adapter marks the change. |
| **tomlc17**<br>[cktan/tomlc17 at 93f6a3e](https://github.com/cktan/tomlc17/tree/93f6a3eedeaeba594cd6b8831222e1e036823142), [original MIT license](qualification/upstream/tomlc17/LICENSE) | Successor from the same maintainer, including original example and its configuration. |
| **TinyExpr**<br>[codeplea/tinyexpr at ba2e32b](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0), [original zlib license](qualification/upstream/tinyexpr/LICENSE) | Unmodified source and header for a source-inspection control. |

[Individual upstream SHA-256 digests](qualification/upstream.json). The optional Linux cross-check uses the host MPFR shared library. This package distributes no MPFR, QNX SDK, QNX image or compiler binaries.

The tomlc99 snapshot also includes its unmodified `toml_cat.c`, `toml_json.c` and two original `stdex` inputs under the same MIT notice. The generated `toml_cat.c` identifies its PVE edits. The exact fixed-point helper is original PVE source.

The optional Lua exercises use the separately acquired MIT-licensed Lua 5.4.8 interpreter. The full source archive and binaries remain external. The decimal exercise includes [a patch with upstream context](guide/lua/decimal-record/source.patch), the input, host runner and measured output. The same Lua notice applies to upstream context in the [fixed-output follow-up](guide/lua/fixed/README.md). Keep it with both changes. [Original Lua notice](guide/lua/decimal-record/LUA-LICENSE) · [Lua license](https://www.lua.org/license.html).

The Jansson exercise includes the unmodified conversion source in its evidence record and a patch for that file. Both the record and generated overlay carry the upstream MIT license, copyright 2009–2020 Petri Lehtinen. Other Jansson sources come from the separately acquired, pinned archive. [Jansson 2.14 snapshot](https://github.com/akheron/jansson/tree/684e18c927e89615c2d501737e90018f4930d6c5) · [Original Jansson notice](jansson-record/JANSSON-LICENSE)

## Additional local exercises

The mixed-document exercise provides PVE input data and recorded observations of Jansson 2.14. The display and message studies use the same pinned MIT-licensed version. Obtain the original archive separately and retain its LICENSE, copyright lines and source notices with any source copies. The display example adapts a copy of examples/simple_parse.c. Its measurement summary contains no upstream source archive. The optional TinyExpr control uses an external original checkout at the revision listed above. No QNX SDK, guest image or prebuilt executable is supplied.

## Optional terminal lab

The [YAJL 2.1.0 upstream tag](https://github.com/lloyd/yajl/tree/2.1.0) is supplied separately by the user. The tested tarball has SHA-256 `3fb73364a5a30efe615046d07e6db9d09fd2b41c763c5f7d3bfb121cd5c5ac5a`. Its archive metadata identifies `a0ecdde0c042b9256170f2f8890dd9451a4240aa`. The preparation tool preserves COPYING and the source notices, including those of Lloyd Hilaiel and Florian Forster, under the [ISC terms](guide/console/YAJL-COPYING.txt). Keep them with any redistributed work. The test uses the original parsing diagnostic and library C sources with a direct C11 link, not the upstream shared-library installation. Retain the full notices for any source context you include when sharing patches. The Jansson exercise uses the previously documented MIT archive and keeps its LICENSE. The QNX SDK and images, CMake and Ubuntu packages are external tools. They are not part of this release.

## TinyExpr calculator study

[TinyExpr](https://github.com/codeplea/tinyexpr/tree/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0) by Lewis Van Winkle is distributed under the [zlib license](https://github.com/codeplea/tinyexpr/blob/ba2e32bbcc2d1e644a7e132d24c2f542821cabe0/LICENSE). Obtain the pinned files separately. This repository includes the experiment and its observations. A locally staged copy retains the supplied license and identifies the altered source. Keep the upstream notice with any copy.
