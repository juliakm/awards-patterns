"""Collect Producers Guild and Directors Guild winners from Wikipedia.

Saves one private table to data/curated/. Run it again after each year's awards.
"""

import csv
import json
import re
import urllib.parse
import urllib.request

from oscar_patterns.data import GUILDS_FILE, GUILDS_START

LISTS = {
    "Producers Guild of America Award for Best Theatrical Motion Picture": "PGA",
    "Directors Guild of America Award for Outstanding Directorial Achievement "
    "in Theatrical Feature Film": "DGA",
}
# The year a film came out, followed by the number of that guild's ceremony.
SEASON = re.compile(r"((?:19|20)\d\d)\D{0,60}?\(?\[?\[?[^\n]*?\d+(?:st|nd|rd|th)")


def download() -> dict[str, str]:
    query = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": "|".join(LISTS),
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
    return {
        page["title"]: page["revisions"][0]["slots"]["main"]["content"]
        for page in pages
    }


def clean(cell: str) -> str:
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = re.sub(r"\{\{[^{}]*\}\}|<[^>]+>|'{2,}|[†‡]", " ", cell)
    return re.sub(r"\s+", " ", cell).strip()


def winners(text: str, body: str) -> list[dict]:
    text = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref.*?</ref>", "", text, flags=re.S)
    year, rows = None, []
    for row in re.split(r"\n\|-", text):
        header = re.search(r"\n[|!][^\n]*(?:rowspan|<small>)[^\n]*", row)
        if header and (season := SEASON.search(clean_header(header[0]))):
            year = int(season[1]) + 1
        shaded = row.split("\n", 1)[0] if "FAEB86" in row.split("\n", 1)[0] else ""
        cells = re.split(r"\n[|!]|\|\|", row)[1:]
        if shaded:
            named = [clean(cell.split("|")[-1]) for cell in map(unlink, cells)]
        else:
            named = [
                clean(cell.split("|", 1)[1])
                for cell in map(unlink, cells)
                if "FAEB86" in cell and "|" in cell
            ]
        named = [name for name in named if name]
        if year and year >= GUILDS_START and len(named) >= 2:
            film = named[1] if body == "DGA" else named[0]
            rows.append({"year": year, "body": body, "film": film})
    return rows


def unlink(cell: str) -> str:
    return re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)


def clean_header(cell: str) -> str:
    return clean(unlink(cell).split("|")[-1])


def main() -> None:
    pages = download()
    rows = [row for title, body in LISTS.items() for row in winners(pages[title], body)]
    GUILDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with GUILDS_FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "winners saved to", GUILDS_FILE)


if __name__ == "__main__":
    main()
