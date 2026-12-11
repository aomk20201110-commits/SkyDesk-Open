def weather_code(t):
    names=('晴','多云','阴','小雨','中雨','大雨','暴雨','雷雨','小雪','中雪','大雪','雨雪','冰雹','冻雨','雾','霾','沙尘','风沙')
    if not t:return 18
    for token,label in (('雷','雷雨'),('雹','冰雹'),('雨夹雪','雨雪'),('冻雨','冻雨'),
                        ('沙尘','沙尘'),('浮尘','风沙'),('扬沙','风沙'),('晴间多云','多云'),
                        ('局部多云','多云'),('小到中','小雨' if '雨' in t else '小雪'),
                        ('中到大','中雨' if '雨' in t else '中雪')):
        if token in t:t=label;break
    else:t=t[:2]
    try:return names.index(t)
    except ValueError:
        if '雨' in t:return 3
        if '雪' in t:return 8
        if '云' in t:return 1
        if '晴' in t:return 0
        if '阴' in t:return 2
        if '雾' in t:return 14
        return 18

