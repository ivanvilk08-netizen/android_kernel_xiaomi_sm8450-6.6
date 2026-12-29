from observe100 import SCRIPT,parse,compare
import subprocess
subprocess.run(['sh','-n'],input=SCRIPT,text=True,check=True)
a=parse('kernel 6.6\nuptime 20.25\nram_kb 12000000\ncount.io 1\ncount.vm 5\ngpu.max 3\nbattery.current_now -2\nend 1')
b=dict(a,uptime=21.5)
b['count.io']=3
b['count.vm']=4
del b['gpu.max']
r=compare(a,b)
assert r['seconds']==1.25 and r['deltas']=={'count.io':2}
assert r['reset']==['count.vm'] and r['missing_in_one']==['gpu.max']
for action in [lambda:parse('end 1'),lambda:compare(b,a),lambda:compare(dict(a,boot='x'),dict(b,boot='y')),lambda:compare(a,dict(b,kernel='other'))]:
    try: action()
    except ValueError: continue
    raise AssertionError('invalid input accepted')
print('Snapshot checks passed')
