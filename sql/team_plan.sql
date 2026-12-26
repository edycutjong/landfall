-- landfall: one team's stored plan row for one scope (no league-card join: the habit view has its own held-out line).
SELECT k, m_rounds, n_rounds, n_series, cover_share, ladder
FROM su.setups
WHERE team_id = $team AND ability = $ability AND phase = $phase AND map = $map AND side = $side;
