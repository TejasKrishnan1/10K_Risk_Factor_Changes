SELECT (SELECT count(*) FROM public.risk_sections) AS base_sections,
       (SELECT count(*) FROM study.filing_pairs) AS annual_pairs,
       (SELECT count(*) FROM study.paragraphs) AS distinct_paragraphs,
       (SELECT count(*) FROM study.paragraph_changes) AS comparison_rows,
       (SELECT count(*) FROM study.daily_prices) AS daily_prices,
       (SELECT count(*) FROM study.text_features) AS text_feature_rows,
       (SELECT count(*) FROM study.forecast_windows) AS forecast_windows,
       (SELECT count(DISTINCT accession) FROM study.model_predictions) AS predicted_filings,
       (SELECT count(*) FROM study.model_predictions) AS predictions;
