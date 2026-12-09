-- Run psql from the repository root. All generated tables are one snapshot.
\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(26471, 14);
\ir study_schema.sql

CREATE TEMP TABLE features_in (
    ticker text, cik bigint, report_date date, accepted_at timestamptz, prior_accession text, accession text PRIMARY KEY,
    prior_paragraphs int, prior_section_words int, prior_tone_tokens int, prior_negative_hits int,
    prior_negative_share float8, prior_uncertainty_hits int, prior_uncertainty_share float8,
    current_paragraphs int, current_section_words int, current_tone_tokens int, current_negative_hits int,
    current_negative_share float8, current_uncertainty_hits int, current_uncertainty_share float8,
    unchanged_count int, edited_count int, added_count int, removed_count int,
    partial_current_count int, partial_prior_count int, added_share float8, removed_share float8,
    partial_current_share float8, partial_prior_share float8, word_count_change int, relative_length_change float8,
    idf_documents int, tfidf_cosine_distance float8, negative_share_change float8, uncertainty_share_change float8
) ON COMMIT DROP;
\copy features_in FROM 'evidence/filing_text_features.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE coverage_in (
    ticker text, cik bigint, prior_accession text, accession text PRIMARY KEY, accepted_at timestamptz,
    trailing_start date, cutoff_session date, forecast_session date, outcome_end date,
    trailing_stock_closes int, trailing_spy_closes int, forward_stock_closes int, forward_spy_closes int,
    eligible boolean NOT NULL, exclusion text
) ON COMMIT DROP;
\copy coverage_in FROM 'evidence/filing_price_coverage.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE sources_in (
    ticker text PRIMARY KEY, cik bigint, vendor_symbol text, vendor_name text, exchange text,
    currency text, instrument text, first_session date, last_session date, usable_closes int,
    missing_between_first_last int, chart_url text, response_sha256 text, series_sha256 text
) ON COMMIT DROP;
\copy sources_in FROM 'evidence/price_sources.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE windows_in (
    accession text PRIMARY KEY, prior_accession text, ticker text, cik bigint, report_date date,
    accepted_at timestamptz, sector text, trailing_start date, cutoff_session date, forecast_session date,
    outcome_end date, split text, purged boolean, stock_volatility_60d float8, stock_return_20d float8,
    spy_volatility_60d float8, added_share float8, removed_share float8, partial_current_share float8,
    partial_prior_share float8, relative_length_change float8, tfidf_cosine_distance float8,
    negative_share_change float8, uncertainty_share_change float8, forward_volatility_60d float8
) ON COMMIT DROP;
\copy windows_in FROM 'evidence/forecast_dataset.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE predictions_in (
    accession text PRIMARY KEY, ticker text, forecast_session date, split text,
    forward_volatility_60d float8, trailing_volatility float8, price_ridge float8, price_text_ridge float8
) ON COMMIT DROP;
\copy predictions_in FROM 'evidence/filing_forecasts.csv' WITH (FORMAT csv, HEADER MATCH)
CREATE TEMP TABLE changes_in (
    ticker text, prior_accession text, accession text, status text, similarity float8,
    overlap_in_opposite_paragraphs text, prior_paragraph int, prior_first_line int, prior_last_line int,
    prior_text text, current_paragraph int, current_first_line int, current_last_line int, current_text text
) ON COMMIT DROP;
\copy changes_in FROM 'data/paragraph_matches.csv' WITH (FORMAT csv, HEADER MATCH)

TRUNCATE study.model_predictions, study.forecast_windows, study.daily_prices,
         study.text_features, study.paragraph_changes, study.paragraphs, study.filing_pairs;
\copy study.daily_prices FROM 'data/daily_prices.csv' WITH (FORMAT csv, HEADER MATCH)

-- Keep passage pairs even if a future data vintage has an incomplete price window.
INSERT INTO study.filing_pairs
SELECT accession, prior_accession FROM features_in;

INSERT INTO study.paragraphs
SELECT accession, current_paragraph, current_first_line, current_last_line, current_text
FROM changes_in WHERE current_paragraph IS NOT NULL
UNION
SELECT prior_accession, prior_paragraph, prior_first_line, prior_last_line, prior_text
FROM changes_in WHERE prior_paragraph IS NOT NULL;

INSERT INTO study.paragraph_changes
SELECT accession, prior_accession, current_paragraph, prior_paragraph, status, similarity,
       coalesce(string_to_array(overlap_in_opposite_paragraphs, ',')::int[], '{}')
FROM changes_in;

INSERT INTO study.text_features
SELECT accession, added_share, removed_share, partial_current_share, partial_prior_share,
       relative_length_change, tfidf_cosine_distance, negative_share_change, uncertainty_share_change
FROM features_in;
INSERT INTO study.forecast_windows
SELECT accession, ticker, sector, trailing_start, cutoff_session, forecast_session, outcome_end,
       split, purged, stock_volatility_60d, stock_return_20d, spy_volatility_60d, forward_volatility_60d
FROM windows_in;
INSERT INTO study.model_predictions
SELECT p.accession, v.model, v.prediction
FROM predictions_in p CROSS JOIN LATERAL (VALUES
    ('trailing_volatility', p.trailing_volatility), ('price_ridge', p.price_ridge),
    ('price_text_ridge', p.price_text_ridge)) v(model, prediction);

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM windows_in) OR NOT EXISTS (SELECT FROM predictions_in) THEN
        RAISE EXCEPTION 'Empty study snapshot';
    END IF;
    IF EXISTS (
        SELECT FROM sources_in src FULL JOIN (
            SELECT ticker, min(session) AS first_session, max(session) AS last_session, count(*) AS n
            FROM study.daily_prices GROUP BY ticker
        ) prices USING (ticker)
        WHERE (src.first_session, src.last_session, src.usable_closes)
              IS DISTINCT FROM (prices.first_session, prices.last_session, prices.n)
    ) THEN RAISE EXCEPTION 'Daily prices differ from audited source coverage'; END IF;
    IF EXISTS (
        SELECT FROM coverage_in c FULL JOIN features_in f USING (accession)
        WHERE (c.prior_accession, c.ticker, c.cik, c.accepted_at)
              IS DISTINCT FROM (f.prior_accession, f.ticker, f.cik, f.accepted_at)
    ) OR EXISTS (
        SELECT FROM (SELECT * FROM coverage_in WHERE eligible) c FULL JOIN windows_in w USING (accession)
        WHERE (c.prior_accession, c.trailing_start, c.cutoff_session, c.forecast_session, c.outcome_end)
              IS DISTINCT FROM (w.prior_accession, w.trailing_start, w.cutoff_session, w.forecast_session, w.outcome_end)
    ) THEN RAISE EXCEPTION 'Forecast cohort or dates differ from audited coverage'; END IF;
    IF EXISTS (
        SELECT FROM features_in f LEFT JOIN (
            SELECT accession, count(current_paragraph) AS current_n, count(prior_paragraph) AS prior_n,
                   count(*) FILTER (WHERE status = 'edited') AS edits,
                   count(*) FILTER (WHERE status = 'unchanged') AS unchanged,
                   count(*) FILTER (WHERE status = 'added') AS added,
                   count(*) FILTER (WHERE status = 'removed') AS removed,
                   count(*) FILTER (WHERE status = 'partial_current') AS partial_current,
                   count(*) FILTER (WHERE status = 'partial_prior') AS partial_prior
            FROM study.paragraph_changes GROUP BY accession
        ) ch USING (accession)
        WHERE (ch.current_n, ch.prior_n, ch.edits, ch.unchanged, ch.added, ch.removed, ch.partial_current, ch.partial_prior)
              IS DISTINCT FROM (f.current_paragraphs, f.prior_paragraphs, f.edited_count, f.unchanged_count,
                                f.added_count, f.removed_count, f.partial_current_count, f.partial_prior_count)
    ) THEN RAISE EXCEPTION 'Passage counts differ from filing evidence'; END IF;
    IF EXISTS (
        SELECT FROM windows_in w JOIN features_in f USING (accession)
        WHERE (w.prior_accession, w.ticker, w.report_date, w.cik, w.accepted_at,
               w.added_share, w.removed_share, w.partial_current_share, w.partial_prior_share,
               w.relative_length_change, w.tfidf_cosine_distance, w.negative_share_change, w.uncertainty_share_change)
              IS DISTINCT FROM (f.prior_accession, f.ticker, f.report_date, f.cik, f.accepted_at,
               f.added_share, f.removed_share, f.partial_current_share, f.partial_prior_share,
               f.relative_length_change, f.tfidf_cosine_distance, f.negative_share_change, f.uncertainty_share_change)
    ) THEN RAISE EXCEPTION 'Forecast inputs differ from filing text features'; END IF;
    IF EXISTS (
        SELECT FROM study.filing_pairs pair
        JOIN public.filings f USING (accession)
        JOIN public.filings prior ON prior.accession = pair.prior_accession
        JOIN public.companies co ON co.cik = f.cik
        JOIN features_in w ON w.accession = pair.accession
        WHERE f.cik <> prior.cik OR prior.accepted_at >= f.accepted_at
           OR f.report_date - prior.report_date NOT BETWEEN 350 AND 380
           OR (w.cik, w.ticker, w.accepted_at, w.report_date, w.prior_accession)
               IS DISTINCT FROM (f.cik, co.ticker, f.accepted_at, f.report_date, prior.accession)
    ) THEN RAISE EXCEPTION 'Filing identity or fiscal period mismatch'; END IF;
    IF EXISTS (
        SELECT FROM windows_in w LEFT JOIN predictions_in p USING (accession)
        WHERE (w.split IN ('validation','test') AND NOT w.purged) <> (p.accession IS NOT NULL)
           OR (p.accession IS NOT NULL AND
               (p.ticker, p.forecast_session, p.split, p.forward_volatility_60d, p.trailing_volatility)
               IS DISTINCT FROM (w.ticker, w.forecast_session, w.split, w.forward_volatility_60d, w.stock_volatility_60d))
    ) THEN RAISE EXCEPTION 'Prediction coverage or target mismatch'; END IF;
    IF EXISTS (
        SELECT FROM study.paragraph_changes ch
        CROSS JOIN LATERAL unnest(ch.overlap_in_opposite_paragraphs) link(n)
        LEFT JOIN study.paragraphs p ON p.paragraph = link.n AND p.accession =
            CASE WHEN ch.status = 'partial_current' THEN ch.prior_accession ELSE ch.accession END
        WHERE p.paragraph IS NULL
    ) THEN RAISE EXCEPTION 'Unresolved partial-overlap paragraph'; END IF;
END $$;
\ir check_price_windows.sql
COMMIT;
