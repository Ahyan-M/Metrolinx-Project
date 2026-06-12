

SELECT route_short_name,
       COUNT(DISTINCT trip_id) AS trips_in_hour
FROM stop_times_fact
WHERE mode = 'Train'
GROUP BY route_short_name, hour
ORDER BY route_short_name, hour;

SELECT route_short_name,
       trip_count,
       avg_duration_min,
       duration_stddev_min,
       consistent_trip_pct,
       line_efficiency_score
FROM line_efficiency
ORDER BY line_efficiency_score DESC;
