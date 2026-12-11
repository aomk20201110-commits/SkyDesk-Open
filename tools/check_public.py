#!/usr/bin/env python3
"""Audit a public candidate. Prints categories and file paths, never matching text.
Default: Git index + nonignored untracked files. --export DIR: every file in DIR.
Supply private identifying strings via SKYDESK_PRIVATE_TERMS, one per line.
This is a heuristic text/byte gate, not a license, photo, or hardware certificate.
"""
import argparse, collections, io, os, pathlib, re, subprocess, sys, zipfile

MASKS = {
    "user-path": r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+[^\\/\s<>\"']+|/(?:Users|home)/[\w.-]+/)",
    "email": r"[\w.+-]{1,64}@[\w.-]{1,128}\.[A-Za-z]{2,24}",
    "student-id": r"(?i)(?<!\w)B[0-9]{8,10}(?!\w)",
    "private-key": r"-{5}BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-{5}",
    "api-token": r"(?:gh[pousr]_[A-Za-z0-9]{28,}|github_pat_[A-Za-z0-9_]{30,}|sk-[a-zA-Z0-9_-]{32,}|AKIA[A-Z0-9]{16})",
    "private-ip": r"(?<![\d.])(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])",
    "bare-serial-port": r"(?i)\bCOM[1-9][0-9]*\b",
    "mac-address": r"(?i)(?<![\da-f])(?:[\da-f]{2}:){5}[\da-f]{2}(?![\da-f])",
    "device-selector": r"(?i)(?:hla_serial|adapter\s+serial|ST-LINK_CLI\s+-c\s+SN=|--serial-number)\s*[=: ]+\s*[0-9a-f]{8,}",
    "credential-literal": r'''(?im)\b(?:wifi_(?:ssid|password)|wlan_password|api_key|access_token|wifi_psk|password|ssid)\b['"]?\s*[:=]\s*['"](?!(?:YOUR_|EXAMPLE|REPLACE|CHANGE_ME|<|\$))[^'"\r\n]{3,}['"]''',
}
compiled = {k: re.compile(v) for k,v in MASKS.items()}
visual = {".png",".jpg",".jpeg",".gif",".webp",".svg",".pdf",".mp4",".webm"}
opaque = {".zip",".7z",".tar",".gz",".tgz",".docx",".pptx",".xlsx",".lnk",".exe",".elf",".axf",".mpy",".bin",".idx",".hex"}
private_dirs = {"local-only","private",".git","__pycache__","objects","listings","debugconfig"}
private_files = {"codex_local_handoff.md","config.py","relay_config.py",".env"}
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.DEVNULL)
def strings(data):
    yield data.decode("utf-8", "ignore")
    if data.isascii() and b"\0" not in data: return
    for codec in ("utf-16-le","utf-16-be"):
        # Explicit UTF-16 scan catches identifiers embedded in binaries, XML, and Windows metadata.
        for offset in (0,1):
            yield data[offset:].decode(codec,"ignore")

def extra_payloads(name, d, why, budget=32*1024*1024, level=0):
    """Bound archive expansion; report metadata or unsupported payloads conservatively."""
    suffix=pathlib.PurePosixPath(name).suffix.lower()
    if level>2: why.add("archive-depth-limit"); return
    if suffix in {".zip",".docx",".xlsx",".pptx"}:
        try:
            with zipfile.ZipFile(io.BytesIO(d)) as z:
                members=z.infolist()
                if len(members)>500 or sum(x.file_size for x in members)>budget:
                    why.add("archive-review-limit"); return
                nested=any(pathlib.PurePosixPath(x.filename).suffix.lower() in opaque for x in members)
                for m in members:
                    if m.is_dir(): continue
                    if m.flag_bits&1: why.add("encrypted-container"); continue
                    if m.file_size>8*1024*1024: why.add("large-archive-member"); continue
                    parts=pathlib.PurePosixPath(m.filename.replace("\\","/")).parts
                    if ".." in parts or any(x.lower() in private_dirs|private_files for x in parts):
                        why.add("excluded-archive-member")
                    yield m.filename.encode("utf8")
                    blob=z.read(m); yield blob
                    if pathlib.PurePosixPath(m.filename).suffix.lower() in visual: why.add("embedded-visual-review")
                    if nested and pathlib.PurePosixPath(m.filename).suffix.lower() in opaque: why.add("nested-container-review")
                    if m.filename=="docProps/core.xml" and re.search(rb"<(?:dc:creator|cp:lastModifiedBy)>[^<]+",blob):
                        why.add("document-author-metadata")
        except Exception: why.add("unreadable-container")
    elif suffix in {".tar",".gz",".tgz",".7z"}: why.add("unsupported-container-review")
    elif suffix==".png":
        pos=8
        while pos+12<=len(d):
            size=int.from_bytes(d[pos:pos+4],"big"); key=d[pos+4:pos+8]; end=pos+size+12
            if end>len(d): why.add("invalid-png"); break
            if key in (b"eXIf",b"iTXt",b"tEXt",b"zTXt"): why.add("png-text-or-exif-review")
            if key in (b"eXIf",b"tEXt",b"iTXt"): yield d[pos+8:end-4]
            pos=end
    elif suffix in {".jpg",".jpeg",".webp"}:
        if any(x in d for x in (b"Exif",b"EXIF",b"http://ns.adobe.com/xap/",b"Photoshop 3.0")):
            why.add("image-metadata-review")
    elif suffix==".gif":
        # Inspect GIF extensions (where comments/application metadata live), not
        # coincidental character sequences inside LZW pixels. Review pixels visually.
        try:
            if len(d)<14 or d[:6] not in (b"GIF87a",b"GIF89a"):
                raise ValueError()
            def subblocks(pos):
                blocks=[]
                while d[pos]:
                    size=d[pos]
                    if pos+1+size>len(d): raise ValueError()
                    blocks.append(d[pos+1:pos+1+size])
                    pos+=1+size
                return pos+1,blocks
            pos=13+(3*(2**((d[10]&7)+1)) if d[10]&128 else 0)
            while pos<len(d):
                key=d[pos]
                pos+=1
                if key==0x3b:
                    if pos!=len(d): why.add("gif-trailing-data-review")
                    break
                if key==0x2c:
                    flag=d[pos+8]
                    pos+=9+(3*(2**((flag&7)+1)) if flag&128 else 0)
                    if not 2<=d[pos]<=8: raise ValueError()
                    pos,_=subblocks(pos+1)
                elif key==0x21:
                    ext=d[pos]
                    pos,blocks=subblocks(pos+1)
                    known_control=ext==0xf9 and len(blocks)==1 and len(blocks[0])==4
                    known_loop=ext==0xff and len(blocks)==2 and blocks[0]==b"NETSCAPE2.0" and len(blocks[1])==3 and blocks[1][0]==1
                    if not (known_control or known_loop):
                        why.add("gif-extension-review")
                        yield b"".join(blocks)
                else:
                    raise ValueError()
            else:
                raise ValueError()
        except (IndexError,ValueError):
            why.add("invalid-gif")
    elif suffix==".wav":
        if len(d)<12 or d[:4]!=b"RIFF" or d[8:12]!=b"WAVE" or int.from_bytes(d[4:8],"little")+8!=len(d):
            why.add("wav-container-invalid")
        else:
            cursor=12
            chunks=[]
            while cursor+8<=len(d):
                tag=d[cursor:cursor+4]
                n=int.from_bytes(d[cursor+4:cursor+8],"little")
                end=cursor+8+n
                if end>len(d):
                    why.add("wav-container-invalid")
                    break
                chunks.append(tag)
                if tag not in (b"fmt ",b"data"):
                    why.add("wav-metadata-review")
                cursor=end+(n&1)
            if cursor!=len(d) or chunks.count(b"fmt ")!=1 or chunks.count(b"data")!=1:
                why.add("wav-container-invalid")
    elif suffix==".pdf":
        try:
            import fitz
            with fitz.open(stream=d,filetype="pdf") as doc:
                if doc.needs_pass or doc.page_count>80: why.add("pdf-review-limit"); return
                if doc.embfile_count(): why.add("pdf-attachment-review")
                if any(doc.metadata.get(k) for k in ("author","subject","keywords")): why.add("pdf-metadata-review")
                yield repr(doc.metadata).encode("utf8")
                for page in doc:
                    yield page.get_text().encode("utf8")
                    for link in page.get_links(): yield str(link.get("uri","")).encode("utf8")
        except Exception: why.add("pdf-review-requires-pymupdf")

def audit(root, export):
    root=root.resolve()
    if export:
        files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink())
    else:
        files = sorted(set(x.decode("utf-8") for x in git(root,"ls-files","-co","--exclude-standard","-z").split(b"\0") if x))
    terms = [x.casefold() for x in os.environ.get("SKYDESK_PRIVATE_TERMS","").splitlines() if x.strip()]
    if not files:
        print("ERROR empty candidate inventory"); return 1
    counts=collections.Counter(); findings=0
    for name in files:
        p=root/name; why=set(); parts={x.casefold() for x in pathlib.PurePosixPath(name).parts}
        if parts & private_dirs or p.name.casefold() in private_files or p.name.startswith(".env."):
            why.add("excluded-path")
        if "excluded-path" in why:
            pass  # Keep private material unread, even for an accidental overly broad export.
        elif not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):
            why.add("missing-or-linked")
        elif p.stat().st_size>16*1024*1024:
            why.add("large-file-requires-review")
        else:
            d=p.read_bytes()
            chunks=list(extra_payloads(name,d,why))
            if p.suffix.lower()!=".gif":
                chunks.insert(0,d)
            elif terms and any(t in txt.casefold() for txt in strings(d) for t in terms):
                why.add("private-term")
            if p.suffix.lower()==".hex":
                try:
                    records=[bytes.fromhex(x[1:]) for x in d.decode("ascii").splitlines() if x.startswith(":")]
                    if not records or any((sum(r)%256 or len(r)!=r[0]+5) for r in records): raise ValueError()
                    chunks.append(b"".join(r[4:-1] for r in records if r[3]==0))
                except (ValueError,UnicodeError,IndexError): why.add("invalid-ihex")
            for chunk in chunks:
                for txt in strings(chunk):
                    for label,pattern in compiled.items():
                        if pattern.search(txt): why.add(label)
                    if terms and any(t in txt.casefold() for t in terms): why.add("private-term")
            if any(t in name.casefold() for t in terms): why.add("private-filename")
            if p.suffix.lower() in visual: counts["visual files: manual visual/metadata approval required"]+=1
            if p.suffix.lower() in opaque: counts["containers/binaries: independent provenance/decode audit required"]+=1
        if why:
            findings+=1
            label="<excluded or private filename>" if {"private-filename","excluded-path"} & why else name
            print(label+": "+", ".join(sorted(why)))
    print(f"{len(files)} candidates; {findings} files with heuristic flags.")
    for k,v in sorted(counts.items()): print(f"{k}: {v}")
    return int(findings>0)
def self_test():
    import contextlib,tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp); (root/"readme.md").write_text("SkyDesk")
        def run():
            out=io.StringIO()
            with contextlib.redirect_stdout(out): rc=audit(root,True)
            return rc,out.getvalue()
        if run()[0]: raise RuntimeError("clean candidate rejected")
        fake="example"+"@"+"example.invalid"
        with zipfile.ZipFile(root/"case.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("docProps/core.xml","<dc:creator>fixture</dc:creator> "+fake)
        code,labels=run()
        if not code or fake in labels or not all(k in labels for k in ("email","document-author-metadata")):
            raise RuntimeError("compressed metadata or output redaction failed")
        (root/"case.zip").unlink()
        (root/"wide.dat").write_bytes(fake.encode("utf-16le"))
        code,labels=run()
        if not code or "email" not in labels or fake in labels: raise RuntimeError("wide string or redaction failed")
        (root/"wide.dat").unlink()
        import base64
        one=base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
        im=root/"test.gif"
        im.write_bytes(one)
        if run()[0]: raise RuntimeError("plain GIF rejected")
        b=fake.encode("ascii")
        im.write_bytes(one[:-1]+bytes([0x21,0xfe,len(b)])+b+bytes([0,0x3b]))
        code,labels=run()
        if not code or "gif-extension-review" not in labels or fake in labels:
            raise RuntimeError("GIF metadata or output redaction failed")
    print("PASS clean export, document/GIF metadata, UTF-16 and output redaction")
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--export",type=pathlib.Path)
    ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    root=(a.export if a.export else pathlib.Path(__file__).resolve().parents[1]).resolve()
    sys.exit(audit(root,a.export is not None))
