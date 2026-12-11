# Read-only local dashboard. No external assets, credentials, writes, or remote commands.
import socket,errno,json
import os
PAGE_FILE='dashboard.html'
def integer(v,lo,hi):
    try:
        n=int(v)
        return n if lo<=n<=hi else None
    except (TypeError,ValueError):return None
def status(st):
    ind=st.get('indoor') or {}
    h=st.get('history'); f=st.get('focus'); a=st.get('alarm')
    history={'t':[],'h':[]}
    if h is not None:
        history={'t':[h.value(i) for i in range(h.count)],'h':[h.value(i,True) for i in range(h.count)]}
    valid=st.get('sensor_ok') is True
    return {'time':st.get('time','--:--'),'date':st.get('today','--'),
            'city':st.get('city',''),'outdoor':integer(st.get('temp'),-99,99),
            'weather':st.get('text',''),'weather_status':st.get('msg',''),
            'weather_stamp':(st.get('weather_date') or '')+' '+(st.get('weather_time') or ''),
            'forecast_status':st.get('forecast_msg',''),
            'forecast':[{'date':d.get('date',''),'text':d.get('text',''),'lo':d.get('lo','--'),'hi':d.get('hi','--')} for d in (st.get('daily') or [])[:3] if not st.get('today') or d.get('date','')>=st['today']],
            'screen_sleep':st.get('screen_sleep'),
            'sensor_ok':valid,'temperature':integer(ind.get('t'),-40,80) if valid else None,
            'humidity':integer(ind.get('h'),0,100) if valid else None,'lux':integer(st.get('lux'),0,100000),
            'focus':f.seconds() if f is not None else None,
            'focus_total':f.minutes*60 if f is not None else None,
            'alarm_time':('%02d:%02d'%(a.data['h'],a.data['m'])) if a is not None else None,
            'focus_mode':('完成' if f.finished else '计时' if f.running else '暂停/待机') if f is not None else '未启用',
            'alarm':('响铃' if a.ringing else '开启' if a.data['enabled'] else '关闭') if a is not None else '未启用',
            'alert':{0:'正常',1:'高温',2:'高湿',3:'温湿过高'}.get(st.get('env_alert',0),'未知'),
            'history':history}
def response(request,st):
    parts=request.split(b'\r\n',1)[0].split(b' ')
    code='200 OK'; mime='text/html; charset=utf-8'; body=None
    if len(parts)!=3 or parts[2] not in (b'HTTP/1.0',b'HTTP/1.1'):
        code='400 Bad Request';body=b'Bad Request'
    elif parts[0]!=b'GET': code='405 Method Not Allowed';body=b'GET only'
    elif parts[1]==b'/api/status':
        mime='application/json; charset=utf-8';body=json.dumps(status(st)).encode('utf-8')
    elif parts[1]!=b'/':code='404 Not Found';body=b'Not Found'
    if body is None:
        try: length=os.stat(PAGE_FILE)[6]
        except OSError: code='503 Service Unavailable';body=b'Page unavailable';length=len(body)
    else:length=len(body)
    head=('HTTP/1.0 '+code+'\r\nContent-Type: '+mime+'\r\nContent-Length: '+str(length)+'\r\nCache-Control: no-store\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n\r\n').encode()
    return head,body
def ipv4(ip):
    p=[int(x) for x in ip.split('.')]
    if len(p)!=4 or any(x<0 or x>255 for x in p):raise ValueError('IPv4')
    return (p[0]<<24)|(p[1]<<16)|(p[2]<<8)|p[3]
def private(ip):
    n=ipv4(ip)
    return n>>24==10 or n>>20==0xac1 or n>>16==0xc0a8
def wouldblock(e):
    return bool(e.args and e.args[0] in (errno.EAGAIN,getattr(errno,'EWOULDBLOCK',errno.EAGAIN),10035))
class Dashboard:
    # Exactly one connection; absolute deadline and bounded request/header.
    def __init__(self,tm,port=8080):
        self.tm,self.port=tm,port
        self.listener=self.client=None
        self.ip=self.mask=None
        self.retry=None
        self.addr_at=None
        self.request=b''
        self.chunks=()
        self.offset=0
        self.started=0
        self.page_file=None
        self.page_left=0
    def close_client(self):
        if self.client is not None:
            try:self.client.close()
            except OSError:pass
        if self.page_file is not None:
            try:self.page_file.close()
            except OSError:pass
        self.page_file=None;self.page_left=0
        self.client=None;self.request=b'';self.chunks=();self.offset=0
    def close(self):
        self.close_client()
        if self.listener is not None:
            try:self.listener.close()
            except OSError:pass
        self.listener=None;self.ip=self.mask=self.addr_at=None
    def step(self,wlan,connected,st,now):
        if not connected or wlan is None:
            if self.listener is not None or self.client is not None:self.close()
            self.retry=None;return
        try:
            if self.listener is None and self.retry is not None and 0<=self.tm.ticks_diff(now,self.retry)<5000:return
            # Poll the socket frequently, but refresh the interface address at most once a second.
            if self.addr_at is None or not 0<=self.tm.ticks_diff(now,self.addr_at)<1000:
                ip,mask=wlan.ifconfig()[:2]
                if not private(ip):self.close();self.retry=now;return
                if ip!=self.ip or mask!=self.mask:self.close()
                self.addr_at=now
            else:ip,mask=self.ip,self.mask
            if self.listener is None:
                self.retry=now
                s=socket.socket()
                self.listener=s
                s.setblocking(False);s.bind((ip,self.port));s.listen(1)
                self.ip,self.mask=ip,mask
                self.retry=None
                print('SkyDesk LAN dashboard ready')
            if self.client is None:
                try:c,addr=self.listener.accept()
                except OSError as e:
                    if wouldblock(e):return
                    raise
                self.client=c
                if (ipv4(addr[0])&ipv4(mask))!=(ipv4(ip)&ipv4(mask)):
                    self.close_client();return
                c.setblocking(False);self.started=now
            if self.tm.ticks_diff(now,self.started)>=2000:self.close_client();return
            if not self.chunks:
                try:b=self.client.recv(256)
                except OSError as e:
                    if wouldblock(e):return
                    self.close_client();return
                if not b:self.close_client();return
                self.request+=b
                if len(self.request)>1024:self.close_client();return
                if b'\r\n\r\n' not in self.request:return
                head,body=response(self.request,st)
                self.request=b''
                if body is None:
                    self.page_file=open(PAGE_FILE,'rb')
                    self.page_left=os.stat(PAGE_FILE)[6]
                    self.chunks=(head,)
                else:self.chunks=(head,body)
            chunk=self.chunks[0]
            try:n=self.client.send(chunk[self.offset:self.offset+512])
            except OSError as e:
                if wouldblock(e):return
                self.close_client();return
            if not n:self.close_client();return
            self.offset+=n
            if self.offset==len(chunk):
                self.chunks=self.chunks[1:];self.offset=0
                if not self.chunks:
                    if self.page_file is not None and self.page_left:
                        data=self.page_file.read(min(512,self.page_left))
                        if not data:self.close_client();return
                        self.page_left-=len(data)
                        self.chunks=(data,)
                    else:self.close_client()
        except (OSError,ValueError,MemoryError,TypeError):
            self.close();self.retry=now
