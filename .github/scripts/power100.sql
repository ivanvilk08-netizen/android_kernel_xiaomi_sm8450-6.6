-- Verify coverage first. Missing event families cannot be scored.
SELECT name,COUNT(*) samples FROM ftrace_event GROUP BY name ORDER BY samples DESC;
SELECT name,value FROM stats WHERE value>0 AND (severity IN ('error','data_loss') OR name LIKE '%overrun%');

-- Group by callback AND object. Hide raw pointer values from the report.
WITH events AS (
 SELECT f.id,f.ts,f.name,
 MAX(CASE WHEN a.key='function' THEN a.display_value END) AS fn,
 MAX(CASE WHEN a.key IN ('work','timer','hrtimer') THEN a.display_value END) AS obj
 FROM ftrace_event f JOIN args a USING(arg_set_id)
 WHERE f.name IN ('timer_expire_entry','hrtimer_expire_entry','workqueue_execute_start')
 GROUP BY f.id,f.ts,f.name
), gaps AS (
 SELECT name,fn,obj,ts-LAG(ts) OVER(PARTITION BY name,fn,obj ORDER BY ts) AS gap
 FROM events WHERE fn IS NOT NULL AND obj IS NOT NULL AND obj NOT IN ('0','0x0','(null)')
)
SELECT name,DENSE_RANK() OVER(ORDER BY name,fn,obj) AS callback_id,COUNT(*) intervals,
 SUM(gap BETWEEN 4500000 AND 5500000) near_5ms,ROUND(AVG(gap)/1e6,3) mean_ms
FROM gaps WHERE gap>0 GROUP BY name,fn,obj HAVING SUM(gap BETWEEN 4500000 AND 5500000)>=5
ORDER BY near_5ms DESC LIMIT 50;

-- A final activation may be legitimate. Absence of the matching edge does not prove a leak.
WITH events AS (
 SELECT f.ts,f.id,f.name,a.display_value AS source,
 ROW_NUMBER() OVER (PARTITION BY a.display_value ORDER BY f.ts DESC,f.id DESC) AS seq
 FROM ftrace_event f JOIN args a USING(arg_set_id)
 WHERE f.name IN ('wakeup_source_activate','wakeup_source_deactivate') AND a.key='name'
)
SELECT source,ROUND((end_ts-ts)/1e6,2) AS observed_active_tail_ms
FROM events CROSS JOIN trace_bounds WHERE seq=1 AND name='wakeup_source_activate'
ORDER BY observed_active_tail_ms DESC;

-- The caller is observable. A worker thread does not identify a unique request owner.
SELECT f.name,f.utid,t.name AS caller,a.display_value AS device,COUNT(*) events,
 ROUND((MAX(f.ts)-MIN(f.ts))/1e6,2) AS span_ms
FROM ftrace_event f LEFT JOIN thread t USING(utid)
LEFT JOIN args a ON a.arg_set_id=f.arg_set_id AND a.key IN ('device','name')
WHERE f.name GLOB '*pm_qos_*request' OR f.name GLOB 'rpm_*' OR f.name GLOB 'device_pm_callback_*'
GROUP BY f.name,f.utid,t.name,a.display_value ORDER BY events DESC LIMIT 100;
