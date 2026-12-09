# 10-K risk disclosures and future stock volatility

[**Open the live filing explorer**](https://ten-k-filings-tejas.fresh-gull-3497.chatgpt.site/) · [Run locally](#run-the-explorer)

Apple’s 2024 10-K added a paragraph explaining how EU rules changed app distribution and payments. The explorer opens on that paragraph. Search 18,152 changed passages across 214 filing pairs, read the original filings, and compare each forecast with what happened next. **Study findings** and **Alphabet analyst note** open in separate views.

**Did the wording help predict volatility?** Across 112 test filings, recent stock volatility gave the closest forecast, with an average error of 8.04 annualized volatility points. The model using prices and disclosure changes averaged 11.13 points. Most of its improvement over the price-only regression came from one Carvana filing.

[![Apple’s added EU disclosure and its three volatility forecasts alongside the realized 21.8%](demo/filing-explorer.jpg)](https://ten-k-filings-tejas.fresh-gull-3497.chatgpt.site/)

## Study design

The study expanded from a 10-company pilot to a roster of 60 companies in information technology, consumer staples, and consumer discretionary. Across 471 pairs of consecutive annual filings, the analysis measures paragraph additions and removals, changes in wording, and shifts in negative and uncertainty language. Each comparison uses the SEC acceptance timestamp to align the disclosure with price data available at filing.

We trained the models on 2016–2020 filings, selected the Ridge regression penalties on 2021–2022 filings, and evaluated all three forecasts on the same 112 filings from 2023–2024. Training and validation observations were excluded when their outcome windows extended into the next period.

## Results

| Forecast | Test mean absolute error (annualized volatility points) |
| --- | ---: |
| Trailing 60-session stock volatility | **8.04** |
| Ridge regression with stock and market price features | 12.68 |
| Ridge regression with price and disclosure features | 11.13 |

Adding disclosure features reduced absolute error for 46 test filings and increased it for 66. Carvana's 2023 filing accounted for most of the average improvement. Excluding that observation reduced the gain over the price-only model from 1.54 volatility points to 0.12. [Forecasts by filing](evidence/filing_forecasts.csv)

The extent of rewriting also showed little relationship with subsequent increases in volatility. Among the 28 test filings with the largest share of changed paragraphs, volatility rose for 16. Among the 28 with the smallest share, it rose for 15. These results concern forecast accuracy and do not establish a causal effect on stock prices.

## Applications

**Equity research.** The explorer helps analysts identify a specific revision and review it in the context of both original filings. For example, Apple's 2024 filing added a paragraph describing changes to app distribution in the EU under the Digital Markets Act. The side-by-side view distinguishes that new disclosure from edits to existing language. [Apple filing example](evidence/filing_trace_example.csv)

**Risk analysis.** A risk team can examine whether the additional disclosure data improved a particular forecast. For the same Apple filing, the price-only model forecast 24.4% annualized volatility. Adding text lowered the forecast to 23.3%, closer to the realized 21.8%. The trailing-volatility benchmark, at 20.1%, provides a reference for both estimates.

For a comparison beyond the study period, select **Alphabet analyst note** in the explorer sidebar. It pairs Alphabet’s FY2024 warning about investment returns with its FY2025 discussion of long-term contracts and unused AI and cloud capacity. Both excerpts link directly to Item 1A.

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

Open the **Local URL** shown in the terminal. The explorer opens on Apple’s added EU app distribution and payment disclosure. The original filings and forecasts appear below it. Choose **Edited** in the sidebar to compare wording, or select another company and filing. Select **Load all changed passages** to see the full side-by-side comparison. The included passage bundle covers every filing in the explorer and works offline after setup. Press **Ctrl+C** to stop the app.

Choose **Search changed passages** to look for a keyword or phrase in either year's text. You can search all companies or filter by ticker or company name. For example, select **AAPL** and search for `alternative payment processing` to find Apple’s 2024 disclosure. Select a matching filing and passage to read it alongside links to both 10-Ks.

## Verify the results

With the same environment active, run `python verify_results.py`. It refits the models and checks all six results tables using the included data. For a rebuild starting with SEC filings and daily prices, follow the [reproduction guide](REPRODUCE.md).
