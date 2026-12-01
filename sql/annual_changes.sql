-- Compare each company's Item 1A word count with its previous annual filing.
WITH filing_history AS (
    SELECT
        c.ticker,
        f.report_date,
        s.word_count,
        LAG(f.report_date) OVER company_history AS prior_report_date,
        LAG(s.word_count) OVER company_history AS prior_words
    FROM companies AS c
    JOIN filings AS f ON f.cik = c.cik
    JOIN risk_sections AS s ON s.accession = f.accession
    WINDOW company_history AS (
        PARTITION BY f.cik
        ORDER BY f.report_date, f.accepted_at, f.accession
    )
)
SELECT
    ticker,
    prior_report_date,
    report_date,
    prior_words,
    word_count AS current_words,
    word_count - prior_words AS change_words,
    ROUND(100.0 * (word_count - prior_words) / prior_words, 2) AS change_pct
FROM filing_history
WHERE report_date - prior_report_date BETWEEN 350 AND 380
ORDER BY ticker, report_date;