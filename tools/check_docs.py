"""Check relative local links and parse the published vector assets."""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
BASE = Path(__file__).resolve().parents[1]
class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets=[]
    def handle_starttag(self, tag, attrs):
        if tag in ("a","script","img","link","audio","source","video"):
            self.targets.extend(v for k,v in attrs if k in ("href","src") and v)
def main():
    count=0
    issues=[]
    files=list(BASE.glob("*.md"))+list((BASE/"docs").glob("*.md"))+list((BASE/"docs").glob("*.html"))+list((BASE/"releases").glob("*.md"))
    for f in sorted(files):
        if f.name=="CODEX_LOCAL_HANDOFF.md": continue
        s=f.read_text(encoding="utf-8-sig")
        if f.suffix==".md":
            targets=re.findall(r"\]\(([^\s)]+)\)",s)
        else:
            p=Links()
            p.feed(s)
            targets=p.targets
        for link in targets:
            u=urlsplit(link)
            if u.scheme or u.netloc or not u.path: continue
            count+=1
            dst=(f.parent/unquote(u.path)).resolve()
            if not dst.is_relative_to(BASE) or not dst.exists(): issues.append(f"{f.relative_to(BASE)}: {link}")
    for p in sorted((BASE/"docs/media").glob("*.svg")): ET.parse(p)
    if issues: raise SystemExit("\n".join(issues))
    print(f"OK: {count} local link targets; SVG XML parsed.")
if __name__=="__main__": main()

