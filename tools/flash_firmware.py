"""Explicit, checksum-verified provisioning. Default is an offline dry run."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from build_firmware import inspect_hex
ROOT=Path(__file__).resolve().parents[1]
# Two alternating records. The other slot remains bootable if a write is interrupted.
LOADER=b'''import os, sys
def _slot(i):
    try:
        with open('/skydesk.sel'+str(i),'r') as f: s=f.read(32)
        p=s.strip().split(':')
        if len(p)!=2 or p[0]!=p[1]: return -1
        n=int(p[0])
        if n<0 or n%2!=i: return -1
        return n
    except (ValueError,OSError): return -1
n=max(_slot(0),_slot(1))
if n>=0:
    folder='/skydesk'+str(n%2)
    os.chdir(folder)
    sys.path.insert(0,folder)
    import dual_bridge_v6
'''
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(folder):
    files={}
    for line in (folder/'SHA256SUMS').read_text('ascii').splitlines():
        m=re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_.-]+)',line)
        if not m or m[2] in files or m[2] in ('.','..'):raise ValueError('invalid manifest')
        p=folder/m[2]
        if digest(p)!=m[1]:raise ValueError('bad payload checksum: '+m[2])
        files[m[2]]=p
    if not files:raise ValueError('empty manifest')
    return files

def provision_esp(a,files):
    if not a.port: raise ValueError('--port required: choose the ESP8266 serial port explicitly')
    if not a.rollback and not (a.config and a.config.is_file()):raise ValueError('--config PRIVATE_CONFIG required')
    required={'main.py','audio.idx','audio.bin','dashboard.html','dual_bridge_v6.mpy','fastcrc.mpy',
              'audio_dual.mpy','weather.mpy','weather_codes.mpy','weather_validate.mpy','dashboard.mpy',
              'dash_views.mpy','voice_dual.mpy','relay_client.mpy'}
    if not required<=set(files):raise ValueError('incomplete ESP application')
    if not a.apply:print('Dry run: checksums verified. No port opened.');return
    cli=shutil.which('mpremote')
    if not cli:raise ValueError('install mpremote first')
    def mp(*ops):return subprocess.check_output([cli,'connect',a.port,'resume',*ops],text=True,errors='replace')
    def remote(code):return mp('exec',code).strip()
    def rh(path):
        return remote("import ubinascii,uhashlib; f=open("+repr(path)+",'rb'); h=uhashlib.sha256(); exec('while True:\\n b=f.read(512)\\n if not b:break\\n h.update(b)'); f.close(); print(ubinascii.hexlify(h.digest()).decode())")
    v=remote("import sys;print(sys.platform,sys.implementation.version[0],sys.implementation.version[1])")
    if v!="esp8266 1 20":raise ValueError('wrong MicroPython platform/version; expected ESP8266 1.20')
    roots=json.loads(remote("import os,ujson;print(ujson.dumps(os.listdir('/')))"))
    managed='main.py' in roots
    if managed and rh('/main.py')!=hashlib.sha256(LOADER).hexdigest():
        raise ValueError('existing unmanaged main.py preserved; use a spare board or back up and prepare a fresh filesystem')
    gens=[]
    for s in (0,1):
        name='skydesk.sel'+str(s)
        if name not in roots:continue
        txt=remote("print(open('/"+name+"').read(32).strip())")
        m=re.fullmatch(r'(\d{1,9}):\1',txt)
        if m and int(m[1])%2==s:gens.append(int(m[1]))
    if gens and not managed:raise ValueError('inconsistent root boot state; inspect via REPL')
    if not gens and any('skydesk'+str(i) in roots for i in (0,1)):raise ValueError('pre-existing staging directory: inspect before retry; no files removed')
    n=max(gens,default=-1)+1
    if n>999999999:raise ValueError('generation counter exceeded')
    slot=n%2
    path='/skydesk'+str(slot)
    if a.rollback:
        if len(gens)!=2 or max(gens)-min(gens)!=1:raise ValueError('no previous managed slot')
        if not remote("import os;print('dual_bridge_v6.mpy' in os.listdir("+repr(path)+"))")=="True":raise ValueError('previous slot missing')
    else:
        target={k:files[k] for k in sorted(required-{'main.py'})}
        target['config.py']=a.config.resolve()
        if a.relay_config:target['relay_config.py']=a.relay_config.resolve()
        if path[1:] in roots:
            entries=json.loads(remote("import os,ujson;print(ujson.dumps(os.listdir("+repr(path)+")))"))
            known=required|{'config.py','relay_config.py'}
            if not set(entries)<=known:raise ValueError('inactive slot contains unmanaged files; refusing to modify it')
            # Invalidate stale fallback record before staging, without touching active slot.
            sel='/skydesk.sel'+str(slot)
            if sel[1:] in roots:remote('import os;os.remove('+repr(sel)+')')
            for name in entries:remote('import os;os.remove('+repr(path+'/'+name)+')')
        else:remote('import os;os.mkdir('+repr(path)+')')
        available=int(remote("import os; s=os.statvfs('/'); print(s[0]*s[3])"))
        if sum(p.stat().st_size for p in target.values())+32768>available:raise ValueError('inactive slot capacity insufficient; active slot unchanged')
        for name,p in sorted(target.items()):
            dest=path+'/'+name
            mp('fs','cp',str(p),':'+dest)
            if rh(dest)!=digest(p):raise ValueError('readback failed for '+name)
    if not managed:
        # Fresh installation has no previous main.py to overwrite.
        with tempfile.TemporaryDirectory() as td:
            loader=Path(td)/'main.py';loader.write_bytes(LOADER)
            mp('fs','cp',str(loader),':/skydesk_boot.new')
            if rh('/skydesk_boot.new')!=digest(loader):raise ValueError('loader readback failed')
            remote("import os;os.rename('/skydesk_boot.new','/main.py')")
    marker=(str(n)+':'+str(n)+'\n')
    remote("f=open('/skydesk.sel"+str(slot)+"','w');f.write("+repr(marker)+");f.close()")
    if remote("print(open('/skydesk.sel"+str(slot)+"').read().strip())")!=marker.strip():raise ValueError('boot selector readback failed')
    print('Verified and selected slot',slot,'generation',n,'; power-cycle the board to start it.')
def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='target',required=True)
    se=sp.add_parser('esp8266');se.add_argument('--port',required=True);se.add_argument('--config',type=Path)
    se.add_argument('--relay-config',type=Path);se.add_argument('--rollback',action='store_true')
    ss=sp.add_parser('stm32');ss.add_argument('--probe',required=True,help='Select your probe serial; not saved')
    ss.add_argument('--programmer',default=shutil.which('STM32_Programmer_CLI'))
    for q in (se,ss):q.add_argument('--build',type=Path,default=ROOT/'build/v1.1.0');q.add_argument('--apply',action='store_true')
    a=p.parse_args()
    files=manifest(a.build/a.target)
    if a.target=='esp8266':provision_esp(a,files);return
    h=files['SkyDesk.hex'];info=inspect_hex(h)
    if not a.apply: print('Dry run:',info,'; no probe opened.');return
    if not a.programmer:raise ValueError('provide --programmer for STM32CubeProgrammer CLI')
    if not re.fullmatch('[A-Za-z0-9_-]+',a.probe):raise ValueError('invalid probe selector')
    conn=[a.programmer,'-c','port=SWD','sn='+a.probe]
    probe=subprocess.check_output(conn,text=True,errors='replace')
    if not re.search(r'Device ID\s*:\s*0x0*410\b',probe,re.I):raise ValueError('not STM32F1 medium-density device 0x410')
    subprocess.run(conn+['-w',str(h),'-v','-rst'],check=True) # Erase touched pages only.
if __name__=='__main__':main()
