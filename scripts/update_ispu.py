"""Read the public KLH station webpage; write only verified station observations."""
import argparse
import datetime as dt
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SOURCE = "https://ispu.kemenlh.go.id/internal/web/site/stasiun/kabupaten_mojokerto"
STATION = "KABUPATEN_MOJOKERTO"
MONTHS = {m.lower(): i+1 for i,m in enumerate("Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split())}
TZ = dt.timezone(dt.timedelta(hours=7))
PARAMS = ("pm10","pm25","so2","co","o3","no2","hc")

class Fields(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]; self.fields={}; self.text=[]
    def handle_starttag(self,tag,attrs):
        if tag in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}: return
        ident=dict(attrs).get("id","")
        self.stack.append((tag,ident if ident.startswith(STATION+"-") else ""))
    def handle_startendtag(self,tag,attrs): pass
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_data(self,data):
        self.text.append(data)
        for _,ident in self.stack:
            if ident:self.fields[ident]=self.fields.get(ident,"")+data

def extract(html):
    p=Fields();p.feed(html)
    if "Stasiun Kabupaten Mojokerto Mojosari" not in " ".join(p.text):
        raise ValueError("Station name mismatch")
    def field(name):
        return " ".join(p.fields.get(STATION+"-"+name,"").split())
    def number(s):
        return int(s) if re.fullmatch(r"\d{1,4}",s) and int(s)<=1000 else None
    stamp=field("sum-waktu")
    m=re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s+(\d{2}):(\d{2})(?::(\d{2}))?",stamp)
    if not m or m[2].lower() not in MONTHS:raise ValueError("Missing official observation time")
    when=dt.datetime(int(m[3]),MONTHS[m[2].lower()],int(m[1]),int(m[4]),int(m[5]),int(m[6] or 0),tzinfo=TZ)
    if when>dt.datetime.now(TZ)+dt.timedelta(minutes=15):raise ValueError("Future observation")
    value=number(field("sum-value")); category=field("category").upper()
    if value is None or category not in {"BAIK","SEDANG","TIDAK SEHAT","SANGAT TIDAK SEHAT","BERBAHAYA"}:raise ValueError("No official ISPU reading")
    critical=field("sum-param").upper().replace(" ","")
    if critical not in {"PM10","PM2.5","SO2","CO","O3","NO2","HC"}:raise ValueError("Invalid critical parameter")
    return {"station_id":STATION,"station_name":"Kabupaten Mojokerto Mojosari","source_url":SOURCE,"observed_at":when.isoformat(),"ispu":value,"category":category,"critical_parameter":critical,"parameters":{key:number(field(key+"-val")) for key in PARAMS}}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--fixture",type=Path);ap.add_argument("--output",type=Path,default=Path("ispu-mojosari.json"));a=ap.parse_args()
    if a.fixture:
        html=a.fixture.read_text()
    else:
        req=urllib.request.Request(SOURCE,headers={"User-Agent":"DLH-Mojokerto-public-ISPU-dashboard/1.0"})
        with urllib.request.urlopen(req,timeout=25) as r:
            if r.geturl()!=SOURCE:raise ValueError("Unexpected redirect")
            html=r.read(2_000_000).decode("utf-8","replace")
    new=extract(html)
    if a.output.exists():
        old=json.loads(a.output.read_text())
        if old.get("station_id")==STATION and old.get("observed_at","")>new["observed_at"]:
            print("Preserved newer observation");return
    out=json.dumps(new,ensure_ascii=False,indent=2)+"\n"
    if not a.output.exists() or a.output.read_text()!=out:a.output.write_text(out)
    print("Verified "+new["observed_at"]+" ISPU "+str(new["ispu"]))

if __name__=="__main__":main()
