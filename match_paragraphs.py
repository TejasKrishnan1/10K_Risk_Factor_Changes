"""Match Item 1A passages across adjacent fiscal years in the expanded study."""

import csv
import re
import unicodedata
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime
from itertools import accumulate, groupby, pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.optimize import linear_sum_assignment

from extract import FilingText
from manifest import read_manifest

ROOT = Path(__file__).resolve().parent
LAYOUT = re.compile(
    r"(?:table of contents|(?:page )?\d{1,3}|[•▪●]|"
    r"(?:[^|]{1,70}\s*\|\s*)?\d{4} form 10-k\s*(?:\|\s*)?(?:page )?\d{1,3}|"
    r"[\w .&-]+ - \d{4} annual report|[a-z]+ \d{1,2}, \d{4} form 10-k)", re.I)
TYPOGRAPHY = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "\u00ad": ""})
THRESHOLD = 0.65


class ParagraphHTML(FilingText):
    """Keep block breaks, while treating wrapped source lines as spaces."""

    def __init__(self):
        super().__init__()
        self.div_breaks = []
        self.last_position = None

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return super().handle_starttag(tag, attrs)
        style = (dict(attrs).get("style") or "").lower().replace(" ", "")
        top = re.search(r"top:([-\d.]+)px", style)
        separator = "\n"
        if "display:inline" in style:
            separator = ""
        elif "position:absolute" in style and top:
            # PDF-like layouts use separate divs even for runs on the same line.
            y = float(top[1])
            font = (("font-weight:bold" in style), ("font-style:italic" in style))
            if self.last_position:
                prev_y, prev_font = self.last_position
                if 0 <= y - prev_y <= 20 and font == prev_font:
                    separator = " "
            self.last_position = y, font
        else:
            self.last_position = None
        self.div_breaks.append("" if separator != "\n" or top else "\n")
        if not self.hidden_depth:
            self.parts.append(separator)

    def handle_endtag(self, tag):
        if tag == "div" and self.div_breaks:
            end = self.div_breaks.pop()
            if not self.hidden_depth:
                self.parts.append(end)
        else:
            super().handle_endtag(tag)

    def handle_data(self, data):
        super().handle_data(re.sub(r"\s+", " ", data))


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    text: str


def passages(raw, section):
    parser = ParagraphHTML()
    parser.feed(raw)
    parser.close()
    blocks = [" ".join(s.split()) for s in "".join(parser.parts).splitlines() if s.strip()]
    compact = ["".join(b.split()) for b in blocks]
    document = "".join(compact)
    lines = section.splitlines()
    ends = list(accumulate(len("".join(s.split())) for s in lines))
    body = "".join(section.split())
    begin = document.find(body)
    if not body or begin < 0 or document.find(body, begin + 1) >= 0:
        raise ValueError("Item 1A does not align uniquely with the source HTML")
    stop = begin + len(body)
    result = []
    offset = 0
    skipped = False
    for text, key in zip(blocks, compact):
        left, right = max(offset, begin), min(offset + len(key), stop)
        if left < right:
            if left != offset or right != offset + len(key):
                positions = [m.start() for m in re.finditer(r"\S", text)]
                text = text[positions[left-offset]:positions[right-offset-1]+1]
            start = bisect_right(ends, left-begin) + 1
            end = bisect_right(ends, right-begin-1) + 1
            if LAYOUT.fullmatch(text):
                skipped = True
            else:
                if skipped and result and text[0].islower() and result[-1].text[-1] not in ".!?":
                    previous = result.pop()
                    start, text = previous.start, previous.text + " " + text
                result.append(Passage(start, end, text))
                skipped = False
        offset += len(key)
        if offset >= stop:
            break
    if not result:
        raise ValueError("Item 1A contains no comparable passages")
    return result


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).translate(TYPOGRAPHY).casefold().split())


def shingles(text):
    tokens = re.findall(r"\w+|[^\w\s]", normalized(text))
    return Counter(pairwise(tokens))


def match(old, new):
    # Lock exact occurrences first, including duplicate copies in filing order.
    available = defaultdict(deque)
    for i, p in enumerate(old):
        available[normalized(p.text)].append(i)
    matches = {}
    used = set()
    for j, p in enumerate(new):
        queue = available[normalized(p.text)]
        if queue:
            i = queue.popleft()
            used.add(i)
            matches[j] = (i, "unchanged", 1.0)

    left = [i for i in range(len(old)) if i not in used]
    right = [j for j in range(len(new)) if j not in matches]
    # Count shared adjacent token pairs using an index scoped to these two filings.
    grams = [shingles(old[i].text) for i in left]
    sizes = [sum(g.values()) for g in grams]
    index = defaultdict(list)
    for i, g in enumerate(grams):
        for token_pair, n in g.items():
            index[token_pair].append((i, n))
    weights = np.zeros((len(left), len(right)))
    for j, pos in enumerate(right):
        g = shingles(new[pos].text)
        size = sum(g.values())
        shared = Counter()
        for token_pair, count in g.items():
            for i, n in index[token_pair]:
                shared[i] += min(n, count)
        for i, overlap in shared.items():
            score = 2 * overlap / (sizes[i] + size)
            if overlap >= 4 and score >= THRESHOLD:
                weights[i, j] = score
    if left and right:
        ii, jj = linear_sum_assignment(weights, maximize=True)
        for i, j in zip(ii, jj):
            if weights[i, j]:
                matches[right[j]] = (left[i], "edited", weights[i, j])
                used.add(left[i])
    for j in range(len(new)):
        i, status, score = matches.get(j, (None, "added", None))
        yield i, j, status, score
    for i in range(len(old)):
        if i not in used:
            yield i, None, "removed", None


def copied_phrases(source, other, unmatched):
    """Find literal runs of 12 words in the opposite filing, including already matched passages."""
    def phrases(text):
        words = normalized(text).split()
        return {tuple(words[k:k + 12]) for k in range(len(words) - 11)}

    wanted = defaultdict(list)
    for i in unmatched:
        for phrase in phrases(source[i].text):
            wanted[phrase].append(i)
    links = defaultdict(set)
    if wanted:
        for j, passage in enumerate(other):
            for phrase in phrases(passage.text):
                for i in wanted.get(phrase, ()):
                    links[i].add(j + 1)
    return links


def comparison(old, new):
    rows = list(match(old, new))
    prior_links = copied_phrases(old, new, [i for i, j, _, _ in rows if j is None])
    current_links = copied_phrases(new, old, [j for i, j, _, _ in rows if i is None])
    for i, j, status, score in rows:
        links = prior_links.get(i) or current_links.get(j) or ()
        if links:
            status = "partial_prior" if j is None else "partial_current"
        yield i, j, status, score, ",".join(str(n) for n in sorted(links))


def side(items, i):
    if i is None:
        return ("", "", "", "")
    p = items[i]
    return (i + 1, p.start, p.end, p.text)


def run(root):
    filings = read_manifest(root / "study_filings_2016_2024.csv")
    with (root / "evidence/study_exclusions.csv").open(newline="") as src:
        excluded = {r["accession"] for r in csv.DictReader(src)}
    filings.sort(key=lambda r: (r["cik"], r["report_date"], r["accepted_at"], r["accession"]))
    data = root / "data"
    output = data / "paragraph_matches.csv"
    n_pairs = 0
    with TemporaryDirectory(dir=data) as tmp:
        path = Path(tmp) / output.name
        with path.open("w", newline="", encoding="utf-8") as out:
            writer = csv.writer(out, lineterminator="\n")
            fields = ("paragraph", "first_line", "last_line", "text")
            writer.writerow(["ticker", "prior_accession", "accession", "status", "similarity", "overlap_in_opposite_paragraphs",
                             *["prior_" + f for f in fields], *["current_" + f for f in fields]])
            for _, group in groupby(filings, key=lambda r: r["cik"]):
                prev = None
                for row in group:
                    acc = row["accession"]
                    if acc in excluded:
                        prev = None
                        continue
                    period = date.fromisoformat(row["report_date"])
                    try:
                        current = passages((data / "raw" / (acc + ".html")).read_text(encoding="utf-8"),
                                           (data / "sections" / (acc + ".txt")).read_text(encoding="utf-8"))
                    except ValueError as exc:
                        raise ValueError(f"{acc}: {exc}") from exc
                    accepted = datetime.fromisoformat(row["accepted_at"])
                    if prev and 350 <= (period - prev_period).days <= 380 and prev_time < accepted:
                        for i, j, status, score, links in comparison(prev, current):
                            writer.writerow([row["ticker"], prev_acc, acc, status,
                                             "" if score is None else round(score, 6), links,
                                             *side(prev, i), *side(current, j)])
                        n_pairs += 1
                    prev, prev_acc, prev_period, prev_time = current, acc, period, accepted
        path.replace(output)
    print(f"Saved paragraph matches for {n_pairs} annual filing pairs to {output}")


if __name__ == "__main__":
    run(ROOT)
