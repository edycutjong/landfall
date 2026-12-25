-- landfall: series count per team in the store (orders the anonymous "Opponent A, B, ..." labels, most series first).
SELECT team_id, count(DISTINCT series_row) AS n_series
FROM lf.casts WHERE team_id IS NOT NULL
GROUP BY 1 ORDER BY n_series DESC, team_id;
