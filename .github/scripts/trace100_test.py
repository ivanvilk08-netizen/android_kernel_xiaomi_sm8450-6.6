"""Synthetic SQLite tests for trace metrics. No connected phone required."""
import sqlite3
from pathlib import Path
db = sqlite3.connect(':memory:')
db.executescript("""
CREATE TABLE trace_bounds(start_ts,end_ts);
INSERT INTO trace_bounds VALUES(0,35000000000);
CREATE TABLE actual_frame_timeline_slice(ts,layer_name,dur,jank_type);
INSERT INTO actual_frame_timeline_slice VALUES(5000000000,'app',9000000,'App'),(1,'app',-1,'unknown');
CREATE TABLE counter_track(id,name);
INSERT INTO counter_track VALUES(1,'cpu_frequency');
CREATE TABLE counter(ts,track_id,value);
INSERT INTO counter VALUES(0,1,100),(2500000000,1,200),(21000000000,1,100);
CREATE TABLE stats(name,value,severity);
CREATE TABLE thread(utid,tid,upid,name,is_main_thread);
INSERT INTO thread VALUES(1,7,2,'RenderThread',0);
CREATE TABLE thread_state(utid,ts,dur,state,blocked_function,io_wait);
INSERT INTO thread_state VALUES(1,0,8400000,'R',NULL,0),(1,9000000,5000000,'D','read',1);
CREATE TABLE sched(utid,ts,cpu,dur);
INSERT INTO sched VALUES(1,0,1,20),(1,30,4,50),(1,80,7,20),(1,120,7,10);
CREATE TABLE slice(track_id,name,ts);
""")
db.executemany("INSERT INTO slice VALUES(1,'timer',?)",[(n*5000000,) for n in range(6)])
queries = Path(__file__).with_name('marble100.sql').read_text().split(';')
frames, freq, loss, waits, moves, timers, stalls = [db.execute(q).fetchall() for q in queries if q.strip()]
assert frames==[('2 scroll','app',1,9,9,'App')]
assert [row[-2:] for row in freq]==[(150,5),(200,15),(200,1)]
assert not loss and waits[0][-1]==1 and moves[0][-2:]==(2,2)
assert timers[0][-1]==5 and stalls[0][-2:]==(5,5)
print('Trace metric fixtures passed')
db.executescript("""
CREATE TABLE ftrace_event(id,ts,name,arg_set_id,utid);
CREATE TABLE args(arg_set_id,key,display_value);
INSERT INTO args VALUES(1,'function','X'),(1,'timer','abc'),(2,'name','audio'),(3,'name','display');
INSERT INTO ftrace_event VALUES(10,100,'wakeup_source_activate',2,1),
 (11,200,'wakeup_source_deactivate',2,1),(12,34000000000,'wakeup_source_activate',3,1),
 (13,200,'rpm_resume',2,1);
""")
db.executemany("INSERT INTO ftrace_event VALUES(?,?,'timer_expire_entry',1,1)",[(n,n*5000000) for n in range(6)])
queries = Path(__file__).with_name('power100.sql').read_text().split(';')
coverage,loss,repeats,active,callers=[db.execute(q).fetchall() for q in queries if q.strip()]
assert repeats==[('timer_expire_entry',1,5,5,5)]
assert active==[('display',1000)] and callers[0][3]=='audio'
print('Power trace metric fixtures passed')
