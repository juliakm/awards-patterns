"""Load the private Kaggle file and build the small tables the site publishes."""

from __future__ import annotations

import re
import unicodedata
from itertools import combinations
from pathlib import Path

import pandas as pd

RAW_FILE = Path("data/raw/kaggle-the-oscar-award-v13/full_data.csv")

# Ceremonies 3-5 ran on a different calendar; the rest are ordinal + 1928.
EARLY_CEREMONY_YEARS = {3: 1930, 4: 1931, 5: 1932}


def ceremony_year(ceremony: int) -> int:
    """Return the calendar year a ceremony number was held."""
    return EARLY_CEREMONY_YEARS.get(ceremony, ceremony + 1928)


def load_nominations(path: Path = RAW_FILE) -> pd.DataFrame:
    """Return one row per competitive ballot entry."""
    rows = pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False)
    rows = rows[~rows["Class"].isin(["Special", "SciTech"])].copy()
    rows["Ceremony"] = rows["Ceremony"].astype(int)
    rows["ceremony_year"] = rows["Ceremony"].map(ceremony_year)
    rows["won"] = rows["Winner"] == "True"
    # The file also lists write-ins, withdrawn nominations and preliminary lists.
    # Write-ins can still win, and ceremony 2 never announced nominees, so its
    # flagged rows are the only field that year.
    unofficial = (
        rows["Note"].str.contains("NOT AN OFFICIAL NOMINATION", regex=False)
        & ~rows["won"]
        & (rows["Ceremony"] != 2)
    )
    return rows[~unofficial]


def film_totals(nominations: pd.DataFrame) -> pd.DataFrame:
    """Count each film's nominations and wins at each ceremony."""
    films = nominations[nominations["FilmId"] != ""].copy()
    # Early acting rows can credit one performance to several films.
    films["FilmId"] = films["FilmId"].str.split("|")
    films["Film"] = films["Film"].str.split("|")
    films = films[films["FilmId"].str.len() == films["Film"].str.len()]
    films = films.explode(["FilmId", "Film"])
    grouped = films.groupby(["Ceremony", "FilmId"], as_index=False)
    return grouped.agg(
        film=("Film", "first"), nominations=("won", "size"), wins=("won", "sum")
    )


def most_nominated_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Compare each ceremony's most-nominated film with its Best Picture winner."""
    totals = film_totals(nominations)
    picture = nominations[
        (nominations["CanonicalCategory"] == "BEST PICTURE") & nominations["won"]
    ]
    rows = []
    for row in picture.sort_values("Ceremony").itertuples():
        field = totals[totals["Ceremony"] == row.Ceremony]
        leaders = field[field["nominations"] == field["nominations"].max()]
        winner = field[field["FilmId"] == row.FilmId].iloc[0]
        rows.append(
            {
                "ceremony": row.Ceremony,
                "year": row.ceremony_year,
                "picture_winner": row.Film,
                "picture_winner_nominations": winner["nominations"],
                "most_nominated": " / ".join(sorted(leaders["film"])),
                "most_nominations": leaders["nominations"].iloc[0],
                "tied_for_most": len(leaders) > 1,
                "most_nominated_won": row.FilmId in set(leaders["FilmId"]),
            }
        )
    return pd.DataFrame(rows)


def picture_director_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Compare each ceremony's Best Picture winner with its Best Director winner."""
    picture = nominations[
        (nominations["CanonicalCategory"] == "BEST PICTURE") & nominations["won"]
    ]
    # Ceremony 1 gave separate comedy and drama directing awards. The Assistant
    # Director award is a different category, so match on the start of the name.
    directing = nominations[
        nominations["CanonicalCategory"].str.startswith("DIRECTING")
    ]
    rows = []
    for row in picture.sort_values("Ceremony").itertuples():
        field = directing[directing["Ceremony"] == row.Ceremony]
        winners = field[field["won"]]
        # A few early nominations credit one director for several films.
        nominated = set(field["FilmId"].str.split("|").explode())
        won = set(winners["FilmId"].str.split("|").explode())
        rows.append(
            {
                "ceremony": row.Ceremony,
                "year": row.ceremony_year,
                "picture_winner": row.Film,
                "director_winner_film": " / ".join(winners["Film"]),
                "director_winner": " / ".join(winners["Name"]),
                "picture_nominated_for_director": row.FilmId in nominated,
                "split": row.FilmId not in won,
            }
        )
    return pd.DataFrame(rows)


OVERDUE_LOSSES = 3


def acting_history(nominations: pd.DataFrame) -> pd.DataFrame:
    """Add each acting nominee's wins and losses from earlier ceremonies."""
    acting = nominations[nominations["Class"] == "Acting"].copy()
    race = ["Ceremony", "CanonicalCategory"]
    # At ceremony 3 one nomination could cover two films, which the file lists as
    # two rows. Keep the row that won.
    acting = acting.sort_values("won", ascending=False, kind="stable")
    acting = acting.drop_duplicates([*race, "NomineeIds"]).sort_index()

    # Someone can be nominated twice in one year, so add up whole ceremonies.
    yearly = acting.groupby(["NomineeIds", "Ceremony"])["won"].agg(["size", "sum"])
    before = yearly.groupby(level="NomineeIds").cumsum() - yearly
    before["past_wins"] = before["sum"]
    before["past_losses"] = before["size"] - before["sum"]
    acting = acting.join(
        before[["past_wins", "past_losses"]], on=["NomineeIds", "Ceremony"]
    )

    # What each nominee would win if every name on the ballot had the same chance.
    odds = acting.groupby(race)["won"]
    acting["even_odds"] = odds.transform("sum") / odds.transform("size")
    acting["never_won"] = acting["past_wins"] == 0
    acting["overdue"] = acting["never_won"] & (acting["past_losses"] >= OVERDUE_LOSSES)
    return acting


def overdue_groups_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Count acting wins by how many times the nominee had lost before."""
    acting = acting_history(nominations)
    losses = acting["past_losses"].clip(upper=5).astype(str).replace("5", "5+")
    acting["group"] = losses.where(acting["never_won"], "Already won")
    grouped = acting.groupby("group", as_index=False)
    table = grouped.agg(
        nominations=("won", "size"), wins=("won", "sum"), even_odds=("even_odds", "sum")
    )
    table["even_odds"] = table["even_odds"].round(1)
    return table


def overdue_nominees_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """List every acting nominee with three or more losses and no win."""
    acting = acting_history(nominations)
    columns = {
        "ceremony_year": "year",
        "Name": "name",
        "Film": "film",
        "past_losses": "past_losses",
        "won": "won",
    }
    overdue = acting.loc[acting["overdue"], list(columns)].rename(columns=columns)
    return overdue.reset_index(drop=True)


# Awards compared with Best Picture, as patterns that match the start of a category
# name. Some awards split by color, genre or script type, so a film can win any of them.
PAIRED_AWARDS = {
    "Director": r"DIRECTING",
    "Screenplay": r"WRITING \((?:Adapted|Original) Screenplay\)",
    "Acting": r"ACT(?:OR|RESS) IN A ",
    "Film Editing": r"FILM EDITING",
    "Cinematography": r"CINEMATOGRAPHY",
    "Production Design": r"ART DIRECTION",
    "Costume Design": r"COSTUME DESIGN",
    "Score": r"MUSIC \(Original (?:Score|Song Score)",
    "Sound": r"SOUND (?:MIXING|RECORDING)",
}


def picture_pairs_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Show which other awards each Best Picture winner was up for and won."""
    films = nominations.assign(FilmId=nominations["FilmId"].str.split("|"))
    films = films.explode("FilmId")
    picture = films[(films["CanonicalCategory"] == "BEST PICTURE") & films["won"]]
    rows = []
    for row in picture.sort_values("Ceremony").itertuples():
        ceremony = films[films["Ceremony"] == row.Ceremony]
        for award, pattern in PAIRED_AWARDS.items():
            field = ceremony[ceremony["CanonicalCategory"].str.match(pattern)]
            if field.empty:
                continue  # Not every award existed at every ceremony.
            mine = field[field["FilmId"] == row.FilmId]
            rows.append(
                {
                    "ceremony": row.Ceremony,
                    "year": row.ceremony_year,
                    "picture_winner": row.Film,
                    "award": award,
                    "nominated": len(mine) > 0,
                    "won": bool(mine["won"].any()),
                }
            )
    return pd.DataFrame(rows)


# Feature-film awards still given today that most Best Picture nominees could win.
MATCHABLE_AWARDS = {
    "Best Picture": "BEST PICTURE",
    "Director": "DIRECTING",
    "Adapted Screenplay": "WRITING (Adapted Screenplay)",
    "Original Screenplay": "WRITING (Original Screenplay)",
    "Best Actor": "ACTOR IN A LEADING ROLE",
    "Best Actress": "ACTRESS IN A LEADING ROLE",
    "Supporting Actor": "ACTOR IN A SUPPORTING ROLE",
    "Supporting Actress": "ACTRESS IN A SUPPORTING ROLE",
    "Film Editing": "FILM EDITING",
    "Cinematography": "CINEMATOGRAPHY",
    "Production Design": "ART DIRECTION",
    "Costume Design": "COSTUME DESIGN",
    "Makeup and Hairstyling": "MAKEUP AND HAIRSTYLING",
    "Score": "MUSIC (Original Score)",
    "Song": "MUSIC (Original Song)",
    "Sound": "SOUND MIXING",
    "Visual Effects": "VISUAL EFFECTS",
}
MATCHES_START = 1981


def matching_awards(nominations: pd.DataFrame) -> pd.DataFrame:
    """Compare every pair of awards at every ceremony since 1981."""
    films = nominations[nominations["ceremony_year"] >= MATCHES_START]
    films = films.assign(FilmId=films["FilmId"].str.split("|")).explode("FilmId")
    names = films.drop_duplicates("FilmId").set_index("FilmId")["Film"]
    rows = []
    for year, ceremony in films.groupby("ceremony_year"):
        fields = {}
        for award, category in MATCHABLE_AWARDS.items():
            field = ceremony[ceremony["CanonicalCategory"] == category]
            if field["won"].any():
                winners = set(field.loc[field["won"], "FilmId"])
                fields[award] = set(field["FilmId"]), winners
        picture = fields["Best Picture"][1]
        for first, second in combinations(fields, 2):
            if (first, second) == ("Adapted Screenplay", "Original Screenplay"):
                continue  # One film can't be up for both.
            (up_a, won_a), (up_b, won_b) = fields[first], fields[second]
            same = won_a & won_b
            rows.append(
                {
                    "year": year,
                    "first": first,
                    "second": second,
                    "match": bool(same),
                    "film": " / ".join(sorted(names[film] for film in same)),
                    # How often a random nominee for each award would be the same film.
                    "by_chance": len(up_a & up_b)
                    * (len(won_a) * len(won_b))
                    / (len(up_a) * len(up_b)),
                    "first_up_for_second": bool(won_a & up_b),
                    "second_up_for_first": bool(won_b & up_a),
                    "picture_won_neither": not picture & (won_a | won_b),
                }
            )
    return pd.DataFrame(rows)


def award_matches_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Count how often each pair of awards went to the same film."""
    pairs = matching_awards(nominations)
    pairs["since_2010"] = pairs["year"] >= 2010
    pairs["matches_since_2010"] = pairs["match"] & pairs["since_2010"]
    pairs["matches_without_picture"] = pairs["match"] & pairs["picture_won_neither"]
    table = pairs.groupby(["first", "second"], as_index=False, sort=False).agg(
        ceremonies=("match", "size"),
        matches=("match", "sum"),
        by_chance=("by_chance", "sum"),
        first_up_for_second=("first_up_for_second", "sum"),
        second_up_for_first=("second_up_for_first", "sum"),
        ceremonies_since_2010=("since_2010", "sum"),
        matches_since_2010=("matches_since_2010", "sum"),
        ceremonies_without_picture=("picture_won_neither", "sum"),
        matches_without_picture=("matches_without_picture", "sum"),
    )
    table["by_chance"] = table["by_chance"].round(1)
    return table.sort_values(
        "matches", ascending=False, kind="stable", ignore_index=True
    )


FEATURED_MATCHES = [
    ("Production Design", "Costume Design"),
    ("Film Editing", "Sound"),
]


def featured_matches_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """List the films behind the closest craft pairs since 2010."""
    pairs = matching_awards(nominations)
    pairs = pairs[pairs["year"] >= 2010].set_index(["first", "second"])
    columns = {
        f"{first} + {second}": pairs.loc[(first, second)].set_index("year")["film"]
        for first, second in FEATURED_MATCHES
    }
    return pd.DataFrame(columns).reset_index()


def load_honorary_ids(path: Path = RAW_FILE) -> set[str]:
    """Return the ids of everyone who was given an honorary or special Oscar."""
    rows = pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False)
    given = rows["CanonicalCategory"].isin(["HONORARY AWARD", "SPECIAL AWARD"])
    return set(rows.loc[given, "NomineeIds"].str.split("|").explode()) - {""}


def people_history(nominations: pd.DataFrame) -> pd.DataFrame:
    """List each person's nominations, one row per person per nomination."""
    race = nominations.groupby(["Ceremony", "CanonicalCategory"])["won"]
    people = nominations.assign(
        even_odds=race.transform("sum") / race.transform("size"),
        id=nominations["NomineeIds"].str.split("|"),
        person=nominations["Nominees"].str.split("|"),
    ).explode(["id", "person"])
    # Studios and countries have other prefixes, and some early nominees have no id.
    people = people[people["id"].str.startswith("nm")].copy()
    people["person"] = people["person"].str.strip()
    people["odds_of_losing"] = 1 - people["even_odds"]
    return people.sort_values("Ceremony", kind="stable")


def people_records(nominations: pd.DataFrame) -> pd.DataFrame:
    """Total each person's nominations, wins and odds of never winning."""
    return (
        people_history(nominations)
        .groupby("id")
        .agg(
            person=("person", "last"),
            nominations=("won", "size"),
            wins=("won", "sum"),
            first_year=("ceremony_year", "min"),
            last_year=("ceremony_year", "max"),
            even_odds=("even_odds", "sum"),
            chance_winless=("odds_of_losing", "prod"),
        )
    )


def winless_people_table(
    nominations: pd.DataFrame, honorary: set[str], minimum: int = 8
) -> pd.DataFrame:
    """List the people with the most nominations and no competitive win."""
    records = people_records(nominations)
    table = records[(records["wins"] == 0) & (records["nominations"] >= minimum)]
    table = table.assign(honorary=table.index.isin(honorary)).drop(columns="wins")
    table[["even_odds", "chance_winless"]] = table[
        ["even_odds", "chance_winless"]
    ].round(3)
    return table.sort_values(
        ["nominations", "person"], ascending=[False, True], ignore_index=True
    )


def winless_films_table(nominations: pd.DataFrame, minimum: int = 10) -> pd.DataFrame:
    """List the films with the most nominations and no wins."""
    films = film_totals(nominations)
    films = films[(films["wins"] == 0) & (films["nominations"] >= minimum)]
    films = films.assign(year=films["Ceremony"].map(ceremony_year))
    return films.sort_values(["nominations", "year"], ascending=[False, True])[
        ["year", "film", "nominations"]
    ].reset_index(drop=True)


def long_waits_table(nominations: pd.DataFrame, minimum: int = 8) -> pd.DataFrame:
    """List the people who lost most often before their first win."""
    people = people_history(nominations)
    wins = people[people["won"]].drop_duplicates("id").set_index("id")
    people = people.join(wins["ceremony_year"].rename("won_year"), on="id")
    before = people[people["ceremony_year"] < people["won_year"]]
    table = before.groupby("id").agg(
        person=("person", "last"),
        losses=("won", "size"),
        first_year=("ceremony_year", "min"),
        won_year=("won_year", "first"),
    )
    table["won_for"] = wins["Film"]
    table["won_year"] = table["won_year"].astype(int)
    table = table[table["losses"] >= minimum]
    return table.sort_values(
        ["losses", "won_year"], ascending=[False, True], ignore_index=True
    )


MAJOR_PATTERN = r"DIRECTING|WRITING|ACTOR|ACTRESS"
CRAFT_PATTERN = r"FILM EDITING|CINEMATOGRAPHY|ART DIRECTION|COSTUME DESIGN|MAKEUP|MUSIC|SOUND|VISUAL"
CRAFT_START = 1981


def picture_crafts_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """Split each Best Picture nominee's other nominations into major and craft."""
    films = nominations[nominations["ceremony_year"] >= CRAFT_START]
    category = films["CanonicalCategory"]
    films = films.assign(
        FilmId=films["FilmId"].str.split("|"),
        major=category.str.match(MAJOR_PATTERN),
        craft=category.str.match(CRAFT_PATTERN),
        editing=category == "FILM EDITING",
        director=category == "DIRECTING",
        acting=films["Class"] == "Acting",
        picture=category == "BEST PICTURE",
    )
    films["picture_won"] = films["picture"] & films["won"]
    table = (
        films.explode("FilmId")
        .groupby(["ceremony_year", "FilmId"])
        .agg(
            film=("Film", "first"),
            nominations=("won", "size"),
            oscars=("won", "sum"),
            major=("major", "sum"),
            craft=("craft", "sum"),
            editing=("editing", "sum"),
            director=("director", "any"),
            acting=("acting", "sum"),
            picture=("picture", "any"),
            won=("picture_won", "any"),
        )
    )
    table = table[table.pop("picture")].reset_index()
    table["field"] = table.groupby("ceremony_year")["film"].transform("size")
    return table.drop(columns="FilmId").rename(columns={"ceremony_year": "year"})


PRECURSOR_FILE = Path("data/curated/precursor-nominees.csv")
# BAFTA moved ahead of the Oscars in 2001. Before that it couldn't predict them.
PRECURSOR_START = 2001
ACTING_AWARDS = {
    "Best Actor": r"^ACTOR IN A LEADING",
    "Best Actress": r"^ACTRESS IN A LEADING",
    "Best Supporting Actor": r"^ACTOR IN A SUPPORTING",
    "Best Supporting Actress": r"^ACTRESS IN A SUPPORTING",
}
PREDICTED_AWARDS = {
    "Best Picture": r"^BEST PICTURE$",
    "Best Director": r"^DIRECTING",
    **ACTING_AWARDS,
    "Original Screenplay": r"^WRITING \(Original",
    "Adapted Screenplay": r"^WRITING \(Adapted",
    "Cinematography": r"^CINEMATOGRAPHY",
    "Film Editing": r"^FILM EDITING",
    "Production Design": r"^(?:PRODUCTION DESIGN|ART DIRECTION)",
    "Costume Design": r"^COSTUME",
    "Makeup and Hairstyling": r"^MAKEUP",
    "Sound": r"^SOUND MIXING",
    "Visual Effects": r"^VISUAL",
    "Original Score": r"^MUSIC \(Original Score",
    "Animated Feature": r"^ANIMATED FEATURE",
    "Documentary Feature": r"^DOCUMENTARY \(Feature",
    "International Feature": r"^(?:INTERNATIONAL|FOREIGN)",
}
# Spellings that differ between Wikipedia and the Academy's records.
SAME_NAME = {
    "birdman or the unexpected virtue of ignorance": "birdman",
    "dr seuss how the grinch stole christmas": "how the grinch stole christmas",
    "youn yuhjung": "yuhjung youn",
}


def match_key(name: str) -> str:
    """Reduce a name or title to a form that ignores accents and punctuation."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    plain = re.sub(r"[^a-z0-9 ]", "", plain.lower().replace("&", "and"))
    plain = re.sub(r"\b([a-z]) (?=[a-z]\b)", r"\1", plain)
    plain = re.sub(r"^(?:the|a|an) ", "", " ".join(plain.split()))
    return SAME_NAME.get(plain, plain)


def precursor_results_table(
    nominations: pd.DataFrame, precursors: pd.DataFrame
) -> pd.DataFrame:
    """One row per SAG or BAFTA winner, with whether it went on to win the Oscar.

    Acting awards match on the person. Everything else matches on the film.
    """
    winners = precursors[precursors["won"] & (precursors["year"] >= PRECURSOR_START)]
    rows = []
    for (award, year, body), won in winners.groupby(
        ["award", "year", "body"], sort=False
    ):
        ballot = nominations[
            nominations["CanonicalCategory"].str.contains(PREDICTED_AWARDS[award])
            & (nominations["ceremony_year"] == year)
        ]
        ours, theirs = ("Name", "name") if award in ACTING_AWARDS else ("Film", "film")
        spelling = {match_key(name): name for name in ballot[ours]}
        champions = {match_key(name) for name in ballot.loc[ballot["won"], ours]}
        for name in won[theirs]:
            key = match_key(name)
            rows.append(
                {
                    "year": year,
                    "award": award,
                    "body": body,
                    "winner": spelling.get(key, name),
                    "nominees": len(ballot),
                    "nominated": key in spelling,
                    "matched": key in champions,
                    "oscar_winner": " / ".join(ballot.loc[ballot["won"], ours]),
                }
            )
    order = {award: position for position, award in enumerate(PREDICTED_AWARDS)}
    return (
        pd.DataFrame(rows)
        .sort_values(
            ["award", "year", "body"],
            key=lambda column: column.map(order) if column.name == "award" else column,
        )
        .reset_index(drop=True)
    )


def precursor_splits(results: pd.DataFrame, awards: list[str]) -> pd.DataFrame:
    """Put the SAG and BAFTA winners side by side for awards that both give."""
    both = results[results["award"].isin(awards)].pivot(
        index=["award", "year", "oscar_winner"],
        columns="body",
        values=["winner", "matched"],
    )
    table = pd.DataFrame(
        {
            "sag": both["winner", "SAG"],
            "bafta": both["winner", "BAFTA"],
            "sag_matched": both["matched", "SAG"].astype(bool),
            "bafta_matched": both["matched", "BAFTA"].astype(bool),
        }
    ).reset_index()
    table["agreed"] = table["sag"].map(match_key) == table["bafta"].map(match_key)
    return table


SHORTS_LENGTHS_FILE = Path("data/curated/shorts-lengths.csv")
SHORTS_AWARDS_FILE = Path("data/curated/shorts-awards.csv")
SHORTS_START = 2010
SHORTS = {
    "SHORT FILM (Live Action)": "Live Action Short",
    "DOCUMENTARY (Short Subject)": "Documentary Short",
    "SHORT FILM (Animated)": "Animated Short",
}
# A short can't run longer than this. Some sources time a longer cut.
SHORT_LIMIT = 40
DISNEY_SHORTS = [
    "Day & Night",
    "La Luna",
    "Paperman",
    "Get a Horse!",
    "Feast",
    "Sanjay's Super Team",
    "Piper",
    "Lou",
    "Bao",
    "Kitbull",
    "Burrow",
]


def shorts_nominees(nominations: pd.DataFrame, lengths: pd.DataFrame) -> pd.DataFrame:
    """One row per nominated short since 1981, with each clue marked.

    A past nominee has someone credited who was nominated at an earlier ceremony,
    in any category. `expected` is the share of a race's nominees that won.
    """

    def people(ids: object) -> list[str]:
        return [person for person in str(ids).split("|") if person.startswith("nm")]

    first: dict[str, int] = {}
    ordered = nominations.sort_values("ceremony_year")
    for year, ids in zip(ordered["ceremony_year"], ordered["NomineeIds"], strict=True):
        for person in people(ids):
            first.setdefault(person, year)

    shorts = nominations[
        nominations["CanonicalCategory"].isin(SHORTS)
        & (nominations["ceremony_year"] >= 1981)
    ]
    table = pd.DataFrame(
        {
            "year": shorts["ceremony_year"],
            "award": shorts["CanonicalCategory"].map(SHORTS),
            "film": shorts["Film"],
            "won": shorts["won"],
            "past_nominee": [
                any(first[person] < year for person in people(ids))
                for year, ids in zip(
                    shorts["ceremony_year"], shorts["NomineeIds"], strict=True
                )
            ],
            "minutes": shorts["FilmId"]
            .map(lengths.set_index("film_id")["minutes"])
            .clip(upper=SHORT_LIMIT),
        }
    )
    races = table.groupby(["year", "award"])
    table["expected"] = races["won"].transform("mean")
    table["longest"] = table["minutes"] == races["minutes"].transform("max")
    table["disney"] = (
        table["film"].isin(DISNEY_SHORTS)
        & (table["award"] == "Animated Short")
        & (table["year"] >= SHORTS_START)
    )
    return table.reset_index(drop=True)


def shorts_clues_table(nominees: pd.DataFrame) -> pd.DataFrame:
    """Count how often each clue pointed to a winner, next to what chance gives."""
    recent = nominees["year"] >= SHORTS_START
    checks = [("Past nominee", "1981-2009", nominees[~recent], "past_nominee")]
    checks += [
        (clue, "2010-2026", nominees[recent], column)
        for clue, column in [
            ("Past nominee", "past_nominee"),
            ("Longest film", "longest"),
            ("Disney or Pixar", "disney"),
        ]
    ]
    rows = []
    for clue, years, group, column in checks:
        for award in SHORTS.values():
            picks = group[group[column] & (group["award"] == award)]
            if len(picks):
                rows.append(
                    {
                        "clue": clue,
                        "years": years,
                        "award": award,
                        "films": len(picks),
                        "won": int(picks["won"].sum()),
                        "expected": round(picks["expected"].sum(), 1),
                        "races": picks["year"].nunique(),
                    }
                )
    return pd.DataFrame(rows)


def shorts_awards_table(nominees: pd.DataFrame, awards: pd.DataFrame) -> pd.DataFrame:
    """One row per winner of another shorts award, with how it did at the Oscars."""
    rows = []
    for winner in awards.sort_values(["body", "year"]).itertuples():
        ballot = nominees[
            (nominees["award"] == winner.award) & (nominees["year"] == winner.year)
        ]
        champions = ballot.loc[ballot["won"], "film"]
        key = match_key(winner.film)
        rows.append(
            {
                "year": winner.year,
                "body": winner.body,
                "award": winner.award,
                "winner": winner.film,
                "nominated": key in set(ballot["film"].map(match_key)),
                "matched": key in set(champions.map(match_key)),
                "oscar_winner": " / ".join(champions),
            }
        )
    return pd.DataFrame(rows)


GUILDS_FILE = Path("data/curated/guild-winners.csv")
# The Producers Guild gave its first award for films from 1989.
GUILDS_START = 1990
GUILD_AWARDS = {"PGA": "Best Picture", "DGA": "Best Director"}


def guild_results_table(
    nominations: pd.DataFrame, guilds: pd.DataFrame
) -> pd.DataFrame:
    """One row per guild winner, with whether that film won the matching Oscar."""
    rows = []
    for winner in guilds.sort_values(["body", "year"]).itertuples():
        award = GUILD_AWARDS[winner.body]
        ballot = nominations[
            nominations["CanonicalCategory"].str.contains(PREDICTED_AWARDS[award])
            & (nominations["ceremony_year"] == winner.year)
        ]
        champions = ballot.loc[ballot["won"], "Film"]
        key = match_key(winner.film)
        rows.append(
            {
                "year": winner.year,
                "body": winner.body,
                "award": award,
                "winner": winner.film,
                "nominated": key in set(ballot["Film"].map(match_key)),
                "matched": key in set(champions.map(match_key)),
                "oscar_winner": " / ".join(champions),
            }
        )
    return pd.DataFrame(rows)


def international_picture_table(nominations: pd.DataFrame) -> pd.DataFrame:
    """List International Feature nominees that were also up for Best Picture."""
    category = nominations["CanonicalCategory"]
    picture = nominations[category == "BEST PICTURE"]
    both = set(zip(picture["ceremony_year"], picture["FilmId"], strict=True))
    entries = nominations[
        category.str.contains(PREDICTED_AWARDS["International Feature"])
    ]
    keep = [
        pair in both
        for pair in zip(entries["ceremony_year"], entries["FilmId"], strict=True)
    ]
    return (
        entries.loc[keep, ["ceremony_year", "Film", "won"]]
        .rename(columns={"ceremony_year": "year", "Film": "film"})
        .sort_values(["year", "won"], ascending=[True, False])
        .reset_index(drop=True)
    )


MORE_AWARDS_FILE = Path("data/curated/more-award-winners.csv")
MORE_AWARDS_START = 2001
SCREEN_AWARDS = ["Original Screenplay", "Adapted Screenplay", "Animated Feature"]


def more_awards_table(nominations: pd.DataFrame, winners: pd.DataFrame) -> pd.DataFrame:
    """Score the writers guild and animation awards the way SAG and BAFTA are."""
    films = winners[winners["award"].isin(SCREEN_AWARDS)]
    return precursor_results_table(
        nominations, films.assign(film=films["winner"], name="", won=True)
    )


def agreements(results: pd.DataFrame, awards: list[str], other: str) -> pd.DataFrame:
    """BAFTA winners that another group also picked for the same award."""
    rows = results[results["award"].isin(awards)]
    keys = ["year", "award"]
    pair = rows[rows["body"] == "BAFTA"].merge(
        rows.loc[rows["body"] == other, [*keys, "winner"]],
        on=keys,
        suffixes=("", "_other"),
    )
    same = pair["winner"].map(match_key) == pair["winner_other"].map(match_key)
    return pair[same].reset_index(drop=True)


def tiebreakers_table(
    nominations: pd.DataFrame, results: pd.DataFrame, winners: pd.DataFrame
) -> pd.DataFrame:
    """Test clues for choosing when SAG and BAFTA pick different actors.

    A clue decides a split when it favors just one of the two. `sag_right` is how
    often SAG's pick won those same splits, for comparison.
    """
    category = nominations["CanonicalCategory"]
    picture = nominations[category == "BEST PICTURE"]
    picture_films = set(zip(picture["ceremony_year"], picture["FilmId"], strict=True))
    acting = nominations[category.str.contains("ACTOR|ACTRESS")]
    acting = acting.assign(key=acting["Name"].map(match_key))
    won = {
        (row.body, row.award, row.year, match_key(row.winner))
        for row in winners.itertuples()
    }

    def clues(name: str, award: str, year: int) -> dict[str, bool]:
        key = match_key(name)
        ballot = acting[
            acting["CanonicalCategory"].str.contains(ACTING_AWARDS[award])
            & (acting["ceremony_year"] == year)
            & (acting["key"] == key)
        ]
        earlier = acting[(acting["key"] == key) & (acting["ceremony_year"] < year)]
        return {
            "Won the Critics Choice award": ("Critics Choice", award, year, key) in won,
            "Won a Golden Globe": ("Globe", award, year, key) in won,
            "In a Best Picture nominee": any(
                (year, film) in picture_films for film in ballot["FilmId"]
            ),
            "Hasn't won an acting Oscar before": not earlier["won"].any(),
        }

    splits = precursor_splits(results, list(ACTING_AWARDS))
    splits = splits[~splits["agreed"] & (splits["year"] >= 2010)]
    rows = []
    for split in splits.itertuples():
        sag = clues(split.sag, split.award, split.year)
        bafta = clues(split.bafta, split.award, split.year)
        rows += [
            {
                "clue": clue,
                "lead": "Supporting" not in split.award,
                "right": split.sag_matched if sag[clue] else split.bafta_matched,
                "sag_right": split.sag_matched,
            }
            for clue in sag
            if sag[clue] != bafta[clue]
        ]
    decided = pd.DataFrame(rows)
    return pd.concat(
        [
            group.groupby("clue", sort=False)
            .agg(
                decided=("right", "size"),
                right=("right", "sum"),
                sag_right=("sag_right", "sum"),
            )
            .reset_index()
            .assign(awards=label)
            for label, group in [("All", decided), ("Lead", decided[decided["lead"]])]
        ],
        ignore_index=True,
    )
