"""Optional artist tool. Rebuild the OFL bitmap subset from a supplied font.
The firmware build needs neither Pillow nor a system font.
"""
from pathlib import Path
import argparse, hashlib, json
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("font", type=Path)
args = parser.parse_args()
labels = json.loads((ROOT/"assets/source/labels.json").read_text(encoding="utf8"))
chars = sorted(set(''.join(labels.values())) | {chr(i) for i in range(32,127)})
def glyph(ch):
    w = 8 if ord(ch)<127 else 16
    f = ImageFont.truetype(str(args.font),13 if w==8 else 15)
    im = Image.new('L',(w,16)); draw=ImageDraw.Draw(im)
    l,t,r,b=draw.textbbox((0,0),ch,font=f)
    # Scale unusually wide ASCII to fit instead of clipping slashes or capitals.
    tmp=Image.new('L',(max(1,r-l),max(1,b-t)))
    ImageDraw.Draw(tmp).text((-l,-t),ch,font=f,fill=255)
    if tmp.width>w: tmp=tmp.resize((w,tmp.height), Image.Resampling.LANCZOS)
    im.paste(tmp,((w-tmp.width)//2,(16-tmp.height)//2))
    data=bytes(sum((im.getpixel((x,p*8+k))>=82)<<k for k in range(8)) for p in range(2) for x in range(w))
    if ch!=' ' and not any(data): raise ValueError(ch)
    return data.hex()
obj={"family":"SkyDesk Bitmap Subset","upstream":"Noto Sans SC","font_sha256":hashlib.sha256(args.font.read_bytes()).hexdigest(),"glyphs":{ch:glyph(ch) for ch in chars}}
(ROOT/"assets/source/glyphs.json").write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode())
