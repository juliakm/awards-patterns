"""Checks for the loader, the private Kaggle file and the published tables."""

import hashlib
from pathlib import Path

import pandas as pd
import pytest

from oscar_patterns.data import (
    RAW_FILE,
    acting_history,
    ceremony_year,
    film_totals,
    load_nominations,
    most_nominated_table,
    overdue_groups_table,
    overdue_nominees_table,
    picture_director_table,
)

COLUMNS = "Ceremony Year Class CanonicalCategory Category Film FilmId Name Winner Note"
UNOFFICIAL = "NOTE: THIS IS NOT AN OFFICIAL NOMINATION."
PUBLIC_TABLE = Path("data/public/most-nominated.csv")
SPLIT_TABLE = Path("data/public/picture-director.csv")
OVERDUE_GROUPS = Path("data/public/overdue-groups.csv")
OVERDUE_NOMINEES = Path("data/public/overdue-nominees.csv")
needs_raw = pytest.mark.skipif(not RAW_FILE.exists(), reason="raw data is private")


@pytest.fixture
def sample(tmp_path):
    rows = [
        "1\t2000\tTitle\tBEST PICTURE\tBEST PICTURE\tA\ttt1\tP\tTrue\t",
        "1\t2000\tTitle\tBEST PICTURE\tBEST PICTURE\tB\ttt2\tP\t\t",
        "1\t2000\tActing\tACTOR\tACTOR\tB|C\ttt2|tt3\tN\t\t",
        "1\t2000\tWriting\tWRITING\tWRITING\tB\ttt2\tW\tTrue\t",
        "1\t2000\tSpecial\tHONORARY AWARD\tHONORARY AWARD\tA\ttt1\tH\tTrue\t",
        f"1\t2000\tActing\tACTRESS\tACTRESS\tA\ttt1\tLoser\t\t{UNOFFICIAL}",
        f"1\t2000\tProduction\tCAMERA\tCAMERA\tC\ttt3\tWinner\tTrue\t{UNOFFICIAL}",
        f"2\t2001\tDirecting\tDIRECTING\tDIRECTING\tD\ttt4\tField\t\t{UNOFFICIAL}",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    return load_nominations(path)


def test_honorary_awards_are_excluded(sample):
    assert "Special" not in set(sample["Class"])


def test_unofficial_rows_drop_unless_they_won_or_are_ceremony_two(sample):
    names = set(sample["Name"])
    assert "Loser" not in names
    assert {"Winner", "Field"} <= names


def test_a_row_naming_two_films_counts_for_both(sample):
    totals = film_totals(sample).set_index("film")
    assert totals.loc["B", "nominations"] == 3
    assert totals.loc["C", "nominations"] == 2


def test_table_compares_leader_with_picture_winner(sample):
    row = most_nominated_table(sample).iloc[0]
    assert row["picture_winner"] == "A"
    assert row["most_nominated"] == "B"
    assert not row["most_nominated_won"]


def test_ceremony_years_handle_the_early_calendar():
    assert [ceremony_year(c) for c in (1, 3, 5, 6, 82, 98)] == [
        1929,
        1930,
        1932,
        1934,
        2010,
        2026,
    ]


@needs_raw
def test_raw_file_matches_its_recorded_checksum():
    manifest = pd.read_csv("data/snapshot_manifest.csv")
    recorded = manifest.loc[manifest["file"] == RAW_FILE.name, "sha256"].iloc[0]
    assert hashlib.sha256(RAW_FILE.read_bytes()).hexdigest() == recorded


@needs_raw
def test_raw_file_has_expected_contests_and_ties():
    recent = load_nominations()
    recent = recent[recent["ceremony_year"].between(2010, 2026)]
    assert recent.groupby(["Ceremony", "CanonicalCategory"]).ngroups == 403
    winners = recent[recent["won"]].groupby(["ceremony_year", "CanonicalCategory"])
    ties = winners.size()
    assert set(ties[ties > 1].index) == {
        (2013, "SOUND EDITING"),
        (2026, "SHORT FILM (Live Action)"),
    }


@needs_raw
@pytest.mark.parametrize(
    ("film", "ceremony", "nominations", "wins"),
    [
        ("Titanic", 70, 14, 11),
        ("La La Land", 89, 14, 6),
        ("Ben-Hur", 32, 12, 11),
        ("The Color Purple", 58, 11, 0),
    ],
)
def test_film_totals_match_well_known_records(film, ceremony, nominations, wins):
    totals = film_totals(load_nominations())
    row = totals[(totals["film"] == film) & (totals["Ceremony"] == ceremony)].iloc[0]
    assert (row["nominations"], row["wins"]) == (nominations, wins)


@needs_raw
def test_unofficial_entries_follow_the_academys_count():
    rows = load_nominations()
    davis = rows[(rows["Name"] == "Bette Davis") & (rows["Class"] == "Acting")]
    assert len(davis) == 10
    assert "Alone Yet Not Alone" not in set(rows["Film"])
    # Hal Mohr won as a write-in, so his row stays.
    mohr = rows[(rows["Name"] == "Hal Mohr") & (rows["Ceremony"] == 8)]
    assert mohr["won"].all() and len(mohr) == 1


@needs_raw
def test_public_table_is_current():
    built = most_nominated_table(load_nominations())
    published = pd.read_csv(PUBLIC_TABLE)
    columns = [
        "picture_winner",
        "picture_winner_nominations",
        "most_nominated",
        "most_nominations",
    ]
    assert built[columns].to_dict("list") == published[columns].to_dict("list")


def test_public_table_has_one_row_per_ceremony():
    table = pd.read_csv(PUBLIC_TABLE)
    assert table["ceremony"].tolist() == list(range(1, 99))


def test_published_finding_matches_the_table():
    """index.qmd and the experiment page quote these counts in their prose."""
    table = pd.read_csv(PUBLIC_TABLE)
    clear = table[~table["tied_for_most"]]
    before = clear[clear["year"].between(1981, 2009)]["most_nominated_won"]
    since = clear[clear["year"].between(2010, 2026)]["most_nominated_won"]
    assert (before.sum(), len(before)) == (16, 23)
    assert (since.sum(), len(since)) == (4, 13)


def test_split_compares_picture_and_director_winners(tmp_path):
    rows = [
        "1\t2000\tTitle\tBEST PICTURE\tBEST PICTURE\tA\ttt1\tP\tTrue\t",
        "1\t2000\tDirecting\tDIRECTING\tDIRECTING\tA\ttt1\tD1\tTrue\t",
        "2\t2001\tTitle\tBEST PICTURE\tBEST PICTURE\tB\ttt2\tP\tTrue\t",
        "2\t2001\tDirecting\tDIRECTING\tDIRECTING\tB|C\ttt2|tt3\tD2\t\t",
        "2\t2001\tDirecting\tDIRECTING\tDIRECTING\tE\ttt5\tD3\tTrue\t",
        "3\t2002\tTitle\tBEST PICTURE\tBEST PICTURE\tF\ttt6\tP\tTrue\t",
        "3\t2002\tDirecting\tDIRECTING\tDIRECTING\tG\ttt7\tD4\tTrue\t",
        "3\t2002\tDirecting\tASSISTANT DIRECTOR\tASSISTANT DIRECTOR"
        "\tF\ttt6\tD5\tTrue\t",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    table = picture_director_table(load_nominations(path))
    assert table["split"].tolist() == [False, True, True]
    assert table["picture_nominated_for_director"].tolist() == [True, True, False]


@needs_raw
def test_split_table_is_current():
    built = picture_director_table(load_nominations())
    published = pd.read_csv(SPLIT_TABLE)
    assert built.to_dict("list") == published.to_dict("list")


def test_split_findings_match_the_table():
    """The picture-director page quotes these counts in its prose."""
    table = pd.read_csv(SPLIT_TABLE)
    assert table["ceremony"].tolist() == list(range(1, 99))

    def splits(first, last):
        rows = table[table["year"].between(first, last)]["split"]
        return rows.sum(), len(rows)

    assert splits(1929, 2026) == (27, 98)
    assert splits(1981, 2009) == (6, 29)
    assert splits(2010, 2026) == (6, 17)
    assert splits(1958, 1998) == (4, 41)
    assert splits(1999, 2026) == (10, 28)
    assert splits(2013, 2022) == (6, 10)
    assert splits(2023, 2026) == (0, 4)
    decades = table.groupby(table["year"] // 10 * 10)["split"].sum()
    assert decades.loc[1930:].tolist() == [6, 2, 4, 1, 1, 1, 2, 3, 5, 1]
    snubbed = table[~table["picture_nominated_for_director"]]["year"].tolist()
    assert snubbed == [1929, 1932, 1990, 2013, 2019, 2022]
    nominated = table[table["picture_nominated_for_director"]]
    before = nominated[nominated["year"] < 2010]["split"]
    since = nominated[nominated["year"] >= 2010]["split"]
    assert (before.sum(), len(before)) == (18, 78)
    assert (since.sum(), len(since)) == (3, 14)


def test_acting_history_counts_only_earlier_ceremonies():
    rows = [
        # Ann loses twice at one ceremony, loses again, then wins, then returns.
        (1, "LEAD", "ann", False),
        (1, "SUPPORTING", "ann", False),
        (1, "LEAD", "bea", True),
        (2, "LEAD", "ann", False),
        (2, "LEAD", "bea", True),
        (3, "LEAD", "ann", True),
        (3, "LEAD", "bea", False),
        (4, "LEAD", "ann", False),
    ]
    columns = ["Ceremony", "CanonicalCategory", "NomineeIds", "won"]
    history = acting_history(pd.DataFrame(rows, columns=columns).assign(Class="Acting"))
    ann = history[history["NomineeIds"] == "ann"]
    assert ann["past_losses"].tolist() == [0, 0, 2, 3, 3]
    assert ann["past_wins"].tolist() == [0, 0, 0, 0, 1]
    assert ann["overdue"].tolist() == [False, False, False, True, False]
    assert history.iloc[-2]["even_odds"] == 0.5


@needs_raw
def test_overdue_tables_are_current():
    nominations = load_nominations()
    for build, path in [
        (overdue_groups_table, OVERDUE_GROUPS),
        (overdue_nominees_table, OVERDUE_NOMINEES),
    ]:
        published = pd.read_csv(path)
        assert build(nominations).to_dict("list") == published.to_dict("list")


@needs_raw
def test_overdue_comparisons_within_a_race():
    """The overdue page quotes these; the published tables can't reproduce them."""
    acting = acting_history(load_nominations())
    race = ["Ceremony", "CanonicalCategory"]
    acting["past_winner"] = ~acting["never_won"]
    both = acting.groupby(race)[["overdue", "past_winner"]].transform("any").all(axis=1)
    shared = acting[both]
    assert shared.groupby(race).ngroups == 58
    overdue = shared[shared["overdue"]]["won"]
    past_winners = shared[shared["past_winner"]]["won"]
    assert (overdue.sum(), len(overdue)) == (19, 65)
    assert (past_winners.sum(), len(past_winners)) == (12, 91)

    # Even odds among only the nominees who had never won.
    never = acting[acting["never_won"]].copy()
    odds = never.groupby(race)["won"]
    never["even_odds"] = odds.transform("sum") / odds.transform("size")
    assert round(never.loc[never["overdue"], "even_odds"].sum()) == 22


def test_overdue_findings_match_the_tables():
    """The overdue page quotes these counts in its prose."""
    groups = pd.read_csv(OVERDUE_GROUPS).set_index("group")
    counts = groups[["wins", "nominations"]].apply(tuple, axis=1).to_dict()
    assert counts == {
        "0": (207, 1009),
        "1": (68, 279),
        "2": (22, 106),
        "3": (14, 52),
        "4": (8, 24),
        "5+": (4, 20),
        "Already won": (55, 374),
    }
    assert round(groups.loc[["3", "4", "5+"], "even_odds"].sum()) == 19
    assert round(groups.loc["Already won", "even_odds"]) == 76

    overdue = pd.read_csv(OVERDUE_NOMINEES)
    assert (overdue["won"].sum(), len(overdue)) == (26, 96)
    winners = overdue[overdue["won"]].set_index("name")["past_losses"]
    assert winners["Geraldine Page"] == winners.max() == 7
    assert winners["Leonardo DiCaprio"] == 4
    since_2020 = overdue[overdue["year"] > 2020]["won"]
    assert (since_2020.sum(), len(since_2020)) == (0, 6)


def test_homepage_tips_match_the_tables():
    """index.qmd quotes these counts in its Oscar pool tips."""
    winners = pd.read_csv(SPLIT_TABLE)
    recent = winners[winners["year"] >= 2010]
    for rows, nominated, matched in [(winners, 92, 71), (recent, 14, 11)]:
        assert rows["picture_nominated_for_director"].sum() == nominated
        assert (~rows["split"]).sum() == matched
    assert (len(winners), len(recent)) == (98, 17)
