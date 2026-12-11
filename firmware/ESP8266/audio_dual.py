# Audio bank streaming, per-block flow control and two independent sources.
import time,ustruct
class Stream:
    def __init__(self,ch):
        self.ch=ch;self.file=None;self.left=0;self.track=0;self.rate=0
        self.backing=bytearray(104);self.buffers=tuple(memoryview(self.backing)[:26*i] for i in range(1,5));self.pending=self.buffers[0];self.have=False;self.first=True;self.next=0
        self.queue=[];self.loop=False;self.failed=False;self.seq=0
    def close(self):
        if self.file:self.file.close()
        self.file=None;self.left=0;self.have=False;self.queue=[];self.track=0
    def open(self,n,first=True):
        if not 1<=n<=164:raise ValueError('audio slot')
        with open('audio.idx','rb') as f:
            f.seek((n-1)*12);b=f.read(12)
        if len(b)!=12:raise ValueError('truncated audio index')
        off,length,rate,_=ustruct.unpack('<IIHH',b)
        if off%26 or not length or length%26 or rate not in (4000,6000):raise ValueError('audio index')
        if self.file:self.file.close()
        self.file=open('audio.bin','rb');self.file.seek(off)
        self.left=length;self.track=n;self.rate=rate;self.have=False;self.first=first
        self.next=time.ticks_us()
    def play(self,ids,loop=False):
        if not ids:raise ValueError('empty track list')
        self.close();self.loop=loop;self.queue=list(ids[1:]);self.failed=False
        self.open(ids[0])
    def feed(self,engine):
        if not self.file or time.ticks_diff(time.ticks_us(),self.next)<0:return
        if not self.have:
            n=min(4,self.left//26)
            self.pending=self.buffers[n-1]
            if self.file.readinto(self.pending)!=26*n:raise OSError('audio bank truncated')
            self.have=True
        n=len(self.pending)//26
        last=self.left==26*n and not self.queue and not self.loop
        flags=(self.rate==6000)|(2 if self.first else 0)|(4 if last else 0)|(self.seq<<3)
        ok,free=engine.batch(self.ch+6,flags,self.pending,n)
        if ok:
            self.have=False;self.first=False;self.left-=26*n;self.seq=(self.seq+1)&31
            if self.left==0:
                if self.queue:self.open(self.queue.pop(0),False)
                elif self.loop:self.open(self.track,False)
                else:self.close()
        # Reserve a full next batch; no full-queue retry storm.
        need=188 if ok else n*47
        wait=max(1000,(need-free+23)*1000000//max(1,self.rate)) if free<need else 0
        if not ok and not free:wait=max(wait,5000)
        self.next=time.ticks_add(time.ticks_us(),wait)
class Audio:
    def __init__(self,spi,cs,crc):
        self.spi=spi;self.cs=cs;self.crc=crc
        self.buf=bytearray(32);self.buf[0]=0xa5;self.buf[1]=0x5a
        self.reply=bytearray(7);self.dummy=bytearray(7)
        self.batch_backing=bytearray(111);self.batch_buffers=tuple(memoryview(self.batch_backing)[:7+26*i] for i in range(1,5));self.batch_ok=0;self.busy_replies=0
        self.music=Stream(0);self.voice=Stream(1);self._streams=(self.music,self.voice);self.last_req=None
        self.last_alert=0;self.last_focus=0;self.last_hour=None;self.last_day=None
        self.last_volume=None;self.mode=-1;self.track=-1;self.error=0;self.sent=0
        self.last_schedule=None;self.last_status=None
    def packet(self,kind,flags,data):
        b=self.buf;b[2]=kind;b[3]=flags
        b[4:30]=data
        c=self.crc(b,30);b[30]=c&255;b[31]=c>>8
        self.cs.value(0)
        try:
            time.sleep_us(40);self.spi.write(b);time.sleep_us(180)
            self.spi.write_readinto(self.dummy,self.reply)
        except OSError:
            self.error+=1;return False,0
        finally:self.cs.value(1)
        for i in range(3):
            if self.reply[i]==0xac and self.reply[i+4]==0xca:
                free=self.reply[i+2]+256*self.reply[i+3]
                if free<=5969 and self.reply[i+1]>>1==flags>>3:
                    ok=self.reply[i+1]&1;self.sent+=ok;return ok,free
        self.error+=1
        return False,0
    def batch(self,kind,flags,data,n):
        b=self.batch_buffers[n-1]
        b[0]=0xa5;b[1]=0x5a;b[2]=kind;b[3]=flags;b[4]=n
        b[5:5+26*n]=data
        tail=len(b)-2;c=self.crc(b,tail);b[tail]=c&255;b[tail+1]=c>>8
        self.cs.value(0)
        try:
            time.sleep_us(40);self.spi.write(b);time.sleep_us(220)
            self.spi.write_readinto(self.dummy,self.reply)
        except OSError:
            self.error+=1;return False,0
        finally:self.cs.value(1)
        for i in range(3):
            if self.reply[i]==0xac and self.reply[i+4]==0xca:
                free=self.reply[i+2]+256*self.reply[i+3]
                if free<=5969 and self.reply[i+1]>>1==flags>>3:
                    ok=self.reply[i+1]&1
                    if ok:self.sent+=n;self.batch_ok+=1
                    else:self.busy_replies+=1
                    return ok,free
        self.error+=1
        return False,0
    def control(self,mask,music,voice):
        b=bytearray(26);b[0]=mask;b[1]=music;b[2]=voice
        return self.packet(5,0,b)[0]
    def stop(self):
        self.music.close();self.voice.close()
        try:self.control(3,0,0)
        except (OSError,MemoryError):self.error+=1
        self.mode=-1;self.track=-1;self.last_volume=None
    def busy(self):return self.music.file is not None or self.voice.file is not None
    def start_voice(self,ids):
        if ids:self.voice.play(ids)
    def feed(self):
        # A damaged flash bank entry in one channel must not mute its peer.
        # A transport fault returns a retryable ACK miss in batch(), leaving bytes pending.
        for stream in self._streams:
            try:stream.feed(self)
            except (OSError,ValueError,MemoryError):
                self.error+=1;stream.close()
                try:self.control(1<<stream.ch,0,0)
                except (OSError,MemoryError):self.error+=1
    def status(self,b,st):
        if not b:return
        mode=b[40]&3;track=b[42];volume=b[43];alert_vol=b[45]
        if mode>2 or track>=6 or volume>100 or not 25<=alert_vol<=100:return
        mute=bool(b[4]&128);focus=bool(b[4]&4);alarm=bool(b[4]&32);done=bool(b[4]&8)
        if self.last_req is None:self.last_req=b[41]
        request=b[41]!=self.last_req;self.last_req=b[41]
        if mute:
            if self.busy():self.stop()
            self.last_alert=alarm;self.last_focus=done
            return
        hour=b[7] if b[4]&1 else -1
        minute=b[6];second=b[5]
        quiet=(b[40]&16) and (hour<7 or hour>=23)
        target=mode==2 or (mode==1 and not quiet and hour>=0) or (focus and bool(b[40]&32))
        if focus and not (b[40]&32) and mode!=2:target=False
        gain=(volume,alert_vol)
        if gain!=self.last_volume:
            if self.control(0,volume,alert_vol):self.last_volume=gain
        # Allow the STM32 journal to commit once buffered audio drains.
        # Finish a spoken announcement; pause music while the save is pending.
        if b[23]&2 and not self.voice.file and not alarm and not done:
            if self.music.file:
                self.music.close();self.control(1,volume,alert_vol)
            self.mode=-1;self.track=-1
            return
        if target and volume:
            if mode!=self.mode or track!=self.track or not self.music.file:
                n=track+1
                order=(b[40]>>6)&3
                if mode==self.mode and track==self.track and self.music.track==0 and order:
                    n=1+(self.last_song%6) if order==1 else 1+(time.ticks_ms()%6)
                self.music.play([n],order==0);self.last_song=n
        elif self.music.file:
            self.music.close();self.control(1,volume,alert_vol)
        self.mode=mode;self.track=track
        if alarm and not self.last_alert:
            tone=(b[44]>>2)&7
            self.start_voice([8 if tone<=1 else tone-1])
        elif done and not self.last_focus:
            tone=(b[44]>>5)&7
            self.start_voice([9 if tone<=1 else tone-1])
        elif request:
            kind=b[44]&3
            if kind==1:self.forecast(st)
            elif kind==2:self.start_voice([7])
        self.last_alert=alarm;self.last_focus=done
        if b[4]&1 and second<12 and minute in (0,30):
            stamp=(b[10],b[9],b[8],hour,minute)
            if stamp!=self.last_schedule:
                self.last_schedule=stamp
                if not self.voice.file and not quiet:
                    if hour==19 and minute==0 and b[40]&4:self.start_voice([7])
                    elif hour==19 and minute==30 and b[40]&8:self.forecast(st)
                    elif minute==0 and mode:self.start_voice([10,60+hour,18])
    def forecast(self,st):
        try:
            import voice_dual,sys
            ids=voice_dual.plan_ids(st)
            self.start_voice(ids)
            del voice_dual
            if 'voice_dual' in sys.modules:del sys.modules['voice_dual']
        except (OSError,ValueError,KeyError,MemoryError):
            self.error+=1
