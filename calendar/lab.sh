#!/usr/bin/env bash
# Run from the repository root, in the Linux shell with the QNX SDK environment.
set -eo pipefail
ROOT=$(pwd)
RUN=${2:?Usage: bash calendar/lab.sh probes|apps|check /absolute/run-directory}
[[ "$RUN" = /* && -f "$ROOT/calendar/civil.c" ]] || { echo "Use an absolute run directory from the repository root." >&2; exit 2; }
qflags=(-Vgcc_ntox86_64 -std=c11 -D_QNX_SOURCE -D_XOPEN_SOURCE=700)
cflags=(-std=c11 -D_XOPEN_SOURCE=700)
export LC_ALL=C TZ=UTC0 PYTHONDONTWRITEBYTECODE=1

case "$1" in
probes)
    mkdir "$RUN"
    mkdir "$RUN/linux" "$RUN/qnx" "$RUN/to-target"
    cp calendar/on_target.sh "$RUN/to-target/run.sh"
    clang-17 --version | head -1
    qcc --version | head -1
    for name in facts observer; do
        clang-17 "${cflags[@]}" -Iprobes "probes/$name.c" -o "$RUN/linux/$name"
        "$RUN/linux/$name" > "$RUN/linux/$name.stdout"
        qcc "${qflags[@]}" -Iprobes "probes/$name.c" -o "$RUN/to-target/$name"
    done
    wc -l "$RUN/linux/observer.stdout"
    ;;
apps)
    python3 -B pve.py --source "$RUN/linux" --target "$RUN/qnx" > "$RUN/differences.txt"
    head -2 "$RUN/differences.txt"
    python3 -B adapt.py --source "$RUN/linux" --target "$RUN/qnx" --input calendar/civil.c --out "$RUN/fixed.c"
    sed 's/"%Y-%m-%d"/"%F"/' calendar/civil.c > "$RUN/short.c"
    python3 -B adapt.py --source "$RUN/linux" --target "$RUN/qnx" --input "$RUN/short.c" --out "$RUN/fixedshort.c"
    cmp "$RUN/fixed.c" "$RUN/fixedshort.c"
    sources=(calendar/civil.c "$RUN/fixed.c" calendar/manual.c "$RUN/short.c")
    names=(before after manual short)
    for i in "${!names[@]}"; do
        name=${names[i]}
        clang-17 "${cflags[@]}" -Wall -Wextra -Werror "${sources[i]}" calendar/dispatch.c -o "$RUN/linux/$name"
        qcc "${qflags[@]}" -Wall -Wextra -Werror "${sources[i]}" calendar/dispatch.c -o "$RUN/to-target/$name"
    done
    (cd "$RUN/linux" && sh "$ROOT/calendar/on_target.sh" apps)
    ;;
check)
    python3 -B calendar/check.py "$RUN"
    python3 -B -m unittest discover -s tests -v
    ;;
*) echo "Expected probes, apps or check." >&2; exit 2 ;;
esac
