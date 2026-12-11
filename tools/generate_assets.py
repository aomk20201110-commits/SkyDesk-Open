"""Build reproducible SkyDesk display + sound resources (Python standard library).
Run anywhere: python tools/generate_assets.py
Compare without modifying the checkout: python tools/generate_assets.py --check
"""
import argparse, hashlib, json, re, struct, sys, tempfile, wave
from array import array
from pathlib import Path
from scene_assets import ROOT, write_headers
STEPS=(7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767)
ADJ=(-1,-1,-1,-1,2,4,6,8)
MOTIFS=((0,3,1,4,2,5,1,3),(2,1,4,0,3,1,5,2),(0,4,3,5,2,1,4,1),(5,3,0,2,4,2,3,0),(3,1,4,2,5,0,2,1),(1,5,2,4,0,3,1,2))
def sound(slot):
    rate=4000 if slot<7 else 6000
    notes=(196,220,247,294,330,392,440,494,587)
    motif=MOTIFS[slot-1] if slot<7 else ((1,4,6,4) if slot==8 else (4,3,1,0))
    # Field Journal: six instrument voices share a small call-and-answer motif.
    # No recorded material; the phase accumulator preserves bass continuity.
    # Keeping the original cue lengths preserves index offsets and bank size.
    beat=(840+slot*72) if slot<7 else (980 if slot==8 else 1500)
    steps=len(motif)*(2 if slot<7 else 1);out=array('h');bp=0
    attack,tail,octave,bassgain,gate=[
        (34,118,7,12,232),(88,148,13,18,248),(48,112,5,9,206),
        (20,96,9,13,178),(64,160,16,16,252),(32,145,8,20,222),
        (22,96,7,15,225),(25,90,6,22,224),(42,135,9,18,239)][slot-1]
    def waveq(ph):
        return 32767-2*abs(ph%65536-32768)
    for j in range(steps):
        f=notes[motif[j%len(motif)] + j//len(motif)]
        bass=notes[(slot+j//4)%4]//2; live=beat*gate//256
        # A short rest in each answering phrase is composed, not a buffer underrun.
        if slot<7 and j%8 in (3,7):live=live*(3 if j%8==3 else 2)//4
        for i in range(beat):
            phase=i*f*65536//rate;bp=(bp+bass*65536//rate)&65535
            env=max(0,min(256,i*256//attack,(live-1-i)*256//tail))
            env=env*(2*beat-i)//(2*beat)
            q=waveq(phase)//4+waveq(phase*2)//octave+waveq(bp)//bassgain
            # Reserve an exact silent block at the end to avoid an audible PWM
            # discontinuity across the loop boundary after ADPCM reconstruction.
            if j==steps-1 and i>=beat-94:env=0
            out.append(q*env//256)
    return out
def encode(src):
    idx=0;enc=bytearray();trace=array('h')
    for start in range(0,len(src),47):
        block=list(src[start:start+47]);block.extend([block[-1]]*(47-len(block)))
        p=block[0];enc.extend(struct.pack('<hB',p,idx));trace.append(p);nib=[]
        for wanted in block[1:]:
            step=STEPS[idx];err=wanted-p;sign=8 if err<0 else 0;err=abs(err)
            code=0;delta=step//8
            for bit,weight in ((4,step),(2,step//2),(1,step//4)):
                if err>=weight:code|=bit;delta+=weight;err-=weight
            p=max(-32768,min(32767,p-delta if sign else p+delta))
            idx=max(0,min(88,idx+ADJ[code]));trace.append(p);nib.append(sign|code)
        enc.extend(nib[k]|(nib[k+1]<<4) for k in range(0,46,2))
    return bytes(enc),trace
def decode(raw):
    if not raw or len(raw)%26:raise ValueError('ADPCM block length')
    out=array('h')
    for i in range(0,len(raw),26):
        p,idx=struct.unpack_from('<hB',raw,i)
        if idx>88:raise ValueError('ADPCM index')
        out.append(p)
        for b in raw[i+3:i+26]:
            for code in (b&15,b>>4):
                step=STEPS[idx]
                magnitude=(step>>3)+(step if code&4 else 0)+(step>>1 if code&2 else 0)+(step>>2 if code&1 else 0)
                p=max(-32768,min(32767,p+(-magnitude if code&8 else magnitude)))
                idx=max(0,min(88,idx+ADJ[code&7]));out.append(p)
    return out
def check_bank(raw,index):
    if len(index)!=164*12 or len(raw)+len(index)>=2600000:raise ValueError('bank dimensions')
    end=0;nblocks=0
    for slot,(off,ln,hz,pad) in enumerate(struct.iter_unpack('<IIHH',index),1):
        if off!=end or ln==0 or ln%26 or off+ln>len(raw) or pad or hz!=(4000 if slot<=6 else 6000):
            raise ValueError('invalid slot '+str(slot))
        samples=decode(raw[off:off+ln])
        if len(samples)!=(ln//26)*47 or max(samples)-min(samples)<128:raise ValueError('dead clip')
        end+=ln;nblocks+=ln//26
    if end!=len(raw):raise ValueError('unreferenced bytes')
    return nblocks
def bank(base):
    src=ROOT/'assets/source';dest=base/'assets/audio';dest.mkdir(parents=True,exist_ok=True)
    with wave.open(str(src/'speech.wav'),'rb') as w:
        assert (w.getframerate(),w.getnchannels(),w.getsampwidth())==(6000,1,2)
        spoken=array('h');spoken.frombytes(w.readframes(w.getnframes()))
        if sys.byteorder!='little':spoken.byteswap()
    cues={};end=0
    for slot,phrase,off,length in json.loads((src/'speech-slices.json').read_text(encoding='utf8')):
        assert slot not in cues and off==end and length and isinstance(phrase,str) and phrase
        cues[slot]=spoken[off:off+length];end+=length
    assert end==len(spoken) and set(cues)=={7,*range(10,165)}
    raw=bytearray();index=bytearray();worst=0
    for slot in range(1,165):
        a=cues.get(slot)
        if a is None:a=sound(slot)
        b,trace=encode(a);ref=decode(b)
        assert ref==trace and len(ref)==((len(a)+46)//47)*47
        # ADPCM is lossy: compare reconstructed PCM with encoder state for
        # exactness, report signal-domain squared error separately.
        power=sum(int(v)*v for v in a);err=sum((v-q)**2 for v,q in zip(a,ref))
        worst=max(worst,(err*1000000+power//2)//power)
        index+=struct.pack('<IIHH',len(raw),len(b),4000 if slot<=6 else 6000,0);raw+=b
    count=check_bank(raw,index)
    for name,data in [('audio.bin',raw),('audio.idx',index)]: (dest/name).write_bytes(data)
    return {'tracks':164,'semantic_speech_slots':156,'original_music_loops':6,'alert_cues':2,'index_bytes':len(index),'audio_bytes':len(raw),'blocks':count,'max_track_error_power_ppm':worst}
def generate(base):
    user=base/'firmware/STM32/User';write_headers(user)
    report=bank(base)
    paths=['firmware/STM32/User/'+p for p in ('atlas_packed.h','ui_assets.h')]+['assets/audio/'+p for p in ('audio.bin','audio.idx')]
    report.update(format='Little-endian IMA: predictor(int16), index(uint8), 23 low-nibble-first payload bytes; 47 PCM16 samples per 26-byte block',atlas_blocks=40,atlas_uncompressed_bytes=90112,atlas_payload_bytes=int(re.findall(r'\d+', (user/'atlas_packed.h').read_text().split('atlas_offsets[]')[1])[-1]),sha256={p:hashlib.sha256((base/p).read_bytes()).hexdigest() for p in paths})
    manifest='assets/resource-manifest.json'
    (base/manifest).write_bytes((json.dumps(report,indent=2,sort_keys=True)+'\n').encode('ascii'))
    print(f"sound: {report['tracks']} tracks / {report['blocks']} blocks / {report['audio_bytes']} bytes; peak per-track error power {report['max_track_error_power_ppm']} ppm")
    return paths+[manifest]
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true',help='regenerate in a temporary folder and compare every output')
    opt=ap.parse_args()
    with tempfile.TemporaryDirectory() as t:
        dest=Path(t)
        paths=generate(dest)
        for key in paths:
            src=dest/key;target=ROOT/key
            if opt.check:
                if not target.is_file() or src.read_bytes()!=target.read_bytes():raise SystemExit('Mismatch: '+key)
            else:
                target.parent.mkdir(parents=True,exist_ok=True)
                if not target.is_file() or src.read_bytes()!=target.read_bytes():target.write_bytes(src.read_bytes())
        print('PASS: '+('compared' if opt.check else 'built')+' 5 release outputs')
if __name__=='__main__':main()
