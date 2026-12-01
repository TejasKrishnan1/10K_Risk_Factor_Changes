BEGIN;

CREATE TABLE IF NOT EXISTS companies (
    cik BIGINT PRIMARY KEY,
    ticker TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS filings (
    accession TEXT PRIMARY KEY,
    cik BIGINT NOT NULL REFERENCES companies(cik),
    report_date DATE NOT NULL,
    filing_date DATE NOT NULL,
    accepted_at TIMESTAMPTZ NOT NULL,
    source_url TEXT NOT NULL,
    raw_path TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS filings_company_period
    ON filings (cik, report_date);

CREATE TABLE IF NOT EXISTS risk_sections (
    accession TEXT PRIMARY KEY REFERENCES filings(accession),
    section_text TEXT NOT NULL CHECK (length(trim(section_text)) > 0),
    word_count INTEGER NOT NULL CHECK (word_count > 0),
    extraction_status TEXT NOT NULL
        CHECK (extraction_status IN ('ok', 'review_short'))
);

COMMIT;