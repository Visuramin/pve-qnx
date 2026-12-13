"""Build-only metadata and selection data. Never pass sites or repairs to discovery."""
import argparse
import hashlib
import json
import shutil
import struct
import sys
import tarfile
import tempfile
from fractions import Fraction
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from portlab.field import pack, require, read
from portlab.project import inventory
from portlab.jansson import configure
from qualification.cases import word
from examples.archive.prepare import cases, unit


def write(dest, folder, db, rows, kind, args):
    sub = dest / folder.name
    options = dict(kind=kind, argv=args, input="stdin", output="stdout")
    build = dict(root=folder.name, version=1, title=folder.name, files=inventory(folder),
                 database=db, libraries=["m"], link_order=[x["file"] for x in db])
    link = {"version":1, "targets":{folder.name:build["link_order"]+["-lm"]}}
    for key, data in [("build",build),("io",options),("cases",rows),("database",db),("link",link)]:
        (dest/(sub.name+"-"+key+".json")).write_bytes(pack(data))


def example(dest, extra=False):
    app = dest/("mirror" if extra else "archive")
    shutil.copytree(root/"examples/archive/record/original", app)
    serial="src/serial.c"
    main="src/archive.c"
    if extra:
        serial="src/channel.c"
        main="src/reconcile.c"
        (app/"src/archive.c").rename(app/main)
        (app/"src/serial.c").rename(app/serial)
        # A second, independently editable call in the same unit. It only
        # handles a separate diagnostic, never invoked by the archive reader.
        with (app/serial).open("ab") as stream:
            stream.write(b'\ndouble diagnostic_value(const char *s, char **end) {\n    return strtod(s, end);\n}\n')
    db = [unit(main,["include","vendor/cJSON","vendor/parson"]),
          unit("vendor/cJSON/cJSON.c"),unit("vendor/parson/parson.c"),unit(serial,["include"])]
    if extra:db.reverse()
    controls,known=cases("qualification")
    write(dest,app,db,controls+known[:24],"text",[])


def upstream(dest, archive):
    cfg=read(root/"guide/jansson/qualification.json")
    require(hashlib.sha256(archive.read_bytes()).hexdigest()==cfg["archive_sha256"],"Check the Jansson 2.14 archive.")
    app=dest/"documents"
    app.mkdir()
    with tempfile.TemporaryDirectory(dir=dest) as t:
        with tarfile.open(archive) as tf:
            tf.extractall(t, filter="data")
        original=Path(t)/("jansson-"+cfg["upstream_commit"])
        shutil.copyfile(original/"LICENSE",app/"LICENSE")
        shutil.copyfile(original/"test/bin/json_process.c",app/"json_process.c")
        src=app/"src"
        src.mkdir()
        for f in (original/"src").iterdir():
            if f.suffix in (".c",".h",".in"):shutil.copyfile(f,src/f.name)
        configure(src)
    db=[unit(f.relative_to(app).as_posix(),["src"],["HAVE_CONFIG_H"])
        for f in sorted(app.rglob("*.c"))]
    tokens=list(cfg["valid_numbers"])
    for j in range(18):
        h=hashlib.sha256(f"v12-find-j/{j}".encode()).digest()
        tokens.append(("-" if j%2 else "")+str(int.from_bytes(h[:6],"big"))+"e-"+str(7-j%7))
    rows=[]
    for t in tokens:
        v=Fraction(t)
        bits=struct.pack(">d",float(v) if v else (-0.0 if t.startswith("-") else 0.0)).hex()
        require(bits==f"{word(t):016x}","Disagreement between numeric references.")
        rows.append(dict(input=f"[{t}]",expected=bits,group="real"))
    write(dest,app,db,rows,"json-real-array",["--env"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--archive",type=Path)
    a=parser.parse_args()
    a.dest.mkdir()
    example(a.dest)
    example(a.dest,True)
    if a.archive:upstream(a.dest,a.archive)
