-- Derived data for the expanded study. Base filings remain in public.
CREATE SCHEMA IF NOT EXISTS study;

CREATE TABLE IF NOT EXISTS study.daily_prices (
    ticker text NOT NULL,
    session date NOT NULL,
    close double precision NOT NULL CHECK (close > 0 AND close < 'Infinity'),
    adjusted_close double precision NOT NULL CHECK (adjusted_close > 0 AND adjusted_close < 'Infinity'),
    PRIMARY KEY (ticker, session)
);

CREATE TABLE IF NOT EXISTS study.filing_pairs (
    accession text PRIMARY KEY REFERENCES public.risk_sections(accession),
    prior_accession text NOT NULL REFERENCES public.risk_sections(accession),
    CHECK (prior_accession <> accession),
    UNIQUE (accession, prior_accession)
);

CREATE TABLE IF NOT EXISTS study.paragraphs (
    accession text NOT NULL REFERENCES public.risk_sections(accession),
    paragraph integer NOT NULL CHECK (paragraph > 0),
    first_line integer NOT NULL CHECK (first_line > 0),
    last_line integer NOT NULL CHECK (last_line >= first_line),
    wording text NOT NULL CHECK (length(wording) > 0),
    PRIMARY KEY (accession, paragraph)
);

CREATE TABLE IF NOT EXISTS study.paragraph_changes (
    accession text NOT NULL,
    prior_accession text NOT NULL,
    current_paragraph integer,
    prior_paragraph integer,
    status text NOT NULL,
    similarity double precision CHECK (similarity BETWEEN 0 AND 1),
    overlap_in_opposite_paragraphs integer[] NOT NULL,
    FOREIGN KEY (accession, prior_accession) REFERENCES study.filing_pairs(accession, prior_accession),
    FOREIGN KEY (accession, current_paragraph) REFERENCES study.paragraphs,
    FOREIGN KEY (prior_accession, prior_paragraph) REFERENCES study.paragraphs,
    UNIQUE (accession, current_paragraph),
    UNIQUE (accession, prior_paragraph),
    CHECK ((status IN ('unchanged', 'edited') AND prior_paragraph IS NOT NULL AND current_paragraph IS NOT NULL AND similarity IS NOT NULL)
        OR (status IN ('added', 'partial_current') AND prior_paragraph IS NULL AND current_paragraph IS NOT NULL AND similarity IS NULL)
        OR (status IN ('removed', 'partial_prior') AND current_paragraph IS NULL AND prior_paragraph IS NOT NULL AND similarity IS NULL)),
    CHECK ((status IN ('partial_current', 'partial_prior')) = (cardinality(overlap_in_opposite_paragraphs) > 0))
);

CREATE TABLE IF NOT EXISTS study.text_features (
    accession text PRIMARY KEY REFERENCES study.filing_pairs,
    added_share double precision NOT NULL CHECK (added_share BETWEEN 0 AND 1),
    removed_share double precision NOT NULL CHECK (removed_share BETWEEN 0 AND 1),
    partial_current_share double precision NOT NULL CHECK (partial_current_share BETWEEN 0 AND 1),
    partial_prior_share double precision NOT NULL CHECK (partial_prior_share BETWEEN 0 AND 1),
    relative_length_change double precision NOT NULL,
    tfidf_cosine_distance double precision NOT NULL,
    negative_share_change double precision NOT NULL,
    uncertainty_share_change double precision NOT NULL
);

CREATE TABLE IF NOT EXISTS study.forecast_windows (
    accession text PRIMARY KEY REFERENCES study.text_features,
    ticker text NOT NULL,
    sector text NOT NULL,
    trailing_start date NOT NULL,
    cutoff_session date NOT NULL,
    forecast_session date NOT NULL,
    outcome_end date NOT NULL,
    split text NOT NULL CHECK (split IN ('train', 'validation', 'test')),
    purged boolean NOT NULL,
    stock_volatility_60d double precision NOT NULL,
    stock_return_20d double precision NOT NULL,
    spy_volatility_60d double precision NOT NULL,
    forward_volatility_60d double precision NOT NULL,
    CHECK (trailing_start < cutoff_session AND cutoff_session < forecast_session AND forecast_session < outcome_end),
    FOREIGN KEY (ticker, trailing_start) REFERENCES study.daily_prices,
    FOREIGN KEY (ticker, cutoff_session) REFERENCES study.daily_prices,
    FOREIGN KEY (ticker, forecast_session) REFERENCES study.daily_prices,
    FOREIGN KEY (ticker, outcome_end) REFERENCES study.daily_prices
);

CREATE TABLE IF NOT EXISTS study.model_predictions (
    accession text NOT NULL REFERENCES study.forecast_windows,
    model text NOT NULL CHECK (model IN ('trailing_volatility', 'price_ridge', 'price_text_ridge')),
    predicted_volatility double precision NOT NULL CHECK (predicted_volatility >= 0 AND predicted_volatility < 'Infinity'),
    PRIMARY KEY (accession, model)
);
