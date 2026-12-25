-- landfall: one team's own plans (the self-scout list), only where the league card also exists so both can be shown.
-- $team is a team id read from meta/teams.csv at run time (Cloud9 GC for the self-scout tab).
SELECT t.ability, t.phase, t.map, t.side, t.k, t.m_rounds, t.n_rounds, t.n_series, t.cover_share, t.ladder
FROM su.setups t
JOIN su.league_plans l USING (ability, phase, map, side)
WHERE t.team_id = $team AND l.heldout_hit IS NOT NULL AND t.k > 0
ORDER BY t.n_rounds DESC, t.n_series DESC, t.ability, t.phase, t.map, t.side;
