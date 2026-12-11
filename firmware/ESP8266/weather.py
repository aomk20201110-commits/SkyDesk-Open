import weather_validate as validate
HOST='api.seniverse.com'
BASE='/v3/weather/'
def parse_now(payload):
    r=payload['results'][0]
    n=r['now']
    return validate.now({'temp':n['temperature'],'text':n['text'],
            'weather_date':r['last_update'][:10],'weather_time':r['last_update'][11:16]})
def parse_daily(payload):
    rows=payload['results'][0]['daily'][:3]
    if not rows: raise ValueError('empty forecast')
    return validate.daily([{'date':d['date'],'text':d['text_day'],'lo':d['low'],'hi':d['high']} for d in rows])
def bounded_line(s,limit,check=None):
    # Read only up to the limit, not an unbounded readline allocation.
    # MicroPython TLS stream and LAN socket both expose read(n).
    out=bytearray()
    while len(out)<limit:
        if check:check()
        c=s.read(1)
        if not c:raise OSError('truncated line')
        out.extend(c)
        if c==b'\n':
            if len(out)<2 or out[-2]!=13:raise OSError('bad line end')
            return bytes(out)
    raise ValueError('HTTP line too long')
def headers(s,check=None):
    status=bounded_line(s,128,check).split()
    if len(status)<2 or status[0] not in (b'HTTP/1.0',b'HTTP/1.1') or status[1]!=b'200':
        raise ValueError('weather HTTP error')
    length=None;chunked=False;seen_transfer=False;total=0
    for _ in range(60):
        line=bounded_line(s,512,check)
        total+=len(line)
        if total>4096:raise ValueError('headers too large')
        if line==b'\r\n':break
        sep=line.find(b':')
        if sep<0:raise ValueError('bad header')
        k,v=line[:sep],line[sep+1:]
        k=k.lower();v=v.strip()
        if k==b'content-length':
            if length is not None or not v or len(v)>4 or not all(48<=c<=57 for c in v):raise ValueError('content length')
            length=int(v)
            if length>4096:raise ValueError('response too large')
        elif k==b'transfer-encoding':
            if seen_transfer or v.lower()!=b'chunked':raise ValueError('transfer encoding')
            seen_transfer=True;chunked=True
    else:raise ValueError('too many headers')
    if chunked and length is not None:raise ValueError('ambiguous HTTP framing')
    return length,chunked
def append_exact(out,s,n,check=None):
    # Only one growing destination; never stage an entire HTTP chunk in a second buffer.
    while n:
        if check: check()
        b=s.read(min(n,256))
        if not b: raise OSError('truncated response')
        if len(b)>n: raise ValueError('invalid stream length')
        out.extend(b);n-=len(b)
def exact(s,n,check=None):
    out=bytearray();append_exact(out,s,n,check);return out
def body(s,n,chunked,limit=4096,check=None):
    out=bytearray()
    if chunked:
        while True:
            if check: check()
            line=bounded_line(s,128,check)
            field=line.split(b';',1)[0].strip()
            if not field or len(field)>8 or any(c not in b'0123456789abcdefABCDEF' for c in field):raise ValueError('bad chunk size')
            size=int(field,16)
            if size==0: return out
            if size<0 or len(out)+size>limit: raise ValueError('response too large')
            append_exact(out,s,size,check)
            if exact(s,2,check)!=b'\r\n': raise OSError('bad chunk end')
    if n is not None:
        if n<0 or n>limit: raise ValueError('response too large')
        append_exact(out,s,n,check);return out
    while True:
        if check: check()
        b=s.read(min(256,limit-len(out)+1))
        if not b: return out
        if len(out)+len(b)>limit: raise ValueError('response too large')
        out.extend(b)
def get(path):
    import gc,socket,json,time
    try: import ssl
    except ImportError: import ussl as ssl
    gc.collect()
    start=time.ticks_ms()
    def check():
        if time.ticks_diff(time.ticks_ms(),start)>=12000: raise OSError("request budget exceeded")
    sock=socket.socket()
    stream=None
    try:
        sock.settimeout(5)
        addr=socket.getaddrinfo(HOST,443,0,socket.SOCK_STREAM)[0][-1]
        check()
        sock.connect(addr)
        check()
        # MicroPython 1.20 ESP8266: this TLS transport does not authenticate the server.
        stream=ssl.wrap_socket(sock,server_hostname=HOST)
        check()
        req=('GET %s HTTP/1.0\r\nHost: %s\r\nConnection: close\r\nAccept: application/json\r\n\r\n'%(path,HOST)).encode()
        pos=0
        while pos<len(req):
            check()
            n=stream.write(req[pos:])
            if not n: raise OSError('write failed')
            pos+=n
        check()
        length,chunked=headers(stream,check)
        raw=body(stream,length,chunked,check=check)
        check()
    finally:
        try:
            if stream is not None: stream.close()
        finally: sock.close()
    gc.collect()
    return json.loads(raw.decode("utf-8"))
def query(key,location):
    for s in (key,location):
        if not s or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in s):
            raise ValueError('invalid API configuration')
    return '?key=%s&location=%s&language=zh-Hans&unit=c'%(key,location)
def fetch_now(key,location,request=get):
    return parse_now(request(BASE+'now.json'+query(key,location)))
def fetch_daily(key,location,request=get):
    return parse_daily(request(BASE+'daily.json'+query(key,location)+'&start=0&days=3'))

def verify_city(payload,city):
    loc=payload['results'][0]['location']
    if loc['name']!=city or loc['country']!='CN':
        raise ValueError('weather city mismatch')
    return payload
def fetch_now_city(key,location,city,request=get):
    return parse_now(verify_city(request(BASE+'now.json'+query(key,location)),city))
def fetch_daily_city(key,location,city,request=get):
    return parse_daily(verify_city(request(BASE+'daily.json'+query(key,location)+'&start=0&days=3'),city))
