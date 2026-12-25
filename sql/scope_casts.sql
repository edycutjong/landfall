-- landfall: the casts of one scope in the order scripts/setups.py reads them (cast_id), with the time reference the
-- timing card uses: the round's first plant (post-plant) or the round start (pre-plant). Same filters as setups.LOAD_SQL.
WITH pr AS (
  SELECT p.game_id, r.round_seq, min(p.t_ms) AS plant_t
  FROM lf.plants p ASOF JOIN lf.rounds r ON p.game_id = r.game_id AND p.t_ms >= r.t_start_ms
  GROUP BY 1, 2)
SELECT c.cast_id, c.series_row, c.game_id, c.round_seq, c.team_id, c.ox, c.oy, c.t_ms, c.bear_x, c.bear_y,
       r.t_start_ms, pr.plant_t
FROM lf.casts c JOIN lf.games g USING (game_id)
LEFT JOIN lf.rounds r ON r.game_id = c.game_id AND r.round_seq = c.round_seq
LEFT JOIN pr ON pr.game_id = c.game_id AND pr.round_seq = c.round_seq
WHERE c.side IN ('attacker', 'defender') AND g.map IS NOT NULL AND c.team_id IS NOT NULL AND c.round_seq IS NOT NULL
  AND c.ability = $ability AND c.post_plant = $post_plant AND g.map = $map AND c.side = $side
ORDER BY c.cast_id;
