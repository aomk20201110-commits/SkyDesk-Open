def forecast_dates(today):
    import weather_validate as v
    v.date(today)
    y, m, d = (int(today[:4]), int(today[5:7]), int(today[8:]))
    dates = [today]
    for _ in range(2):
        leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
        d += 1
        if d > (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m - 1]:
            d = 1
            m += 1
            if m == 13:
                m = 1
                y += 1
        dates.append('%04d-%02d-%02d' % (y, m, d))
    return dates

VOICE_CITIES = ['南京', '北京', '上海', '杭州', '苏州', '广州', '深圳']

VOICE_WEATHER = ['晴', '多云', '阴', '小雨', '中雨', '大雨', '暴雨', '雷阵雨', '阵雨', '小雪', '中雪', '大雪', '暴雪', '雨夹雪', '雾', '霾', '沙尘', '晴转多云', '多云转晴', '阴转小雨', '小雨转阴']

def offline_weather_plan(st):
    import weather_validate as v
    result = ['weather_intro', 'opening']
    city = st.get('city')
    today = st.get('today')
    try:
        dates = forecast_dates(today)
    except (ValueError, TypeError):
        dates = []
    if city not in VOICE_CITIES or not dates:
        return result + ['no_city', 'closing']

    def number(n):
        return 'num_%02d' % int(n)
    result.extend(('date_intro', number(today[5:7]), 'month', number(today[8:]), 'day', 'city_%02d' % VOICE_CITIES.index(city), 'city_suffix'))

    def condition(text):
        return 'weather_%02d' % VOICE_WEATHER.index(text) if text in VOICE_WEATHER else 'unknown_weather'

    def temperature(n):
        n = int(n)
        if n < 0:
            result.append('minus')
        result.append(number(abs(n)))
    try:
        n = v.now(st)
    except (ValueError, TypeError, KeyError):
        n = None
    if n and n['weather_date'] == today:
        result.extend(('current', condition(n['text'])))
        temperature(n['temp'])
        result.append('degrees')
    try:
        rows = v.daily(st.get('daily'))
    except (ValueError, TypeError, KeyError):
        rows = []
    rows = [r for r in rows if r['date'] in dates]
    for row in rows:
        result.extend((('today_label', 'tomorrow_label', 'day_after_label')[dates.index(row['date'])], condition(row['text'])))
        temperature(row['lo'])
        result.append('range_to')
        temperature(row['hi'])
        result.append('degrees')
    if not rows:
        result.append('no_forecast')
    return result + ['closing']

FIXED={'music_01': 1, 'music_02': 2, 'music_03': 3, 'music_04': 4, 'music_05': 5, 'music_06': 6, 'evening_1900': 7, 'alarm': 8, 'focus_done': 9, 'hourly': 10, 'welcome': 11, 'weather_updated': 12, 'weather_intro': 13, 'opening': 14, 'city_intro': 15, 'city_suffix': 16, 'current': 17, 'hour': 18, 'minute': 19, 'temperature': 20, 'minus': 21, 'degrees': 22, 'outlook': 23, 'month': 24, 'day': 25, 'low': 26, 'high': 27, 'unknown_weather': 28, 'no_city': 29, 'no_forecast': 30, 'closing': 31, 'date_intro': 160, 'today_label': 161, 'tomorrow_label': 162, 'day_after_label': 163, 'range_to': 164}

def plan_ids(st):
    out=[]
    for name in offline_weather_plan(st):
        if name in FIXED:out.append(FIXED[name])
        elif name.startswith('city_'):out.append(32+int(name[5:]))
        elif name.startswith('weather_'):out.append(39+int(name[8:]))
        elif name.startswith('num_'):out.append(60+int(name[4:]))
        else:raise ValueError(name)
    return out
