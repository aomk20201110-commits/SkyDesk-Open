# Optional LAN transport for the same Seniverse JSON schema.
import weather
import relay_config as cfg
def enabled():
    return bool(cfg.HOST)
def get(route):
    import socket,time
    start=time.ticks_ms() if hasattr(time,'ticks_ms') else None
    def check():
        if start is not None and time.ticks_diff(time.ticks_ms(),start)>=12000:raise OSError('relay request budget exceeded')
    if route not in ('/now','/daily'): raise ValueError('relay route')
    parts=cfg.HOST.split('.')
    if len(parts)!=4 or any(not p.isdigit() or not 0<=int(p)<=255 for p in parts):
        raise ValueError('relay requires IPv4 address')
    a,b=int(parts[0]),int(parts[1])
    if not (a==10 or a==192 and b==168 or a==172 and 16<=b<=31 or a==127):
        raise ValueError('relay requires private IPv4')
    if not 1<=cfg.PORT<=65535 or len(cfg.TOKEN)!=32 or any(c not in '0123456789abcdef' for c in cfg.TOKEN):
        raise ValueError('relay configuration')
    s=socket.socket()
    try:
        s.settimeout(5)
        s.connect((cfg.HOST,cfg.PORT))
        check()
        req=('GET %s HTTP/1.0\r\nHost: %s\r\nX-Clock-Token: %s\r\nConnection: close\r\n\r\n'%(route,cfg.HOST,cfg.TOKEN)).encode()
        pos=0
        while pos<len(req):
            check()
            n=s.write(req[pos:])
            if not n: raise OSError('relay write')
            pos+=n
        length,chunked=weather.headers(s,check)
        if length is None or chunked: raise ValueError('relay length required')
        import json
        raw=weather.body(s,length,False,check=check)
        check()
        return json.loads(raw.decode('utf-8'))
    finally: s.close()
def fetch_now(key,location):
    return weather.parse_now(get('/now'))
def fetch_daily(key,location):
    return weather.parse_daily(get('/daily'))
