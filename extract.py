"""Save Item 1A from the local 10-K filings listed in the selected filing CSV."""
import re
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile

from manifest import DEFAULT, manifest_argument, read_manifest

ROOT = Path(__file__).resolve().parent
BLOCKS = {"p", "div", "tr", "td", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
HIDDEN = {"script", "style", "ix:header"}

START = re.compile(
    r"^item\s*1a[\s.:–—-]*risk\s+factors[. \t]*$",
    re.I | re.M,
)
END = re.compile(
    r"^item\s*(?:1b[\s.:–—-]*unresolved staff comments|"
    r"1c[\s.:–—-]*cybersecurity|2[\s.:–—-]*properties)[. \t]*$",
    re.I | re.M,
)


class FilingText(HTMLParser):
    """Keep line breaks around headings and paragraphs, but join inline text."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN:
            self.hidden_depth += 1
        elif tag in BLOCKS and not self.hidden_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in HIDDEN:
            self.hidden_depth = max(0, self.hidden_depth - 1)
        elif tag in BLOCKS and not self.hidden_depth:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden_depth:
            self.parts.append(data)


def extract_item_1a(html):
    parser = FilingText()
    parser.feed(html)
    parser.close()

    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    text = "\n".join(line for line in lines if line)

    # The contents page repeats the headings. Keep the longest bounded section.
    sections = []
    for start in START.finditer(text):
        end = END.search(text, start.end())
        if end:
            section = text[start.end():end.start()].strip()
            if not START.search(section):
                sections.append(section)

    return max(sections, key=len, default="")


def save_section(path, section):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp.write(section + "\n")
    Path(temp.name).replace(path)


def main(manifest=DEFAULT):
    output = ROOT / "data" / "sections"
    output.mkdir(parents=True, exist_ok=True)

    for row in read_manifest(manifest):
        accession = row["accession"]
        raw = ROOT / "data" / "raw" / f"{accession}.html"
        if not raw.is_file():
            raise SystemExit(f"Missing {raw.name}. Run python3 collect.py first.")

        section = extract_item_1a(raw.read_text(encoding="utf-8"))
        if not section:
            raise SystemExit(f"Could not locate Item 1A in {raw.name}.")

        save_section(output / f"{accession}.txt", section)

        words = len(section.split())
        flag = " (short section: review boundaries)" if words < 1500 else ""
        print(f"{row['ticker']} {row['report_date']}: {words:,} words{flag}")


if __name__ == "__main__":
    main(manifest_argument(__doc__))
