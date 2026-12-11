import micropython
@micropython.viper
def crc16(b:ptr8,n:int)->int:
    c=65535
    for i in range(n):
        c^=int(b[i])
        for j in range(8):
            if c&1:c=(c>>1)^40961
            else:c>>=1
    return c
