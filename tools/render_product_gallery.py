"""Capture real firmware show()/drawing routines with synthetic inputs; no board I/O.
Requires C99 compiler, Pillow and generated firmware assets. Also decode a short
local soundtrack excerpt from the release ADPCM bank (not a speaker recording).
"""
from pathlib import Path
import os, shutil, subprocess, tempfile, struct, sys, wave
from PIL import Image, ImageDraw, ImageFont
from generate_assets import decode
ROOT=Path(__file__).resolve().parents[1]
USER=ROOT/"firmware/STM32/User"
OUT=ROOT/"docs/media"
NAMES=("CLOCK","WEATHER","ROOM","FOCUS","ALARM","AUDIO")
PAGES=(0,1,3,4,5,12)
def source():
    s=(USER/"main.c").read_text("utf8")
    decl=s[s.index("static volatile uint8_t scan1"):s.index("#define CYCCNT")]
    label=s[s.index("static const uint8_t digits"):s.index("static uint16_t crc16")]
    draw=s[s.index("static void pixel("):s.index("int main(void)")]
    draw=draw.replace('#include "product_port.h"',"")
    if "static void time_alarm_tick" in draw: draw=draw[:draw.index("static void time_alarm_tick")]+draw[draw.index("static void icon_draw"):]
    if "static void edit_time_text" in s:
        a=s.index("static void edit_time_text"); draw=s[a:s.index("\n}",a)+2]+"\n"+draw
    return '''#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "ui_assets.h"
''' + decl + '''
static uint8_t city_idx,city_choice,ip_valid,ip_octets[4],ring_enabled,soft_mute;
static uint8_t audio_mode=1,audio_track,audio_volume=25,audio_news=1,audio_forecast=1,audio_order,audio_quiet=1,audio_focus_music,audio_alarm_tone,audio_focus_tone,audio_alert_volume=75,audio_menu_sel;
static int i1,oled_shadow_valid; static int oled_init(void){return 1;} static int oled_flush(void){return 1;}
static int regread(void*p,int a,int b,uint8_t*c,int n){(void)p;(void)a;(void)b;(void)c;(void)n;return 0;}
static uint8_t weather_fresh(void){return 1;}
''' + label + draw + '''
int main(int argc,char**argv){
 const int pg[]={0,1,3,4,5,12}; FILE*f; if(argc!=2 || !(f=fopen(argv[1],"wb")))return 1;
 rtc_ok=oled_ok=have_frame=light_ok=1;clock_face=1;rtc_time[2]=8;rtc_time[1]=35;
 rtc_time[3]=12;rtc_time[4]=6;rtc_time[5]=26;frame[4]=31;frame[5]=23;frame[6]=48;
 frame[7]=22;frame[20]=2;frame[27]=8;frame[28]=30;lux=186;
 focus_run=1;focus_seconds=19*60+42;alarm_on=1;alarm_hour=7;alarm_minute=10;
 for(int i=0;i<6;i++){page=pg[i];show();if(fwrite(screen,1,1024,f)!=1024)return 2;}
 return fclose(f);
}'''
def main():
    cc=shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:raise SystemExit("A C99 compiler is required")
    with tempfile.TemporaryDirectory() as td:
        td=Path(td); c=td/"screen.c"; c.write_text(source(),encoding="utf8")
        exe=td/("screen.exe" if os.name=="nt" else "screen")
        subprocess.run([cc,"-std=c99","-O2","-I",str(USER),str(c),"-o",str(exe)],check=True)
        f=td/"frames";subprocess.run([str(exe),str(f)],check=True);raw=f.read_bytes()
    assert len(raw)==len(NAMES)*1024 and len({raw[i:i+1024] for i in range(0,len(raw),1024)})==6
    grid=Image.new("RGB",(864,396),"#142530");d=ImageDraw.Draw(grid);font=ImageFont.load_default(size=16)
    for n,name in enumerate(NAMES):
        data=raw[1024*n:1024*(n+1)];im=Image.new("RGB",(128,64))
        im.putdata([(174,239,204) if data[x+128*(y//8)] & (1<<(y%8)) else (9,26,23) for y in range(64) for x in range(128)])
        x,y=20+282*(n%3),18+192*(n//3)
        d.text((x,y),str(n+1).zfill(2)+"  /  "+name,font=font,fill="#b1c8c7")
        grid.paste(im.resize((256,128),Image.Resampling.NEAREST),(x,y+30))
    grid.save(OUT/"oled-gallery.png",optimize=True)
    bank=ROOT/"assets/audio"; off,length,hz,_=struct.unpack_from("<IIHH",(bank/"audio.idx").read_bytes(),0)
    samples=decode((bank/"audio.bin").read_bytes()[off:off+length])[:hz*5]
    if sys.byteorder != "little":samples.byteswap()
    with wave.open(str(OUT/"track-preview.wav"),"wb") as f:
        f.setparams((1,2,hz,0,"NONE","not compressed"));f.writeframes(samples.tobytes())
    print("PASS 6 host-rendered 128x64 firmware frames; soundtrack samples:",len(samples),"rate:",hz)
if __name__=="__main__":main()
