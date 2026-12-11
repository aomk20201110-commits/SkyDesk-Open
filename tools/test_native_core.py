"""Compile the shipped pure C codec, atlas and journal checks on a host C compiler.
This is not an electrical, OLED, timer latency, or flash-endurance measurement.
"""
import argparse
from array import array
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from scene_assets import terrain, sprite
from generate_assets import decode
ROOT=Path(__file__).resolve().parents[1]; USER=ROOT/'firmware/STM32/User'
def function(src,name):
    start=re.search(r'(?m)^static [^\n;{}]*\b'+name+r'\([^;{}]*?\)\s*\{',src)
    if start is None:raise ValueError('missing target function '+name)
    pos=start.end();depth=1
    while depth:
        if pos>=len(src):raise ValueError('unclosed function '+name)
        depth+=(src[pos]=='{')-(src[pos]=='}')
        pos+=1
    return src[start.start():pos]
HEAD=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "atlas_packed.h"
static int playing; static int mockmode;
#define GPIOA ((void *)0)
static void pinmode(void*p,int n,int mode){(void)p;assert(n==8);mockmode=mode;}
static struct {uint16_t CCR1;} pwmtimer;
#define TIM1 (&pwmtimer)
#include "audio_port.h"
'''
MAIN=r'''
int main(void) {
    uint8_t p[111]={0},rec[48]={0},damaged[48],out[3072];
    unsigned i,cap;FILE *f,*src;
    /* Directly exercise the deployed atlas decoder against every generated id. */
    f=fopen("pixels.bin","wb");assert(f);
    for(i=0;i<40;i++){
        cap=i<24?3072:1024;assert(!atlas_unpack(i,out,cap-1));
        assert(atlas_unpack(i,out,cap));assert(fwrite(out,1,cap,f)==cap);
    }
    fclose(f);
    /* A setting record is committed by the final halfword after CRC and tag. */
    put16(rec,0x534B);rec[2]=1;put32(rec+4,9);
    rec[8+5]=2;rec[8+9]=25;rec[8+10]=7;
    put16(rec+44,crc16(rec,44));put16(rec+46,0xA53C);
    assert(record_valid(rec));
    for(i=0;i<48;i+=2){
        memset(damaged,0xff,sizeof damaged);memcpy(damaged,rec,i);
        assert(!record_valid(damaged)); /* all 24 pre-commit prefixes */
    }
    for(i=0;i<48;i++){memcpy(damaged,rec,48);damaged[i]^=1;assert(!record_valid(damaged));}
    /* Simulate the SPI receiver delivering a pre-validated batch. */
    p[2]=6;p[3]=2|4;p[4]=1;
    src=fopen("block.bin","rb");assert(src);assert(fread(p+5,1,26,src)==26);fclose(src);
    assert(audio_batch_receive(p,100));assert(audio_count(&audio_ch[0])==47);
    assert(audio_batch_receive(p,100));assert(audio_packets[0]==1);
    f=fopen("samples.bin","wb");assert(f);
    for(i=0;i<47;i++){
        int q=audio_sample(&audio_ch[0]);assert(audio_sample(&audio_ch[0])==q);
        assert(audio_sample(&audio_ch[0])==q);fputc((unsigned char)(int8_t)q,f);
    }
    assert(audio_sample(&audio_ch[0])==0);assert(!audio_ch[0].started);fclose(f);
    p[2]=7;p[3]=2|4|1;p[7]=89;assert(!audio_batch_receive(p,101));
    p[7]=0;p[5]=0;p[6]=32;assert(audio_batch_receive(p,102));
    p[2]=6;p[3]=2|4;assert(audio_batch_receive(p,103));
    audio_mute=0;audio_output();assert(audio_mixed_samples==1&&playing==1&&mockmode==11);
    assert(TIM1->CCR1>128&&TIM1->CCR1<255);
    audio_mute=1;audio_output();assert(!playing&&mockmode==4&&TIM1->CCR1==128);
    /* An already-full queue never partially consumes a four-block batch. */
    audio_clear(&audio_ch[0]);audio_seq_valid[0]=0;p[2]=6;p[4]=4;
    for(i=0;i<31;i++){p[3]=(i%32)<<3;assert(audio_batch_receive(p,1000+i));}
    assert(audio_count(&audio_ch[0])==124*47);
    p[3]=(31u<<3);assert(!audio_batch_receive(p,1031));
    assert(audio_count(&audio_ch[0])==124*47);
    return 0;
}
'''
def main():
    par=argparse.ArgumentParser(description=__doc__);par.add_argument('--cc',default=shutil.which('cc') or shutil.which('gcc') or shutil.which('clang'))
    cc=par.parse_args().cc
    if not cc:raise SystemExit('Provide --cc with GCC or Clang.')
    src=(USER/'main.c').read_text('utf8');product=(USER/'product_port.h').read_text('utf8')
    scene=(USER/'scene_port.h').read_text('utf8')
    code=HEAD+function(src,'crc16')+'\n'
    code+='\n'.join(function(product,n) for n in ('put16','put32','get16','settings_valid','record_valid'))
    code+='\n'+function(scene,'atlas_unpack')+'\n'+MAIN
    raw=(ROOT/'assets/audio/audio.bin').read_bytes()[:26]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);(d/'test.c').write_text(code,encoding='utf8')
        (d/'block.bin').write_bytes(raw);exe=d/'native-test.exe'
        subprocess.run([cc,'-std=c99','-O1','-I',str(USER),str(d/'test.c'),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],cwd=d,check=True)
        ref=b''.join(terrain(i) for i in range(8))+b''.join(sprite(r,m,i) for r in range(4) for m in range(2) for i in range(8))
        if (d/'pixels.bin').read_bytes()!=ref:raise ValueError('C atlas differs from source pixels')
        if (d/'samples.bin').read_bytes()!=bytes(((v>>8)&255) for v in decode(raw)):raise ValueError('C audio differs from reference')
    print('PASS native C: 40 atlas blocks / 90,112 bytes; 24 partial journal records and 48 one-bit faults;')
    print('ADPCM samples and 3x hold, duplicate ACK, queue pressure, two-channel mixer and mute.')
if __name__=='__main__':main()
