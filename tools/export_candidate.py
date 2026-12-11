"""Create a local, uncommitted source candidate; never publish or include firmware binaries."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOP = {".gitignore", "README.md", "README_EN.md", "CHANGELOG.md", "LICENSE"}
DIRS = {".github", "assets", "docs", "firmware", "hardware", "releases", "tools"}
PUBLIC_SUFFIX = {".md", ".json", ".txt", ".py", ".c", ".h", ".uvprojx", ".svg", ".png",
                 ".gif", ".wav", ".css", ".html", ".js", ".mjs", ".yml", ".yaml", ".toml", ".sct"}
BLOCKED = {"local-only", "build", "private", "objects", "listings", "debugconfig", "__pycache__"}
EXACT_DENY = {"config.py", "relay_config.py", "atlas_packed.h", "ui_assets.h"}
def inventory():
    raw = subprocess.run(["git","-C",str(ROOT),"ls-files","-co","--exclude-standard","-z"],
                         check=True,capture_output=True).stdout
    for name in sorted(set(raw.decode("utf-8").split("\0"))-{""}):
        r = Path(name)
        if r.as_posix() not in TOP and (r.parts[0] not in DIRS or r.suffix.lower() not in PUBLIC_SUFFIX):
            raise ValueError("Review newly encountered candidate path: " + r.as_posix())
        if r.name.casefold() in EXACT_DENY or any(p.casefold() in BLOCKED for p in r.parts):
            raise ValueError("Forbidden candidate path detected")
        s = ROOT / r
        if s.is_symlink() or not s.is_file() or not s.resolve().is_relative_to(ROOT):
            raise ValueError("Candidate must be a regular in-tree file")
        yield r,s
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="New ZIP path; existing files are not overwritten")
    a=p.parse_args()
    if a.out.suffix.lower()!=".zip" or a.out.exists(): raise SystemExit("Choose a new .zip output path.")
    with TemporaryDirectory(prefix="skydesk-source-") as temp:
        tmp=Path(temp)
        files=[]
        for r,s in inventory():
            out=tmp/r
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(s.read_bytes())
            files.append(r)
        cmd=[sys.executable,"-B",str(ROOT/"tools/check_public.py"),"--export",str(tmp)]
        subprocess.run(cmd,check=True)
        subprocess.run([sys.executable,"-B",str(tmp/"tools/check_docs.py")],check=True)
        a.out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(a.out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for r in files:
                name="SkyDesk/"+r.as_posix()
                info=zipfile.ZipInfo(name,date_time=(2000,1,1,0,0,0))
                info.compress_type=zipfile.ZIP_DEFLATED
                info.external_attr=0o100644<<16
                z.writestr(info,(tmp/r).read_bytes(),compresslevel=9)
        with zipfile.ZipFile(a.out) as z:
            assert z.testzip() is None and len(z.namelist())==len(files)
        print(f"Source candidate: {len(files)} files; SHA-256 {hashlib.sha256(a.out.read_bytes()).hexdigest()}")
if __name__=="__main__": main()

