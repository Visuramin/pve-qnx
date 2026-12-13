"""Restore the two smaller captures from shared original bytes, with no program execution."""
from pathlib import Path
import shutil
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from portlab.project import evaluate, inventory, require

PINS={
    "partial":"051c95cccb93ddbe28d3a8d88210182004f76e34879dab187e72199d3ccda322",
    "controls":"3114dc78e782e6d41f1b2b3d4ffa0ae1e561d1e08e9bd06115cbaa916fa1486e"
}


def restore(dest):
    require(dest.parent.is_dir() and not dest.exists() and
            not any(p.is_symlink() for p in (dest,*dest.absolute().parents)),
            "Select a new destination outside the source directory.")
    require(not dest.resolve().is_relative_to(HERE),"Keep the captures separate from the example.")
    original=HERE/"record"
    shared=inventory(original)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/"results"
        for key,pin in PINS.items():
            extra=HERE/"variations"/key
            require(set(inventory(extra))<=set(shared),"Unexpected file in the variant.")
            shutil.copytree(original,stage/key,symlinks=True)
            shutil.copytree(extra,stage/key,dirs_exist_ok=True,symlinks=True)
            print(key,evaluate(stage/key,pin)[0]["decision"])
        require(not dest.exists() and not dest.is_symlink(),"Destination already exists.")
        stage.rename(dest)


if __name__=="__main__":
    if len(sys.argv)!=2:sys.exit("Usage: python examples/archive/restore.py NEW_DIRECTORY")
    restore(Path(sys.argv[1]))
