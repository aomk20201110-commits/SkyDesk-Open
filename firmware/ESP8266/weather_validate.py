# Validate data crossing the API/cache boundary before it reaches UI.
def text(v,n):
    if not isinstance(v,str) or not v or len(v)>n: raise ValueError('invalid text')
    return v
def digits(s):
    return bool(s) and all('0'<=c<='9' for c in s)
def date(s):
    if not isinstance(s,str) or len(s)!=10 or s[4]!='-' or s[7]!='-' or not digits(s[:4]+s[5:7]+s[8:]):
        raise ValueError('invalid date')
    y,m,d=int(s[:4]),int(s[5:7]),int(s[8:])
    if not 1<=m<=12: raise ValueError('invalid month')
    leap=y%4==0 and (y%100!=0 or y%400==0)
    if not 1<=d<=(31,29 if leap else 28,31,30,31,30,31,31,30,31,30,31)[m-1]:
        raise ValueError('invalid day')
    return s
def hm(s):
    if not isinstance(s,str) or len(s)!=5 or s[2]!=':' or not digits(s[:2]+s[3:]) or int(s[:2])>23 or int(s[3:])>59:
        raise ValueError('invalid time')
    return s
def temp(v):
    if isinstance(v,bool) or not isinstance(v,(str,int)): raise ValueError('invalid temperature')
    s=str(v)
    if not digits(s[1:] if s.startswith('-') else s) or len(s)>4: raise ValueError('invalid temperature')
    n=int(s)
    if not -99<=n<=99: raise ValueError('temperature outside display range')
    return str(n)
def now(d):
    return {'temp':temp(d['temp']),'text':text(d['text'],32),
            'weather_date':date(d['weather_date']),'weather_time':hm(d['weather_time'])}
def daily(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=3: raise ValueError('invalid forecast')
    out=[]
    prev=''
    for row in rows:
        day=date(row['date'])
        lo,hi=temp(row['lo']),temp(row['hi'])
        if day<=prev or int(lo)>int(hi): raise ValueError('invalid forecast order/range')
        out.append({'date':day,'text':text(row['text'],32),'lo':lo,'hi':hi})
        prev=day
    return out
