"""Exercise the release assets against the unmodified native C decode functions.
Uses Python 3.10+ and a host C99 compiler (default cc or gcc); does not flash.
"""
import argparse, os, re, shutil, struct, subprocess, tempfile
from pathlib import Path
from generate_assets import ROOT, check_bank, decode
from scene_assets import terrain, sprite, unpack

HARNESS=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static int playing;
static void pinmode(void *p,int a,int b){(void)p;(void)a;(void)b;}
#define GPIOA ((void*)0)
static struct {int CCR1;} timer_stub;
#define TIM1 (&timer_stub)
#include "audio_port.h"
#include "atlas_packed.h"
__UNPACK__
int main(int argc,char **argv){
    FILE *src,*dst;uint8_t in[27],p[32]={0},map[3072];int i,r,c;
    if(argc!=3 || !(src=fopen(argv[1],"rb")) || !(dst=fopen(argv[2],"wb")))return 1;
    for(i=0;i<40;i++){unsigned n=i<24?3072:1024;if(!atlas_unpack(i,map,n))return 2;if(fwrite(map,1,n,dst)!=n)return 3;}
    p[2]=6;p[4]=1;
    while((r=(int)fread(in,1,sizeof(in),src))==27){
        audio_seq_valid[0]=0;
        p[3]=6|in[0];memcpy(p+5,in+1,26);
        if(!audio_batch_receive(p,0))return 4;
        for(i=0;i<47*(in[0]?2:3);i++){
            c=audio_sample(&audio_ch[0]);
            if(fputc((uint8_t)c,dst)==EOF)return 5;
        }
        if(audio_sample(&audio_ch[0])!=0 || audio_ch[0].started)return 6;
    }
    if(r || ferror(src))return 7;
    return fclose(src)||fclose(dst);
}
'''
def ice(s):
    try:s()
    except ValueError:return
    raise AssertionError('corruption not rejected')
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--cc')
    a=ap.parse_args();cc=a.cc or shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    if not cc:raise SystemExit('Host C99 compiler required, e.g. --cc gcc')
    user=ROOT/'firmware/STM32/User'
    # Extract the one target function with braces balanced; no patched C decoder.
    src=(user/'scene_port.h').read_text(encoding='utf8')
    off=src.index('static int atlas_unpack('); brackets=0
    for j in range(src.index('{',off),len(src)):
        brackets+=(src[j]=='{')-(src[j]=='}')
        if brackets==0:break
    fn=src[off:j+1];assert fn.startswith('static int atlas_unpack(')
    audio=(ROOT/'assets/audio/audio.bin').read_bytes()
    index=(ROOT/'assets/audio/audio.idx').read_bytes()
    blocks=check_bank(audio,index)
    for bad in (b'',b'\x00',b'\x00'*1968):ice(lambda:check_bank(audio,bad))
    bad=bytearray(index);bad[0]=1;ice(lambda:check_bank(audio,bad))
    bad=bytearray(audio);bad[2]=89;ice(lambda:check_bank(bad,index))
    ice(lambda:check_bank(audio[:-1],index));ice(lambda:check_bank(audio+b'X',index))
    for bad,n in ((b'\x00',1),(b'\x80',3),(b'\x80\x00\x00',3),(b'\x80\x05\x00',3),(b'\x00X',2),(b'\x00X',0)):
        ice(lambda:unpack(bad,n))
    temp_input=bytearray();expect=bytearray()
    for i in range(8):expect+=terrain(i)
    for r in range(4):
        for m in range(2):
            for i in range(8):expect+=sprite(r,m,i)
    assert len(expect)==90112
    for offset,ln,rate,_ in struct.iter_unpack('<IIHH',index):
        for k in range(offset,offset+ln,26):
            b=audio[k:k+26];temp_input.append(int(rate==6000));temp_input+=b
            for v in decode(b):expect.extend(bytes([(v>>8)&255])*(12000//rate))
    with tempfile.TemporaryDirectory() as t:
        t=Path(t);f=t/'media.c';f.write_text(HARNESS.replace('__UNPACK__',fn),encoding='ascii')
        exe=t/('media.exe' if os.name=='nt' else 'media');data=t/'fixture';out=t/'actual'
        data.write_bytes(temp_input)
        subprocess.run([cc,'-std=c99','-O2','-I',str(user),str(f),'-o',str(exe)],check=True)
        subprocess.run([str(exe),str(data),str(out)],check=True)
        if out.read_bytes()!=expect:raise SystemExit('Host C decoder differs from the PCM/atlas reference')
    print('PASS native C: 40 atlas blocks, %d ADPCM blocks, %d 12-kHz signed mixer inputs; 13 malformed-input rejections (host validators)' % (blocks,len(expect)-90112))
if __name__=='__main__':main()
