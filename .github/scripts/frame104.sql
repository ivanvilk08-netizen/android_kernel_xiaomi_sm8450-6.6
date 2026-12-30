-- Only runnable time on the owning thread during the frame. Concurrent
-- RenderThread work and fence waits are not additive to this duration.
WITH frames AS (
 SELECT f.id,f.ts,f.dur,f.track_id,f.layer_name,f.jank_type,t.utid
 FROM actual_frame_timeline_slice f JOIN process p USING(upid)
 JOIN thread t ON t.upid=p.upid AND t.is_main_thread=1
 CROSS JOIN trace_bounds b
 WHERE f.dur>0 AND f.ts>=b.start_ts AND f.ts+f.dur<=b.end_ts
), waits AS (
 SELECT f.id, SUM(MIN(s.ts+s.dur,f.ts+f.dur)-MAX(s.ts,f.ts)) wait_ns
 FROM frames f JOIN thread_state s ON s.utid=f.utid
 WHERE s.dur>0 AND s.state IN ('R','R+') AND s.ts<f.ts+f.dur AND s.ts+s.dur>f.ts
 GROUP BY f.id
)
SELECT f.track_id,f.layer_name,f.jank_type,COUNT(*) frames,COUNT(w.id) with_main_wait,
 ROUND(MAX(w.wait_ns)/1e6,3) max_main_wait_ms,
 SUM(CASE WHEN w.wait_ns>8333333 THEN 1 ELSE 0 END) waits_over_120hz_period
FROM frames f LEFT JOIN waits w USING(id)
GROUP BY f.track_id,f.layer_name,f.jank_type ORDER BY max_main_wait_ms DESC;
