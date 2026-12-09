# Can a company's risk warnings tell us how much its stock will swing?

Each year, U.S. public companies describe what could go wrong with their business in the **Risk Factors** section of their annual report (10-K, Item 1A). This project shows exactly what changed from one year to the next. It also tests whether those edits help predict how widely a stock's price swings over the next 60 trading days. That measure is called **volatility**.

**The most accurate forecast assumed each stock would stay about as volatile as it had been over the previous 60 trading days.** [Run the explorer](#run-the-explorer)

## What did we find?

We started with 10 companies, expanded to 60 across three sectors, and compared 471 pairs of annual filings. We saved 112 filings from 2023–2024 for the final test.

| Forecast | Average error on the test |
| --- | ---: |
| Use the stock's volatility over the previous 60 trading days | **8.04 points** |
| Use a model based on stock and market prices | 12.68 points |
| Add changes in the company's risk warnings to that model | 11.13 points |

Predicting 28% annualized volatility when the actual figure is 20% gives an error of 8 points. Adding text helped on **46 filings** and hurt on **66**. One large improvement for Carvana in 2023 accounted for most of the average gain. [Forecasts by filing](evidence/filing_forecasts.csv)

**Did bigger rewrites signal bigger swings?** Of the 28 test filings with the most paragraph changes, 16 stocks became more volatile. Of the 28 with the fewest changes, 15 did. That one-stock difference gives little reason to treat heavy editing as a warning sign. The study measures swings in either direction.

## What can you use it for?

- **Find a change worth investigating.** An analyst following Apple can jump to the paragraph it added in 2024 about distributing apps in the EU, then open the SEC filing to read it in context. [Apple example](evidence/filing_trace_example.csv)
- **Check a forecast against reality.** For that filing, recent volatility suggested **20.1%**, the model using prices and text predicted **23.3%**, and actual volatility was **21.8%**. A risk team can make the same comparison for other companies in the explorer.

## Run the explorer

On Mac or Linux, use Git and Python 3.12. Open a terminal and run the commands below. If you already have the project open in VS Code, skip the first two lines.

```sh
git clone https://github.com/TejasKrishnan1/10K_Risk_Factor_Changes.git
cd 10K_Risk_Factor_Changes
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run filing_explorer.py
```

Open the **Local URL** shown in the terminal. Try **Apple → November 1, 2024 → Added** for the EU app paragraph, or choose **Edited** to see individual word changes. The saved examples work offline after setup. **Load all changed passages** can fetch the original filings from the SEC. Press **Ctrl+C** to stop the app.

## Verify the results

With the same environment active, run `python verify_results.py`. It refits the models and checks all six results tables using the included data. For a rebuild starting with SEC filings and daily prices, follow the [reproduction guide](REPRODUCE.md).
