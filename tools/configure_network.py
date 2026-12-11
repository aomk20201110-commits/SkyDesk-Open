"""Create a deployment-only Wi-Fi config outside the source tree. Never displays passwords."""
import argparse
import getpass
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def checked(value, lo, hi, label):
    if any(ord(c)<32 or ord(c)==127 for c in value) or not lo<=len(value.encode("utf-8"))<=hi:
        raise ValueError(f"{label} length or characters are invalid.")
    return value
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True,help="private folder outside the source tree")
    a=p.parse_args()
    dst=a.out.expanduser().resolve()
    if dst.is_relative_to(ROOT) or dst.name!="config.py" or not dst.parent.is_dir():
        p.error("Choose an existing private folder outside the source tree and name the file config.py.")
    if dst.exists(): p.error("Refusing to replace an existing configuration.")
    if not sys.stdin.isatty(): p.error("Run in an interactive terminal; do not pipe or log credentials.")
    ssid=checked(input("Wi-Fi network name > "),1,32,"SSID")
    pw=checked(getpass.getpass("Wi-Fi passphrase (empty for open network): "),0,64,"passphrase")
    if pw and (len(pw.encode("utf-8"))<8 or len(pw.encode("utf-8"))==64 and not all(c in "0123456789abcdefABCDEF" for c in pw)):
        p.error("Use an empty passphrase, 8–63 bytes, or a 64-digit hexadecimal key.")
    api=checked(getpass.getpass("Weather service key (empty for offline use) > "),0,256,"API key")
    city=checked(input("Weather location (provider name/code): ").strip(),1,80,"location")
    hours=float(input("UTC offset in hours (for example 8): "))
    seconds=int(hours*3600)
    if not -43200<=seconds<=50400 or hours*3600!=seconds: p.error("Invalid UTC offset.")
    values={"WIFI_SSID":ssid,"WIFI_PASSWORD":pw,"API_KEY":api,"LOCATION":city,"UTC_OFFSET":seconds,"DHT_PIN":5}
    fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:
        for key,value in values.items(): f.write(f"{key} = {value!r}\n")
    print("Private config created. Keep it out of Git and pass it to the ESP8266 deploy tool.")
if __name__=="__main__": main()

