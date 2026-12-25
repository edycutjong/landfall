-- landfall: store build info and the number of series loaded (the health check behind the app's status line).
SELECT (SELECT value FROM lf.meta WHERE key = 'store_version') AS store_version,
       (SELECT value FROM lf.meta WHERE key = 'built_at') AS built_at,
       (SELECT count(*) FROM lf.series) AS series_loaded;
