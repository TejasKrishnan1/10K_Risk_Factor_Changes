-- Check the size and completeness of the two-company pilot.
SELECT
    (SELECT COUNT(*) FROM companies) AS companies,
    (SELECT COUNT(*) FROM filings) AS filings,
    (SELECT COUNT(*) FROM risk_sections) AS risk_sections,
    (
        SELECT COUNT(*)
        FROM filings AS f
        LEFT JOIN risk_sections AS s ON s.accession = f.accession
        WHERE s.accession IS NULL
    ) AS filings_missing_item_1a,
    (
        SELECT COUNT(*)
        FROM risk_sections
        WHERE extraction_status = 'review_short'
    ) AS sections_flagged_short;