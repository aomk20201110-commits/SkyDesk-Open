"""Render an original product storyboard (not firmware capture). Requires Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
OUT = Path(__file__).resolve().parents[1] / "docs" / "media"
font=lambda n: ImageFont.load_default(size=n)
def frame(label,line,sub,pos,lamp):
    im=Image.new("RGB",(780,318),"#111e2b")
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((24,24,755,293),22,fill="#172b36",outline="#46626b",width=2)
    d.text((52,50),"SKYDESK / PRODUCT WALKTHROUGH",font=font(17),fill="#9cf8d7")
    d.text((52,82),label,font=font(29),fill="#effaff")
    d.text((52,137),sub,font=font(17),fill="#c2d6db")
    d.text((52,255),"ILLUSTRATION    "+str(pos)+"/4",font=font(14),fill="#91abae")
    d.rounded_rectangle((469,54,710,191),16,fill="#091917",outline="#638683",width=2)
    d.text((490,81),line,font=font(32),fill="#adfad8")
    d.text((490,139),"SKYDESK / "+label.upper(),font=font(13),fill="#78ba9f")
    for i in range(8):
        x=469+31*i
        d.ellipse((x,211,x+17,228),fill="#94f0c7" if i<lamp else "#375b5c")
    return im
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    phases=[
        ("Time","07:35","RTC-backed local clock",1,8),
        ("Weather","22 C","Network data when available",2,4),
        ("Focus","25:00","Physical keypad and progress ring",3,6),
        ("Offline","--","Local controls still work",4,3)]
    f=[frame(*p) for p in phases]
    f[0].save(OUT/"walkthrough.gif",save_all=True,append_images=f[1:],duration=2000,loop=0,optimize=True)
    for i,im in enumerate(f,1):im.save(OUT/f"view-{i}.png",optimize=True)
if __name__=="__main__":main()

