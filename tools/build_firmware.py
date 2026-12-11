"""Build SkyDesk application payloads; does not open serial ports or program boards."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FLASH, SETTINGS = 0x08000000, 0x0800F800
PINNED_WHEEL = "074fb79da38ca699440cb9001ffbe2e84dab33256349e589c457ac5ea7fe5ada"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect_hex(path):
    """Strict IHEX parsing: no overlaps, wraparound, data after EOF or writes into settings."""
    base, eof, mem = 0, False, {}
    for line in path.read_text("ascii").splitlines():
        if not line.startswith(":") or eof:
            raise ValueError("invalid Intel HEX framing")
        b = bytes.fromhex(line[1:])
        if len(b) < 5 or len(b) != b[0] + 5 or sum(b) & 255:
            raise ValueError("invalid Intel HEX length/checksum")
        offset, kind, data = int.from_bytes(b[1:3], "big"), b[3], b[4:-1]
        if kind == 0:
            addr = base + offset
            if offset + len(data) > 65536 or not FLASH <= addr or addr+len(data) > SETTINGS:
                raise ValueError("application outside permitted flash")
            for i, v in enumerate(data, addr):
                if i in mem: raise ValueError("overlapping records")
                mem[i] = v
        elif kind in (2, 4) and len(data) == 2 and offset == 0:
            base = int.from_bytes(data, "big") << (4 if kind == 2 else 16)
        elif kind == 1 and not data and offset == 0:
            eof = True
        elif kind in (3, 5) and len(data) == 4 and offset == 0:
            pass
        else:
            raise ValueError("unsupported or malformed Intel HEX record")
    if not eof or not all(i in mem for i in range(FLASH, FLASH+8)):
        raise ValueError("missing EOF or reset vector")
    sp, rv = (int.from_bytes(bytes(mem[FLASH+i+j] for j in range(4)), "little") for i in (0,4))
    if not (0x20000000 < sp <= 0x20005000 and sp % 4 == 0 and rv&1 and (rv&~1) in mem):
        raise ValueError("invalid reset vector")
    return {"flash_start":"0x%08x"%min(mem),"flash_end_exclusive":"0x%08x"%(max(mem)+1),
            "journal_start":"0x%08x"%SETTINGS,"programmed_bytes":len(mem)}

def vendor_import(vendor, stage):
    manifest = json.loads((ROOT/"firmware/STM32/vendor-inputs.json").read_text("utf8"))
    if not vendor or not vendor.is_dir():
        raise ValueError("provide --vendor: extracted, lawfully obtained legacy STM32F10x SPL/CMSIS SDK")
    for rel, digest in manifest.items():
        target = stage/rel
        candidates = [vendor/rel] if (vendor/rel).is_file() else list(vendor.rglob(target.name))
        matched = next((c for c in candidates if c.is_file() and hashlib.sha256(c.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest), None)
        if not matched: raise ValueError("missing or mismatched SDK input: "+rel)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(matched,target)

def stm(a,work,out):
    if not a.uv4 or not Path(a.uv4).is_file(): raise ValueError("provide --uv4 with a Keil uVision executable")
    src=ROOT/"firmware/STM32"; tmp=work/"stm"; tmp.mkdir()
    shutil.copyfile(src/"Project.uvprojx",tmp/"Project.uvprojx");shutil.copytree(src/"User",tmp/"User")
    vendor_import(a.vendor,tmp)
    log=tmp/"build.log"
    p=subprocess.run([str(Path(a.uv4).resolve()),"-r",str(tmp/"Project.uvprojx"),"-o",str(log)],cwd=tmp)
    content=log.read_bytes().decode("utf8","replace") if log.exists() else ""
    if p.returncode not in (0,1) or not re.search(r"0 Error\(s\), 0 Warning\(s\)",content):
        print("\n".join(content.splitlines()[-18:]),file=sys.stderr)
        raise RuntimeError("Keil build failed or warnings remain")
    if "V5.06 update 7 (build 960)" not in content: raise ValueError("different ARMCC toolchain")
    hexfile=tmp/"Objects/SkyDesk_Dual.hex"; info=inspect_hex(hexfile)
    size=re.search(r"Code=(\d+) RO-data=(\d+) RW-data=(\d+) ZI-data=(\d+)",content)
    if not size: raise ValueError("unrecognized Keil map summary")
    info.update(dict(zip(("code","ro","rw","zi"),map(int,size.groups()))))
    info.update({"compiler":"Arm Compiler 5.06 update 7 (build 960)","errors":0,"warnings":0})
    out.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(hexfile,out/"SkyDesk.hex");return info

def esp(a,work,out):
    src=ROOT/"firmware/ESP8266"
    if not a.mpy_cross: raise ValueError("provide --mpy-cross or MPY_CROSS")
    exe=Path(a.mpy_cross).resolve()
    if exe.suffix.lower()==".whl":
        if sha(exe)!=PINNED_WHEEL:raise ValueError("different mpy-cross wheel; use the 1.20.0 executable on other platforms")
        with zipfile.ZipFile(exe) as z:
            member=next(n for n in z.namelist() if n.endswith("/mpy-cross.exe"))
            exe=work/"mpy-cross.exe";exe.write_bytes(z.read(member))
    version=subprocess.check_output([str(exe),"--version"],text=True).strip()
    if not re.search(r"(?<!\d)1\.20\.0(?!\d)",version):raise ValueError("mpy-cross 1.20.0 required")
    out.mkdir(parents=True,exist_ok=True)
    modules=[]
    for p in sorted(src.glob("*.py")):
        if "." in p.stem: continue
        name="dual_bridge_v6" if p.stem=="main" else p.stem
        dest=out/(name+".mpy")
        subprocess.run([str(exe),"-march=xtensa","-s",p.name,"-o",str(dest),str(p)],check=True)
        if dest.read_bytes()[:2]!=b"M\x06":raise ValueError("incorrect MPY version")
        modules.append(name)
    (out/"main.py").write_bytes(b"import dual_bridge_v6\n")
    shutil.copyfile(src/"dashboard.html",out/"dashboard.html")
    for name in ("audio.bin","audio.idx"):shutil.copyfile(ROOT/"assets/audio"/name,out/name)
    return {"mpy_cross":version,"architecture":"xtensa","modules":modules,"boot":"import dual_bridge_v6",
            "configuration":"separate private config.py; relay_config.py optional"}

def main():
    par=argparse.ArgumentParser(description=__doc__)
    par.add_argument("--uv4",default=os.getenv("UV4") or shutil.which("UV4"))
    par.add_argument("--vendor",type=Path,default=Path(os.environ["SKYDESK_VENDOR"]) if "SKYDESK_VENDOR" in os.environ else None)
    par.add_argument("--mpy-cross",default=os.getenv("MPY_CROSS") or shutil.which("mpy-cross"))
    par.add_argument("--only",choices=["all","esp8266","stm32"],default="all")
    par.add_argument("--out",type=Path,default=ROOT/"build/v1.1.0")
    a=par.parse_args()
    subprocess.run([sys.executable,str(ROOT/"tools/generate_assets.py")],cwd=ROOT,check=True)
    a.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as wd:
        work=Path(wd)
        for name,fn in (("stm32",stm),("esp8266",esp)):
            if a.only not in ("all",name):continue
            tmp=work/("payload-"+name);info=fn(a,work,tmp)
            (tmp/"build-info.json").write_text(json.dumps(info,indent=2,sort_keys=True)+"\n",encoding="utf8")
            sums="".join(sha(p)+"  "+p.name+"\n" for p in sorted(tmp.iterdir()) if p.is_file())
            (tmp/"SHA256SUMS").write_bytes(sums.encode("ascii"))
            dest=a.out/name;dest.mkdir(exist_ok=True)
            stale={p.name for p in dest.iterdir()}-{p.name for p in tmp.iterdir()}
            if stale:raise ValueError("output directory contains files from another build; use a new --out")
            for p in tmp.iterdir():shutil.copyfile(p,dest/p.name)
            print(name+":",json.dumps(info,sort_keys=True))

if __name__=="__main__":main()
