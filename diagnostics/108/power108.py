"""Marble 108 read-only ADB snapshots. No polling between measurements."""
import json,shutil,subprocess,sys,time
from pathlib import Path
here=Path(__file__).resolve().parent
def snapshot():
    adb=shutil.which("adb") or r"C:\platform-tools\adb.exe"
    ident=subprocess.check_output([adb,"get-serialno"],text=True,timeout=10).strip()
    if not ident or ident=="unknown":raise ValueError("Missing device")
    data=subprocess.run([adb,"-s",ident,"shell","sh","-s"],input=(here/"probe.sh").read_text().encode(),stdout=subprocess.PIPE,timeout=60,check=True)
    values={"device":ident}
    for line in data.stdout.decode(errors="replace").splitlines():
        fields=line.split()
        if len(fields)!=2:continue
        k,v=fields
        if k in ("boot","kernel","rom"):values[k]=v
        elif v.lstrip("-").isdigit() and k!="device":values[k]=int(v)
    if values.get("end")!=1:raise ValueError("Incomplete snapshot")
    return values

def compare(a,b):
    ids=("device","boot","kernel","rom","ram")
    if any(not a.get(k) or a[k]!=b.get(k) for k in ids):raise ValueError("Device, boot or ROM changed")
    seconds=b["up"]-a["up"]
    if seconds<=0:raise ValueError("Invalid interval")
    metrics=(a.keys()|b.keys())-set(ids)-{"end","up","epoch"}
    reset=[]; missing=[]; delta={}; gauges={}
    for k in sorted(metrics):
        if k not in a or k not in b:missing.append(k)
        elif not k.startswith("count."):gauges[k]=[a[k],b[k]]
        elif b[k]<a[k]:reset.append(k)
        else:delta[k]=b[k]-a[k]
    elapsed=delta.get("count.elapsed",0)
    awake=delta.get("count.awake",-1)
    sleep=None
    if (seconds>=60 and a.get("epoch",0)>0 and a["epoch"]==b.get("epoch") and
        elapsed>0 and abs(elapsed/1000-seconds)<=3 and 0<=awake<=elapsed):
        sleep=round(100*(elapsed-awake)/elapsed,2)
    wakes=sorted(((v,k) for k,v in delta.items() if k.endswith(".wakeup_count") and v),reverse=True)
    return dict(kernel=a["kernel"],rom=a["rom"],seconds=seconds,suspend_pct_estimate=sleep,
                top_wakeup_counters=wakes[:10],delta=delta,gauges=gauges,reset=reset,missing=missing)

def test():
    a=dict(device="d",boot="b",kernel="k",rom="r",ram=1,up=1,epoch=10,
           **{"count.elapsed":1000,"count.awake":500,"count.test":4,"battery.temp":250})
    b=dict(a,up=101,**{"count.elapsed":101000,"count.awake":20500,"count.test":1})
    del b["battery.temp"]
    r=compare(a,b)
    assert r["suspend_pct_estimate"]==80 and r["reset"]==["count.test"] and r["missing"]==["battery.temp"]
    for k in ("boot","device","rom","kernel","ram","up"):
        try:compare(a,dict(b,**{k:0}))
        except ValueError:continue
        raise AssertionError(k)
    for k,v in (("epoch",11),("count.elapsed",0),("count.awake",999999),("up",40)):
        assert compare(a,dict(b,**{k:v}))["suspend_pct_estimate"] is None
    print("Power interval checks OK")

if __name__=="__main__":
    if "--test" in sys.argv:test()
    else:
        scenario=input("sleep/video/network/charging/camera/audio [sleep] ").strip() or "sleep"
        if scenario not in "sleep video network charging camera audio".split():raise ValueError("Unknown scenario")
        a=snapshot()
        input("Run the test. For sleep, unplug and lock for 30+ minutes. Reconnect and press Enter.")
        r=compare(a,snapshot())
        path=here/f"Marble108-{scenario}-{int(time.time())}.json"
        with path.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2)
        print(path,"Estimated suspend %",r["suspend_pct_estimate"])
