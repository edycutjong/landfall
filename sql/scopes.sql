-- landfall: every scope that has a held-out league card (SETUPS.md addendum A, errata 6: no card without one).
-- Opened in DataGrip against the derived store; the API runs this same file.
SELECT ability, phase, map, side, k, m_units, n_units, n_series,
       heldout_hit, heldout_lo, heldout_hi, heldout_units, heldout_series, ladder
FROM su.league_plans
WHERE heldout_hit IS NOT NULL
ORDER BY ability, phase, map, side;
