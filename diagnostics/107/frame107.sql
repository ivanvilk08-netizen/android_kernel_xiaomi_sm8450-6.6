-- One row per process and surface. Run on a fixed refresh rate, same app and scene.
-- A frame token may have multiple layers. Do not mix them or count a token twice.
WITH actual AS (
  SELECT upid, layer_name, surface_frame_token, min(ts) AS start_ns,
         max(ts + dur) AS end_ns, count(*) AS slices,
         max(CASE WHEN jank_type IS NULL OR jank_type IN ('','Unknown') THEN NULL
                  WHEN jank_type = 'None' THEN 0 ELSE 1 END) AS janky,
         max(CASE WHEN present_type IS NULL THEN NULL
                  WHEN lower(present_type) LIKE '%drop%' THEN 1 ELSE 0 END) AS dropped
  FROM actual_frame_timeline_slice
  WHERE dur > 0 AND surface_frame_token > 0 AND upid IS NOT NULL
  GROUP BY upid, layer_name, surface_frame_token
), ranked AS (
  SELECT *, end_ns - start_ns AS length_ns,
         row_number() OVER (PARTITION BY upid, layer_name ORDER BY end_ns - start_ns) AS rn,
         count(*) OVER (PARTITION BY upid, layer_name) AS n
  FROM actual WHERE slices=1
), results AS (
  SELECT upid, layer_name, count(*) AS frames,
         count(janky) AS classified,
         round(avg(janky)*100,2) AS jank_pct,
         count(dropped) AS present_known,
         sum(dropped) AS dropped_frames,
         round(max(CASE WHEN rn=(95*n+99)/100 THEN length_ns END)/1e6,3) AS p95_ms,
         round(max(CASE WHEN rn=(99*n+99)/100 THEN length_ns END)/1e6,3) AS p99_ms
  FROM ranked GROUP BY upid, layer_name
)
SELECT process.name AS app, results.* FROM results LEFT JOIN process USING(upid)
ORDER BY frames DESC;
