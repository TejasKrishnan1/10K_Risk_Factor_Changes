-- Called inside the snapshot load transaction. Check all four saved market variables
-- from adjusted closes, including the first and last sessions in each return window.
CREATE TEMP TABLE window_check ON COMMIT DROP AS
WITH returns AS (
    SELECT ticker, session, adjusted_close,
           ln(adjusted_close / lag(adjusted_close) OVER history) AS daily_return,
           adjusted_close / lag(adjusted_close, 20) OVER history - 1 AS recent_return,
           lag(session, 60) OVER history AS first_session
    FROM study.daily_prices
    WINDOW history AS (PARTITION BY ticker ORDER BY session)
), rolling AS (
    SELECT ticker, session, first_session, recent_return,
           stddev_samp(daily_return) OVER (
               PARTITION BY ticker ORDER BY session ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
           ) * sqrt(252.0::float8) AS volatility
    FROM returns
)
SELECT w.accession,
       w.trailing_start = past.first_session AND w.trailing_start = market.first_session
           AND w.forecast_session = future.first_session AND w.forecast_session = market_future.first_session
           AS dates_match,
       abs(w.stock_volatility_60d - past.volatility) AS stock_vol_error,
       abs(w.stock_return_20d - past.recent_return) AS stock_return_error,
       abs(w.spy_volatility_60d - market.volatility) AS market_vol_error,
       abs(w.forward_volatility_60d - future.volatility) AS outcome_error
FROM study.forecast_windows w
LEFT JOIN rolling past ON (past.ticker, past.session) = (w.ticker, w.cutoff_session)
LEFT JOIN rolling market ON (market.ticker, market.session) = ('SPY', w.cutoff_session)
LEFT JOIN rolling future ON (future.ticker, future.session) = (w.ticker, w.outcome_end)
LEFT JOIN rolling market_future ON (market_future.ticker, market_future.session) = ('SPY', w.outcome_end);

DO $$
BEGIN
    IF EXISTS (
        SELECT FROM window_check WHERE (dates_match AND stock_vol_error < 1e-8 AND stock_return_error < 1e-8
            AND market_vol_error < 1e-8 AND outcome_error < 1e-8) IS NOT TRUE
    ) THEN RAISE EXCEPTION 'Adjusted prices do not reproduce the saved forecasting windows'; END IF;
END $$;
