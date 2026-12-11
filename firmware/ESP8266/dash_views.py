import time
class FocusView:
    def __init__(self,b):
        self.remaining=b[13]+256*b[14]
        self.minutes=b[15]
        self.running=bool(b[4]&4)
        self.finished=bool(b[4]&8)
    def seconds(self):return self.remaining
class AlarmView:
    def __init__(self,b):
        self.ringing=bool(b[4]&32)
        self.data={'h':b[16],'m':b[17],'enabled':bool(b[4]&16)}
class HistoryView:
    def __init__(self,t,h):self.t=t;self.h=h
    @property
    def count(self):return len(self.t)
    def value(self,i,humidity=False):return (self.h if humidity else self.t)[i]

def dashboard_state(tick,city,clock_valid,offset,indoor,weather_at,now_data,daily_data,telemetry,telemetry_at,history_t,history_h):
    state={}
    state['city']=city
    if clock_valid:
        t=time.localtime(time.time()+offset)
        state['time']='%02d:%02d'%(t[3],t[4])
        state['today']='%04d-%02d-%02d'%t[:3]
    if indoor is not None:
        state['sensor_ok']=True;state['indoor']={'t':str(indoor[0]),'h':str(indoor[1])}
        state['env_alert']=(1 if indoor[0]>=30 else 0)|(2 if indoor[1]>=75 else 0)
    else:state['sensor_ok']=False
    fresh=weather_at is not None and 0<=time.ticks_diff(tick,weather_at)<1800000
    if fresh and now_data is not None:state.update(now_data)
    else:state['msg']='更新中'
    if fresh and daily_data is not None:state['daily']=daily_data
    else:state['forecast_msg']='更新中'
    state['history']=HistoryView(history_t,history_h)
    if telemetry is not None and telemetry_at is not None and 0<=time.ticks_diff(tick,telemetry_at)<15000:
        b=telemetry
        if b[4]&2:state['lux']=b[11]+256*b[12]
        state['focus']=FocusView(b);state['alarm']=AlarmView(b)
        if b[4]&1:
            state['time']='%02d:%02d'%(b[7],b[6])
            state['today']='%04d-%02d-%02d'%(2000+b[10],b[9],b[8])
    return state

