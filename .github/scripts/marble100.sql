-- Exclude incomplete slices. Count layers separately from display frames.
WITH frames AS (
 SELECT CASE WHEN ts-start_ts < 5000000000 THEN '1 idle'
             WHEN ts-start_ts < 20000000000 THEN '2 scroll'
             WHEN ts-start_ts < 25000000000 THEN '3 pause'
             ELSE '4 exit' END AS phase,
        COALESCE(layer_name, '[display]') AS layer, dur, jank_type
 FROM actual_frame_timeline_slice CROSS JOIN trace_bounds WHERE dur >= 0
)
SELECT phase, layer, COUNT(*) AS samples, ROUND(AVG(dur)/1e6,2) AS mean_ms,
       ROUND(MAX(dur)/1e6,2) AS max_ms, jank_type
FROM frames GROUP BY phase, layer, jank_type ORDER BY phase, samples DESC;

-- Weight by observed duration, excluding the unknown tail after the final sample.
WITH intervals AS (
 SELECT t.name, c.track_id, c.value, c.ts,
        LEAD(c.ts) OVER (PARTITION BY c.track_id ORDER BY c.ts) AS stop
 FROM counter c JOIN counter_track t ON t.id=c.track_id
 WHERE lower(t.name) LIKE '%freq%' OR lower(t.name) LIKE '%qos%'
), phases(label,lo,hi) AS (VALUES ('1 idle',0,5),('2 scroll',5,20),('3 pause',20,25),('4 exit',25,35))
SELECT label, name, track_id,
       ROUND(SUM((MIN(stop,start_ts+hi*1000000000)-MAX(ts,start_ts+lo*1000000000))*value) /
       (1.0*SUM(MIN(stop,start_ts+hi*1000000000)-MAX(ts,start_ts+lo*1000000000))),2) AS weighted_value,
       ROUND(SUM(MIN(stop,start_ts+hi*1000000000)-MAX(ts,start_ts+lo*1000000000))/1e9,3) AS covered_s
FROM intervals CROSS JOIN phases CROSS JOIN trace_bounds
WHERE ts<start_ts+hi*1000000000 AND stop>start_ts+lo*1000000000 AND stop>ts
GROUP BY label, name, track_id ORDER BY track_id,label;

SELECT name, value FROM stats WHERE value>0 AND (severity IN ('error','data_loss') OR name LIKE '%overrun%');

-- Runnable intervals include preemptions (R+) as a separate category.
WITH waits AS (
 SELECT CASE WHEN s.ts-start_ts < 5000000000 THEN '1 idle'
             WHEN s.ts-start_ts < 20000000000 THEN '2 scroll'
             WHEN s.ts-start_ts < 25000000000 THEN '3 pause'
             ELSE '4 exit' END phase, s.utid, t.name, s.state, s.dur
 FROM thread_state s JOIN thread t USING(utid) CROSS JOIN trace_bounds
 WHERE s.state IN ('R','R+') AND s.dur>=0
 AND (t.name LIKE 'RenderThread%' OR t.name LIKE 'surfaceflinger%' OR t.is_main_thread=1
      OR t.name LIKE 'InputReader%' OR t.name LIKE 'InputDispatcher%')
)
SELECT phase,utid,name,state,COUNT(*) samples,
 ROUND(AVG(dur)/1e6,3) mean_ms,ROUND(MAX(dur)/1e6,3) max_ms,
 SUM(dur>8333333) over_120hz_interval
FROM waits GROUP BY phase,utid,name,state ORDER BY max_ms DESC;

-- PRIME is CPU 7 on this target. Track migrations by thread, not by name.
WITH changes AS (
 SELECT utid,ts,cpu,LAG(cpu) OVER (PARTITION BY utid ORDER BY ts) prev
 FROM sched WHERE utid!=0 AND dur>0
)
SELECT c.utid,t.name,COUNT(*) runs,SUM(cpu=7) prime_runs,
 SUM(CASE WHEN prev IS NOT NULL AND
       ((prev<4)!=(cpu<4) OR (prev=7)!=(cpu=7)) THEN 1 ELSE 0 END) cluster_changes
FROM changes c JOIN thread t USING(utid)
GROUP BY c.utid,t.name HAVING SUM(cpu=7)>0 ORDER BY prime_runs DESC LIMIT 50;

-- Candidate periodic callbacks. A short interval is not proof of a wakeup.
WITH gaps AS (
 SELECT track_id,name,ts-LAG(ts) OVER (PARTITION BY track_id,name ORDER BY ts) gap
 FROM slice WHERE name GLOB '*timer*' OR name GLOB '*workqueue*' OR name GLOB '*irq*'
)
SELECT track_id,name,COUNT(*) intervals,SUM(gap BETWEEN 4500000 AND 5500000) near_5ms
FROM gaps WHERE gap>0 GROUP BY track_id,name HAVING SUM(gap BETWEEN 4500000 AND 5500000)>=5
ORDER BY near_5ms DESC;

-- Reclaim and I/O stalls. Do not mix blocked and runnable time.
SELECT t.utid,t.name,s.blocked_function,COUNT(*) stalls,
 ROUND(SUM(s.dur)/1e6,2) blocked_ms,ROUND(MAX(s.dur)/1e6,2) peak_ms
FROM thread_state s JOIN thread t USING(utid)
WHERE s.io_wait=1 AND s.dur>0
GROUP BY t.utid,t.name,s.blocked_function ORDER BY blocked_ms DESC LIMIT 40;
