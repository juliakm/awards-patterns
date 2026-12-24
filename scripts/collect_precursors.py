"""Collect SAG and BAFTA nominees and winners from Wikipedia's award lists.

Saves the page text to data/raw/ and one tidy table to data/curated/. Both stay
private. Run with --offline to rebuild the table from the saved pages.
"""

import csv
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PAGES = Path("data/raw/wikipedia-precursors")
OUTPUT = Path("data/curated/precursor-nominees.csv")
SAG = "Actor Award for Outstanding Performance by a "
BAFTA = "BAFTA Award for Best "
# Wikipedia page title -> (award body, the matching Oscar)
LISTS = {
    SAG + "Cast in a Motion Picture": ("SAG", "Best Picture"),
    SAG + "Male Actor in a Leading Role": ("SAG", "Best Actor"),
    SAG + "Female Actor in a Leading Role": ("SAG", "Best Actress"),
    SAG + "Male Actor in a Supporting Role": ("SAG", "Best Supporting Actor"),
    SAG + "Female Actor in a Supporting Role": ("SAG", "Best Supporting Actress"),
    BAFTA + "Film": ("BAFTA", "Best Picture"),
    BAFTA + "Direction": ("BAFTA", "Best Director"),
    BAFTA + "Actor in a Leading Role": ("BAFTA", "Best Actor"),
    BAFTA + "Actress in a Leading Role": ("BAFTA", "Best Actress"),
    BAFTA + "Actor in a Supporting Role": ("BAFTA", "Best Supporting Actor"),
    BAFTA + "Actress in a Supporting Role": ("BAFTA", "Best Supporting Actress"),
    BAFTA + "Original Screenplay": ("BAFTA", "Original Screenplay"),
    BAFTA + "Adapted Screenplay": ("BAFTA", "Adapted Screenplay"),
    BAFTA + "Cinematography": ("BAFTA", "Cinematography"),
    BAFTA + "Editing": ("BAFTA", "Film Editing"),
    BAFTA + "Production Design": ("BAFTA", "Production Design"),
    BAFTA + "Costume Design": ("BAFTA", "Costume Design"),
    BAFTA + "Makeup and Hair": ("BAFTA", "Makeup and Hairstyling"),
    BAFTA + "Sound": ("BAFTA", "Sound"),
    BAFTA + "Special Visual Effects": ("BAFTA", "Visual Effects"),
    BAFTA + "Original Music": ("BAFTA", "Original Score"),
    BAFTA + "Animated Film": ("BAFTA", "Animated Feature"),
    BAFTA + "Documentary": ("BAFTA", "Documentary Feature"),
    BAFTA + "Film Not in the English Language": ("BAFTA", "International Feature"),
}
# These lists name the person before the film.
PERSON_FIRST = ("Direction", "Role")
WINNER_COLOR = "FAEB86"
CEREMONY = re.compile(
    r"\[\[(\d+)(?:st|nd|rd|th) (Screen Actors Guild|Actor|British Academy)[^\]]*Awards"
)


def download() -> None:
    PAGES.mkdir(parents=True, exist_ok=True)
    titles = list(LISTS)
    for start in range(0, len(titles), 8):
        query = urllib.parse.urlencode(
            {
                "action": "query",
                "prop": "revisions",
                "rvprop": "ids|timestamp|content",
                "rvslots": "main",
                "titles": "|".join(titles[start : start + 8]),
                "format": "json",
                "formatversion": 2,
            }
        )
        request = urllib.request.Request(
            f"https://en.wikipedia.org/w/api.php?{query}",
            headers={"User-Agent": "awards-history-research/1.0"},
        )
        with urllib.request.urlopen(request, timeout=40) as response:
            pages = json.load(response)["query"]["pages"]
        for page in pages:
            revision = page["revisions"][0]
            print(revision["revid"], revision["timestamp"], page["title"])
            text = revision["slots"]["main"]["content"]
            (PAGES / f"{page['title']}.txt").write_text(text, encoding="utf-8")


def clean(cell: str) -> str:
    cell = re.sub(r"^[^|\[{']*(?:style|rowspan|align|scope)[^|]*\|", "", cell.strip())
    cell = re.sub(
        r"\{\{sortname\|([^|}]*)\|([^|}]*)[^}]*\}\}", r"\1 \2", cell, flags=re.I
    )
    cell = re.sub(r"\{\{sort\|[^|]*\|(.*?)\}\}", r"\1", cell, flags=re.I)
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = re.sub(r"\{\{[^{}]*\}\}|<small>.*?</small>|<[^>]+>|'{2,}|[†‡]", " ", cell)
    return re.sub(r"\s+", " ", cell).strip()


def nominees(title: str) -> list[dict]:
    text = (PAGES / f"{title}.txt").read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref.*?</ref>", "", text, flags=re.S)
    # Skip the infobox above the tables and the statistics below them.
    decades = text.index("===2020s===")
    start = text.rindex("\n==", 0, text.index("\n==="))
    text = text[start:decades] + re.split(r"\n==[^=]", text[decades:])[0]
    body, award = LISTS[title]
    year, found = None, []
    for row in re.split(r"\n\|-[^\n]*", text):
        row = row.split("\n|}")[0]
        cells = re.split(r"\n[|!](?![}\-+])|\|\|", row)[1:]
        if ceremony := CEREMONY.search(row):
            first = 1947 if body == "BAFTA" else 1994
            year, cells = first + int(ceremony[1]), cells[1:]
        values = [value for value in map(clean, cells) if value]
        if year is None or len(values) < 2:
            continue
        name, film = values[:2] if title.endswith(PERSON_FIRST) else values[1::-1]
        found.append(
            {
                "year": year,
                "body": body,
                "award": award,
                "film": film,
                "name": name,
                "won": WINNER_COLOR in row.upper(),
            }
        )
    return found


def main() -> None:
    if "--offline" not in sys.argv:
        download()
    rows = [row for title in LISTS for row in nominees(title)]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "nominees saved to", OUTPUT)


if __name__ == "__main__":
    main()
