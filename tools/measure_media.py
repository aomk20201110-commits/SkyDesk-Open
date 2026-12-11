"""Measure source-owned sprite motion, ADPCM loop seams and atlas bytes.
Run after generating resources. --write saves an aggregate-only baseline.
Pass --compare FILE to compare with those recorded aggregates from a prior version.
No wall-clock or audio-quality claims; samples are decoded PCM, before mixing.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from scene_assets import ROOT,sprite,terrain,pack
from generate_assets import decode

def measure():
    a=ROOT/'assets'
    man=json.loads((a/'resource-manifest.json').read_text(encoding='utf8'))
    bank=(a/'audio/audio.bin').read_bytes(); idx=(a/'audio/audio.idx').read_bytes()
    assert hashlib.sha256(bank).hexdigest()==man['sha256']['assets/audio/audio.bin']
    seam=[];length=[]
    for off,n,rate,reserved in list(struct.iter_unpack('<IIHH',idx))[:6]:
        assert rate==4000 and reserved==0
        pcm=decode(bank[off:off+n]);seam.append(abs(pcm[-1]-pcm[0]));length.append(len(pcm))
    return {'atlas_raw_bytes':man['atlas_uncompressed_bytes'],'atlas_encoded_bytes':man['atlas_payload_bytes'],
            'audio_bank_bytes':len(bank),'music_decoded_lengths_samples':length,'music_wrap_delta_pcm16':seam,
            'idle_sprite_distinct_images_per_8_frames':[len({sprite(r,0,f) for f in range(8)}) for r in range(4)]}
def compare_parsers():
    """Compare the old, bounded greedy token policy and current parser on IDENTICAL bytes."""
    from collections import defaultdict
    def legacy_size(raw):
        seen=defaultdict(list);total=lit=i=0;n=len(raw)
        while i<n:
            longest=0
            if i+3<=n:
                for p in reversed(seen[raw[i:i+3]][-24:]):
                    k=3
                    while k<130 and i+k<n and raw[p+k]==raw[i+k]:k+=1
                    longest=max(k,longest)
                    if longest==130:break
            if longest>=4:
                total+=3+(lit+1 if lit else 0);lit=0;take=longest
            else:
                lit+=1;take=1
                if lit==128:total+=129;lit=0
            for p in range(i,i+take):seen[raw[p:p+3]].append(p)
            i+=take
        return total+(1+lit if lit else 0)
    blocks=[]
    for i in range(8):
        raw=terrain(i);blocks.extend(raw[i:i+3072] for i in (0,3072,6144))
    for r in range(4):
        for m in range(2):
            seq=[sprite(r,m,f) for f in range(8)]
            blocks.extend([b''.join(seq[:4]),b''.join(seq[4:])])
    return {'block_count':len(blocks),'decoded_bytes':sum(map(len,blocks)),
            'legacy_greedy_bytes':sum(map(legacy_size,blocks)),
            'shortest_parse_bytes':sum(len(pack(b)) for b in blocks)}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',type=Path)
    p.add_argument('--compare',type=Path);p.add_argument('--compare-parsers',action='store_true')
    a=p.parse_args();result=measure()
    if a.compare_parsers:print(json.dumps(compare_parsers(),indent=2))
    if a.write:a.write.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    if a.compare:
        before=json.loads(a.compare.read_text(encoding='utf8'))
        assert before.keys()==result.keys()
        print(json.dumps({'before':before,'after':result},indent=2))
    else:print(json.dumps(result,indent=2))
if __name__=='__main__':main()

