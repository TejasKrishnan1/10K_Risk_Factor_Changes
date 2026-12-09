"""Build one disclosure-change feature row per eligible annual filing pair."""

import argparse
import csv
import hashlib
import math
import re
from collections import Counter
from datetime import date, datetime
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from manifest import read_manifest
from match_paragraphs import normalized
from study_coverage import write_rows

ROOT = Path(__file__).resolve().parent
LM_URL = ("https://cdn.jsdelivr.net/gh/quanteda/quanteda.sentiment@"
          "0f2a11a01afe41d02eecbe38af36f9e403e4dff3/sources/Loughran-McDonald/"
          "Loughran_and_McDonald_2014.cat")
LM_SHA256 = "4357736d2a5790a36682af64c24f85c7eb882820598efa1e3297458f4ac8a5b4"
TONE_WORD = re.compile(r"[a-z]+")
TERM = re.compile(r"[^\W_]+", re.UNICODE)
SIDES = {
    "unchanged": (True, True), "edited": (True, True),
    "added": (False, True), "removed": (True, False),
    "partial_current": (False, True), "partial_prior": (True, False),
}


def read_dictionary(path=None):
    if path is None:
        with urlopen(LM_URL, timeout=45) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != LM_SHA256:
        raise ValueError("Dictionary checksum differs from the pinned 2014 release")
    lists = {"negative": set(), "uncertainty": set()}
    category = None
    for line in data.decode("latin1").splitlines():
        if line and not line[0].isspace():
            category = line.lower()
        elif line.strip() and category in lists:
            lists[category].add(line.split()[0].lower())
    return lists


def passage_counts(rows):
    prior, current, counts = {}, {}, Counter()
    for row in rows:
        status = row["status"]
        if status not in SIDES:
            raise ValueError(f"Unknown match status {status}")
        counts[status] += 1
        for prefix, dest, required in zip(("prior", "current"), (prior, current), SIDES[status]):
            ordinal, text = row[prefix + "_paragraph"], row[prefix + "_text"]
            if bool(ordinal) != required or bool(text) != required:
                raise ValueError(f"Invalid {prefix} passage for {status}")
            if required:
                number = int(ordinal)
                if number in dest:
                    raise ValueError(f"Repeated {prefix} paragraph {number}")
                dest[number] = text
    for dest in (prior, current):
        if not dest or set(dest) != set(range(1, len(dest) + 1)):
            raise ValueError("Missing or nonconsecutive paragraph numbering")
    return prior, current, counts


def summarize_document(passages, lexicon, section_path):
    text = normalized(" ".join(passages[i] for i in range(1, len(passages) + 1)))
    words = Counter(TONE_WORD.findall(text))
    tokens = words.total()
    if not tokens:
        raise ValueError(f"No word tokens in {section_path.name}")
    metrics = {"paragraphs": len(passages), "section_words": len(section_path.read_text(encoding="utf-8").split()),
               "tone_tokens": tokens}
    for category, dictionary in lexicon.items():
        hits = sum(count for word, count in words.items() if word in dictionary)
        metrics[category + "_hits"] = hits
        metrics[category + "_share"] = hits / tokens
    return hashlib.sha256(text.encode()).digest(), Counter(TERM.findall(text)), metrics


class TrainingIDF:
    def __init__(self):
        self.n = 0
        self.df = Counter()

    def add(self, counts):
        self.n += 1
        self.df.update(counts.keys())

    def distance(self, old, new):
        dot = old_norm = new_norm = 0.0
        for term in sorted(old.keys() | new.keys()):
            df = self.df[term]
            if not df:
                continue
            weight = 1 + math.log((1 + self.n) / (1 + df))
            a, b = old[term] * weight, new[term] * weight
            dot += a * b
            old_norm += a * a
            new_norm += b * b
        if not old_norm or not new_norm:
            raise ValueError("Cannot score a filing with zero training-vocabulary coverage")
        return max(0.0, 1 - dot / math.sqrt(old_norm * new_norm))


def eligible_pairs(root):
    manifest = read_manifest(root / "study_filings_2016_2024.csv")
    with (root / "evidence/study_exclusions.csv").open(newline="") as f:
        excluded = {row["accession"] for row in csv.DictReader(f)}
    pairs = {}
    for _, group in groupby(sorted(manifest, key=lambda r: (r["cik"], r["report_date"], r["accepted_at"], r["accession"])),
                            key=lambda r: r["cik"]):
        prior = None
        for row in group:
            if row["accession"] in excluded:
                prior = None
                continue
            if prior:
                gap = date.fromisoformat(row["report_date"]) - date.fromisoformat(prior["report_date"])
                if 350 <= gap.days <= 380 and datetime.fromisoformat(prior["accepted_at"]) < datetime.fromisoformat(row["accepted_at"]):
                    pairs[prior["accession"], row["accession"]] = row
            prior = row
    return pairs


def build(root, lexicon):
    pairs = eligible_pairs(root)
    documents, changes = {}, {}
    data = root / "data"
    with (data / "paragraph_matches.csv").open(encoding="utf-8", newline="") as source:
        for key, group in groupby(csv.DictReader(source), key=lambda r: (r["prior_accession"], r["accession"])):
            if key not in pairs or key in changes:
                raise ValueError(f"Unexpected or repeated filing pair {key}")
            before, after, counts = passage_counts(group)
            for acc, passages in zip(key, (before, after)):
                doc = summarize_document(passages, lexicon, data / "sections" / (acc + ".txt"))
                if acc in documents and (doc[0], doc[2]) != (documents[acc][0], documents[acc][2]):
                    raise ValueError(f"Inconsistent paragraph text for {acc}")
                documents[acc] = doc
            changes[key] = counts
    if changes.keys() != pairs.keys():
        raise ValueError("Paragraph matches do not cover the eligible filing pairs")

    chronological = sorted(pairs, key=lambda key: (datetime.fromisoformat(pairs[key]["accepted_at"]), key))
    idf = TrainingIDF()
    features = []
    for _, batch in groupby(chronological, key=lambda key: datetime.fromisoformat(pairs[key]["accepted_at"])):
        batch = list(batch)
        for key in batch:
            # Freeze word weights after the training years.
            if 2016 <= int(pairs[key]["accepted_at"][:4]) <= 2020:
                idf.add(documents[key[1]][1])
        for key in batch:
            old, new = key
            meta = pairs[key]
            _, old_terms, a = documents[old]
            _, new_terms, b = documents[new]
            counts = changes[key]
            row = {k: meta[k] for k in ("ticker", "cik", "report_date", "accepted_at")}
            row.update(prior_accession=old, accession=new)
            for side, metrics in (("prior", a), ("current", b)):
                row.update({side + "_" + k: v for k, v in metrics.items()})
            row.update({s + "_count": counts[s] for s in SIDES})
            row.update(added_share=counts["added"] / b["paragraphs"],
                       removed_share=counts["removed"] / a["paragraphs"],
                       partial_current_share=counts["partial_current"] / b["paragraphs"],
                       partial_prior_share=counts["partial_prior"] / a["paragraphs"],
                       word_count_change=b["section_words"] - a["section_words"],
                       relative_length_change=b["section_words"] / a["section_words"] - 1,
                       idf_documents=idf.n, tfidf_cosine_distance=idf.distance(old_terms, new_terms),
                       negative_share_change=b["negative_share"] - a["negative_share"],
                       uncertainty_share_change=b["uncertainty_share"] - a["uncertainty_share"])
            features.append(row)
    return features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dictionary", type=Path, help="local copy of the pinned 2014 .cat file")
    features = build(ROOT, read_dictionary(parser.parse_args().dictionary))
    output = ROOT / "evidence/filing_text_features.csv"
    with TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / output.name
        write_rows(pending, features[0].keys(), features)
        pending.replace(output)
    print(f"Saved {len(features)} filing pairs to {output}")


if __name__ == "__main__":
    main()
