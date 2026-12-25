-- landfall: where the spike was planted on this map, on a 2 m grid (landmarks come from the data, never from map art).
SELECT CAST(floor(p.x / 200) AS INTEGER) AS ix, CAST(floor(p.y / 200) AS INTEGER) AS iy, count(*) AS n
FROM lf.plants p JOIN lf.games g USING (game_id)
WHERE g.map = $map AND p.x IS NOT NULL
GROUP BY 1, 2;
