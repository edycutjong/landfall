-- landfall: the plan's spots for one scope, in plan order (rank 0 = first spot the greedy cover picked).
SELECT rank, spot_id, cx, cy, n_casts, n_units, n_series, t_q1, t_q3, spread_cm, aim_spread_deg, lineup, dt_dmg_med, n_dmg
FROM su.league_plan_spots
WHERE ability = $ability AND phase = $phase AND map = $map AND side = $side
ORDER BY rank;
