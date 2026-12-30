from observe104 import report,capture
from unittest.mock import patch
import subprocess
run=subprocess.run
def adb(cmd,**opts):
    assert cmd==['adb','shell','sh','-s']
    run(['sh','-n'],input=opts['input'],check=True)
    return subprocess.CompletedProcess(cmd,0,b'kernel k\nboot id\nram_kb 7500000\nuptime 5\ncount.ufs.read_ms 50\ncount.ufs.reads 10\ncount.net.wlan0.rx_bytes 40\ncount.wake.wakeup1.wlan.event_count 5\nend 1\n')
with patch('observe104.subprocess.run',side_effect=adb): a=capture()
b=dict(a,uptime=15)
b.update({'count.ufs.read_ms':54,'count.ufs.reads':12,'count.net.wlan0.rx_bytes':60,'count.wake.wakeup1.wlan.event_count':7})
r=report(a,b)
assert r['ufs_mean_ms']=={'read':2} and r['network_bytes_per_s']=={'wlan0.rx_bytes':2}
assert r['wake_events']==[('count.wake.wakeup1.wlan.event_count',2)]
assert 'battery' in r['unavailable'] and 'network' not in r['unavailable']
assert not report(a,dict(b,**{'count.ufs.read_ms':0}))['ufs_mean_ms']
for bad in [dict(b,boot=None),dict(b,boot='other'),dict(b,uptime=0)]:
    try:report(a,bad)
    except ValueError:continue
    raise AssertionError(bad)
print('104 counters, resets and boot identity passed')
import sqlite3
from pathlib import Path
db=sqlite3.connect(':memory:')
db.executescript("""
CREATE TABLE trace_bounds(start_ts,end_ts);
INSERT INTO trace_bounds VALUES(0,100000000);
CREATE TABLE actual_frame_timeline_slice(id,ts,dur,track_id,layer_name,jank_type,upid);
CREATE TABLE process(upid);
CREATE TABLE thread(upid,utid,is_main_thread);
CREATE TABLE thread_state(utid,ts,dur,state);
INSERT INTO process VALUES(1);
INSERT INTO thread VALUES(1,2,1),(1,3,0);
INSERT INTO actual_frame_timeline_slice VALUES(1,5000000,20000000,4,'ui','None',1),
 (2,40000000,3000000,4,'ui','None',1),(3,45000000,-1,4,'ui','None',1);
INSERT INTO thread_state VALUES(2,0,11000000,'R'),(2,21000000,9000000,'R+'),
 (3,5000000,20000000,'R'),(2,41000000,2000000,'S');
""")
assert db.execute(Path(__file__).with_name('frame104.sql').read_text()).fetchall()==[(4,'ui','None',2,1,10.0,1)]
print('Main-thread overlap, clipping and incomplete frame checks passed')
