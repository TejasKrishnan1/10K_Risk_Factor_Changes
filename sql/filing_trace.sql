-- One result per changed passage. Override the default with -v accession=...
\if :{?accession}
\else
\set accession '0000320193-24-000123'
\endif
WITH predictions AS (
    SELECT accession,
           max(predicted_volatility) FILTER (WHERE model = 'price_ridge') AS price_forecast,
           max(predicted_volatility) FILTER (WHERE model = 'price_text_ridge') AS price_text_forecast
    FROM study.model_predictions WHERE accession = :'accession'
    GROUP BY accession
)
SELECT w.ticker, f.accepted_at, ch.prior_accession, f.accession, f.source_url,
       ch.status, ch.prior_paragraph, old.wording AS prior_text,
       ch.current_paragraph, new.wording AS current_text, ch.overlap_in_opposite_paragraphs,
       tf.added_share, tf.removed_share, tf.tfidf_cosine_distance,
       w.forecast_session, px.adjusted_close AS forecast_adjusted_close, w.outcome_end,
       pred.price_forecast, pred.price_text_forecast, w.forward_volatility_60d AS realized_volatility
FROM public.filings f
JOIN study.forecast_windows w USING (accession)
JOIN study.text_features tf USING (accession)
JOIN study.paragraph_changes ch USING (accession)
LEFT JOIN predictions pred USING (accession)
JOIN study.daily_prices px ON (px.ticker, px.session) = (w.ticker, w.forecast_session)
LEFT JOIN study.paragraphs old ON (old.accession, old.paragraph) = (ch.prior_accession, ch.prior_paragraph)
LEFT JOIN study.paragraphs new ON (new.accession, new.paragraph) = (ch.accession, ch.current_paragraph)
WHERE f.accession = :'accession' AND ch.status <> 'unchanged'
ORDER BY ch.current_paragraph NULLS LAST, ch.prior_paragraph;
