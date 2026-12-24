"""Collect winners of other awards that are given out before the Oscars.

Covers the Golden Globes and Critics Choice for acting, the writers guild, and
the Annie and producers guild awards for animation. Saves one private table to
data/curated/. Run it again after each year's awards.
"""

import csv
import json
import re
import urllib.parse
import urllib.request

from oscar_patterns.data import MORE_AWARDS_FILE, MORE_AWARDS_START

GLOBE = "Golden Globe Award for Best "
CRITICS = "Critics' Choice Movie Award for Best "
GUILD = "Writers Guild of America Award for Best "
# Page -> (body, matching Oscar, year before the body's first ceremony)
LISTS = {
    GLOBE + "Actor in a Motion Picture – Drama": ("Globe", "Best Actor", 1943),
    GLOBE + "Actor in a Motion Picture – Musical or Comedy": (
        "Globe",
        "Best Actor",
        1943,
    ),
    GLOBE + "Actress in a Motion Picture – Drama": ("Globe", "Best Actress", 1943),
    GLOBE + "Actress in a Motion Picture – Musical or Comedy": (
        "Globe",
        "Best Actress",
        1943,
    ),
    GLOBE + "Supporting Actor – Motion Picture": (
        "Globe",
        "Best Supporting Actor",
        1943,
    ),
    GLOBE + "Supporting Actress – Motion Picture": (
        "Globe",
        "Best Supporting Actress",
        1943,
    ),
    CRITICS + "Actor": ("Critics Choice", "Best Actor", 1995),
    CRITICS + "Actress": ("Critics Choice", "Best Actress", 1995),
    CRITICS + "Supporting Actor": ("Critics Choice", "Best Supporting Actor", 1995),
    CRITICS + "Supporting Actress": (
        "Critics Choice",
        "Best Supporting Actress",
        1995,
    ),
    GUILD + "Original Screenplay": ("WGA", "Original Screenplay", 1948),
    GUILD + "Adapted Screenplay": ("WGA", "Adapted Screenplay", 1948),
    "Annie Award for Best Animated Feature": ("Annie", "Animated Feature", 1973),
    "Producers Guild of America Award for Best Animated Motion Picture": (
        "PGA",
        "Animated Feature",
        1989,
    ),
}
WINNER = re.compile(r"FAEB86|B0C4DE", re.I)
ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b")


def download() -> dict[str, str]:
    pages, titles = {}, list(LISTS)
    for start in range(0, len(titles), 7):
        query = urllib.parse.urlencode(
            {
                "action": "query",
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "titles": "|".join(titles[start : start + 7]),
                "format": "json",
                "formatversion": 2,
            }
        )
        request = urllib.request.Request(
            f"https://en.wikipedia.org/w/api.php?{query}",
            headers={"User-Agent": "awards-history-research/1.0"},
        )
        with urllib.request.urlopen(request, timeout=40) as response:
            for page in json.load(response)["query"]["pages"]:
                text = page["revisions"][0]["slots"]["main"]["content"]
                pages[page["title"]] = text
    return pages


def clean(cell: str) -> str:
    cell = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", cell)
    cell = cell.split("|")[-1]
    cell = re.sub(
        r"\{\{[^{}]*\}\}|<[^>]+>|'{2,}|[†‡§]|\((?:tie|posthumous)[^)]*\)",
        " ",
        cell,
        flags=re.I,
    )
    return re.sub(r"\s+", " ", cell).strip()


def winners(text: str, title: str) -> list[dict]:
    body, award, before = LISTS[title]
    text = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref.*?</ref>", "", text, flags=re.S)
    year, rows = None, []
    for row in re.split(r"\n\|-", text):
        shaded_row = bool(WINNER.search(row.split("\n", 1)[0]))
        cells = re.split(r"\n[|!](?![}\-+])|\|\|", row)[1:]
        if cells and not WINNER.search(cells[0]):
            if ordinal := ORDINAL.search(re.sub(r"style=\"[^\"]*\"", "", cells[0])):
                year = before + int(ordinal[1])
                cells = cells[1:]
        picked = [cell for cell in cells if shaded_row or WINNER.search(cell)]
        if picked and year and year >= MORE_AWARDS_START and clean(picked[0]):
            rows.append(
                {"year": year, "body": body, "award": award, "winner": clean(picked[0])}
            )
    return rows


def main() -> None:
    pages = download()
    rows = [row for title in LISTS for row in winners(pages[title], title)]
    MORE_AWARDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with MORE_AWARDS_FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "winners saved to", MORE_AWARDS_FILE)


if __name__ == "__main__":
    main()
