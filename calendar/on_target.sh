#!/bin/sh
# Run in a fresh writable directory containing the transferred executables.
set -eu
export LC_ALL=C TZ=UTC0
case "$1" in
probes)
    uname -srm
    ./facts > facts.stdout
    ./observer > observer.stdout
    head -2 facts.stdout
    wc -l observer.stdout
    ;;
apps)
    for name in before after manual short; do
        "./$name" --sweep > "$name.all"
        "./$name" 2024-02-29 2024-03-02 2000-02-29 2100-02-29 \
            2399-12-31 1999-12-31 2400-01-01 2024-00-01 2024-13-01 \
            2024-01-00 2024-02-x 2024-2-29 2015-03-05tail 03/05/15 09:x '' \
            ' 2024-02-29' > "$name.edges"
        head -2 "$name.edges"
    done
    ;;
*) echo "Expected probes or apps." >&2; exit 2 ;;
esac
