"""Explore annual Item 1A changes alongside the corresponding held-out forecasts."""

import csv
import json
import os
import re
from collections import Counter
from difflib import SequenceMatcher
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

import streamlit as st

from collect import filing_html
from extract import extract_item_1a
from match_paragraphs import comparison, passages, side

ROOT = Path(__file__).resolve().parent
FEATURED_ACCESSION = "0000320193-24-000123"
FEATURED_PARAGRAPH = "88"
STATUSES = {
    "edited": "Edited", "added": "Added", "removed": "Removed",
    "partial_current": "Partial overlap in current filing",
    "partial_prior": "Partial overlap in prior filing",
}


def read_rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


@st.cache_data
def catalog():
    def by_accession(name):
        return {r["accession"]: r for r in read_rows(name)}

    filings = by_accession("study_filings_2016_2024.csv")
    features = by_accession("evidence/filing_text_features.csv")
    windows = by_accession("evidence/forecast_dataset.csv")
    companies = {r["ticker"]: r["name"] for r in read_rows("study_companies.csv")}
    entries = {}
    for forecast in read_rows("evidence/filing_forecasts.csv"):
        accession = forecast["accession"]
        row = features[accession]
        entries[accession] = (forecast, row, windows[accession], filings[row["prior_accession"]], filings[accession])
    return companies, entries, read_rows("evidence/paragraph_match_examples.csv")


@st.cache_data(max_entries=32, show_spinner=False)
def load_passages(accession, url):
    local = ROOT / "data/raw" / f"{accession}.html"
    if local.is_file():
        html = local.read_text(encoding="utf-8")
    else:
        agent = os.getenv("SEC_USER_AGENT") or "10K Risk Factors research (github.com/TejasKrishnan1/10K_Risk_Factor_Changes)"
        with urlopen(Request(url, headers={"User-Agent": agent}), timeout=25) as response:
            raw = response.read()
        if not filing_html(raw):
            raise ValueError("EDGAR did not return a Form 10-K")
        html = raw.decode("utf-8")
    return passages(html, extract_item_1a(html))


@st.cache_data(max_entries=32, show_spinner=False)
def changed_passages(prior, current):
    bundle = ROOT / "evidence/explorer_passages.zip"
    if bundle.is_file():
        member = f"{prior['accession']}_{current['accession']}.json"
        with ZipFile(bundle) as archive:
            if member in archive.namelist():
                with archive.open(member) as source:
                    return json.load(source)
    local = ROOT / "data/paragraph_matches.csv"
    if local.is_file():
        with local.open(encoding="utf-8", newline="") as src:
            return [r for r in csv.DictReader(src) if r["accession"] == current["accession"]
                    and r["prior_accession"] == prior["accession"] and r["status"] in STATUSES]
    old, new = (load_passages(r["accession"], r["source_url"]) for r in (prior, current))
    rows = []
    for i, j, status, score, links in comparison(old, new):
        if status in STATUSES:
            row = dict(status=status, overlap_in_opposite_paragraphs=links)
            for prefix, values in (("prior", side(old, i)), ("current", side(new, j))):
                for field, value in zip(("paragraph", "first_line", "last_line", "text"), values):
                    row[f"{prefix}_{field}"] = value
            rows.append(row)
    return rows


def markup_pair(before, after):
    words = [before.split(), after.split()]
    output = [[], []]
    for tag, i, j, k, l in SequenceMatcher(None, *words, autojunk=False).get_opcodes():
        for idx, part in enumerate((words[0][i:j], words[1][k:l])):
            if part:
                text = escape(" ".join(part))
                element = ("del", "ins")[idx]
                output[idx].append(text if tag == "equal" else f"<{element}>{text}</{element}>")
    return [" ".join(parts) for parts in output]


def passage_view(rows, accession):
    counts = Counter(r["status"] for r in rows)
    statuses = [s for s in STATUSES if counts[s]]
    featured = next((r for r in rows if accession == FEATURED_ACCESSION
                     and r["status"] == "added"
                     and str(r["current_paragraph"]) == FEATURED_PARAGRAPH), None)
    status = st.sidebar.selectbox("Change type", statuses,
                                  index=statuses.index("added") if featured else 0,
                                  format_func=lambda s: f"{STATUSES[s]} ({counts[s]})",
                                  key=f"status-{accession}")
    choices = [r for r in rows if r["status"] == status]

    def label(i):
        text = choices[i]["current_text"] or choices[i]["prior_text"]
        return f"{i + 1}. {text[:90]}{'…' if len(text) > 90 else ''}"

    index = choices.index(featured) if featured and status == "added" else 0
    selected = st.sidebar.selectbox("Passage", range(len(choices)), index=index,
                                    format_func=label, key=f"passage-{accession}-{status}")
    row = choices[selected]
    if featured is not None and row is featured:
        st.subheader("Apple added new EU app distribution and payment terms")
    else:
        st.subheader(f"{STATUSES[status]} passage")
    render_passage(row)


def render_passage(row):
    status = row["status"]
    if status in ("added", "removed"):
        prefix = "current" if status == "added" else "prior"
        st.caption(f"{prefix.title()} filing · Paragraph {row[prefix+'_paragraph']} · "
                   f"Section lines {row[prefix+'_first_line']}–{row[prefix+'_last_line']}")
        st.html(f"<blockquote>{escape(row[prefix+'_text'])}</blockquote>")
        return

    bodies = markup_pair(row["prior_text"], row["current_text"])
    for column, prefix, body in zip(st.columns(2), ("prior", "current"), bodies):
        column.markdown(f"**{prefix.title()} filing**")
        if body:
            column.caption(f"Paragraph {row[prefix+'_paragraph']} · Section lines "
                           f"{row[prefix+'_first_line']}–{row[prefix+'_last_line']}")
            column.html(f"<p>{body}</p>")
        else:
            column.caption("No paired paragraph.")
    if links := row["overlap_in_opposite_paragraphs"]:
        st.caption(f"Matching wording also appears in opposite-filing paragraph(s) {links}.")


def filing_links(prior, current):
    st.markdown(f"[Prior 10-K · {prior['report_date']}]({prior['source_url']})  ·  "
                f"[Current 10-K · {current['report_date']}]({current['source_url']})")


@st.cache_data(max_entries=8, show_spinner=False)
def find_passages(query, filing_pairs):
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    results = {}
    with ZipFile(ROOT / "evidence/explorer_passages.zip") as archive:
        for prior, current in filing_pairs:
            hits = {}
            with archive.open(f"{prior}_{current}.json") as source:
                for index, row in enumerate(json.load(source)):
                    for side in ("current", "prior"):
                        text = row[f"{side}_text"]
                        if text and (match := pattern.search(text)):
                            start = text.rfind(" ", 0, max(0, match.start() - 25)) + 1
                            end = max(start + 110, match.end())
                            excerpt = ("…" if start else "") + text[start:end].strip()
                            if end < len(text):
                                excerpt += "…"
                            paragraph = row[f"{side}_paragraph"]
                            hits[index] = f"{STATUSES[row['status']]} · {side} ¶{paragraph} · {excerpt}"
                            break
            if hits:
                results[current] = hits
    return results


def search_view(companies, entries, tickers):
    st.title("Search changed passages")
    query = st.text_input("Keyword or phrase", placeholder="e.g. alternative payment processing").strip()
    ticker = st.selectbox("Company", [None, *tickers],
                          format_func=lambda t: f"{t} · {companies[t]}" if t else "All companies")
    if not query and not ticker:
        st.caption("Enter a phrase to search both filing years, or choose a company to browse its changes.")
        return
    pairs = [(prior["accession"], current["accession"]) for _, _, _, prior, current in entries.values()
             if ticker is None or current["ticker"] == ticker]
    try:
        results = find_passages(query, pairs)
    except (OSError, KeyError, ValueError, BadZipFile):
        st.error("Search needs the complete evidence/explorer_passages.zip from the repository.")
        return
    if not results:
        st.info("No changed passages match. Try a shorter phrase or a different company.")
        return
    count = sum(len(hits) for hits in results.values())
    st.caption(f"Matching passages: {count:,} · Filing pairs: {len(results):,}")

    def filing_label(accession):
        current = entries[accession][4]
        return f"{current['filing_date']} · {current['ticker']} · {companies[current['ticker']]}"

    accession = st.selectbox("Matching filing", sorted(results, key=filing_label, reverse=True),
                             format_func=filing_label)
    hits = results[accession]
    index = st.selectbox("Matching passage", list(hits), format_func=hits.__getitem__)
    prior, current = entries[accession][3:]
    row = changed_passages(prior, current)[index]
    st.subheader(f"{STATUSES[row['status']]} passage")
    render_passage(row)
    filing_links(prior, current)


def model_inputs(window):
    with st.expander("Inputs used for this forecast"):
        inputs = [
            ("Stock volatility, 60 sessions", "stock_volatility_60d", ".2%"),
            ("Stock return, 20 sessions", "stock_return_20d", ".2%"),
            ("SPY volatility, 60 sessions", "spy_volatility_60d", ".2%"),
            ("Added share of current paragraphs", "added_share", ".2%"),
            ("Removed share of prior paragraphs", "removed_share", ".2%"),
            ("Partial overlap, current paragraphs", "partial_current_share", ".2%"),
            ("Partial overlap, prior paragraphs", "partial_prior_share", ".2%"),
            ("Section word count change", "relative_length_change", "+.2%"),
            ("TF-IDF cosine distance", "tfidf_cosine_distance", ".5f"),
            ("Negative word share change (percentage points)", "negative_share_change", "+.3f"),
            ("Uncertainty word share change (percentage points)", "uncertainty_share_change", "+.3f"),
        ]
        values = []
        for label, key, fmt in inputs:
            value = float(window[key])
            if key in ("negative_share_change", "uncertainty_share_change"):
                value *= 100
            values.append({"Input": label, "Value": format(value, fmt)})
        st.table(values)


def alphabet_comparison():
    st.title("Alphabet · AI and cloud capacity")
    st.caption("Item 1A analyst note · FY2024 to FY2025 · Outside the 2016–2024 forecast study")
    prior, current = st.columns(2)
    with prior:
        st.subheader("FY2024 · Return on investment")
        st.markdown("> “may not result in an adequate return of capital”")
        st.write("Alphabet warned that investments beyond advertising might earn too little. "
                 "It also flagged the risk that changes in technology or usage could shorten "
                 "the useful life of its infrastructure.")
        st.markdown("[Read FY2024 Item 1A](https://www.sec.gov/Archives/edgar/data/1652044/"
                    "000165204425000014/goog-20241231.htm#:~:text=Our%20ongoing%20investment)")
    with current:
        st.subheader("FY2025 · Leases and unused capacity")
        st.markdown("> “excess capacity that we cannot easily redeploy”")
        st.write("Alphabet described leasing capacity from third parties for AI and cloud computing. "
                 "It warned that a downturn or a failure to deliver on long-term contracts could "
                 "leave it with unused capacity and unpaid bills from customers.")
        st.markdown("[Read FY2025 Item 1A](https://www.sec.gov/Archives/edgar/data/1652044/"
                    "000165204426000018/goog-20251231.htm#:~:text=To%20meet%20the%20compute%20capacity)")
    st.subheader("Analyst note")
    st.write("For Google Cloud, the timing matters. Alphabet can commit to computing capacity "
             "before customers use it. If demand slows, lease payments can continue while "
             "the revenue meant to cover them falls short.")
    st.markdown("**What to check next.** In the next filing, compare growth in lease commitments "
                "with growth in Google Cloud revenue. Alphabet reports leases across the company, "
                "so that comparison is a starting point for questions about utilization.")


def main():
    st.set_page_config(page_title="10-K filing explorer", layout="wide")
    st.sidebar.header("10-K risk factor explorer")
    view = st.sidebar.radio("View", ("Study filings", "Search changed passages", "Alphabet analyst note"))
    if view == "Alphabet analyst note":
        alphabet_comparison()
        return
    companies, entries, examples = catalog()
    tickers = sorted({v[0]["ticker"] for v in entries.values()})
    if view == "Search changed passages":
        search_view(companies, entries, tickers)
        return
    ticker = st.sidebar.selectbox("Company", tickers, index=tickers.index("AAPL") if "AAPL" in tickers else 0,
                                  format_func=lambda t: f"{t} · {companies[t]}")
    options = sorted((k for k, v in entries.items() if v[0]["ticker"] == ticker),
                     key=lambda k: entries[k][4]["accepted_at"], reverse=True)
    accession = st.sidebar.selectbox("Filing date", options,
                                     index=options.index(FEATURED_ACCESSION) if FEATURED_ACCESSION in options else 0,
                                     format_func=lambda k: entries[k][4]["accepted_at"][:10])
    forecast, features, window, prior, current = entries[accession]
    st.title(f"{ticker} · {current['report_date'][:4]} Form 10-K")
    st.caption(f"{window['sector']} · "
               f"Fiscal year ended {current['report_date']} · SEC accession {accession}")
    show_changes(accession, prior, current, features, examples)
    filing_links(prior, current)
    st.divider()
    st.subheader("60-session volatility")
    for col, (label, key) in zip(st.columns(4), (
            ("Trailing volatility", "trailing_volatility"), ("Price-only forecast", "price_ridge"),
            ("Price + text forecast", "price_text_ridge"), ("Realized volatility", "forward_volatility_60d"))):
        col.metric(label, f"{float(forecast[key]):.1%}")
    st.caption(f"Annualized · Prices through {window['cutoff_session']} · "
               f"Forecast at the {forecast['forecast_session']} close · Outcome ends {window['outcome_end']}")
    model_inputs(window)


def show_changes(accession, prior, current, features, examples):
    rows = [r for r in examples if r["accession"] == accession and r["status"] in STATUSES]
    expected = Counter({s: int(features[s + "_count"]) for s in STATUSES})
    if not expected.total():
        st.info("The matcher found no changed passages in this pair.")
        return
    # Bind the load request to one filing even when the user switches companies.
    complete = st.sidebar.checkbox("Load all changed passages", key=f"full-{accession}", value=not rows)
    if complete:
        try:
            with st.spinner("Comparing Item 1A passages…"):
                full = changed_passages(prior, current)
            if Counter(r["status"] for r in full) != expected:
                raise ValueError("Passage counts differ from the study evidence")
            rows = full
        except (OSError, ValueError) as exc:
            st.warning(f"Full comparison unavailable. {exc}. For offline access, copy evidence/explorer_passages.zip or data/paragraph_matches.csv from the complete project ZIP into the matching folder, then retry.")
            if st.button("Retry comparison"):
                changed_passages.clear(prior, current)
                for filing in (prior, current):
                    load_passages.clear(filing["accession"], filing["source_url"])
                st.rerun()
            complete = False
    if rows:
        if not complete:
            st.sidebar.caption(f"Showing {len(rows)} reviewed examples from this filing pair.")
        passage_view(rows, accession)
    elif not complete and not st.session_state.get(f"full-{accession}"):
        st.caption("Select ‘Load all changed passages’ to inspect this filing pair.")


if __name__ == "__main__":
    main()
