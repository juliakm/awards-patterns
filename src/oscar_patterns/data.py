"""Load the private Kaggle file and build the small tables the site publishes."""

from __future__ import annotations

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
