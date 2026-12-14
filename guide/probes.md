# Investigate a date portability difference on QNX 8.0

A ported parser returns the expected date. Can the caller also rely on the weekday? Compare the fields that the same C probe records on Linux and QNX.

## Read a measured result

From the repository root, run `python3 -B pve.py`. Find the two lines for query 1, input `2024-02-29`, format `%Y-%m-%d`. Each line represents one initial value of `errno`. The consumed offset agrees. The returned `tm_wday` and `tm_yday` differ on both seeds. Query 26 shows another failure mode. For `09:x` and `%R`, both parsers reject the input, but only the QNX measurement leaves 9 in `tm_hour`.

## Build a fresh Linux reference

The measured setup used Ubuntu 24.04 x86-64 under WSL2, Python 3.12.3 and Clang 17.0.6. Use a Linux host with Clang 17, native C development headers and the linker. In Bash, from the root of a fresh clone:

```sh
ROOT=$PWD
RUN=$(mktemp -d)
mkdir "$RUN/linux" "$RUN/qnx" "$RUN/target-bin"
cd "$ROOT/probes"
for probe in facts observer; do
  clang-17 -std=c11 -D_XOPEN_SOURCE=700 -I. "$probe.c" -o "$RUN/linux/$probe.bin" || exit 1
  LC_ALL=C "$RUN/linux/$probe.bin" > "$RUN/linux/$probe.stdout" || exit 1
done
wc -l "$RUN/linux/observer.stdout"
```

Expect 80 rows. Each probe invocation sets its locale to C. Each pair measures the same query with `errno` initially zero and then set to the platform's `EDOM`.

## Cross-build for QNX and execute on the target

The measured QNX development host used QNX SDP 8 and `qcc -Vgcc_ntox86_64`, reporting GCC 12.2.0. Source the environment script from your own licensed SDK installation. The path shown is the one used in the experiment. Keep the build log beside your private measurements. [QNX SDK setup](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/install_host.html)

```sh
source "$HOME/qnx800/qnxsdp-env.sh"
qcc --version
for probe in facts observer; do
  qcc -Vgcc_ntox86_64 -std=c11 -D_QNX_SOURCE -D_XOPEN_SOURCE=700 -I. \
    "$probe.c" -o "$RUN/target-bin/$probe.bin" || exit 1
done
```

Transfer the two newly built executables into a fresh writable directory on your own QNX 8.0 x86-64 system. The measured target was a QEMU 8.2.2 guest with a temporary disk overlay. In the guest directory, run:

```sh
uname -srm
chmod u+x facts.bin observer.bin
LC_ALL=C ./facts.bin > facts.stdout && LC_ALL=C ./observer.bin > observer.stdout
echo $?
wc -l observer.stdout
```

The measured guest reported `QNX 8.0.0 x86pc`, exit 0 and 80 rows. The facts probe independently reported the compiler's `x86_64` architecture and QNX target macro. Return the two stdout files byte-for-byte into `$RUN/qnx` on the host. A binary transfer preserves the line endings. To verify transfer, compare `openssl dgst -sha256 facts.stdout observer.stdout` on the guest with `sha256sum "$RUN"/qnx/*.stdout` on Linux.

## Compare and decide

```sh
cd "$ROOT"
python3 -B pve.py --source "$RUN/linux" --target "$RUN/qnx"
python3 -B pve.py --source "$RUN/linux" --target "$RUN/qnx" --json > "$RUN/report.json"
python3 -B -m unittest discover -s tests -v
```

The included measurement returned `REVIEW | 11/40 cases differ (80 target rows)`. Inspect the first failing input in the report. Using `%F` on the guest returned a null pointer. Expanding the format repaired the return position, but the weekday and ordinal day still differed. Before accepting that change, inspect whether the application reads either field. For a field that the application uses after a failed parse, repeat the same inspection on a malformed input such as `09:x`.

For a malformed capture, PVE reports which check failed and exits 2. Verify the reported OS and ABI, rerun the QNX probes you compiled from source, and keep both raw streams. To replay the four supplied recordings, return to **Read a measured result** above.

---

[PVE](../README.md) · [Codelab](../CODELAB_EN.md) · [Support matrix](../guide/support.md)
