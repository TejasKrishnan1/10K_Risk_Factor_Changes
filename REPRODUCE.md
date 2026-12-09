# Reproduce the 10-K study

Start in the repository folder with the Python environment active. The [README](README.md#run-the-explorer) has the setup commands. On Windows, create the environment with `py -3.12 -m venv .venv` and activate it in PowerShell with `.\.venv\Scripts\Activate.ps1`. Then use the same `python -m pip` and `python -m streamlit` commands.

## 1. Check the published forecasts

```sh
python -m unittest discover -s tests
python verify_results.py
```

The verifier starts with the 471 rows in `evidence/forecast_dataset.csv`. It fits the models again and compares the results with the six published CSVs, including all 214 validation and test forecasts. It checks identifiers, counts, table dimensions and row order exactly. It allows an absolute difference of up to `1e-10` in calculated floating-point values because numerical libraries can round the final digits differently. A mismatch makes the command exit with an error. This check needs neither database setup nor an internet connection after installation.

## 2. Rebuild the dataset from the original inputs

Use a fresh checkout for a rebuild. These scripts write intermediate files under `data/` and replace some derived CSVs under `evidence/`. Use the committed filing manifest to keep the original sample fixed.

**Filings.** With the original 562 HTML files in `data/raw/`, start at `study_coverage.py`. To obtain them from SEC EDGAR, run the collector first and enter your name and email when prompted.

```sh
python collect.py --manifest study_filings_2016_2024.csv
python study_coverage.py
python match_paragraphs.py
python filing_text_features.py
```

The last command downloads and checks the pinned 2014 Loughran–McDonald finance dictionary. For an offline copy, use `python filing_text_features.py --dictionary /path/to/dictionary.cat`. The study produced **532 usable sections**, **30 excluded filings** and **471 annual comparisons**. [Source filing URLs](study_filings_2016_2024.csv) · [Exclusion reasons](evidence/study_exclusions.csv)

**Prices.** If you have the original 61 compressed responses in `data/quotes/`, start at the second command. Otherwise the collector requests daily prices for the 60 stocks and SPY from Yahoo Finance.

```sh
python collect_prices.py
python price_coverage.py --check
python forecast_dataset.py
python verify_results.py
```

The price check compares the dates and values against the saved series hashes before writing `data/daily_prices.csv`. The published snapshot contains **166,166 prices**. Yahoo can revise adjusted prices. If a new download fails this check, reproducing the original price panel requires the original cache. The [published forecasting dataset](evidence/forecast_dataset.csv) remains sufficient for step 1. [Price sources and hashes](evidence/price_sources.csv)

To write fresh copies of the model output tables after verifying against the published copies, run `python compare_forecasts.py` and `python explain_forecasts.py`.

## 3. Rebuild the PostgreSQL database

Use a running PostgreSQL 15+ server with `psql` and `createdb` available in the terminal. Run `createdb risk_pilot` once for a new database. The commands below use the local files generated in step 2 and the saved model predictions. Reloading replaces the derived tables under the `study` schema in one transaction.

```sh
psql -X -d risk_pilot -v ON_ERROR_STOP=1 -f sql/schema.sql
python load.py --manifest data/study_usable_filings.csv
psql -X -d risk_pilot -f sql/load_study.sql
psql -X -q -d risk_pilot --csv -f sql/study_counts.sql
```

Expect **471 filing pairs**, **66,416 distinct paragraphs**, **166,166 daily prices** and **642 predictions** (three per held-out filing). The SQL loader recalculates the price measures and realized volatility before committing. If `psql` is missing on a Mac using Postgres.app, open its SQL terminal or add its command-line tools to your shell's PATH. [Expected database counts](evidence/relational_load_check.csv)

To inspect Apple's November 2024 filing and time the price lookup, use the following commands.

```sh
psql -X -q -d risk_pilot --csv -v accession=0000320193-24-000123 -f sql/filing_trace.sql > apple_trace.csv
psql -X -q -d risk_pilot --csv -f sql/price_index_benchmark.sql
```

The trace returns 40 changed passages. Current paragraph 88 is the added EU app distribution disclosure. The benchmark measures the same 61-price lookup before and after indexing a temporary table. Execution times vary by machine. [Example trace row](evidence/filing_trace_example.csv) · [Recorded benchmark](evidence/price_index_benchmark.csv)

## What was verified

A fresh GitHub clone and a new Python 3.12.16 environment installed from `requirements.txt` passed all 30 tests. With only the files in the clone, the explorer opened Apple's reviewed example and the verifier matched all six model tables. The clean install used NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.2, scikit-learn 1.9.1, exchange-calendars 4.11.2 and Streamlit 1.68.0.

A second clean checkout started with the 562 cached SEC originals, the 61 cached Yahoo responses, the committed manifests and the checksum-verified dictionary. It regenerated the sections, paragraph matches, daily prices, text features and forecasting dataset. The forecasting dataset matched the published CSV byte for byte. Across the six recalculated model tables, the largest absolute numerical difference was below `1e-14`. A fresh PostgreSQL 16.2 database reproduced the published counts and the added Apple paragraph with its forecasts. A new live Yahoo download may use a different price vintage.

## How the numbers were built

| Decision | Study rule |
| --- | --- |
| Company sample | The 10-company pilot expanded to 20 companies each in information technology, consumer staples and consumer discretionary. The fixed roster and available filing histories limit how far the findings generalize. |
| Filings | Original 10-Ks accepted in 2016–2024 plus available predecessors. A section needed both boundaries and at least 1,500 words. Consecutive fiscal year ends had to be 350–380 days apart. |
| Wording | The matcher finds identical paragraphs first, including reordered passages, then pairs edits using neighboring word and punctuation tokens. Unpaired passages sharing a run of 12 normalized words receive a partial-overlap label. Major paraphrases can look like additions and removals. |
| Model inputs | The price model uses recent stock volatility, 20-session stock return and recent SPY volatility. The text model adds paragraph turnover and overlap, length change, wording distance, and changes in negative and uncertainty word shares. The vocabulary weights freeze after training. |
| Forecast timing | Price inputs end at the last close strictly before SEC acceptance. The forecast starts at the close of the first session whose open follows acceptance. The target uses the sample standard deviation of the next 60 daily log returns multiplied by the square root of 252. Prices are adjusted for splits and dividends. |
| Fair comparison | Train on 2016–2020 (240 filings), choose Ridge penalties on 2021–2022 (102), then test on 2023–2024 (112). Seventeen training or validation outcomes extended into the next split and were excluded. Each model is scored on the same filings, with one vote per filing. |

**Reading the evidence.** The SEC accession number identifies a filing. Each features row also records its predecessor's accession. The SQL schema ties these to passages, prices, and predictions. Volatility and its errors are decimals in CSVs; multiply by 100 for the units in the README. [Database tables](sql/study_schema.sql) · [Filing features](evidence/filing_text_features.csv) · [30 manually reviewed extraction boundaries](evidence/item_1a_boundary_review.csv) · [Dictionary source](https://sraf.nd.edu/loughranmcdonald-master-dictionary/)

**Counting edits.** To compare the most and least edited filings in the README, rank the 112 test pairs by the fraction of paragraphs with changes across both years using `1 - 2 × unchanged_count / (prior_paragraphs + current_paragraphs)`. In each group of 28, count the filings where forward volatility exceeded trailing stock volatility.

**Why the text result is uncertain.** The model using disclosure text did worse during validation. On the final test it beat the price-only model by 1.54 points on average, falling to 0.12 if Carvana's 2023 filing is left out. Comparing both models at the same Ridge penalty gives a 0.29-point gain; the 95% interval from resampling issuers includes zero. These are historical forecasts from three sectors. Shared market events can move several companies together. [Feature comparisons](evidence/disclosure_ablations.csv) · [Sector and year results](evidence/disclosure_group_errors.csv)

The [development notes at the database milestone](https://github.com/TejasKrishnan1/10K_Risk_Factor_Changes/blob/98db1f8d411edef0addc1b475299a472b618b7ad/README.md) preserve the pilot commands, detailed matching rules, feature definitions and worked examples.
