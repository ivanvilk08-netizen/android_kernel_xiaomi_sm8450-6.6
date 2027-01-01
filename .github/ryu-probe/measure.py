import os,time,subprocess,sys
def used():
    s=os.statvfs('trial')
    return (s.f_blocks-s.f_bfree)*s.f_frsize
base=used()
peak=base
print('Packaged tools and scripts bytes',base,flush=True)
p=subprocess.Popen(sys.argv[1:])
while p.poll() is None:
    peak=max(peak,used())
    time.sleep(.1)
print('Peak used bytes including tools',peak,'end',used(),flush=True)
assert p.returncode==0
assert peak<2*1024**3
