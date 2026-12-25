-- landfall: one team's plan spots in one scope, in plan order (the self-scout card checks its live recompute
-- against these rows, like league_spots.sql for the league card).
SELECT rank, spot_id, cx, cy, n_casts, n_rounds, n_series, t_q1, t_q3, spread_cm, aim_spread_deg, lineup,
       dt_dmg_med, n_dmg
FROM su.setup_spots
WHERE team_id = $team AND ability = $ability AND phase = $phase AND map = $map AND side = $side
ORDER BY rank;
