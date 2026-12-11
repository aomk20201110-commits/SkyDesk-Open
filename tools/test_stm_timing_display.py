"""Host replay of the shipped STM32 timing and OLED routines; no physical I/O."""
import argparse
import datetime
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile
from test_native_core import function
ROOT=Path(__file__).resolve().parents[1]
INCLUDE=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint8_t screen[1024],oled_shadow[1024],oled_shadow_valid,display[1024];
static unsigned cycles,starts,stops,failat,pos,cur,page,lowcol,highcol,control;
static int i1;
static int byteok(void){cycles++;return !failat||cycles!=failat;}
static void address(uint8_t c){
  if(c>=0xb0&&c<=0xb7)page=c&7;
  else if((c&0xf0)==0)lowcol=c;else if((c&0xf0)==0x10)highcol=c&15;else assert(0);
  cur=highcol*16+lowcol;
}
static int iw(const int*b,uint8_t addr,const uint8_t*d,unsigned n){
  unsigned k;int ok;(void)b;assert(addr==0x3c);starts++;stops++;
  ok=byteok(); for(k=0;k<n&&ok;k++){ok=byteok();if(ok&&k)address(d[k]);}
  assert(d[0]==0);return ok;
}
static int cmd(uint8_t v){uint8_t data[2]={0,v};return iw(&i1,0x3c,data,2);}
static int istart(const int*b){(void)b;starts++;pos=0;return 1;}
static void istop(const int*b){(void)b;stops++;}
static int ibyte(const int*b,uint8_t v){(void)b;if(!byteok())return 0;
  if(pos==0)assert(v==0x78);else if(pos==1)assert(v==0x40);
  else {assert(page<8&&cur<128);display[128*page+cur++]=v;}
  pos++;return 1;}
static void resetcounts(void){cycles=starts=stops=0;}
'''
BENCH=r'''
static void sample(const char *label){
  resetcounts();assert(oled_flush());assert(!memcmp(display,screen,1024));assert(starts==stops);
  printf("%s %u %u\n",label,cycles,starts);
}
int main(void){
 unsigned i,j,off,seed=0x661U;uint8_t copy[1024];
 sample("cold");sample("unchanged");
 screen[0]=255;screen[127]=255;sample("far_pair");
 memset(screen,0,sizeof(screen));oled_shadow_valid=0;large_clock("12:34");assert(oled_flush());
 memset(screen,0,sizeof(screen));large_clock("12:35");sample("clock_minute");
 for(i=0;i<1024;i++)screen[i]^=255;sample("all_dirty");
 /* NACK any candidate wire byte in a constructed two-change transfer.
  * Invalidate state and force a complete resync after each interrupted write. */
 memcpy(copy,screen,1024);
 for(off=1;off<145;off++){
   memcpy(screen,copy,1024);oled_shadow_valid=0;failat=0;assert(oled_flush());
   screen[0]^=1;screen[127]^=1;resetcounts();failat=off;
   i=(unsigned)oled_flush();if(!i)assert(!oled_shadow_valid);
   failat=0;assert(oled_flush());assert(!memcmp(display,screen,1024));
 }
 for(i=0;i<1000;i++){
   for(j=0;j<(i%13);j++){
     seed=1664525U*seed+1013904223U;off=(seed>>12)&1023;
     screen[off]^=(uint8_t)(1U<<((seed>>5)&7));
   }
   assert(oled_flush());assert(!memcmp(display,screen,1024));
 }
 return 0;
}'''
TIME_GLOBALS=r'''
static uint32_t focus_seconds,focus_tick,focus_total_minutes,snooze_until,alarm_started;
static uint16_t focus_remainder_ms,focus_count,alarm_stamp;
static uint8_t focus_run,focus_done,focus_minutes,rtc_ok,rtc_time[7],alarm_on,alarm_hour,alarm_minute;
static uint8_t alarm_repeat,alarm_active,alarm_snoozes,snooze_armed,rtc_raw[7],status;
static int i2;
static int regread(const int*b,int dev,int reg,uint8_t*out,int n){
  (void)b;assert(dev==0x68);if(reg==0){assert(n==7);memcpy(out,rtc_raw,7);}
  else {assert(reg==15&&n==1);*out=status;}return 1;
}
'''
TIME_TEST=r'''
int main(int argc,char**argv){
 char buf[6];unsigned y,m,d;FILE*f;uint16_t key;
 if(argc!=2)return 2;f=fopen(argv[1],"wb");assert(f);
 rtc_ok=1;
 for(y=0;y<100;y++)for(m=0;m<=13;m++)for(d=0;d<=32;d++){
   key=calendar_stamp(y,m,d);
   if(key){rtc_time[5]=y;rtc_time[4]=m;rtc_time[3]=d;fputc((int)weekday_now(),f);}
 }
 fclose(f);
 assert(!calendar_stamp(99,2,29)&&calendar_stamp(0,2,29)&&!calendar_stamp(100,1,1));
 edit_time_text(buf,0,0);assert(!strcmp(buf,"--:--"));
 edit_time_text(buf,7,2);assert(!strcmp(buf,"07:--"));
 edit_time_text(buf,731,4);assert(!strcmp(buf,"07:31"));
 focus_seconds=2;focus_minutes=1;toggle_focus(0xfffffe00U);
 advance_focus(0x50);assert(focus_seconds==2&&focus_remainder_ms==592);
 toggle_focus(0x80);assert(focus_seconds==2&&!focus_run&&focus_remainder_ms==640);
 toggle_focus(7000);advance_focus(7360);assert(focus_seconds==1&&focus_remainder_ms==0);
 advance_focus(9500);assert(!focus_run&&focus_done&&focus_count==1&&focus_total_minutes==1);
 advance_focus(100000);assert(focus_count==1);
 rtc_ok=1;rtc_time[5]=26;rtc_time[4]=11;rtc_time[3]=1;
 rtc_time[2]=7;rtc_time[1]=30;alarm_on=1;alarm_hour=7;alarm_minute=30;
 time_alarm_tick(0);assert(alarm_active);alarm_active=0;time_alarm_tick(500);assert(!alarm_active);
 rtc_time[4]=12;time_alarm_tick(900);assert(alarm_active);
 alarm_active=0;alarm_repeat=1;alarm_stamp=0;rtc_time[4]=11;rtc_time[3]=1;
 time_alarm_tick(1000);assert(!alarm_active);rtc_time[3]=2;time_alarm_tick(2000);assert(alarm_active);
 alarm_repeat=2;alarm_active=0;rtc_time[3]=3;time_alarm_tick(3000);assert(!alarm_active);
 rtc_time[3]=7;time_alarm_tick(4000);assert(alarm_active);
 alarm_stamp=0;alarm_active=0;alarm_repeat=3;time_alarm_tick(5000);assert(alarm_active&&!alarm_on);
 alarm_active=0;snooze_armed=1;snooze_until=0;time_alarm_tick(0xffffffffU);assert(!alarm_active);
 time_alarm_tick(0);assert(alarm_active&&!snooze_armed);time_alarm_tick(60000);assert(!alarm_active);
 alarm_on=1;alarm_repeat=0;alarm_stamp=0xff07;time_alarm_tick(61000);assert(!alarm_active);
 rtc_time[3]=8;time_alarm_tick(62000);assert(alarm_active);
 memset(rtc_raw,0,7);rtc_raw[4]=0x29;rtc_raw[5]=2;rtc_raw[6]=0x24;read_rtc();assert(rtc_ok);
 rtc_raw[0]=0x1a;read_rtc();assert(!rtc_ok);
 rtc_raw[0]=0x01;rtc_raw[6]=0x25;read_rtc();assert(!rtc_ok);
 return 0;
}'''
def build(src,names,head,tail,wd,name,cc,parameters=()):
    body=head+"\n"+"\n".join(function(src,f) for f in names)+"\n"+tail
    c=wd/(name+".c")
    c.write_text(body,encoding="utf8")
    exe=wd/(name+(".exe" if __import__('os').name=="nt" else ""))
    subprocess.run([cc,"-std=c99","-O2",str(c),"-o",str(exe)],check=True)
    return subprocess.check_output([str(exe),*parameters],text=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--cc",default=shutil.which("cc") or shutil.which("gcc"));p.add_argument("--baseline",type=Path,help="v1.0.0 source candidate ZIP (optional)")
    a=p.parse_args()
    if not a.cc:p.error("host C compiler required")
    src=(ROOT/"firmware/STM32/User/main.c").read_text()
    args=["oled_flush","pixel","block","large_clock"]
    with tempfile.TemporaryDirectory() as wd:
        wd=Path(wd)
        rng={}
        if a.baseline:
            with zipfile.ZipFile(a.baseline) as z:old=z.read("SkyDesk/firmware/STM32/User/main.c").decode("utf-8-sig")
            rng["baseline"]=build(old,args,INCLUDE,BENCH,wd,"old",a.cc)
        rng["candidate"]=build(src,args,INCLUDE,BENCH,wd,"candidate",a.cc)
        stat={name:{r.split()[0]:[int(x) for x in r.split()[1:]] for r in val.splitlines()} for name,val in rng.items()}
        assert stat["candidate"]["far_pair"]==[16,4] and stat["candidate"]["unchanged"]==[0,0]
        assert stat["candidate"]["cold"]==[1080,16] and stat["candidate"]["all_dirty"]==[1080,16]
        print(json.dumps(stat,sort_keys=True))
        dates=wd/"weekdays.bin"
        build(src,["valid_date","dec","valid_bcd","read_rtc","calendar_stamp","advance_focus","toggle_focus","edit_time_text","weekday_now","time_alarm_tick"],INCLUDE+TIME_GLOBALS,TIME_TEST,wd,"timing",a.cc,[str(dates)])
        t=datetime.date(2000,1,1);d=[]
        while t<datetime.date(2100,1,1):
            d.append((t.weekday()+1)%7);t+=datetime.timedelta(days=1)
        assert bytes(d)==dates.read_bytes()
        print("PASS 36,525 calendar dates; weekday/weekend/once alarms, RTC corruption, wraparound snooze and repeated focus pause/resume; OLED shadow resync and 1,000 deterministic transfer sequences.")
if __name__=="__main__":main()

