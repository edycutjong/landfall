-- landfall: every team's stored plan (built from all series) for one ability before the plant, for the habit view
-- (docs/PREPLANT.md). Only abilities that passed the date-ordered check are asked for; $floor is the opponent floor.
SELECT team_id, map, side, k, m_rounds, n_rounds, n_series, cover_share, ladder
FROM su.setups
WHERE ability = $ability AND phase = 'pre' AND k > 0 AND n_rounds >= $floor
ORDER BY map, side, n_rounds DESC, n_series DESC, team_id;
