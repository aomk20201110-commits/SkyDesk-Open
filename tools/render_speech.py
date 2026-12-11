"""Optional authoring step, never needed to build or flash. Uses native cmn
formant synthesis (no recordings, voice cloning, MBROLA, web or keys).
Install espeakng-loader==0.2.4 separately; the library is not redistributed.
"""
import ctypes as C, json, math, struct, sys, wave
from array import array
from functools import lru_cache
from pathlib import Path
import espeakng_loader as engine
ROOT=Path(__file__).resolve().parents[1]
TEXT={7:"夜幕降临，晴时为你报时。",10:"现在是",11:"你好，晴时准备好了。",12:"天气已更新。",13:"晴时天气。",14:"为你播报天气。",15:"当前城市",16:"市。",17:"现在，",18:"点。",19:"分。",20:"温度",21:"零下",22:"度。",23:"展望",24:"月",25:"日。",26:"最低",27:"最高",28:"天气情况未知。",29:"城市暂不可用。",30:"暂无预报。",31:"播报完毕。",160:"今天是",161:"今天，",162:"明天，",163:"后天，",164:"到"}
TEXT.update(dict(enumerate("南京 北京 上海 杭州 苏州 广州 深圳".split(),32)))
TEXT.update(dict(enumerate("晴 多云 阴 小雨 中雨 大雨 暴雨 雷阵雨 阵雨 小雪 中雪 大雪 暴雪 雨夹雪 雾 霾 沙尘 晴转多云 多云转晴 阴转小雨 小雨转阴".split(),39)))
def number(i):
    chars="零一二三四五六七八九"
    if i<10:return chars[i]
    return (chars[i//10] if i>=20 else '')+'十'+(chars[i%10] if i%10 else '')
TEXT.update((60+i,number(i)) for i in range(100))
def run():
    lib=engine.load_library()
    sr=lib.espeak_Initialize(2,80,str(Path(engine.get_data_path()).parent).encode(),32768)
    if sr!=22050 or lib.espeak_SetVoiceByName(b'cmn')!=0:raise RuntimeError("Need the native cmn voice at 22050 Hz")
    lib.espeak_SetParameter(1,148,0)
    chunks=[]
    CB=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.c_void_p)
    @CB
    def cb(ptr,n,events):
        if ptr and n:chunks.append(C.string_at(ptr,n*2))
        return 0
    lib.espeak_SetSynthCallback(cb)
    lib.espeak_Synth.argtypes=[C.c_char_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.c_void_p,C.c_void_p]
    @lru_cache(None)
    def coeff(rem):
        frac=rem/6000;vals=[]
        for k in range(-15,16):
            f=.12;d=k-frac
            sinc=2*f if abs(d)<1.e-12 else math.sin(2*math.pi*f*d)/(math.pi*d)
            vals.append(sinc*(.54+.46*math.cos(math.pi*k/16)))
        s=sum(vals);return [round(v/s*32768) for v in vals]
    source=ROOT/'assets/source'; source.mkdir(parents=True,exist_ok=True)
    rows=[]; pcm=bytearray()
    for ix,phrase in sorted(TEXT.items()):
        chunks.clear();t=phrase.encode('utf8')
        if lib.espeak_Synth(t,len(t)+1,0,1,0,1,None,None):raise RuntimeError("voice failure")
        lib.espeak_Synchronize()
        samples=array('h');samples.frombytes(b''.join(chunks))
        active=[i for i,v in enumerate(samples) if abs(v)>80]
        if not active:raise ValueError(f"empty speech for {ix}")
        samples=samples[max(0,active[0]-350):active[-1]+1200]
        output=array('h')
        for n in range(len(samples)*6000//sr):
            p,rem=divmod(n*sr,6000)
            v=sum(w*samples[p+j] for j,w in enumerate(coeff(rem),-15) if 0<=p+j<len(samples))
            output.append(max(-32768,min(32767,v//32768)))
        gain=max(abs(v) for v in output)
        output=array('h',(int(v*15500/gain) for v in output))
        rows.append([ix,phrase,len(pcm)//2,len(output)])
        if sys.byteorder!='little':output.byteswap()
        pcm.extend(output.tobytes())
    with wave.open(str(source/'speech.wav'),'wb') as w:
        w.setparams((1,2,6000,0,'NONE','not compressed'));w.writeframes(pcm)
    (source/'speech-slices.json').write_bytes((json.dumps(rows,ensure_ascii=False,indent=1)+'\n').encode())
    lib.espeak_Terminate()
    print(f"Mandarin: {len(rows)} indexed prompts; {len(pcm)//2} samples at 6000 Hz")
if __name__=="__main__":run()
