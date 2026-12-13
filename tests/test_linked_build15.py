"""Exercise real host compilation, graph selection and neighboring target isolation."""
import argparse
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from portlab import intake
from portlab import linked_build as lb

EXAMPLE = lb.ROOT / "guide" / "linked-case"


class Format(unittest.TestCase):
    def test_no_missing_or_mislabeled_rows(self):
        self.assertEqual(lb.choose({0:[1],1:[],2:[],3:[]},2),1)
        self.assertEqual(lb.choose({0:[],1:[]},1),0)
        self.assertIsNone(lb.choose({0:[1],1:[2]},1))
        with self.assertRaises(ValueError):
            lb.choose({0:[1],1:[],2:[]},2)
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"pairs.json"
            row=dict(input="x",expected="y")
            for data in ([],[row,row],[dict(row,chosen=1)],[dict(row,input="x\ny")]):
                path.write_bytes(lb.pack(data))
                with self.assertRaises(ValueError):
                    lb.contracts(path)

    def test_link_dialect(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t).resolve()
            for c in ("-std=c11","-std=c17","-std=gnu99"):
                _,_,targets=intake._records(path,path,"clang-17 "+c+" main.o -lm -o example",True)
                self.assertEqual(targets,{"example":[c,"main.o","-lm"]})
                rec=[({"file":"main.c","number":1,"output":"main.o"},[],None)]
                self.assertEqual(intake._resolve(rec,{},targets),({},{"example":[c,1,"-lm"]}))
            with self.assertRaises(ValueError):
                intake._records(path,path,"clang-17 -std=c++17 main.o -o example",True)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),"Linux Clang 17 required")
class Product(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp=Path(td.name).resolve()
        self.root=self.tmp/"two targets"
        shutil.copytree(EXAMPLE,self.root)
        base=self.root/"build"
        base.mkdir()
        (base/"setup.h").write_text("#define BASE 10\n")
        self.cmds="""clang-17 -O0 -std=c11 -I'../include files' -c ../convert.c -o c.o
ar rcs a.a c.o
clang-17 -O0 -std=c11 -I'../include files' -I. -DROLE=9 -UROLE -DROLE=1 -c ../meter.c -o r.o
clang-17 -std=c11 r.o a.a -lm -o first
clang-17 -O0 -std=c11 -I'../include files' -I. -DROLE=2 -c ../meter.c -o m.o
clang-17 -std=c11 m.o a.a -lm -o second
"""
        self.args=argparse.Namespace(root=self.root,base=base,configuration="Debug",extra=["Makefile"],
            cmake=None,make_log=self.tmp/"commands.txt",target="build/first",database=None,link=None)
        self.args.make_log.write_text(self.cmds)

    def test_live_relocation_and_neighbor(self):
        meter=self.root/"meter.c"
        data=b"/* \xc3\xb6 */\r\n"+meter.read_bytes().replace(b"\n",b"\r\n")
        meter.write_bytes(data)
        plan=lb.assess(self.args)
        self.assertEqual(plan["guard"],("ROLE","1","2"))
        self.assertEqual([x["token"] for x in plan["sites"]],["read_left","read_right"])
        native={}
        initial=self.tmp/"initial"
        lb.snapshot(self.root,initial,plan)
        for mask in range(4):
            dst=self.tmp/f"trial {mask}"
            lb.materialize(initial,dst,plan,mask)
            records=lb.staged(dst,plan)
            for name in (plan["target"],plan["sibling"]):
                lb.active_check(plan,dst,records,name,"linux",mask,native)
                with tempfile.TemporaryDirectory() as temp:
                    out=Path(temp)
                    intake._build(dst,records,plan["archives"],plan["links"][name],out)
                    got=subprocess.check_output([out/"host-program"],input=b"bad|1.0\n")
                    self.assertEqual(got,b"11 REJECT 4\n" if name==plan["target"] else b"12 REJECT 4\n")
        self.assertEqual(meter.read_bytes(),data)
        meter.write_bytes(data+b" ")
        with self.assertRaises(ValueError):
            lb.snapshot(self.root,self.tmp/"stale",plan)
        with self.assertRaises(ValueError):
            lb.render(b"x"+data,plan["sites"],1,plan["guard"])

    def test_shared_or_missing_provider(self):
        for line in [self.cmds.replace("r.o a.a","r.o"),self.cmds.replace("ROLE=2","ROLE=1")]:
            self.args.make_log.write_text(line)
            with self.assertRaises(ValueError):
                lb.assess(self.args)

    def test_no_trust_in_changed_template(self):
        (self.root/"PVE-LICENSE").write_text("reserved")
        with self.assertRaises(ValueError):
            lb.assess(self.args)
