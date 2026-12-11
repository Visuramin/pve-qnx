"""Run fixed experiment programs on a disposable local QNX x86-64 guest."""
import base64
import hashlib
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager

def digest(data):
    return hashlib.sha256(data).hexdigest()

def serial(directory, command):
    tag=secrets.token_hex(8).encode()
    start=b"BEGIN"+tag
    stop=b"END"+tag
    line=b"printf '\\n%s\\n' "+start+b"; "+command.encode("ascii")+b"; rc=$?; printf '\\n%s %d\\n' "+stop+b' "$rc"\r'
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(120)
        s.connect(str(directory/"serial"))
        s.sendall(line)
        data=bytearray()
        while len(data)<1000000:
            part=s.recv(65536)
            if not part:break
            data.extend(part)
            tail=data[-128:].replace(b"\r",b"")
            end=re.search(rb"\n"+stop+rb" (\d+)\n",tail)
            if end:
                body=data.replace(b"\r",b"").split(b"\n"+start+b"\n",1)[1].split(b"\n"+stop+b" ",1)[0]
                if int(end[1]):raise RuntimeError("QNX command failed: "+command+"\n"+body.decode(errors="replace")[-400:])
                return bytes(body)
    raise RuntimeError("Incomplete response from the QNX serial console")

@contextmanager
def target(disk, payload, log):
    backing=disk.resolve(strict=True)
    if not backing.is_file() or "," in str(backing):raise ValueError("Supply a local QNX raw disk file")
    with tempfile.TemporaryDirectory(prefix="pvelab-",dir="/var/tmp") as location:
        d=Path(location)
        subprocess.run(["qemu-img","create","-q","-f","qcow2","-F","raw","-b",str(backing),str(d/"overlay")],check=True)
        acc=["-machine","pc,accel=kvm","-cpu","host"] if os.access("/dev/kvm",os.R_OK|os.W_OK) else ["-machine","pc,accel=tcg","-cpu","max"]
        cmd=["qemu-system-x86_64",*acc,"-smp","2","-m","768","-display","none","-nic","none","-no-reboot",
             "-drive",f"file={d/'overlay'},format=qcow2,if=ide,index=0",
             "-drive",f"file=fat:ro:{payload.resolve()},format=raw,if=ide,index=1,snapshot=on",
             "-chardev",f"socket,id=target,path={d/'serial'},server=on,wait=off,logfile={d/'console'}",
             "-serial","chardev:target","-monitor",f"unix:{d/'monitor'},server=on,wait=off"]
        with log.open("wb") as err:
            proc=subprocess.Popen(cmd,stdout=err,stderr=err)
            try:
                for _ in range(360):
                    if proc.poll() is not None:raise RuntimeError("QEMU exited: "+log.read_text()[-600:])
                    if (d/"console").exists() and b"Startup complete" in (d/"console").read_bytes():break
                    time.sleep(.5)
                else:raise RuntimeError("Guest startup timed out. Check the image and serial console.")
                identity=serial(d,"uname -srm").decode().strip()
                if identity!="QNX 8.0.0 x86pc":raise ValueError("Unreviewed target identity: "+identity)
                print("Target:",identity,flush=True)
                serial(d,"mkdir /tmp/pve-in && mount -t dos -o ro /dev/hd1t6 /tmp/pve-in && mkdir /data/pve")
                for f in sorted(payload.iterdir()):
                    if not re.fullmatch("[a-z][a-z0-9]{0,7}",f.name):raise ValueError("Invalid payload filename")
                    check=serial(d,f"cd /data/pve && cp /tmp/pve-in/{f.name} . && chmod u+x {f.name} && openssl dgst -sha256 {f.name}").split()[-1].decode()
                    if check!=digest(f.read_bytes()):raise ValueError("Transfer digest mismatch")
                def execute(command):return serial(d,"cd /data/pve && export LC_ALL=C TZ=UTC0 && "+command)
                yield execute
            finally:
                # Stop the guest before copying its final serial output. Archiving can fail.
                if proc.poll() is None:
                    try:
                        with socket.socket(socket.AF_UNIX) as monitor:
                            monitor.settimeout(5)
                            monitor.connect(str(d / "monitor"))
                            monitor.sendall(b"quit\n")
                        proc.wait(timeout=8)
                    except (OSError, subprocess.TimeoutExpired):
                        proc.terminate()
                        try:
                            proc.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
                console = d / "console"
                if console.exists():
                    log.with_suffix(".serial").write_bytes(console.read_bytes())

def capture(execute,cmd):
    execute(cmd+" > result")
    sha=execute("openssl dgst -sha256 result").split()[-1].decode()
    data=base64.b64decode(b"".join(execute("base64 result").split()),validate=True)
    if digest(data)!=sha:raise ValueError("Result digest mismatch")
    return data
