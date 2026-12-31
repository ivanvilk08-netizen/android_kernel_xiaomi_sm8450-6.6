import sqlite3
from pathlib import Path
db=sqlite3.connect(':memory:')
db.executescript("""
CREATE TABLE actual_frame_timeline_slice(upid,layer_name,surface_frame_token,ts,dur,jank_type,present_type);
CREATE TABLE process(upid,name);
INSERT INTO process VALUES(1,'ui'),(2,'game');
""")
rows=[(1,'menu',i,0,i*1000000,'None' if i<=90 else 'App Deadline Missed','On-time Present') for i in range(1,101)]
rows.extend([(1,'menu',101,0,100,None,None)]*2)
rows.extend([(1,'menu',102,0,-1,None,None),(2,'game',1,0,3_000_000,None,'Dropped Frame'),
             (1,'other',1,0,5_000_000,'None',None),(1,'menu',0,0,1,None,None)])
db.executemany("INSERT INTO actual_frame_timeline_slice VALUES(?,?,?,?,?,?,?)",rows)
result=db.execute(Path(__file__).with_name('frame107.sql').read_text()).fetchall()
assert len(result)==3 and result[0]==('ui',1,'menu',100,100,10.0,100,0,95.0,99.0),result
assert ('game',2,'game',1,0,None,1,1,3.0,3.0) in result
assert ('ui',1,'other',1,1,0.0,0,None,5.0,5.0) in result
print('FrameTimeline fixture passed')
