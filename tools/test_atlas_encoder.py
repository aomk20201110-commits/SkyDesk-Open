"""Check the offline shortest atlas parser against exhaustive reference for short blocks."""
from functools import lru_cache
from itertools import product
from scene_assets import pack,unpack

def brute(raw):
    n=len(raw)
    @lru_cache(None)
    def best(i):
        if i==n:return 0
        costs=[1+k+best(i+k) for k in range(1,min(128,n-i)+1)]
        for p in range(i):
            k=0
            while k<min(130,n-i) and raw[p+k]==raw[i+k]:
                k+=1
                if k>=3:costs.append(3+best(i+k))
        return min(costs)
    return best(0)
def main():
    count=0
    for n in range(10):
        for items in product((0,1),repeat=n):
            src=bytes(items);enc=pack(src)
            assert len(enc)==brute(src) and unpack(enc,n)==src
            count+=1
    for n in [127,128,129,130,131,260,3072]:
        src=bytes(n);assert unpack(pack(src),n)==src
    s=bytes(range(129));assert len(pack(s))==131 and unpack(pack(s),129)==s
    print(f'PASS {count} exhaustive short blocks plus 8 literal/backreference boundary cases')
if __name__=='__main__':main()

