"""Render the actual release scene code with fixture inputs. No device recording.
Requires a C99 host compiler and Pillow. Does not read a device, camera or network.
"""
import json, os, shutil, subprocess, tempfile, argparse
from pathlib import Path
from PIL import Image, ImageDraw
ROOT=Path(__file__).resolve().parents[1]
FIXTURE=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static uint8_t screen[1024],role,phase,scene_pause,rtc_ok=1,rtc_time[7],mpu_ok,have_frame=1,frame[64];
static uint32_t ms,last_rx;
static int i1;
static int regread(void *p,int a,int b,uint8_t*c,int n){(void)p;(void)a;(void)b;(void)c;(void)n;return 0;}
static uint8_t weather_fresh(void){return 1;}
__PIXEL__
#include "scene_port.h"
int main(int argc,char **argv){
    if(argc!=2)return 1;FILE*f=fopen(argv[1],"wb");if(!f)return 2;
    for(role=0;role<4;role++){
        scene_pos=role==2?645:240;speed=3;phase=0;ms=0;last_scene=0;
        variant=(role==1 || role==3);tilt=role==2?4:0;
        visit_until=collect_until=0;visit_last=65535;action_active=0;
        rtc_time[2]=(role==1||role==3)?20:10;
        frame[4]=4;frame[20]=role==2?1:(role==3?3:0);
        for(int i=0;i<32;i++){
            ms+=100;scene_tick();memset(screen,0,1024);
            if(role==0 && i==12){action_start=ms;action_active=1;}
            render_scene();if(fwrite(screen,1,1024,f)!=1024)return 3;
        }
    }
    return fclose(f);
}
'''
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--cc')
    opt=ap.parse_args();cc=opt.cc or shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    if not cc:raise SystemExit('Requires host C99 compiler')
    user=ROOT/'firmware/STM32/User';src=(user/'main.c').read_text(encoding='utf8')
    a=src.index('static void pixel(');b=src.index('\n}',a)+2
    with tempfile.TemporaryDirectory() as folder:
        t=Path(folder);f=t/'scene.c';f.write_text(FIXTURE.replace('__PIXEL__',src[a:b]),encoding='ascii')
        exe=t/('scene.exe' if os.name=='nt' else 'scene');out=t/'frames'
        subprocess.run([cc,'-std=c99','-O2','-I',str(user),str(f),'-o',str(exe)],check=True)
        subprocess.run([str(exe),str(out)],check=True);raw=out.read_bytes()
    assert len(raw)==4*32*1024
    glyphs=json.loads((ROOT/'assets/source/glyphs.json').read_text(encoding='utf8'))['glyphs']
    colors=['#111b29','#263746','#192632','#80d7c5','#b4dae0','#9cc1cf','#f1c99a','#c7d5ee']
    palette=bytes.fromhex(''.join(c[1:] for c in colors))+bytes(768-len(colors)*3)
    def paint_bits(w,h,bytes_,fg,bg):
        img=Image.new('P',(w,h))
        img.putdata([fg if bytes_[w*(y//8)+x] & (1<<(y%8)) else bg for y in range(h) for x in range(w)]);img.putpalette(palette)
        return img
    def text_at(canvas,s,x,y,clr):
        for i,ch in enumerate(s):
            tile=paint_bits(8,16,bytes.fromhex(glyphs[ch]),clr,0)
            canvas.paste(tile,(x+i*8,y))
    frames=[]
    for i in range(32):
        img=Image.new('P',(568,358),0);img.putpalette(palette);draw=ImageDraw.Draw(img)
        for r,name in enumerate(('RIDGE CRAWLER','TIDAL PROBE','CLOUD GLIDER','CITY WALKER')):
            x=16+(r%2)*278;y=12+(r//2)*173;accent=(3,4,6,7)[r]
            text_at(img,'0'+str(r+1),x,y,accent);text_at(img,name,x+28,y,5)
            draw.line((x,y+22,x+255,y+22),fill=1)
            buf=raw[(32*r+i)*1024:(32*r+i+1)*1024]
            tile=paint_bits(128,64,buf,accent,2).resize((256,128),Image.Resampling.NEAREST)
            img.paste(tile,(x,y+28))
        frames.append(img)
    path=ROOT/'docs/media/scene-preview.gif';path.parent.mkdir(parents=True,exist_ok=True)
    frames[0].save(path,save_all=True,append_images=frames[1:],duration=100,loop=0,optimize=False,disposal=2)
    with Image.open(path) as im:
        assert im.n_frames==32 and im.size==(568,358) and set(im.info)<= {'version','background','loop','duration','extension','transparency'}
    print('PASS 4 scenarios x 32 true render_scene() framebuffers; 568 x 358, 32 indexed frames, no EXIF/comment.')
if __name__=='__main__':main()
