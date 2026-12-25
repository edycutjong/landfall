-- landfall: the league card for one scope (plan built from all series; held-out hit rate measured on series it never saw).
SELECT k, m_units, n_units, n_series, heldout_hit, heldout_lo, heldout_hi, heldout_units, heldout_series, ladder
FROM su.league_plans
WHERE ability = $ability AND phase = $phase AND map = $map AND side = $side;
