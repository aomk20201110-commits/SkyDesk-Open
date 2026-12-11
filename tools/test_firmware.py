"""Host regression tests. All buses, timers, sockets and storage faults are simulated."""
import ast, contextlib, hashlib, importlib.util, io, json, os, struct, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
from build_firmware import inspect_hex, FLASH, SETTINGS
from flash_firmware import LOADER, manifest
ROOT=Path(__file__).resolve().parents[1]; SRC=ROOT/'firmware/ESP8266';sys.path.insert(0,str(SRC))
import dashboard, weather, weather_validate
def functions(name,*names,ns=None):
    tree=ast.parse((SRC/name).read_text('utf8'))
    tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    for n in tree.body:
        n.decorator_list=[];n.returns=None
        for arg in n.args.args:arg.annotation=None
    env={} if ns is None else ns
    exec(compile(tree,name,'exec'),env)
    return env
crc=functions('fastcrc.py','crc16')['crc16']
class Clock:
    ticks_us=staticmethod(lambda:100)
    ticks_ms=staticmethod(lambda:200)
    ticks_diff=staticmethod(lambda a,b:a-b)
    ticks_add=staticmethod(lambda a,b:a+b)
    sleep_us=staticmethod(lambda n:None)
    sleep_ms=staticmethod(lambda n:None)
class Pin:
    def __init__(self):self.values=[]
    def value(self,n):self.values.append(n)
def audio():
    with patch.dict(sys.modules,{'ustruct':struct}):
        spec=importlib.util.spec_from_file_location('_audio',SRC/'audio_dual.py')
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.time=Clock
    return m
def ihex(off,kind,data):
    b=bytes([len(data)])+off.to_bytes(2,'big')+bytes([kind])+data
    return ':'+(b+bytes([-sum(b)&255])).hex().upper()
class Protocol(unittest.TestCase):
    def test_crc_vector(self):
        self.assertEqual(crc(b'123456789',9),0x4b37)
    def test_ack_sequence_crc_and_deassert(self):
        class Spi:
            def write(self,b):self.tx=bytes(b)
            def write_readinto(self,_,b):
                b[:]=bytes([0,0xac,7,0,2,0xca,0])
        bus=Spi();pin=Pin();e=audio().Audio(bus,pin,crc)
        self.assertEqual(e.batch(6,0x18,bytes(52),2),(1,512))
        self.assertEqual(crc(bus.tx,len(bus.tx)-2),int.from_bytes(bus.tx[-2:],'little'))
        self.assertEqual(pin.values,[0,1]);self.assertEqual(e.sent,2)
        self.assertEqual(e.batch(6,0x20,bytes(52),2),(False,0))
        self.assertEqual(e.sent,2)
    def test_transport_error_releases_cs(self):
        class Spi:
            def write(self,p):raise OSError('bus')
        pin=Pin();ns=dict(telemetry=None,telemetry_at=None,tx_errors=0,last_exchange=None,
            city_idx=0,now_data=None,daily_data=None,weather_at=None,last_weather=None,cs=pin,
            time=Clock,spi=Spi(),crc16=crc)
        f=functions('main.py','exchange',ns=ns)['exchange']
        self.assertFalse(f(bytearray(32)));self.assertEqual(pin.values,[0,1]);self.assertEqual(ns['tx_errors'],1)
class Audio(unittest.TestCase):
    def test_corrupt_and_empty_index(self):
        s=audio().Stream(0)
        with self.assertRaises(ValueError): s.play([])
        for i in (0,165):
            with self.assertRaises(ValueError):s.open(i)
        with patch('builtins.open',return_value=io.BytesIO(b'bad')):
            with self.assertRaisesRegex(ValueError,'truncated'):s.open(1)
    def test_backpressure_same_payload_once(self):
        stream=audio().Stream(0);stream.file=io.BytesIO(b'x'*26);stream.left=26;stream.rate=4000
        seen=[]
        class E:
            def batch(self,ch,flags,data,n):
                seen.append((ch,flags,bytes(data),n));return len(seen)==2,400
        e=E();stream.feed(e);self.assertEqual(stream.left,26);self.assertEqual(stream.seq,0)
        stream.feed(e);self.assertEqual(seen[0],seen[1]);self.assertEqual(stream.seq,1);self.assertIsNone(stream.file)
    def test_truncated_bank_closes_streams(self):
        class Bus:
            def write(self,_):raise OSError('link unavailable')
        e=audio().Audio(Bus(),Pin(),crc);e.music.file=io.BytesIO(b'x');e.music.left=26;e.music.rate=4000
        e.feed();self.assertEqual(e.error,2);self.assertFalse(e.busy())
class Dashboard(unittest.TestCase):
    def test_listener_reconnect_without_optional_module(self):
        class Sock:
            def __init__(self):self.closed=False
            def setblocking(self,b):pass
            def bind(self,addr):pass
            def listen(self,n):pass
            def accept(self):raise BlockingIOError(dashboard.errno.EAGAIN,'pending')
            def close(self):self.closed=True
        wlan=types.SimpleNamespace(ifconfig=lambda:('.'.join(map(str,(10,0,0,2))),'.'.join(map(str,(255,255,255,0)))))
        d=dashboard.Dashboard(Clock);a=Sock();b=Sock()
        with patch.object(dashboard.socket,'socket',side_effect=[a,b]),contextlib.redirect_stdout(io.StringIO()):
            d.step(wlan,True,{},0);self.assertIs(d.listener,a)
            d.step(wlan,False,{},10);self.assertTrue(a.closed)
            d.step(wlan,True,{},20);self.assertIs(d.listener,b);d.close()
        self.assertTrue(b.closed)
    def test_public_page_and_bad_routes(self):
        with patch.object(dashboard,'PAGE_FILE',str(SRC/'dashboard.html')):
            self.assertIn(b'200 OK',dashboard.response(b'GET / HTTP/1.0\r\n',{})[0])
        for req,code in [(b'POST / HTTP/1.1',405),(b'GET /bad HTTP/1.1',404),(b'GET',400)]:
            self.assertIn(str(code).encode(),dashboard.response(req,{})[0])
    def test_weather_boundaries(self):
        with self.assertRaises(ValueError):weather.headers(io.BytesIO(b'HTTP/1.1 200 OK\r\nContent-Length: 4097\r\n\r\n'))
        with self.assertRaises(OSError):weather.body(io.BytesIO(b'x'),3,False)
        self.assertEqual(weather.body(io.BytesIO(b'3\r\nabc\r\n0\r\n\r\n'),None,True),b'abc')
        with self.assertRaises(ValueError):weather.verify_city({'results':[{'location':{'name':'other','country':'CN'}}]},'expected')
class Boot(unittest.TestCase):
    def test_partial_record_falls_back(self):
        tree=ast.parse(LOADER);tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef)]
        env={}
        exec(compile(tree,'boot','exec'),env)
        for records,expected in [(['0:0','1:1'],1),(['2:','1:1'],1),(['2:2','3:'],2),(['7:7','1:1'],1)]:
            env['open']=lambda n,m:io.StringIO(records[int(n[-1])])
            self.assertEqual(max(env['_slot'](0),env['_slot'](1)),expected)
    def test_manifest_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=p/'test.bin';f.write_bytes(b'ok')
            (p/'SHA256SUMS').write_text(hashlib.sha256(b'ok').hexdigest()+'  test.bin\n')
            manifest(p);f.write_bytes(b'no')
            with self.assertRaises(ValueError):manifest(p)
    def test_hex_journal_and_eof(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'app.hex'
            ext=ihex(0,4,b'\x08\x00');end=ihex(0,1,b'')
            head=ihex(0,0,struct.pack('<II',0x20005000,FLASH+9)+b'\x00\xbf')
            def write(*rows):p.write_text('\n'.join(rows)+'\n')
            write(ext,head,end);self.assertEqual(inspect_hex(p)['programmed_bytes'],10)
            for rows in [(ext,head,ihex(SETTINGS-FLASH,0,b'x'),end),(ext,head,head,end),(ext,head),(ext,head,end,head)]:
                write(*rows)
                with self.assertRaises(ValueError):inspect_hex(p)
class Reliability(unittest.TestCase):
    def test_weather_global_and_chunked_reads_are_bounded(self):
        class Stream(io.BytesIO):
            def read(self,n):
                self.largest=max(getattr(self,'largest',0),n);return super().read(n)
        data=b'z'*4096
        for obj,n,chunked in [(Stream(data),4096,False),(Stream(b'1000\r\n'+data+b'\r\n0\r\n\r\n'),None,True),(Stream(data),None,False)]:
            self.assertEqual(weather.body(obj,n,chunked),data)
            self.assertLessEqual(obj.largest,256)
        with self.assertRaises(OSError):weather.body(Stream(b'1000\r\n'+data[:-1]),None,True)
        with self.assertRaises(ValueError):weather.body(Stream(data+b'!'),None,False)
    def test_dashboard_poll_budget_roam_and_immediate_disconnect(self):
        def addr(last):return '.'.join(map(str,(10,0,0,last)))
        MASK='.'.join(map(str,(255,255,255,0)))
        class Wlan:
            n=0;address=addr(1)
            def ifconfig(self):self.n+=1;return self.address,MASK
        class Listener:
            def setblocking(self,_):pass
            def bind(self,info):self.bound=info
            def listen(self,_):pass
            def accept(self):raise BlockingIOError(dashboard.errno.EAGAIN,'pending')
            def close(self):self.closed=True
        w=Wlan();d=dashboard.Dashboard(Clock);a,b,c=Listener(),Listener(),Listener()
        with patch.object(dashboard.socket,'socket',side_effect=[a,b,c]),contextlib.redirect_stdout(io.StringIO()):
            for tick in range(0,10000,40):d.step(w,True,{},tick)
            self.assertEqual(w.n,10)
            w.address=addr(7);d.step(w,True,{},10000)
            self.assertTrue(a.closed);self.assertEqual(b.bound[0],w.address)
            d.step(w,False,{},10040);self.assertTrue(b.closed)
            d.step(w,True,{},10080);self.assertIs(d.listener,c);d.close()
    def test_spi_read_failure_keeps_batch_and_other_channel(self):
        class T(Clock):
            now=0
            @classmethod
            def ticks_us(cls):return cls.now
        class Bus:
            def __init__(self):self.sent=[];self.first=True
            def write(self,b):self.sent.append(bytes(b))
            def write_readinto(self,_,b):
                if self.first:self.first=False;raise OSError('transient')
                b[:]=bytes([0xac,1,47,0,0xca,0,0])
        m=audio();m.time=T;bus=Bus();pin=Pin();eng=m.Audio(bus,pin,crc)
        for j,s in enumerate((eng.music,eng.voice)):
            s.file=io.BytesIO(bytes([j])*26);s.left=26;s.rate=4000
        eng.feed()
        self.assertTrue(eng.music.have);self.assertEqual(eng.music.left,26)
        self.assertIsNone(eng.voice.file);self.assertEqual(eng.sent,1)
        T.now=100000;eng.feed()
        self.assertEqual(bus.sent[0],bus.sent[2]);self.assertEqual(eng.sent,2)
        self.assertEqual(pin.values,[0,1]*3);self.assertFalse(eng.busy())
    def test_truncated_channel_isolated(self):
        class Bus:
            def write(self,p):self.last=bytes(p)
            def write_readinto(self,_,p):p[:]=bytes([0xac,1|((self.last[3]>>3)<<1),0,4,0xca,0,0])
        bus=Bus();e=audio().Audio(bus,Pin(),crc)
        e.music.file=io.BytesIO(b'x');e.music.left=26;e.music.rate=4000
        e.voice.file=io.BytesIO(bytes(130));e.voice.left=130;e.voice.rate=6000
        e.feed();self.assertIsNone(e.music.file);self.assertIsNotNone(e.voice.file)
        self.assertEqual(e.voice.left,26);self.assertEqual(e.error,1)
        e.feed();self.assertFalse(e.busy());self.assertEqual(e.voice.seq,2)
    def test_uptime_latched_and_expired_values_never_revive(self):
        class WrapClock:
            period=1<<24
            @classmethod
            def ticks_diff(cls,a,b):return (a-b+cls.period//2)%cls.period-cls.period//2
        class Sound:
            def __init__(self):self.stops=0
            def stop(self):self.stops+=1
        w=WrapClock;stamp=w.period-3000
        ns=dict(time=w,boot_at=stamp,weather_at=stamp,now_data={'temp':'21'},daily_data=[1],telemetry=b'x',telemetry_at=stamp,audio=Sound())
        functions('main.py','expire_inputs','boot_age',ns=ns)
        self.assertEqual(ns['boot_age'](1000),4000)
        self.assertEqual(ns['boot_age'](2000),5000)
        self.assertEqual(ns['boot_age'](w.period//2+4000),5000)
        for age in [14999,15000,1799999,1800000,w.period//2+10,w.period+1000]:
            ns['expire_inputs']((stamp+age)%w.period)
            self.assertEqual(ns['telemetry'] is not None,age<15000)
            self.assertEqual(ns['now_data'] is not None,age<1800000)
        self.assertEqual(ns['audio'].stops,1)
    def test_forecast_dates_leap_century_and_midnight(self):
        import voice_dual
        self.assertEqual(voice_dual.forecast_dates('2028-02-28'),['2028-02-28','2028-02-29','2028-03-01'])
        self.assertEqual(voice_dual.forecast_dates('2100-02-28')[1],'2100-03-01')
        self.assertEqual(voice_dual.forecast_dates('2026-12-31')[1:],[ '2027-01-01','2027-01-02'])
        with self.assertRaises(ValueError):voice_dual.forecast_dates('2027-02-29')

class ServiceLoop(unittest.TestCase):
    def test_actual_bridge_with_audio_wifi_flap_sensor_and_lan(self):
        # Execute the unmodified firmware entry point; only hardware, time and upstream
        # services are substituted. Counts are scheduler observations, not timing claims.
        import builtins, calendar, time as real_time, dash_views
        class EndOfScenario(BaseException):pass
        class Timer:
            us=0
            @classmethod
            def ticks_ms(cls):
                cls.us+=1000
                if cls.us>=32000000:raise EndOfScenario()
                return cls.us//1000
            @classmethod
            def ticks_us(cls):cls.us+=50;return cls.us
            @classmethod
            def sleep_us(cls,n):cls.us+=n
            @classmethod
            def sleep_ms(cls,n):cls.us+=max(1,n)*1000
            ticks_add=staticmethod(lambda a,b:a+b)
            ticks_diff=staticmethod(lambda a,b:a-b)
            time=staticmethod(lambda:calendar.timegm((2026,1,1,12,0,0)))
            localtime=staticmethod(real_time.gmtime)
        counters={'dht':0,'bad_read':0,'music':0,'voice':0,'after':0,'spi_status':0,'wx':0}
        prefix=lambda last:'.'.join(map(str,(10,0,0,last)))
        class Wlan:
            def active(self,_):pass
            def connect(self,*_):pass
            def isconnected(self):return not 12500000<=Timer.us<18700000
            def ifconfig(self):return prefix(7),'.'.join(map(str,(255,255,255,0)))
        class ChipPin:
            OUT=1
            def __init__(self,*_,**kw):pass
            def value(self,n):pass
        class Sensor:
            def __init__(self,*_):pass
            def measure(self):counters['dht']+=1
            def temperature(self):return 21
            def humidity(self):return 52
        class Bus:
            def __init__(self,*_,**kw):pass
            def write(self,p):self.p=bytes(p)
            def write_readinto(self,_,out):
                if len(out)==51:
                    b=bytearray(48);b[:4]=bytes((0xc3,0x3c,2,0))
                    b[4]=1;b[5:11]=bytes((32,41,12,1,1,26));b[40]=2
                    b[41]=int(Timer.us>=7500000);b[43]=50;b[44]=2;b[45]=50
                    x=crc(b,46);b[46:48]=bytes((x&255,x>>8));out[:]=b+bytes(3)
                    counters['spi_status']+=1
                else:
                    typ=self.p[2]
                    if typ==6 and Timer.us>=9000000 and not counters['bad_read']:
                        counters['bad_read']=1;raise OSError('injected SPI read')
                    if typ in (6,7):
                        counters['music' if typ==6 else 'voice']+=1
                        if Timer.us>19000000:counters['after']+=1
                    out[:]=bytes((0xac,1|((self.p[3]>>3)<<1),47,0,0xca,0,0))
        sockets=[];served=[]
        class Client:
            def __init__(self):self.data=bytearray()
            def setblocking(self,_):pass
            def recv(self,_):return b'GET /api/status HTTP/1.0\r\n\r\n'
            def send(self,chunk):self.data.extend(chunk);return len(chunk)
            def close(self):served.append(bytes(self.data))
        class Listener:
            def __init__(self):self.used=False;sockets.append(self)
            def setblocking(self,_):pass
            def bind(self,_):pass
            def listen(self,_):pass
            def close(self):pass
            def accept(self):
                if not self.used:
                    self.used=True;return Client(),(prefix(2),1234)
                raise BlockingIOError(dashboard.errno.EAGAIN,'pending')
        bank=bytes(26*32)
        index=b''.join(struct.pack('<IIHH',0,len(bank),4000 if n<7 else 6000,0) for n in range(1,165))
        m=audio();m.time=Timer
        m.open=lambda name,_:io.BytesIO(index if name=='audio.idx' else bank)
        def now(*_):
            counters['wx']+=1
            return dict(temp='22',text='clear',weather_date='2026-01-01',weather_time='12:00')
        ns=types.SimpleNamespace
        mocks={'machine':ns(Pin=ChipPin,SoftSPI=Bus,freq=lambda _:None),
               'config':ns(DHT_PIN=5,UTC_OFFSET=0,API_KEY='',WIFI_SSID='',WIFI_PASSWORD=''),
               'time':Timer,'gc':ns(collect=lambda:None,mem_free=lambda:0),
               'network':ns(STA_IF=1,WLAN=lambda _:Wlan()),'dht':ns(DHT11=Sensor),
               'fastcrc':ns(crc16=crc),'ntptime':ns(settime=lambda:None),'sys':ns(modules={}),
               'weather':ns(fetch_now_city=now,fetch_daily_city=lambda *_:[]),
               'relay_client':ns(enabled=lambda:False),'audio_dual':m,'dashboard':dashboard}
        def load(name,*args,**kwargs):
            if name in mocks:return mocks[name]
            return builtins.__import__(name,*args,**kwargs)
        env={'__builtins__':dict(vars(builtins),__import__=load),'__name__':'bridge_under_test'}
        with patch.object(dash_views,'time',Timer),patch.object(dashboard.socket,'socket',Listener),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(EndOfScenario):
                exec(compile((SRC/'main.py').read_bytes(),'bridge','exec'),env)
        self.assertEqual(counters['bad_read'],1);self.assertEqual(counters['wx'],1)
        self.assertGreater(counters['music'],5);self.assertGreater(counters['voice'],0)
        self.assertGreater(counters['after'],0);self.assertGreater(counters['dht'],5)
        self.assertGreater(counters['spi_status'],12);self.assertEqual(len(sockets),2)
        self.assertEqual(len(served),2)
        self.assertTrue(all(b'HTTP/1.0 200 OK' in b for b in served))

def compare_esp_baseline(zip_path):
    """Compare actual archived/current methods with identical host I/O, not board timing."""
    import zipfile
    from unittest.mock import Mock
    def assay(source):
        def mod(name):
            m=types.ModuleType('bench_'+name)
            with patch.dict(sys.modules,{'ustruct':struct}):
                exec(compile(source(name),name,'exec'),m.__dict__)
            return m
        dash=mod('dashboard.py');wx=mod('weather.py');snd=mod('audio_dual.py');snd.time=Clock
        sock=Mock();sock.accept.side_effect=BlockingIOError(dashboard.errno.EAGAIN,'idle')
        wlan=Mock();wlan.ifconfig.return_value=('.'.join(map(str,(10,0,0,1))),'.'.join(map(str,(255,255,255,0))))
        with patch.object(dash.socket,'socket',return_value=sock),contextlib.redirect_stdout(io.StringIO()):
            d=dash.Dashboard(Clock)
            for tick in range(0,10000,40):d.step(wlan,True,{},tick)
            d.close()
        class Stream(io.BytesIO):
            peak=0
            def read(self,n):self.peak=max(self.peak,n);return super().read(n)
        stream=Stream(b'1000\r\n'+b'x'*4096+b'\r\n0\r\n\r\n')
        assert wx.body(stream,None,True)==b'x'*4096
        class Bus:
            first=True
            def write(self,p):pass
            def write_readinto(self,_,p):
                if self.first:self.first=False;raise OSError('transient')
                p[:]=bytes([0xac,1,0,4,0xca,0,0])
        e=snd.Audio(Bus(),Pin(),crc)
        for s in (e.music,e.voice):
            s.file=io.BytesIO(bytes(130));s.left=130;s.rate=4000
        e.feed()
        return {'wifi_address_queries_250_idle_polls':wlan.ifconfig.call_count,
                'max_stream_read_bytes_4096B_chunk':stream.peak,
                'channels_remaining_after_one_SPI_read_error':sum(s.file is not None for s in (e.music,e.voice))}
    with zipfile.ZipFile(zip_path) as z:
        old=assay(lambda n:z.read('SkyDesk/firmware/ESP8266/'+n))
    new=assay(lambda n:(SRC/n).read_bytes())
    print(json.dumps({'archive_sha256':hashlib.sha256(Path(zip_path).read_bytes()).hexdigest(),
                      'before':old,'after':new},sort_keys=True,indent=2))
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--compare-esp-baseline':compare_esp_baseline(sys.argv[2])
    else:unittest.main(verbosity=2)

