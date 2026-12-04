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
