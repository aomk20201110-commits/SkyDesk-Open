"""Original monochrome sky/coast/city charts and four tiny autonomous rovers."""
import json, struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NOTICE="/* SkyDesk release media; see assets/README.md and assets/licenses/OFL-Noto.txt. */\n"
def array(name,data,t="uint8_t"):
    return 'static const '+t+' '+name+'[]={\n'+',\n'.join(','.join(map(str,data[i:i+32])) for i in range(0,len(data),32))+'\n};\n'
def pages(w,h,fn):
    return bytes(sum(bool(fn(x,y+b))<<b for b in range(8)) for y in range(0,h,8) for x in range(w))
def weather(k,x,y):
    sun=36<=(x-17)**2+(y-11)**2<=59
    rays=(abs(x-17)<=1 and (y<=2 or 20<=y<=23)) or (abs(y-11)<=1 and (x<=7 or x>=27))
    def cloud(xx,yy):
        return ((xx-9)**2+(yy-17)**2<=23 or (xx-15)**2+(yy-15)**2<=36 or (xx-22)**2+(yy-17)**2<=25 or (9<=xx<=22 and 15<=yy<=21))
    edge=cloud(x,y) and any(not cloud(x+i,y+j) for i,j in ((1,0),(-1,0),(0,1),(0,-1),(0,2)))
    if k==0:return sun or rays
    if k==1:return edge or ((sun or rays) and not cloud(x,y))
    if k in (2,3,4,5):return edge or (k==3 and 24<=y<29 and (x+y//2)%7<2 and 4<x<27) or (k==4 and 23<=y<=28 and (x%8==4 or (y%5==0 and x%8 in (3,5))) and 6<x<26) or (k==5 and ((22<=y<=25 and x==20-(y-22)) or (y==25 and 17<=x<=21) or (25<=y<=29 and x==21-(y-25))))
    if k==6:return (y in (11,16,21) and 3+(y%4)<x<29-(y%5)) or (y in (9,14,19) and x in (5,25))
    return (x in (5,26) and 6<=y<=25) or (y in (6,25) and 5<=x<=26) or (y==16 and 11<=x<=20)
def ui():
    source=ROOT/'assets/source'
    labels=json.loads((source/'labels.json').read_text(encoding='utf8'))
    glyph={k:bytes.fromhex(v) for k,v in json.loads((source/'glyphs.json').read_text(encoding='utf8'))['glyphs'].items()}
    data=bytearray()
    for k in range(8):
        for s in (32,16):
            data.extend(pages(s,s,lambda x,y: any(weather(k,xx,yy) for xx in range(x*32//s,(x+1)*32//s) for yy in range(y*32//s,(y+1)*32//s))))
    assert len(data)==1280
    out=NOTICE+array("ui_ascii",b''.join(glyph[chr(i)] for i in range(32,127)))+array("ui_icons",data)
    for key,label in labels.items():
        raw=b''.join(glyph[c] for c in label);assert len(raw)==32*len(label)
        out+=array(key,raw or b'\x00')
        if key.startswith("UI_"):out+='#define W_'+key[3:]+' '+str(16*len(label))+'\n'
    return out
def tri(x,period): return abs((x%period)-period//2)
def terrain(scene):
    family,variation=divmod(scene,2)
    def landmark(x,y):
        # Navigation silhouettes are anchored in world coordinates; no per-frame RAM.
        xx=x%192; c=xx-(81 if variation else 113)
        if not -19<=c<=19:return False
        if family==0: # hilltop observatory / radio array
            if variation:return (c==0 and 8<=y<=24) or (y in (7,11) and abs(c)<=6) or (abs(c)==abs(y-15) and 11<=y<=15)
            rr=c*c+(y-17)**2
            return (y<=17 and 41<=rr<=56) or (y==18 and abs(c)<=8) or (abs(c)==6 and 19<=y<=23)
        if family==1: # tall coast light / paired daymarks
            if variation:return (abs(c) in (3,12) and 15<=y<23) or (14<=y<=17 and min(abs(c-3),abs(c+12))==y-14)
            return (abs(c)==2 and 11<=y<=23) or (y in (8,12) and abs(c)<=4) or (y in (9,10) and abs(c)==3) or (abs(c)==8 and 8<=y<=10)
        if family==2: # weather balloon / survey dirigible
            if variation:return (45<=c*c//3+(y-12)**2<=57) or (16<=y<=18 and abs(c)<=2)
            rr=c*c+(y-11)**2
            return (15<=rr<=25) or (abs(c)==(19-y)//2 and 15<=y<=19) or (abs(c)<=1 and y==20)
        # night transit mast / round roofline
        if variation:return (7<=y<=14 and 52<=c*c+(y-14)**2<=66) or (y==15 and abs(c)<10)
        return (c==0 and 5<=y<=19) or (abs(c)==2 and 10<=y<=15) or (y in (9,16) and abs(c)<=4)
    def far(x,y):
        x=(x+variation*23)%384
        if family==0: height=15+tri(x,96)//5+tri(x+23,48)//5
        elif family==1:height=13+tri(x,64)//4+tri(x+41,128)//6
        elif family==2:height=19+tri(x+17,128)//5+tri(x,48)//6
        else:height=14+((x//16*13+x//48*7)%16)
        if y<height and landmark(x,y):return True
        if y in (height,height+1):return True
        if family==3 and y>height+3:return y%5==0 and x%8 in (3,4)
        return (y>height+2 and y<height+7 and (x-y)%11==0) or (y in (6,9) and (x//6+y*7)%41==0)
    def near(x,y):
        x=(x+variation*29)%1536;g=15+tri(x,96)//9+tri(x+23,64)//14
        if y in (g,g+1):return True
        if y>g+2:return (x+3*y)%51<2 and y%7<2
        if family==0:
            a=abs(x%64-27);return g-12<=y<g and a<=max(0,(y-(g-12))//2) and (a<2 or (y+a)%4==0)
        if family==1:return (y+1)%8==0 and (x+y//3)%32<8
        if family==2:return g-4<y and ((x+y)%32 in (1,2))
        return (x%96 in (22,23) and y>=g-9) or (y==g-9 and 20<=x%96<=25)
    return pages(512,40,far)+pages(1664,32,near)
def sprite(role,mode,frame):
    # Four tiny field instruments share a two-pixel inspection lamp and frame.
    # Each has a different actuator (bogie, fins, wing, legs). Integer raster only.
    cycle=(0,1,2,1,0,-1,-2,-1)[frame]
    jump=(0,1,2,3,3,2,1,0)[frame] if mode else 0
    def shape(x,y):
        y+=jump
        if role==0:
            dome=(x-15)**2+(y-15)**2<=40 and y<=16
            chassis=6<=x<=25 and 16<=y<=20 and 6<=x+(y-18)<=27
            wheels=any((x-k)**2+(y-21)**2<=5 for k in (10,16,22))
            return dome or chassis or wheels or (x==12 and 7<=y<=10) or (y==7 and 12<=x<=15)
        if role==1:
            hull=((x-16)**2*2+(y-15)**2*8<=133)
            vane=(4<=x<=12 and abs(y-15-cycle*(11-x)//8)<=max(1,(12-x)//2))
            dorsal=13<=x<=18 and 9+max(0,(x-15)//2)<=y<=13
            return hull or vane or dorsal or (10<=x<=14 and 17<=y<=20+cycle//2)
        if role==2:
            fuselage=4<=x<=28 and abs(y-15)<=min(2,max(0,(28-x)//2))
            wing=9<=x<=20 and 11+cycle//2<=y<=20+cycle//2 and abs(17-x)<=max(1,abs(y-15)+1) and x<=19
            tail=6<=x<=10 and 9<=y<=15 and x<=y-2
            return fuselage or wing or tail or (x==3 and 14<=y<=16)
        body=9<=x<=23 and 10<=y<=21 and not (x in (9,23) and y in (10,21))
        leg=(x==12+cycle or x==20-cycle) and 21<=y<=24
        shoe=y==25 and (12+cycle<=x<=14+cycle or 20-cycle<=x<=22-cycle)
        return body or leg or shoe or (x==13 and 7<=y<=10) or (14<=x<=16 and y==7)
    def ink(x,y):
        if not shape(x,y):return False
        yy=y+jump
        if any(not shape(x+dx,y+dy) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1))):return True
        if role==0:
            return (yy==14 and 15<=x<=18) or (yy==18 and 18<=x<=22) or (yy==20+frame%2 and x in (10,16,22))
        if role==1:return (x in (19,20) and yy in (14,15)) or (yy==16 and 11<=x<=13)
        if role==2:return (yy==15 and 21<=x<=23) or (yy==14+cycle//2 and 14<=x<=16)
        return (yy in (13,14) and 15<=x<=20) or (x in (13,14) and yy==18)
    return pages(32,32,ink)+pages(32,32,shape)
def pack(raw):
    # Shortest byte encoding for the fixed firmware format. DP compares all
    # literal lengths and all attainable backreference lengths within this block.
    # rfind's end bound permits overlap in the native byte-at-a-time decoder.
    n=len(raw);best=[0]*(n+1);token=[None]*n;longest=[(0,0)]*n
    for i in range(n-2):
        lo,hi,off=3,min(130,n-i),0
        while lo<=hi:
            k=(lo+hi)//2
            p=raw.rfind(raw[i:i+k],0,i+k-1)
            if p>=0:off=i-p;lo=k+1
            else:hi=k-1
        if off:longest[i]=(hi,off)
    for i in range(n-1,-1,-1):
        # Stable tie break: longer single run first, literal on exact tie.
        lim=min(128,n-i);k=min(range(1,lim+1),key=lambda k:(1+k+best[i+k],-k))
        best[i]=1+k+best[i+k];token[i]=(k,0)
        length,off=longest[i]
        if length>=3:
            k=min(range(3,length+1),key=lambda k:(best[i+k],-k))
            cost=3+best[i+k]
            if cost<best[i]:best[i]=cost;token[i]=(k,off)
    out=bytearray();i=0
    while i<n:
        k,off=token[i]
        if off:out.append(128+k-3);out.extend(struct.pack('<H',off))
        else:out.append(k-1);out.extend(raw[i:i+k])
        i+=k
    assert len(out)==best[0]
    return bytes(out)
def unpack(buf,expected):
    p=0;out=bytearray()
    while p<len(buf):
        t=buf[p];p+=1
        if t<128:
            n=t+1
            if p+n>len(buf):raise ValueError('short literal')
            out.extend(buf[p:p+n]);p+=n
        else:
            if p+2>len(buf):raise ValueError('short offset')
            off=struct.unpack_from('<H',buf,p)[0];p+=2
            if not 0<off<=len(out):raise ValueError('invalid backreference')
            for _ in range((t&127)+3):out.append(out[-off])
        if len(out)>expected:raise ValueError('overflow')
    if len(out)!=expected:raise ValueError('truncated output')
    return bytes(out)
def atlas():
    b=[]
    for s in range(8):
        raw=terrain(s);assert len(raw)==9216
        b.extend(raw[i:i+3072] for i in range(0,9216,3072))
    for r in range(4):
        for m in range(2):
            for h in range(2):b.append(b''.join(sprite(r,m,i) for i in range(h*4,h*4+4)))
    assert len(b)==40 and list(map(len,b))==[3072]*24+[1024]*16
    enc=bytearray();offset=[0]
    for raw in b:
        t=pack(raw);assert unpack(t,len(raw))==raw
        enc.extend(t);offset.append(len(enc))
    assert len(enc)<23500 and max(offset)<65536
    return NOTICE+array("atlas_data",enc)+array("atlas_offsets",offset,"uint16_t"),len(enc)
def write_headers(base):
    base.mkdir(parents=True,exist_ok=True)
    ag,n=atlas()
    (base/'atlas_packed.h').write_bytes(ag.encode('ascii'))
    (base/'ui_assets.h').write_bytes(ui().encode('ascii'))
    print(f"atlas: 40 blocks / 90112 decoded bytes / {n} packed bytes; UI: 8 weather icon pairs")
if __name__=='__main__': write_headers(ROOT/'firmware/STM32/User')
