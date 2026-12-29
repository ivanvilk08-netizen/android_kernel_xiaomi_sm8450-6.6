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
