-- Nearest-rank percentiles. Frame lifespan is not touch-to-photon latency.
WITH frames AS (
 SELECT CASE WHEN ts-start_ts < 5000000000 THEN 'idle'
             WHEN ts-start_ts < 20000000000 THEN 'scroll'
             WHEN ts-start_ts < 25000000000 THEN 'pause'
             ELSE 'exit' END phase, track_id,
        COALESCE(layer_name,'[display]') layer, dur, jank_type
 FROM actual_frame_timeline_slice CROSS JOIN trace_bounds
 WHERE dur>0 AND ts>=start_ts AND ts+dur<=end_ts
), ranked AS (
 SELECT *, ROW_NUMBER() OVER (PARTITION BY phase,track_id,layer ORDER BY dur) pos,
           COUNT(*) OVER (PARTITION BY phase,track_id,layer) n
 FROM frames
)
SELECT phase,track_id,layer,COUNT(*) n,
 ROUND(MAX(CASE WHEN pos=(n*50+99)/100 THEN dur END)/1e6,3) p50_ms,
 ROUND(MAX(CASE WHEN pos=(n*95+99)/100 THEN dur END)/1e6,3) p95_ms,
 ROUND(MAX(CASE WHEN pos=(n*99+99)/100 THEN dur END)/1e6,3) p99_ms,
 SUM(CASE WHEN jank_type IS NULL OR jank_type IN ('','Unknown') THEN 1 ELSE 0 END) unknown,
 SUM(CASE WHEN jank_type NOT IN ('','None','Unknown') THEN 1 ELSE 0 END) marked_jank
FROM ranked GROUP BY phase,track_id,layer ORDER BY phase,n DESC;
