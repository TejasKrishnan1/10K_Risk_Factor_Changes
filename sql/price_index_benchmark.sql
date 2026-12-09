-- Same warm-cache range query before/after indexing an isolated copy.
\set ON_ERROR_STOP on
BEGIN;
CREATE TEMP TABLE bench_prices AS SELECT * FROM study.daily_prices ORDER BY ticker, session;
ANALYZE bench_prices;
CREATE TEMP TABLE bench_runs (phase text, run integer, plan text, ms numeric, rows_read integer);
CREATE FUNCTION pg_temp.measure_prices(label text) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    result json;
    i integer;
BEGIN
    FOR i IN 0..9 LOOP
        EXECUTE $q$EXPLAIN (ANALYZE, FORMAT JSON)
            SELECT session, adjusted_close FROM bench_prices
            WHERE ticker = 'AAPL' AND session BETWEEN DATE '2024-11-01' AND DATE '2025-01-31'$q$ INTO result;
        IF i > 0 THEN
            INSERT INTO bench_runs VALUES (label, i, result->0->'Plan'->>'Node Type',
                (result->0->>'Execution Time')::numeric, (result->0->'Plan'->>'Actual Rows')::integer);
        END IF;
    END LOOP;
END $$;
DO $$ BEGIN PERFORM pg_temp.measure_prices('without_index'); END $$;
CREATE UNIQUE INDEX bench_ticker_session ON bench_prices (ticker, session);
DO $$ BEGIN PERFORM pg_temp.measure_prices('with_index'); END $$;
SELECT current_setting('server_version') AS postgres, phase, plan,
       (SELECT count(*) FROM bench_prices) AS price_rows, rows_read AS window_rows,
       count(*) AS measured_runs, percentile_disc(0.5) WITHIN GROUP (ORDER BY ms) AS median_ms
FROM bench_runs GROUP BY phase, plan, rows_read ORDER BY phase DESC;
ROLLBACK;
