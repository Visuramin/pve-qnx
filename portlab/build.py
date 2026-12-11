from pathlib import Path
import os
import subprocess
from .target import target,capture

ROOT=Path(__file__).resolve().parents[1]
def compile_c(output,sources,platform="linux",includes=(),extra=(),libraries=()):
    compiler={"linux":["clang-17"],"qnx":["qcc","-Vgcc_ntox86_64","-D_QNX_SOURCE"],
              "arm":["qcc","-Vgcc_ntoaarch64le","-D_QNX_SOURCE"]}[platform]
    subprocess.run([*compiler,"-std=c11","-O2","-D_XOPEN_SOURCE=700",*["-I"+str(p) for p in includes],
                    *extra,*map(str,sources),*libraries,"-o",str(output)],check=True)

def probes(out,disk):
    from .numeric_trial import build_probes,capture_probe
    for d in ("linux","qnx","probes"): (out/d).mkdir(parents=True)
    for name in ("facts","observer","render","buffer"):
        c=ROOT/"probes"/(name+".c")
        host=out/"linux"/name
        compile_c(host,[c])
        (out/"linux"/(name+".stdout")).write_bytes(subprocess.check_output([host],env=os.environ|{"LC_ALL":"C","TZ":"UTC0"}))
        compile_c(out/"probes"/name,[c],"qnx")
    build_probes(out)
    with target(disk,out/"probes",out/"probe.log") as run:
        for name in ("facts","observer","render","buffer"):
            (out/"qnx"/(name+".stdout")).write_bytes(capture(run,"./"+name))
        capture_probe(out,run)
