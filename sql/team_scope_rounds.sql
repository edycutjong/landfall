-- landfall: rounds and series per team in every scope that has a held-out league card. The canned views of
-- `make demo` are picked from this table by rule (largest n first, never by K): see api/engine.py demo_views().
WITH sc AS (SELECT ability, phase, map, side FROM su.league_plans WHERE heldout_hit IS NOT NULL)
SELECT c.ability, CASE WHEN c.post_plant THEN 'post' ELSE 'pre' END AS phase, g.map, c.side, c.team_id,
       count(DISTINCT (c.series_row, c.game_id, c.round_seq)) AS n_rounds,
       count(DISTINCT c.series_row) AS n_series
FROM lf.casts c JOIN lf.games g USING (game_id)
JOIN sc ON sc.ability = c.ability AND sc.phase = (CASE WHEN c.post_plant THEN 'post' ELSE 'pre' END)
       AND sc.map = g.map AND sc.side = c.side
WHERE c.side IN ('attacker', 'defender') AND c.team_id IS NOT NULL AND c.round_seq IS NOT NULL
GROUP BY ALL
ORDER BY n_rounds DESC, n_series DESC, c.ability, phase, g.map, c.side, c.team_id;
