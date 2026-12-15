# A valid document and an expected refusal belong in the same check

The first confirmation document contains the value `26.6080842064712630445910690468735992908477783203125`. The original QNX build of Jansson 2.14 wrote `26.608084206471265`. The candidate wrote `26.608084206471261`. They look equally plausible. Check the two neighboring binary64 words using the reference in the measured trace. The original ended in `0219`, the correctly rounded value in `0218`.

In the extracted source root, run this with Python 3.11 or later.

```sh
python3 -B guide/mixed/audit.py
```

On Windows, replace `python3` with `py -3`. Exit 0 means the stored streams agreed with the checks. This operation takes no SDK and cannot authorize an export. The two JSON files include the application inputs, build inventory, measurements and timing. Source material and complete guest logs are outside this excerpt. The local hashes check consistency. They provide no independent signature.

**What changed in V14?** The old reader could fix this conversion but returned REVIEW on mixed confirmation data. It could not establish whether the malformed document reused values from selection. The new contract recognizes one trailing comma before a closing square bracket. It extracts the real numbers from the otherwise valid array, checks them for overlap and still feeds the untouched malformed input to the application. It requires exit 1, no output and the exact expected diagnostic. Other unclassified syntax stays under review. Both phases of a mixed trial need successful inputs and refusals. Integers are structural JSON metadata. Only real-valued tokens contribute to the decimal comparison.

The upstream program is `test/bin/json_process.c --env` with C locale, precision 17, the configured Jansson sources, 13 compilation units and a single eligible conversion in `src/strconv.c`. Two production builds and two diagnostic builds ran per platform per phase. Selection and confirmation each contain 12 valid documents and one malformed array.

This trial reuses the 24 valid documents from the [nested study’s selection set](../qnx-documents/README.md). It uses the first 12 for selection and the remaining 12 for confirmation. Removing the only edit in confirmation reproduces 11 wrong documents. Selection took about 58 seconds, confirmation about 50 seconds in these sessions including analysis, building and VM setup. These times measure the tool on this host. They cannot establish a general application speedup.

## Rebuild a reviewed copy

Use an existing licensed QNX SDP 8 environment, authorized local QNX image and a reviewed local upstream archive matching [the pinned identity](../jansson/qualification.json). Review [the discovery requirements](../discovery.md) first. Set `ARCHIVE` and `PVE_DISK` to those local files. Use a new directory for each output. In the following exercise the inputs have already been disclosed. For your own project create fresh independent cases.

```sh
python3 -B examples/discovery/challenge.py demo --archive "$ARCHIVE"
python3 -B -c "import json,pathlib; [pathlib.Path(n+'.json').open('x').write(json.dumps(json.loads(pathlib.Path('guide/mixed/'+n+'.json').read_text())['rows'])) for n in ('selection','confirmation')]"
python3 -B -m portlab.guide init demo/documents --database demo/documents-database.json --link demo/documents-link.json --target documents --kind json-tree --arg=--env --cases selection.json --out profile
python3 -B -m portlab.guide preview --profile profile --out preview
python3 -B -m portlab.guide check --disk "$PVE_DISK"
```

Inspect all application sources, arguments, data and proposed edits before execution. `PLAN` only reports the inspection result. Run the search separately and check its decision before continuing.

```sh
python3 -B -m portlab.guide search --profile profile --disk "$PVE_DISK" --execute-reviewed --out search
```

**Continue only if the search reports `PROPOSED` and exits with status 11.** Store the returned seal separately. Before confirming, compare the current seal digest with the one you retained at selection. In this local exercise, the following commands read the digest on the same machine.

```sh
pin=$(sha256sum search/seal.json | cut -c1-64)
python3 -B -m portlab.guide confirm --record search --expect-sha256 "$pin" --cases confirmation.json --disk "$PVE_DISK" --execute-reviewed --out checked
```

Only a fresh confirmation with both `approval_issued` and `usable_for_export` true permits the new export. Exit 0 alone can also mean inspection or replay. Use the mask from the measured decision. For this example it was 1. Row 1 maps to raw frame 0.

```sh
python3 -B -m portlab.guide explain --record checked --mask 1 --row 1
confirmed=$(sha256sum checked/seal.json | cut -c1-64)
python3 -B -m portlab.guide verify-export --record checked --expect-sha256 "$confirmed"
python3 -B -m portlab.guide verify --profile profile --project demo/documents
```

`explain` reads the decision. `sha256sum` computes the confirmation seal digest. The export check compares the approved files, helper, license, patch, handoff and exact rebuild instructions against the measured records. In `checked/REBUILD.md`, run each accepted build in a fresh copy of `checked/approved`. For rollback, run each `Original` block in a fresh copy of `checked/record/original`. Compare each executable’s digest with its recorded value. Keep later edits separate. If a digest differs, retain both copies and inspect the changed source before starting over in a fresh directory.

## Try a two-field sensor line

Inspect [measure.c](measure.c) and [the four example inputs](pairs.txt). The contract accepts two signed ASCII decimal fields separated by one comma. It expects two hexadecimal binary64 words in nearest-even mode or exact rejection of an empty field or `?`. Quotes, embedded commas, spaces and a header row are outside this format.

```sh
python3 -B -m portlab.pair_cases guide/mixed/pairs.txt --out pairs.json
python3 -B -m portlab.guide init guide/mixed/measure.c --kind decimal-pair --cases pairs.json --out pair-profile
python3 -B -m portlab.guide preview --profile pair-profile --out mixed-pair-preview
```

Expect `"rows": 4` and `"negative_controls": 2` from the first command. Two lines contain valid pairs. The other two exercise an empty field and a question mark. Look for `PLAN`, two calls and `UNMEASURED` in the preview. Inspect both edits in `mixed-pair-preview/preview.patch`, then check the original against its snapshot.

```sh
python3 -B -m portlab.guide verify --project guide/mixed/measure.c --profile pair-profile
```

Look for `Original and snapshot match`. Both calls appear in one function. Which of them needs to change? These four rows define what to test. A decision requires measurements, selection and separate confirmation.

---

[PVE](../../README.md) · [Codelab](../../CODELAB_EN.md) · [Discovery](../../guide/discovery.md)
