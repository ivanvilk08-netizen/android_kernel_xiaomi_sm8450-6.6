"""Instrumented test of the host analysis, independent of the kernel build."""
from pathlib import Path
import sqlite3
from observe102 import report
a={'uptime':10,'boot':'ok','kernel':'k','ram_kb':7400000,'count.psi_us.memory.some':10,
   'count.vidc.runtime_active_time':2,'count.vidc.runtime_suspended_time':4,'battery.temp':302}
b=dict(a,uptime=20)
b.update({'count.psi_us.memory.some':100010,'count.vidc.runtime_active_time':7,
          'count.vidc.runtime_suspended_time':19,'battery.temp':305})
r=report(a,b)
assert r['runtime_pm_active_percent']=={'vidc':25}
assert r['pressure_percent']=={'memory.some':1}
assert r['battery_temp_change_C']==0.3
assert report(a,dict(b,**{'count.vidc.runtime_active_time':0}))['runtime_pm_active_percent']=={}
for invalid in [dict(b,boot='no'),dict(b,uptime=10),dict(b,ram_kb=11300000)]:
    try: report(a,invalid)
    except ValueError: continue
    raise AssertionError(invalid)
db=sqlite3.connect(':memory:')
db.executescript("""
CREATE TABLE trace_bounds(start_ts,end_ts);
INSERT INTO trace_bounds VALUES(100,35000000100);
CREATE TABLE actual_frame_timeline_slice(ts,track_id,layer_name,dur,jank_type);
INSERT INTO actual_frame_timeline_slice VALUES(100,1,NULL,-1,NULL),(100,2,NULL,1,NULL),
(35000000099,1,NULL,5000,NULL),(5000000100,1,'app',9000000,'App Deadline Missed');
""")
db.executemany("INSERT INTO actual_frame_timeline_slice VALUES(100,1,NULL,?,'None')",
               [(i*1000000,) for i in range(1,101)])
rows=db.execute(Path(__file__).with_name('frame102.sql').read_text()).fetchall()
assert len(rows)==3 and rows[0][3:]==(100,50,95,99,0,0) and rows[1][-2:]==(1,0) and rows[2][-2:]==(0,1)
print('Host comparisons, resets, incomplete frames, phases and percentiles verified')
