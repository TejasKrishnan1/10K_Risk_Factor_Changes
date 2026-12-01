-- load.py sends one CSV row per filing to psql's standard input.
CREATE TEMP TABLE pilot_import (
    accession TEXT PRIMARY KEY,
    cik BIGINT NOT NULL,
    ticker TEXT NOT NULL,
    report_date DATE NOT NULL,
    filing_date DATE NOT NULL,
    accepted_at TIMESTAMPTZ NOT NULL,
    source_url TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    section_text TEXT NOT NULL,
    word_count INTEGER NOT NULL,
    extraction_status TEXT NOT NULL
) ON COMMIT DROP;

\copy pilot_import FROM pstdin WITH (FORMAT csv, ENCODING 'UTF8')

INSERT INTO companies (cik, ticker)
SELECT DISTINCT cik, ticker FROM pilot_import
ON CONFLICT (cik) DO UPDATE SET ticker = EXCLUDED.ticker;

INSERT INTO filings (
    accession, cik, report_date, filing_date, accepted_at, source_url, raw_path
)
SELECT accession, cik, report_date, filing_date, accepted_at, source_url, raw_path
FROM pilot_import
ON CONFLICT (accession) DO UPDATE SET
    cik = EXCLUDED.cik,
    report_date = EXCLUDED.report_date,
    filing_date = EXCLUDED.filing_date,
    accepted_at = EXCLUDED.accepted_at,
    source_url = EXCLUDED.source_url,
    raw_path = EXCLUDED.raw_path;

INSERT INTO risk_sections (accession, section_text, word_count, extraction_status)
SELECT accession, section_text, word_count, extraction_status
FROM pilot_import
ON CONFLICT (accession) DO UPDATE SET
    section_text = EXCLUDED.section_text,
    word_count = EXCLUDED.word_count,
    extraction_status = EXCLUDED.extraction_status;

-- Show the saved result for each filing in this batch.
SELECT c.ticker, f.report_date, f.accession, s.word_count, s.extraction_status
FROM pilot_import AS p
JOIN filings AS f ON f.accession = p.accession
JOIN companies AS c ON c.cik = f.cik
JOIN risk_sections AS s ON s.accession = f.accession
ORDER BY c.ticker, f.report_date;