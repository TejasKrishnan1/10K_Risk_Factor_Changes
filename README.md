## Interim pilot

The pilot covers Apple's and Costco's fiscal 2023 and 2024 Form 10-K filings.
It compares the length of Item 1A, where each company describes its risk factors.

| Company | 2023 words | 2024 words | Net change |
|---|---:|---:|---:|
| Apple | 9,790 | 9,909 | +119 (+1.22%) |
| Costco | 5,812 | 5,914 | +102 (+1.75%) |

Apple added more words, while Costco had the larger percentage increase. Word
counts alone cannot tell us whether a company introduced a new risk or rewrote
an existing paragraph. Comparing the language and testing its relationship to
future volatility are the next steps.

## Reproduce the pilot

Use Python 3 and a running PostgreSQL server with `psql` available in your
terminal. Run the commands from the repository root. Create the project
database once:

```sh
createdb risk_pilot
```

Then run:

```sh
python3 collect.py
python3 extract.py
psql -d risk_pilot -v ON_ERROR_STOP=1 -f sql/schema.sql
python3 load.py
psql -d risk_pilot -v ON_ERROR_STOP=1 -f sql/quality.sql
psql -d risk_pilot -v ON_ERROR_STOP=1 -f sql/annual_changes.sql
```

The collector asks for a name and email for the SEC request. It saves the HTML
filings in `data/raw/`. The extractor writes one Item 1A text file per filing
to `data/sections/`. The SEC accession number connects each text file to its
filing in PostgreSQL.

The pilot produces four filing records and two year-over-year comparisons.
The saved query results are in `evidence/quality.csv` and
`evidence/annual_changes.csv`.

## List filings for the 10-company pilot

Run `python3 list_pilot_filings.py` and enter your name and contact email, or
set `SEC_USER_AGENT` before running it. The script reads `pilot_companies.csv`
and writes `pilot_filings_2023_2024.csv` using the same columns as
`pilot_filings.csv`. It selects original 10-Ks by the calendar year the SEC
accepted them in New York. The fiscal period end and filing date are recorded
separately.

For the historical pilot, run `python3 list_pilot_filings.py --historical`.
It reads recent and archived SEC submissions and writes
`pilot_filings_2016_2024.csv`, with one row per accession. For each company,
it includes the 10-Ks accepted from 2016 through 2024 plus the most recent
earlier fiscal period disclosed before the window. That extra filing supplies
the comparison for the first in-range report.

`evidence/pilot_history_coverage.csv` lists each company's in-range count and
the accession numbers of its first filing and predecessor. It flags a missing
predecessor, a company with no in-range filings, or a gap outside the 350–380
days used by the annual comparison query.

## Process a selected filing list

After creating the database and tables as shown above, pass the same CSV to
each step. For example, to process the historical pilot:

```sh
python3 collect.py --manifest pilot_filings_2016_2024.csv
python3 extract.py --manifest pilot_filings_2016_2024.csv
python3 load.py --manifest pilot_filings_2016_2024.csv
```

You can also use `pilot_filings_2023_2024.csv` or a subset with the same
columns. Without `--manifest`, each script uses the original four filings.
Raw HTML and extracted sections are saved by accession number, so overlapping
lists can reuse downloads and update the same PostgreSQL records.

## Item 1A boundary review

The [boundary review](evidence/item_1a_boundary_review.csv) covers 30 of the
100 historical pilot filings. For each of the ten issuers, the sample includes
one filing from each acceptance-year band (2015–2017, 2018–2021 and 2022–2024).
Within each band, the selection cycles through the years in ticker order.

A pass means the extract starts immediately after the substantive Item 1A
heading, includes the final risk passage, and stops before the next item.
For each row, the opening and closing excerpts were checked against the
surrounding headings in the original HTML. A second HTML parser also matched
the full text between those excerpts after normalizing Unicode and ignoring
whitespace and case. The SHA-256 identifies the exact extracted text file.

All 30 passed the boundary check and ended before Item 1B. Eight retained
page numbers or footer text after the last risk sentence. The CSV records
those cases separately because layout text can affect year-over-year word
counts. The other 70 filings have not had this boundary review.

## Expanded filing sample

[The study roster](study_companies.csv) retains the ten pilot companies and
includes 20 issuers each in information technology, consumer staples and
consumer discretionary. This is a fixed convenience sample. Filing history
follows each listed CIK, so coverage can start late for a newer registrant.
The roster does not reconstruct historical sector membership.

The [filing manifest](study_filings_2016_2024.csv) covers original 10-Ks
accepted in 2016–2024 and the available predecessor for each issuer.
[History coverage](evidence/study_history_coverage.csv) records the first
filing and predecessor by company. To rebuild the study from the repository
root with the PostgreSQL schema installed:

```sh
python3 list_pilot_filings.py --study
python3 collect.py --manifest study_filings_2016_2024.csv
python3 study_coverage.py
python3 load.py --manifest data/study_usable_filings.csv
```

The coverage step saves extracted text and the usable filing list under
`data/`. It counts a section as usable when the extractor finds both headings
and returns at least 1,500 words, the pilot's short-section review threshold.
[Exclusions](evidence/study_exclusions.csv) identify the accession and reason.
[Issuer coverage](evidence/study_coverage.csv) counts consecutive usable
filings with fiscal period ends 350–380 days apart. Boundary review covers
the 30 filings documented above.

The manifest contains 510 in-range filings and 52 predecessor filings.
Of the 562 documents, 532 passed the automated screen across 58 issuers,
yielding 471 annual pairs. Twenty extracts were shorter than 1,500 words,
and the extractor could not locate Item 1A in ten filings. All ten Clorox
filings and all ten Expedia filings were excluded. The [database load
check](evidence/study_load_check.csv) records identical counts after both
loads into a fresh study database.

## Match Item 1A paragraphs across years

After running the expanded filing study, use Python 3.10 or later:

```sh
python3 -m pip install -r requirements.txt
python3 match_paragraphs.py
python3 -m unittest discover -s tests
```

`data/paragraph_matches.csv` identifies both filings by accession and each
passage by its one-based paragraph number, line range in `data/sections/`,
and wording. Filter by ticker and the current accession to inspect one annual
pair. Only adjacent eligible filings 350–380 fiscal days apart are compared,
and the earlier filing must already have been accepted.

Paragraph boundaries come from the original HTML, aligned to the saved Item
1A text. Headings and short disclosures are retained. Source line wraps and
inline spacing do not start new paragraphs. For positioned HTML, runs with the
same emphasis and a vertical step of 0–20 pixels are grouped. Recognized
standalone page furniture is dropped. A lowercase continuation across a
removed footer rejoins an unfinished passage. Unusual layouts can still split
or join passages differently across years.

Matching uses only the two filings in a pair:

1. Match exact text after normalizing case, typographic quotes, Unicode and
   whitespace. Search the entire section, so a reordered paragraph keeps its
   match. Pair repeated identical occurrences in filing order.
2. For remaining passages, score overlap of adjacent token pairs, including
   punctuation and numbers. The score is twice the shared count divided by the
   two counts combined. Keep candidates scoring at least 0.65 with four shared
   token pairs. Choose the one-to-one assignment with maximum total score.
   These matches are labeled `edited`; the score measures wording overlap.
3. For unpaired passages, search the entire opposite filing for runs of at
   least 12 identical normalized words. `partial_current` and `partial_prior`
   list the opposite paragraph numbers that share wording. This can reveal
   splits, merges or repeated boilerplate. Remaining passages are labeled
   `added` or `removed`. A substantial paraphrase can receive either label.

The [worked examples](evidence/paragraph_match_examples.csv) include an Apple
paragraph redistributed across multiple disclosures, a new Apple passage on
EU app distribution, and two Chipotle passages whose relative order reversed.
The full passage output is generated locally.
The examples also include nine edited matches spot-checked across three score
bands (0.65–<0.75, 0.75–<0.90 and 0.90–1). Within each band the three lowest
SHA-256 values of `accession/current_paragraph` determined the sample.
The notes describe what changed in each selected passage.

Across the 471 annual pairs, the matcher linked 33,954 unchanged and 16,238
edited passage pairs. Apple's 2023–2024 comparison illustrates the distinction:
2023 paragraph 13 shares wording with 2024 paragraphs 13, 14 and 16, while
2024 paragraph 88 on EU app distribution is classified as added.

## Filing-level disclosure features

[The feature table](evidence/filing_text_features.csv) has one row per annual
pair, keyed by the prior and current SEC accession numbers. After generating
the paragraph matches, run `python3 filing_text_features.py` to rebuild it.
For an offline run, pass `--dictionary PATH` with the same 2014 dictionary
file. Both paths check the file's SHA-256 before scoring.

| Columns | Meaning |
| --- | --- |
| `added_share`, `removed_share` | Added count divided by all current paragraphs, and removed count divided by all prior paragraphs. Each source paragraph appears once on its side. |
| `partial_current_share`, `partial_prior_share` | Share of each side that was unpaired but shared a run of at least 12 words with the opposite filing. These have their own counts and are excluded from the added and removed numerators. |
| `word_count_change`, `relative_length_change` | Current minus prior extracted section word count, and that difference divided by the prior count. Whitespace splitting preserves the original SQL word counts, including retained layout text. |
| `tfidf_cosine_distance`, `idf_documents` | One minus cosine similarity between the two cleaned sections, and the number of training documents used for that row's weights. Zero distance means the term-frequency profiles coincide in the fitted vocabulary. |
| `negative_share_change`, `uncertainty_share_change` | Current minus prior dictionary-word shares, expressed as fractions. Multiply by 100 for percentage points. Both sides' hits and token totals are available for inspection. |

TF-IDF and dictionary scoring use the original wording of every retained
passage, including headings, in its filing order. For TF-IDF, alphanumeric
tokens contribute their raw frequencies. An observed term receives weight
`1 + log((1 + N) / (1 + document_frequency))`. For a training row, only
current filings in eligible 2016–2020 pairs accepted by that row's SEC
timestamp enter the vocabulary and weights. Filings with the same timestamp
enter together. From 2021 onward the vocabulary and weights stay frozen at
249 documents. Unseen terms are ignored. An empty vector raises an error.
This is a filing-date split; outcome-window purging takes place when price
data are joined for forecasting.

Tone uses exact, case-insensitive matches against the negative and uncertainty
lists in the 2014 Loughran–McDonald dictionary. Each denominator counts runs
of English letters, including repeated words; numbers and punctuation act as
separators. Scores measure word use and do not account for negation.
[Dictionary authors and academic-use terms](https://sraf.nd.edu/loughranmcdonald-master-dictionary/) ·
[Pinned 2014 release copy](https://github.com/quanteda/quanteda.sentiment/blob/0f2a11a01afe41d02eecbe38af36f9e403e4dff3/sources/Loughran-McDonald/Loughran_and_McDonald_2014.cat)

For Apple's 2024 filing, one added paragraph out of 115 gives an added share
of 0.87%. One removed paragraph out of 112 gives a removed share of 0.89%.
Seven current and four prior paragraphs had partial overlap. The section
grew by 119 words. Negative-word hits rose from 455/9,998 to 465/10,124,
an increase of about 0.042 percentage points.

## Daily prices and filing windows

The price panel covers the 60 study stocks and SPY, the S&P 500 ETF used as
the market benchmark. The Yahoo Finance request spans January 2014 through
April 2025, providing a buffer around the 2016–2024 filing period. The
collector uses the study ticker for joins and the vendor ticker for downloads
(for example, `BF.B` maps to `BF-B`). The SEC CIK comes from the study roster.
Yahoo supplies the symbol, security name, instrument type, currency and time
zone. Historical prices follow the vendor's ticker series across name changes.

From the repository root, reconstruct the panel and verify it against the
saved evidence:

```sh
python3 -m pip install -r requirements.txt
python3 collect_prices.py
python3 price_coverage.py --check
```

The collector reuses completed responses in `data/quotes/` after an
interruption. The coverage script can run offline once the cache is complete.
It writes `data/daily_prices.csv`, keyed by study ticker and exchange session,
with both the vendor close and the split- and dividend-adjusted close.
Use ratios of adjusted closes for returns. A later download can revise
historical values. Preserve the cache to reproduce the exact snapshot.
To audit a new vintage, use a fresh directory with `--cache DIR` on both
scripts and run the coverage script without `--check` to regenerate evidence.
[Yahoo's adjustment methodology](https://help.yahoo.com/kb/SLN28256.html)

[Price sources and coverage](evidence/price_sources.csv) records the canonical
chart URL, market metadata, usable dates, interior session gaps and two
SHA-256 hashes per symbol. The response hash identifies the exact downloaded
bytes. The series hash covers the dates, closes and adjusted closes used by
the study, so a change in live quote metadata alone does not break the check.
The audit rejects a wrong symbol, currency, time zone, instrument type,
frequency, duplicate or off-calendar date, inconsistent array lengths, and
nonpositive or nonfinite prices. Null prices leave a gap.

[Coverage by filing](evidence/filing_price_coverage.csv) joins each annual pair
to prices by its current accession. The SEC acceptance timestamp determines
the windows. The pinned XNYS session calendar supplies the opens and closes,
including holidays and shortened sessions.

| Window | Boundaries | Coverage requirement |
| --- | --- | --- |
| Trailing | Ends at the last session close strictly before SEC acceptance. | 61 consecutive stock and SPY closes ending at the cutoff. |
| Forward | The forecast is made at the close of the first session whose open is strictly after SEC acceptance. The window ends 60 sessions later. | The forecast close and the next 60 closes for both instruments. |

A premarket filing can use that day's close as its forecast anchor. An
intraday or after-hours filing uses the next session's close. The first
forward return runs from the forecast close to the following close. Each
filing row includes all four observed close counts and a reason for each
incomplete window. No missing close is filled or skipped over.

As a corporate-action spot check, Apple's adjusted close rose 3.39% from
August 28 to August 31, 2020, across its four-for-one split. From August 6
to August 7, its close fell 2.45% while its adjusted close fell 2.27%,
consistent with the quarterly dividend. Both comparisons use the cached series.
[Apple's split and dividend history](https://investor.apple.com/dividend-history/)

The snapshot contains 166,166 daily observations across 61 instruments.
All 471 filing pairs from 57 issuers have complete windows. For example,
Adobe's January 19, 2016 filing was accepted at 8:05 a.m. Eastern. Its
trailing window ends Friday, January 15, before the market holiday. Its
forecast close is January 19 and its 60th forward return ends April 14.
Completeness measures trading-session coverage. The data are a retrospective
adjusted-price snapshot and do not establish the historical vendor vintage.

## Volatility forecasting dataset

[The forecasting dataset](evidence/forecast_dataset.csv) has one row per
price-eligible current accession. After building the daily price panel, run
`python3 forecast_dataset.py` to rebuild it. The script verifies each price
series against its saved hash and checks each filing's identity and window
against the coverage audit before joining its disclosure features.

| Role | Columns and interpretation |
| --- | --- |
| Price controls | `stock_volatility_60d` and `spy_volatility_60d` use the 60 daily log returns ending at the cutoff. `stock_return_20d` is the cumulative stock return over the last 20 sessions, calculated as ending adjusted close divided by starting adjusted close minus one. |
| Text predictors | Added, removed and partial-overlap paragraph shares, relative length change, TF-IDF cosine distance, and the changes in negative and uncertainty word shares come from the current filing's comparison with its predecessor. |
| Target | `forward_volatility_60d` uses 60 stock log returns beginning with the move from the forecast close to the following close. All volatility columns use the sample standard deviation multiplied by the square root of 252 and are expressed as decimals. |
| Audit and grouping | The accessions, issuer identifiers, dates, study-roster sector, split and purge flag identify the observation and its evaluation period. |

For example, Apple filed at 6:08 p.m. Eastern on Thursday, November 2, 2023.
The controls use prices through Thursday's close. The forecast anchor is
Friday, November 3, so the first target return runs from Friday's close to
Monday's close. The last return ends February 1, 2024. Apple's trailing
annualized volatility was 20.93% and its subsequent realized volatility was
18.42%.

Split assignment uses the SEC acceptance year in New York. Use rows with
`purged = 0` for modeling. A training or validation filing is flagged if
its last target return reaches the next split's calendar year. The final test
period has no following split, so late-2024 filings can use outcomes that
mature in 2025. All 471 price-eligible observations remain visible for audit.

| Split | Acceptance years | Filing pairs | Purged | Available for modeling |
| --- | --- | ---: | ---: | ---: |
| Train | 2016–2020 | 249 | 9 | 240 |
| Validation | 2021–2022 | 110 | 8 | 102 |
| Test | 2023–2024 | 112 | 0 | 112 |

## Does disclosure text improve volatility forecasts?

The simplest forecast carries a stock's trailing 60-session volatility forward.
The price-only Ridge model uses trailing stock volatility, the stock's 20-session
return, and trailing SPY volatility. The third model adds the eight Item 1A
change features from the forecasting dataset.

Run `python3 compare_forecasts.py` after installing the requirements. The
committed forecasting dataset is sufficient to reproduce the comparison.
Both Ridge models standardize predictors and fit log forward volatility on
the 240 training filings. For each model, the penalty with the lowest mean
absolute error (MAE) on the 102 validation filings is selected from 0.01,
0.1, 1, 10, 100 and 1000. Exact ties select the smaller penalty. The fitted
training model is then applied to the 112 test filings. Predictions are
exponentiated before scoring. Each filing has equal weight.

| Forecast | Selected penalty | Test MAE (volatility points) | Test RMSE (volatility points) |
| --- | ---: | ---: | ---: |
| Trailing stock volatility | — | 8.04 | 13.73 |
| Price-only Ridge | 0.01 | 12.68 | 39.06 |
| Price-plus-text Ridge | 10 | 11.13 | 24.41 |

One volatility point is one percentage point of annualized volatility. The
evidence CSVs store decimals. Adding disclosure text reduced test MAE by
1.54 points relative to price-only Ridge, but increased validation MAE from
9.74 to 11.55 points. Trailing volatility had the lowest MAE and root mean
squared error (RMSE) in both periods. The results give mixed evidence for
incremental predictive value from text in this sample.

[Validation and test metrics](evidence/forecast_metrics.csv) ·
[Forecasts by accession](evidence/filing_forecasts.csv) ·
[Validation scores for each penalty](evidence/ridge_validation.csv)

## What drove the difference?

The two Ridge models above selected different penalties on validation. To
compare the feature sets at the same penalty, run `python3 explain_forecasts.py`.
It repeats the comparison with alpha fixed at 10, the full model's
validation-selected value. Every variant uses the same training filings,
price predictors, and evaluation rows. The edit features measure paragraph
turnover, partial overlap, section length change and TF-IDF distance. Tone
uses changes in the shares of negative and uncertainty words.

| Features at alpha 10 | Validation MAE (volatility points) | Test MAE (volatility points) |
| --- | ---: | ---: |
| Prices | 9.87 | 11.42 |
| Prices + edits | 11.13 | 11.25 |
| Prices + tone | 10.05 | 11.40 |
| Prices + edits + tone | 11.55 | 11.13 |

Adding all eight text features improved test MAE by 0.29 points at the common
penalty. Edits alone improved it by 0.17 points and tone alone by 0.02.
All three additions increased validation error. The feature groups overlap
in what they can predict, so their individual gains need not add up to the
combined gain. [Feature-group results](evidence/disclosure_ablations.csv)

With the original penalties, the full model improved 46 of 112 test filings
and worsened 66. Its average gain was 3.27 points in 2023 and a loss of
0.18 in 2024. Consumer Discretionary showed the largest average gain
(3.91 points across 38 filings), followed by Information Technology
(1.18 across 38). Consumer Staples lost 0.57 points across 36 filings.

Carvana had both the largest gain and the largest loss in the original
comparison. Its 2023 filing added 33 risk paragraphs and removed 25.
Prices alone predicted 492.4% annualized volatility and prices plus text
predicted 332.4%. Both overshot the realized 125.2%. In 2024, Carvana added
14 paragraphs and removed 55. Adding text lowered the forecast from 69.7%
to 60.5% when realized volatility was 89.0%. Leaving just the 2023 Carvana
observation out of the test score reduces the original mean gain from 1.54
to 0.12 points. At the common penalty, the remaining 111 filings show a mean
loss of 0.18 points. [Filing-level errors](evidence/disclosure_filing_errors.csv) ·
[Filing text measurements](evidence/filing_text_features.csv)

For uncertainty, the analysis resamples whole issuers with replacement
10,000 times (seed 42), keeps both forecasts for each selected filing, and
recalculates the filing-weighted mean absolute-error gain. The 95% percentile
interval across 56 test issuers is −0.66 to +4.91 points with the original
penalties and −0.70 to +1.56 with the common penalty. Both intervals include
zero. These intervals treat issuers as independent and condition on the
fitted models and observed years. Common market shocks can affect multiple
issuers at once. [Paired comparisons by sector and year](evidence/disclosure_group_errors.csv)

## Explore an individual filing

From the repository root, run:

```sh
python -m pip install -r requirements.txt
python -m streamlit run filing_explorer.py
```

Select a company and SEC filing date to inspect one of the 214 validation
and test forecasts across 56 companies. The opening view shows Apple's
November 1, 2024 filing. Compare each model with realized volatility, expand
the inputs to see the three price controls and eight disclosure features,
then inspect the Item 1A passages alongside the two original SEC filings.
The forecasts come from the saved evaluation. The passage comparison shows
the wording behind the filing-level features.

Where reviewed examples are available, they open immediately offline.
Select **Load all changed passages** to see the complete comparison.
The explorer uses `data/paragraph_matches.csv` if present. Otherwise it runs
the study matcher for the selected pair, reading local HTML from `data/raw/`
or downloading missing originals from EDGAR. To identify archive requests
with your own contact details, set `SEC_USER_AGENT` before starting the app.
Complete comparisons must agree with the study's saved counts for all five
change types. Added and removed text is marked on its respective side.
Partial overlaps list the opposite filing's paragraph numbers.

## Trace a forecast in PostgreSQL

The expanded study uses PostgreSQL 15 or newer for CSV header verification.
From the repository root, load the usable filings into `risk_pilot` as described
under **Expanded filing sample**. Generate `data/paragraph_matches.csv` with
`python3 match_paragraphs.py` and `data/daily_prices.csv` with
`python3 price_coverage.py --check` after collecting the prices. The filing
features and holdout predictions are already in `evidence/`. Then run:

```sh
psql -X -d risk_pilot -f sql/load_study.sql
psql -X -d risk_pilot -f sql/study_counts.sql
psql -X -d risk_pilot --csv -v accession=0000320193-24-000123 -f sql/filing_trace.sql > apple_trace.csv
psql -X -q -d risk_pilot --csv -f sql/price_index_benchmark.sql
```

The load creates the `study` schema on its first run. Each later run replaces
the derived study snapshot in one transaction. An import or validation failure
rolls it back. The existing company, filing and risk-section records stay in
the public schema. Each comparison is keyed by the current SEC accession.

| Study table | One row represents |
| --- | --- |
| `filing_pairs` | A current and prior accession for two consecutive annual disclosures. |
| `paragraphs` | A paragraph in a filing used in a comparison, with its wording and extracted line range. A filing used in two pairs shares one set of paragraphs. |
| `paragraph_changes` | A matched pair of paragraphs or a one-sided change, with its status, similarity and any opposite-filing overlap references. |
| `daily_prices` | One stock or SPY session with the close and adjusted close. |
| `text_features` | The eight disclosure predictors for one filing pair. |
| `forecast_windows` | The session boundaries, price controls, realized volatility, split and purge flag for a price-eligible filing. |
| `model_predictions` | One model's saved prediction for a validation or test filing. |

The trace returns each changed passage alongside the prior and current wording,
the SEC source link, selected text features, forecast-date price, both Ridge
forecasts and realized volatility. For training or purged observations the
prediction fields are empty. The loader reconciles passage counts and prediction
coverage against the saved evidence. It also recomputes all three price controls
and the forward volatility from daily prices, within an absolute tolerance of
`1e-8`, before it commits.

The [index benchmark](evidence/price_index_benchmark.csv) uses a temporary
copy of the daily price table. It looks up Apple's 61 closing prices from
November 1, 2024 through January 31, 2025, first without an index and then
with the same unique B-tree on ticker and session as the real table's primary
key. Each measurement is the median execution time from nine warm-cache
`EXPLAIN ANALYZE` runs after one warm-up. Timings depend on hardware and cache
state. The script rolls back the temporary experiment.

The [verified load](evidence/relational_load_check.csv) linked 471 filing pairs,
66,416 distinct filing paragraphs, 166,166 daily prices and 642 model
predictions. Two loads of the same snapshot produced the same counts and Apple
trace. A deliberately invalid prediction rolled the reload back. Apple's
November 2024 trace returns 40 changed passages. The [example row](evidence/filing_trace_example.csv)
shows its added paragraph 88 about EU app distribution alongside the 24.4%
price-only forecast, 23.3% price-plus-text forecast and 21.8% realized volatility.
