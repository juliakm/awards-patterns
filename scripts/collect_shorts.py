"""Collect facts about Oscar-nominated shorts from Wikipedia and Wikidata.

Saves running times and the winners of other shorts awards to data/curated/,
which stays private. Run it again after each ceremony.
"""

import csv
import io
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from oscar_patterns.data import SHORTS, SHORTS_START, load_nominations

LENGTHS = Path("data/curated/shorts-lengths.csv")
AWARDS = Path("data/curated/shorts-awards.csv")
AGENT = {"User-Agent": "awards-history-research/1.0"}
# Page -> (body, Oscar, year before the first ceremony)
LISTS = {
    "Annie Award for Best Animated Short Subject": ("Annie", "Animated Short", 1973),
    "BAFTA Award for Best Short Animation": ("BAFTA", "Animated Short", 1947),
}
CEREMONY = re.compile(r"\[\[(\d+)(?:st|nd|rd|th) (?:Annie|British Academy)[^\]]*Awards")
WINNER = re.compile(r"FAEB86;?\"\s*\|\s*'{2,}(.+?)'{4,}", re.I)
# Wikipedia lists these on many pages with different layouts, so they're typed in.
CINEMA_EYE = {
    2011: ["The Poodle Trainer"],
    2012: ["Diary"],
    2013: ["Good Bye Mandima (Kwa Heri Mandima)"],
    2014: ["A Story for the Modlins"],
    2015: ["The Lion's Mouth Opens"],
    2016: ["Buffalo Juggalos", "Hotel 22"],
    2017: ["La Laguna"],
    2018: ["The Rabbit Hunt"],
    2019: ["My Dead Dad's Porno Tapes"],
    2020: ["Ghosts of Sugar Land"],
    2021: ["A Love Song for Latasha"],
    2022: ["Three Songs for Benazir"],
    2023: ["Nuisance Bear"],
    2024: ["Black Girls Play: The Story of Hand Games"],
    2025: ["Incident"],
    2026: ["All the Empty Rooms"],
}
# Missing from both sources, or listed there for a different cut or in seconds.
KNOWN_MINUTES = {
    "Revolting Rhymes": 29,
    "Butterfly": 15,
    "World of Tomorrow": 17,
    "Pitääkö Mun Kaikki Hoitaa? (Do I Have to Take Care of Everything?)": 7,
}


def fetch(url: str, query: dict, headers: dict | None = None) -> str:
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(query).encode(),
        headers={**AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode()


def wikipedia(titles: list[str]) -> dict[str, str]:
    pages = {}
    for start in range(0, len(titles), 45):
        reply = fetch(
            "https://en.wikipedia.org/w/api.php",
            {
                "action": "query",
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "titles": "|".join(titles[start : start + 45]),
                "format": "json",
                "formatversion": 2,
            },
        )
        for page in json.loads(reply)["query"]["pages"]:
            if "revisions" in page:
                text = page["revisions"][0]["slots"]["main"]["content"]
                pages[page["title"]] = text
    return pages


def minutes(text: str) -> float | None:
    """Read the running time from a film article's infobox."""
    field = re.search(r"\n\s*\|\s*runtime\s*=([^\n]*)", text)
    if not field:
        return None
    timed = re.search(r"\{\{duration\|(?:h=(\d+)\|)?m=(\d+)", field[1], re.I)
    if timed:
        return int(timed[1] or 0) * 60 + int(timed[2])
    plain = re.search(r"\d+", field[1])
    return int(plain[0]) if plain else None


def film_lengths(films: pd.DataFrame) -> list[dict]:
    ids = " ".join(f'"{film}"' for film in films["FilmId"].unique())
    reply = fetch(
        "https://query.wikidata.org/sparql",
        {
            "query": f"""SELECT ?imdb ?title ?minutes WHERE {{
            VALUES ?imdb {{ {ids} }} ?film wdt:P345 ?imdb .
            OPTIONAL {{ ?film wdt:P2047 ?minutes }}
            OPTIONAL {{ ?page schema:about ?film; schema:name ?title;
              schema:isPartOf <https://en.wikipedia.org/> }} }}"""
        },
        {"Accept": "text/csv"},
    )
    found = pd.read_csv(io.StringIO(reply)).drop_duplicates("imdb").set_index("imdb")
    pages = wikipedia(found["title"].dropna().tolist())
    rows = []
    for film in films.drop_duplicates("FilmId").itertuples():
        entry = found.loc[film.FilmId] if film.FilmId in found.index else None
        length = KNOWN_MINUTES.get(film.Film)
        if length is None and entry is not None:
            length = minutes(pages.get(entry["title"], "")) or entry["minutes"]
        rows.append({"film_id": film.FilmId, "minutes": length})
    return rows


def award_winners() -> list[dict]:
    rows = [
        {"year": year, "body": "Cinema Eye", "award": "Documentary Short", "film": film}
        for year, films in CINEMA_EYE.items()
        for film in films
    ]
    for page, text in wikipedia(list(LISTS)).items():
        body, award, before = LISTS[page]
        year = None
        for row in re.split(r"\n\|-[^\n]*", text):
            if ceremony := CEREMONY.search(row):
                year = before + int(ceremony[1])
            winner = WINNER.search(row)
            if winner and year and year >= SHORTS_START:
                film = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", winner[1])
                film = film.replace("'''", "").strip("' ")
                rows.append({"year": year, "body": body, "award": award, "film": film})
    return rows


def save(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "rows saved to", path)


def main() -> None:
    nominations = load_nominations()
    films = nominations[
        nominations["CanonicalCategory"].isin(SHORTS)
        & (nominations["ceremony_year"] >= SHORTS_START)
    ]
    save(LENGTHS, film_lengths(films))
    save(AWARDS, award_winners())


if __name__ == "__main__":
    main()
