"use strict";
const byId = id => document.getElementById(id);
const company = byId("company"), query = byId("query");
const filing = byId("filing"), passage = byId("passage");
const featured = "0000320193-24-000123";
const labels = {added: "Added", removed: "Removed", edited: "Edited",
  partial_current: "Partial overlap in current filing", partial_prior: "Partial overlap in prior filing"};
let filings, rows, matches;

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function showPassage() {
  const record = filings.find(item => item.accession === filing.value);
  const row = rows[record.accession][Number(passage.value)];
  const appleExample = record.accession === featured && row.status === "added" && String(row.current_paragraph) === "88";
  byId("type").textContent = record.ticker + " · Period ended " + record.end + " · " + labels[row.status];
  byId("headline").textContent = appleExample
    ? "Apple added new EU app distribution and payment terms"
    : record.company + " · Changes to Item 1A";
  const text = byId("text"), links = byId("links");
  text.replaceChildren();
  links.replaceChildren();
  for (const side of ["prior", "current"]) {
    const period = side === "prior" ? record.priorEnd : record.end;
    if (row[side + "_text"]) {
      text.append(element("h3", period + " · Paragraph " + row[side + "_paragraph"]),
        element("blockquote", row[side + "_text"]));
    }
    const link = element("a", "10-K · " + period);
    link.href = side === "prior" ? record.priorUrl : record.url;
    links.append(link);
  }
  if (row.overlap_in_opposite_paragraphs) {
    text.append(element("p", "Related paragraphs in the other filing: " + row.overlap_in_opposite_paragraphs));
  }
  const metrics = byId("metrics");
  metrics.replaceChildren();
  for (const [label, key] of [["Trailing volatility","trailing_volatility"],["Price-only forecast","price_ridge"],
    ["Price + text forecast","price_text_ridge"],["Realized volatility","forward_volatility_60d"]]) {
    const line = element("div", "");
    line.append(element("dt", label), element("dd", (100 * Number(record.forecast[key])).toFixed(1) + "%"));
    metrics.append(line);
  }
  byId("session").textContent = "Forecast date · " + record.forecast.forecast_session;
}

function showFiling(preferApple = false) {
  const indices = matches.get(filing.value), term = query.value.trim().toLowerCase();
  passage.replaceChildren();
  for (const i of indices) {
    const row = rows[filing.value][i];
    const current = row.current_text && row.current_text.toLowerCase().includes(term);
    const side = current ? "current" : "prior";
    const body = row[side + "_text"];
    const start = Math.max(0, body.toLowerCase().indexOf(term) - 18);
    const excerpt = (start ? "…" : "") + body.slice(start, start + 84);
    const label = labels[row.status] + " · ¶" + row[side + "_paragraph"] + " · " + excerpt;
    const selected = preferApple && filing.value === featured && row.status === "added" && String(row.current_paragraph) === "88";
    passage.add(new Option(label, i, false, selected));
  }
  showPassage();
}

function search(initial = false) {
  const term = query.value.trim().toLowerCase();
  const previous = initial ? featured : filing.value;
  matches = new Map();
  let count = 0;
  filing.replaceChildren();
  for (const record of filings) {
    if (company.value && record.ticker !== company.value) continue;
    const indices = [];
    rows[record.accession].forEach((row, i) => {
      if (!term || row.current_text.toLowerCase().includes(term) || row.prior_text.toLowerCase().includes(term)) indices.push(i);
    });
    if (indices.length) {
      matches.set(record.accession, indices);
      count += indices.length;
      const label = record.ticker + " · " + record.priorEnd + " to " + record.end;
      filing.add(new Option(label, record.accession, false, record.accession === previous));
    }
  }
  byId("status").textContent = count ? count.toLocaleString("en-US") + " changed passages across " +
    matches.size.toLocaleString("en-US") + " filing pairs" : "No matching passages. Try another phrase or company.";
  byId("selectors").hidden = !count;
  byId("comparison").hidden = !count;
  if (count) showFiling(initial);
}

async function asset(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Could not load " + path);
  return response;
}

async function start() {
  try {
    const [index, archive] = await Promise.all([asset("filings.json"), asset("passages.bin")]);
    filings = (await index.json()).sort((a, b) => b.date.localeCompare(a.date) || a.ticker.localeCompare(b.ticker));
    rows = await new Response(archive.body.pipeThrough(new DecompressionStream("gzip"))).json();
    const names = new Map(filings.map(r => [r.ticker, r.company]));
    for (const ticker of [...names.keys()].sort()) company.add(new Option(ticker + " · " + names.get(ticker), ticker));
    search(true);
    company.addEventListener("change", () => search());
    query.addEventListener("input", () => search());
    filing.addEventListener("change", () => showFiling());
    passage.addEventListener("change", showPassage);
  } catch (error) {
    byId("status").textContent = "Could not load the filing data. Refresh the page in a current browser to retry.";
    console.error(error);
  }
}
const views = document.querySelectorAll("nav button[aria-controls]");
for (const button of views) {
  button.addEventListener("click", () => {
    for (const view of views) {
      const active = view === button;
      view.setAttribute("aria-pressed", String(active));
      byId(view.getAttribute("aria-controls")).hidden = !active;
    }
  });
}
byId("filters").addEventListener("submit", event => event.preventDefault());
start();
