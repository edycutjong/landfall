-- landfall: the map's walkable silhouette on a 1 m grid, from where players stood when they cast an ability and where
-- damage victims stood. Counts only; no Riot map art is used anywhere.
SELECT ix, iy, sum(n) AS n FROM (
  SELECT CAST(floor(c.ox / 100) AS INTEGER) AS ix, CAST(floor(c.oy / 100) AS INTEGER) AS iy, count(*) AS n
  FROM lf.casts c JOIN lf.games g USING (game_id) WHERE g.map = $map GROUP BY 1, 2
  UNION ALL
  SELECT CAST(floor(d.victim_x / 100) AS INTEGER), CAST(floor(d.victim_y / 100) AS INTEGER), count(*)
  FROM lf.damage d JOIN lf.games g USING (game_id) WHERE g.map = $map AND d.victim_x IS NOT NULL GROUP BY 1, 2
) GROUP BY 1, 2;
