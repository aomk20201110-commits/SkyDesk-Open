# SkyDesk ESP8266 network and DHT11 bridge; no OLED or UI imports.
import time, gc, network, dht
from machine import Pin, SoftSPI, freq
from fastcrc import crc16
import config as cfg

cs=Pin(4,Pin.OUT,value=1)
freq(80000000)
spi=SoftSPI(baudrate=1000000,polarity=0,phase=0,sck=Pin(14),mosi=Pin(13),miso=Pin(12))
sensor=dht.DHT11(Pin(cfg.DHT_PIN))
wlan=network.WLAN(network.STA_IF)
wlan.active(True)
packet=bytearray(32)
packet[0]=0xA5
packet[1]=0x5A
packet[2]=1
seq=0
indoor=None
now_data=None
daily_data=None
clock_valid=False
last_dht=last_wifi=last_ntp=last_weather=last_send=None
weather_at=None
city_idx=0
CITY_PRESETS=(('南京', 'nanjing'), ('北京', 'beijing'), ('上海', 'shanghai'), ('杭州', 'hangzhou'), ('苏州', 'suzhou'), ('广州', 'guangzhou'), ('深圳', 'shenzhen'))
last_net=last_exchange=last_history=None
telemetry=None
telemetry_at=None
tx_errors=0
history_t=[]
history_h=[]
netpacket=bytearray(32)
response=bytearray(51)
status_dummy=bytearray(51)
dummy=bytearray(1)
incoming=bytearray(1)
dashboard=None
audio=None
last_dash=None
state_cache=None
last_yield=time.ticks_ms()
boot_at=time.ticks_ms()
last_audio_init=last_dash_init=None
last_net=boot_at



def due(now,last,ms):
    return last is None or time.ticks_diff(now,last)>=ms

def boot_age(tick):
    global boot_at
    if boot_at is None:return 5000
    elapsed=time.ticks_diff(tick,boot_at)
    if elapsed>=5000 or elapsed<0:
        boot_at=None;return 5000
    return elapsed

def expire_inputs(tick):
    global weather_at,now_data,daily_data,telemetry,telemetry_at
    if weather_at is not None and not 0<=time.ticks_diff(tick,weather_at)<1800000:
        weather_at=now_data=daily_data=None
    if telemetry_at is not None and not 0<=time.ticks_diff(tick,telemetry_at)<15000:
        telemetry_at=telemetry=None
        if audio is not None:audio.stop()

def signed(v):
    return max(-127,min(127,int(v)))&255

# Exact original ui_v2.short categories; ids defined jointly with STM32.
def exchange(p):
    global telemetry,telemetry_at,tx_errors,last_exchange,city_idx,now_data,daily_data,weather_at,last_weather
    c=crc16(p,30);p[30]=c&255;p[31]=c>>8
    cs.value(0)
    try:
        time.sleep_us(200)
        spi.write(p)
        time.sleep_us(180)
        spi.write_readinto(status_dummy,response)
    except OSError:
        last_exchange=time.ticks_ms();tx_errors+=1
        return False
    finally:cs.value(1)
    last_exchange=time.ticks_ms()
    time.sleep_ms(1)
    for start in range(4):
        if response[start]==0xc3 and response[start+1]==0x3c and response[start+2]==2:
            b=response[start:start+48]
            if crc16(b,46)==b[46]+256*b[47] and b[3]<7:
                telemetry=b;telemetry_at=last_exchange
                if city_idx!=b[3]:
                    city_idx=b[3];now_data=daily_data=weather_at=last_weather=None
                    print('City selected',CITY_PRESETS[city_idx][1])
                return True
    tx_errors+=1
    return False

def send_network():
    for i in range(32):netpacket[i]=0
    netpacket[0]=0xa5;netpacket[1]=0x5a;netpacket[2]=2
    if wlan.isconnected():
        ip=wlan.ifconfig()[0].split('.')
        if len(ip)==4:
            netpacket[4]=1
            for i in range(4):netpacket[5+i]=int(ip[i])
    exchange(netpacket)

def dashboard_state(tick):
    import dash_views
    return dash_views.dashboard_state(tick,CITY_PRESETS[city_idx][0],clock_valid,cfg.UTC_OFFSET,indoor,weather_at,now_data,daily_data,telemetry,telemetry_at,history_t,history_h)

def send():
    global seq
    for i in range(3,32):packet[i]=0
    seq=(seq+1)&255
    packet[3]=seq
    flags=16 if wlan.isconnected() else 0
    if indoor is not None:
        flags|=1
        packet[5]=signed(indoor[0])
        packet[6]=max(0,min(100,int(indoor[1])))
    if clock_valid:
        t=time.localtime(time.time()+cfg.UTC_OFFSET)
        if 2000<=t[0]<=2099:
            flags|=2
            for i in range(6):packet[8+i]=(t[0]-2000 if i==0 else t[i])
    fresh=weather_at is not None and 0<=time.ticks_diff(time.ticks_ms(),weather_at)<1800000
    if fresh:
        from weather_codes import weather_code
    if fresh and now_data is not None:
        flags|=4
        packet[7]=signed(now_data['temp'])
        packet[20]=weather_code(now_data['text'])
        packet[27]=int(now_data['weather_time'][:2])
        packet[28]=int(now_data['weather_time'][3:5])
    if fresh and daily_data is not None and len(daily_data)>=3:
        flags|=8
        for i in range(3):
            packet[14+2*i]=signed(daily_data[i]['lo'])
            packet[15+2*i]=signed(daily_data[i]['hi'])
            packet[21+i]=weather_code(daily_data[i]['text'])
            packet[24+i]=int(daily_data[i]['date'][-2:])
    packet[4]=flags
    packet[29]=0x50|city_idx
    ok=exchange(packet)
    if audio is None or not audio.busy():gc.collect()
    print('SPI seq',seq,'flags',flags,'up',int(ok),'heap',gc.mem_free())
    return ok

def weather_update():
    import weather
    provider=weather
    try:
        import relay_client
        if relay_client.enabled():provider=relay_client
    except ImportError:
        pass
    city,location=CITY_PRESETS[city_idx]
    if provider is weather:
        n=weather.fetch_now_city(cfg.API_KEY,location,city)
        ds=weather.fetch_daily_city(cfg.API_KEY,location,city)
    else:
        if location!=cfg.LOCATION:raise ValueError('relay city unsupported')
        n=provider.fetch_now(cfg.API_KEY,location)
        ds=provider.fetch_daily(cfg.API_KEY,location)
    return n,ds

print('SkyDesk network and sensor bridge ready')
while True:
    tick=time.ticks_ms()
    age=boot_age(tick)
    expire_inputs(tick)
    if audio is not None:audio.feed()
    if due(tick,last_dht,3000):
        last_dht=tick
        try:
            sensor.measure()
            indoor=(sensor.temperature(),sensor.humidity())
        except Exception as e:
            indoor=None
            print('DHT',type(e).__name__)
    if due(tick,last_send,1000) and due(tick,last_exchange,80):
        last_send=tick
        got_status=send()
        if dashboard is not None or audio is not None:
            try:state_cache=dashboard_state(tick)
            except MemoryError:state_cache=None
        if got_status and audio is not None and telemetry is not None:
            try:
                audio.status(telemetry,state_cache or {})
            except (OSError,ValueError,MemoryError) as e:
                print('Audio status',type(e).__name__)
    elif due(tick,last_net,5000) and due(tick,last_exchange,80):
        last_net=tick
        print("NET frame start")
        send_network()
        print("NET frame end")
    if due(tick,last_history,60000):
        last_history=tick
        if indoor is not None:
            history_t.append(indoor[0]);history_h.append(indoor[1])
            if len(history_t)>60:history_t.pop(0);history_h.pop(0)
    if dashboard is not None and due(tick,last_dash,40):
        last_dash=tick
        try:dashboard.step(wlan,wlan.isconnected(),state_cache or {},tick)
        except Exception as e:print('Dashboard',type(e).__name__)
    if not wlan.isconnected() and due(tick,last_wifi,30000):
        last_wifi=tick
        try:
            wlan.connect(cfg.WIFI_SSID,cfg.WIFI_PASSWORD)
        except OSError as e:
            print('WiFi',type(e).__name__)
    if wlan.isconnected() and age>3000:
        last_wifi=None
        if (audio is None or not audio.busy()) and due(tick,last_ntp,21600000 if clock_valid else 60000):
            last_ntp=tick
            try:
                print('NTP start',gc.mem_free())
                import ntptime
                ntptime.settime()
                clock_valid=True
            except Exception as e:
                print('NTP',type(e).__name__)
        if (audio is None or not audio.busy()) and (dashboard is None or dashboard.client is None) and due(tick,last_weather,600000 if weather_at is not None else 60000):
            last_weather=tick
            state_cache=None
            if dashboard is not None:
                dashboard.close();dashboard=None
            if audio is not None:
                audio.stop();audio=None
            import sys
            for mod in ('audio_dual','voice_dual','dash_views','weather_codes'):
                if mod in sys.modules:del sys.modules[mod]
            if 'dashboard' in sys.modules:del sys.modules['dashboard']
            try:
                gc.collect()
                print('Weather start',gc.mem_free())
                now_data,daily_data=weather_update()
                weather_at=time.ticks_ms()
            except Exception as e:
                print('Weather',type(e).__name__)
            for mod in ('weather','weather_validate','relay_client','relay_config','ssl','ussl'):
                if mod in sys.modules:del sys.modules[mod]
            gc.collect()
        if dashboard is None and last_weather is not None and due(tick,last_dash_init,5000):
            last_dash_init=tick
            try:
                import dashboard as dash_mod
                dashboard=dash_mod.Dashboard(time)
                del dash_mod
                gc.collect()
                print('Dashboard init',gc.mem_free())
            except Exception as e:print('Dashboard init',type(e).__name__)
    if audio is None and (last_weather is not None or (not wlan.isconnected() and age>=5000)) and due(tick,last_audio_init,5000):
        last_audio_init=tick
        try:
            import audio_dual
            audio=audio_dual.Audio(spi,cs,crc16)
            del audio_dual
            gc.collect()
            print('Audio engine ready',gc.mem_free())
        except (OSError,MemoryError) as e:print('Audio init',type(e).__name__)
    if audio is not None:audio.feed()
    if audio is not None and audio.busy():
        if due(tick,last_yield,20):
            time.sleep_ms(0);last_yield=time.ticks_ms()
    else:time.sleep_ms(20)
