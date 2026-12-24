"""Checks for the loader, the private Kaggle file and the published tables."""

import hashlib
import re
from pathlib import Path

import pandas as pd
import pytest

from oscar_patterns.data import (
    ACTING_AWARDS,
    GUILDS_FILE,
    MORE_AWARDS_FILE,
    PRECURSOR_FILE,
    RAW_FILE,
    SCREEN_AWARDS,
    SHORTS_AWARDS_FILE,
    SHORTS_LENGTHS_FILE,
    acting_history,
    agreements,
    award_matches_table,
    ceremony_year,
    featured_matches_table,
    film_totals,
    guild_results_table,
    international_picture_table,
    load_honorary_ids,
    load_nominations,
    long_waits_table,
    match_key,
    matching_awards,
    more_awards_table,
    most_nominated_table,
    overdue_groups_table,
    overdue_nominees_table,
    people_history,
    people_records,
    picture_crafts_table,
    picture_director_table,
    picture_pairs_table,
    precursor_results_table,
    precursor_splits,
    shorts_awards_table,
    shorts_clues_table,
    shorts_nominees,
    tiebreakers_table,
    winless_films_table,
    winless_people_table,
)

COLUMNS = "Ceremony Year Class CanonicalCategory Category Film FilmId Name Winner Note"
UNOFFICIAL = "NOTE: THIS IS NOT AN OFFICIAL NOMINATION."
PUBLIC_TABLE = Path("data/public/most-nominated.csv")
SPLIT_TABLE = Path("data/public/picture-director.csv")
OVERDUE_GROUPS = Path("data/public/overdue-groups.csv")
OVERDUE_NOMINEES = Path("data/public/overdue-nominees.csv")
PAIRS_TABLE = Path("data/public/picture-pairs.csv")
MATCHES_TABLE = Path("data/public/award-matches.csv")
FEATURED_TABLE = Path("data/public/featured-matches.csv")
WINLESS_PEOPLE = Path("data/public/winless-people.csv")
WINLESS_FILMS = Path("data/public/winless-films.csv")
LONG_WAITS = Path("data/public/long-waits.csv")
CRAFTS_TABLE = Path("data/public/picture-crafts.csv")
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


def test_strategies_match_the_tables():
    """strategies.qmd quotes these counts in its Oscar pool strategies."""
    winners = pd.read_csv(SPLIT_TABLE)
    recent = winners[winners["year"] >= 2010]
    for rows, nominated, matched in [(winners, 92, 71), (recent, 14, 11)]:
        assert rows["picture_nominated_for_director"].sum() == nominated
        assert (~rows["split"]).sum() == matched
    assert (len(winners), len(recent)) == (98, 17)


def test_pairs_count_split_awards_and_shared_nominations(tmp_path):
    rows = [
        "1\t2000\tTitle\tBEST PICTURE\tBEST PICTURE\tA\ttt1\tP\tTrue\t",
        "1\t2000\tProduction\tCINEMATOGRAPHY (Color)\tC\tB\ttt2\tN\tTrue\t",
        "1\t2000\tProduction\tCINEMATOGRAPHY (Black-and-White)\tC\tA\ttt1\tN\tTrue\t",
        "1\t2000\tActing\tACTOR IN A LEADING ROLE\tACTOR\tB|A\ttt2|tt1\tN\t\t",
        "1\t2000\tWriting\tWRITING (Original Story)\tW\tA\ttt1\tN\tTrue\t",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    pairs = picture_pairs_table(load_nominations(path)).set_index("award")
    assert pairs.index.tolist() == ["Acting", "Cinematography"]
    assert pairs["nominated"].tolist() == [True, True]
    assert pairs["won"].tolist() == [False, True]


@needs_raw
def test_pairs_table_is_current():
    built = picture_pairs_table(load_nominations())
    published = pd.read_csv(PAIRS_TABLE)
    assert built.to_dict("list") == published.to_dict("list")


def test_pairs_findings_match_the_table():
    """The picture-pairs page and strategies.qmd quote these counts in their prose."""
    table = pd.read_csv(PAIRS_TABLE)

    def count(award, column, first, last=2026):
        rows = table[(table["award"] == award) & table["year"].between(first, last)]
        return rows[column].sum(), len(rows)

    assert count("Director", "won", 1929) == (71, 98)
    assert count("Screenplay", "won", 1929) == (64, 98)
    assert count("Director", "won", 2010) == (11, 17)
    assert count("Screenplay", "won", 2010) == (13, 17)
    assert count("Director", "won", 1981) == (34, 46)
    assert count("Screenplay", "won", 1981) == (34, 46)
    assert count("Screenplay", "nominated", 1981) == (45, 46)
    assert count("Film Editing", "nominated", 1981) == (43, 46)
    assert count("Film Editing", "won", 1981) == (20, 46)

    # Not every award existed at every early ceremony, so stick to 1981 onward.
    recent = table[table["year"] >= 1981]
    wins = recent.pivot(index="year", columns="award", values="won")
    neither = wins[~wins["Director"] & ~wins["Screenplay"]]
    assert neither.index.tolist() == [2001, 2003]
    crafts = ["Cinematography", "Production Design", "Costume Design", "Score", "Sound"]
    swept = wins[crafts].sum(axis=1)
    assert ((swept.loc[:2009] >= 3).sum(), len(swept.loc[:2009])) == (12, 29)
    assert swept[swept == 5].index.tolist() == [1988, 1997, 1998]
    assert swept.loc[2010:].max() == 2
    assert (swept.loc[2010:] == 0).sum() == 12


@needs_raw
def test_pairs_seen_from_the_other_award():
    """The picture-pairs page quotes these; its table can't reproduce them."""
    rows = load_nominations()
    rows = rows[rows["won"] & (rows["ceremony_year"] >= 1981)]
    category = rows["CanonicalCategory"]

    def winners(kind):
        found = rows[category.str.contains(kind, regex=False)]
        return set(zip(found["ceremony_year"], found["Film"]))

    picture, director = winners("BEST PICTURE"), winners("DIRECTING")
    screenplay = winners("Screenplay")
    recent = {pair for pair in screenplay if pair[0] >= 2010}
    assert (len(recent & picture), len(recent)) == (13, 34)
    kinds = [winners(kind) & recent & picture for kind in ("Original", "Adapted")]
    assert [len(kind) for kind in kinds] == [8, 5]
    both = director & screenplay
    assert (len(both & picture), len(both)) == (24, 27)
    assert {film for _, film in both - picture} == {
        "Traffic",
        "The Pianist",
        "Brokeback Mountain",
    }


def test_matching_awards_compare_winners_and_fields(tmp_path):
    rows = [
        # Ceremony 60 was held in 1988. A wins Picture and Sound; B wins Score.
        "60\t1987\tTitle\tBEST PICTURE\tBEST PICTURE\tA\ttt1\tP\tTrue\t",
        "60\t1987\tTitle\tBEST PICTURE\tBEST PICTURE\tB\ttt2\tP\t\t",
        "60\t1987\tProduction\tSOUND MIXING\tSOUND\tA\ttt1\tN\tTrue\t",
        "60\t1987\tProduction\tSOUND MIXING\tSOUND\tC\ttt3\tN\t\t",
        "60\t1987\tMusic\tMUSIC (Original Score)\tMUSIC\tB\ttt2\tN\tTrue\t",
        "60\t1987\tMusic\tMUSIC (Original Score)\tMUSIC\tC\ttt3\tN\t\t",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    pairs = matching_awards(load_nominations(path)).set_index(["first", "second"])
    sound = pairs.loc[("Best Picture", "Sound")]
    assert (sound["match"], sound["film"], sound["by_chance"]) == (True, "A", 0.25)
    score = pairs.loc[("Best Picture", "Score")]
    assert not score["match"]
    # B won Score and was up for Picture; A wasn't up for Score.
    assert score["second_up_for_first"] and not score["first_up_for_second"]
    assert not score["picture_won_neither"]


@needs_raw
def test_match_tables_are_current():
    nominations = load_nominations()
    built = award_matches_table(nominations)
    assert built.to_dict("list") == pd.read_csv(MATCHES_TABLE).to_dict("list")
    built = featured_matches_table(nominations)
    published = pd.read_csv(FEATURED_TABLE, keep_default_na=False)
    assert built.to_dict("list") == published.to_dict("list")


@needs_raw
def test_named_matches():
    """The award-matches page names these films."""
    pairs = matching_awards(load_nominations())
    pairs = pairs[pairs["match"]].set_index(["first", "second"])

    def films(first, second):
        return pairs.loc[[(first, second)], "film"].tolist()

    assert films("Best Actor", "Best Actress") == [
        "On Golden Pond",
        "The Silence of the Lambs",
        "As Good as It Gets",
    ]
    assert films("Best Actor", "Supporting Actress") == ["My Left Foot"]
    makeup = films("Best Actress", "Makeup and Hairstyling")
    assert len(makeup) == 5
    assert {"The Iron Lady", "The Eyes of Tammy Faye", "Poor Things"} <= set(makeup)
    effects = pairs.loc[[("Cinematography", "Visual Effects")]]
    assert {"Gravity", "Life of Pi", "Dune"} <= set(effects["film"])
    assert effects["year"].max() == 2022


def test_match_findings_match_the_tables():
    """The award-matches page and strategies.qmd quote these counts in their prose."""
    table = pd.read_csv(MATCHES_TABLE)
    assert len(table) == 135
    assert round(table["matches"].sum() / table["ceremonies"].sum(), 2) == 0.15
    top = table.head(3)
    assert list(zip(top["first"], top["second"], top["matches"])) == [
        ("Best Picture", "Director", 34),
        ("Production Design", "Costume Design", 25),
        ("Film Editing", "Sound", 24),
    ]
    assert (top["ceremonies"] == 46).all()
    chance = (table["by_chance"] / table["ceremonies"]).head(10).round(2)
    assert (chance.min(), chance.max()) == (0.08, 0.13)

    pairs = table.set_index(["first", "second"])
    design = pairs.loc[("Production Design", "Costume Design")]
    sound = pairs.loc[("Film Editing", "Sound")]
    without = ["matches_without_picture", "ceremonies_without_picture"]
    assert design[without].tolist() == [17, 32]
    assert sound[without].tolist() == [15, 23]
    assert design["second_up_for_first"] == 37
    assert sound["second_up_for_first"] == 35
    assert (sound["matches_since_2010"], sound["ceremonies_since_2010"]) == (9, 17)
    assert pairs.loc[("Cinematography", "Production Design"), "matches"] == 18
    effects = pairs.loc[("Cinematography", "Visual Effects")]
    assert (effects["matches"], effects["matches_since_2010"]) == (10, 8)

    films = pd.read_csv(FEATURED_TABLE, keep_default_na=False).set_index("year") != ""
    design, sound = films.iloc[:, 0], films.iloc[:, 1]
    assert design.loc[2024:].tolist() == [True] * 3 and not design.loc[2023]
    assert (sound.loc[2014:2022].sum(), sound.loc[2023:].sum()) == (8, 0)


def test_people_records_count_shared_nominations_and_waits():
    rows = [
        (1, "SOUND", "nm1|nm2|co9", "Ann|Bea|Studio", "A", False),
        (1, "SOUND", "nm3", "Cal", "B", True),
        (2, "SOUND", "nm1", "Ann", "C", True),
        (2, "SOUND", "nm2", "Bea", "D", False),
        (3, "SOUND", "nm1", "Ann", "E", False),
        (3, "SOUND", "nm3", "Cal", "F", True),
    ]
    columns = ["Ceremony", "CanonicalCategory", "NomineeIds", "Nominees", "Film", "won"]
    nominations = pd.DataFrame(rows, columns=columns)
    nominations["ceremony_year"] = nominations["Ceremony"] + 2000
    records = people_records(nominations).set_index("person")
    assert records["nominations"].to_dict() == {"Ann": 3, "Bea": 2, "Cal": 2}
    assert records.loc["Bea", "chance_winless"] == 0.25
    winless = winless_people_table(nominations, {"nm2"}, minimum=1)
    assert winless[["person", "honorary"]].to_numpy().tolist() == [["Bea", True]]
    # Ann's loss after her win isn't part of the wait.
    waits = long_waits_table(nominations, minimum=1)
    assert waits[["person", "losses", "won_for"]].to_numpy().tolist() == [
        ["Ann", 1, "C"]
    ]


@needs_raw
def test_luck_tables_are_current():
    nominations = load_nominations()
    for built, path in [
        (winless_people_table(nominations, load_honorary_ids()), WINLESS_PEOPLE),
        (winless_films_table(nominations), WINLESS_FILMS),
        (long_waits_table(nominations), LONG_WAITS),
    ]:
        assert built.to_dict("list") == pd.read_csv(path).to_dict("list")


@needs_raw
def test_luck_findings_from_the_raw_file():
    """The worst-luck page quotes these; its tables can't reproduce them."""
    nominations = load_nominations()
    records = people_records(nominations)
    regulars = records[records["nominations"] >= 10]
    assert (len(regulars), (regulars["wins"] == 0).sum()) == (155, 15)
    assert round(regulars["chance_winless"].sum()) == 10

    people = people_history(nominations)
    by_name = {name: rows for name, rows in people.groupby("person")}
    films = {
        name: set(zip(by_name[name]["Ceremony"], by_name[name]["Film"]))
        for name in ["Kevin O'Connell", "Greg P. Russell"]
    }
    assert len(films["Kevin O'Connell"] & films["Greg P. Russell"]) == 12

    anderson = by_name["Paul Thomas Anderson"]
    assert anderson[anderson["won"]]["ceremony_year"].tolist() == [2026] * 3
    wins = people[people["won"]].groupby("id")["ceremony_year"].min()
    waits = (wins - people.groupby("id")["ceremony_year"].min()).nlargest(2)
    assert waits.tolist() == [42, 41]
    assert records.loc[waits.index, "person"].tolist() == [
        "Julia Reichert",
        "Henry Fonda",
    ]


def test_luck_findings_match_the_tables():
    """The worst-luck page and index.qmd quote these counts in their prose."""
    people = pd.read_csv(WINLESS_PEOPLE)
    top = people[people["nominations"] >= 12]
    assert len(top) == 10
    assert people["person"].head(2).tolist() == ["Diane Warren", "Greg P. Russell"]
    assert people["nominations"].head(3).tolist() == [17, 16, 15]
    assert round(people["chance_winless"][0], 2) == 0.02
    assert set(top[top["honorary"]]["person"]) == {
        "Diane Warren",
        "Alex North",
        "Loren L. Ryder",
        "Federico Fellini",
    }
    films = pd.read_csv(WINLESS_FILMS)
    assert len(films) == 7
    assert films[films["nominations"] == 11]["film"].tolist() == [
        "The Turning Point",
        "The Color Purple",
    ]
    waits = pd.read_csv(LONG_WAITS).set_index("person")
    assert waits["losses"].head(2).to_dict() == {
        "Victor Young": 20,
        "Kevin O'Connell": 20,
    }


def test_picture_crafts_split_major_and_craft_nominations(tmp_path):
    rows = [
        "60\t1987\tTitle\tBEST PICTURE\tBEST PICTURE\tA\ttt1\tP\tTrue\t",
        "60\t1987\tTitle\tBEST PICTURE\tBEST PICTURE\tB\ttt2\tP\t\t",
        "60\t1987\tDirecting\tDIRECTING\tDIRECTING\tA\ttt1\tD\t\t",
        "60\t1987\tActing\tACTRESS IN A LEADING ROLE\tACTRESS\tA\ttt1\tN\t\t",
        "60\t1987\tProduction\tFILM EDITING\tEDITING\tA\ttt1\tE\tTrue\t",
        "60\t1987\tProduction\tCASTING\tCASTING\tA\ttt1\tC\t\t",
        "60\t1987\tProduction\tVISUAL EFFECTS\tEFFECTS\tC\ttt3\tV\tTrue\t",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    table = picture_crafts_table(load_nominations(path)).set_index("film")
    # C isn't up for Best Picture, and Casting counts for neither side.
    assert table.index.tolist() == ["A", "B"]
    counts = ["nominations", "oscars", "major", "craft", "editing", "acting", "field"]
    assert table.loc["A", counts].tolist() == [5, 2, 2, 1, 1, 1, 2]
    assert table.loc["A", "won"] and not table.loc["B", "won"]


@needs_raw
def test_crafts_table_is_current():
    built = picture_crafts_table(load_nominations())
    assert built.to_dict("list") == pd.read_csv(CRAFTS_TABLE).to_dict("list")


def test_craft_findings_match_the_table():
    """The craft-heavy page and strategies.qmd quote these counts in their prose."""
    table = pd.read_csv(CRAFTS_TABLE)
    table["even_odds"] = 1 / table["field"]
    table["heavy"] = table["craft"] > table["major"]
    table["no_actors"] = table["acting"] == 0
    before, since = table[table["year"] < 2010], table[table["year"] >= 2010]

    def tally(rows):
        return rows["won"].sum(), len(rows), round(rows["even_odds"].sum())

    assert tally(before[before["heavy"]]) == (16, 50, 10)
    assert tally(since[since["heavy"]]) == (6, 65, 7)
    assert tally(before[before["major"] > before["craft"]]) == (9, 77, 15)
    assert tally(since[since["major"] > since["craft"]]) == (10, 82, 9)
    assert tally(since[since["heavy"] & since["no_actors"]])[:2] == (0, 26)
    assert tally(since[since["heavy"] & ~since["no_actors"]]) == (6, 39, 4)
    assert tally(before[before["no_actors"]]) == (4, 20, 4)
    assert tally(since[since["no_actors"]]) == (1, 37, 4)
    winner = since[since["no_actors"] & since["won"]]
    assert winner["film"].tolist() == ["Parasite"]
    assert round(before[before["heavy"]]["director"].mean(), 2) == 0.72
    assert round(since[since["heavy"]]["director"].mean(), 2) == 0.48
    late = since[since["heavy"] & since["won"] & (since["year"] >= 2019)]
    assert late["film"].tolist() == ["Oppenheimer"]

    strict = table[table["craft"] - table["editing"] > table["major"]]
    assert tally(strict[strict["year"] < 2010])[:2] == (12, 39)
    assert tally(strict[strict["year"] >= 2010])[:2] == (4, 49)
    oscars = table.set_index("film")["oscars"]
    assert oscars["Mad Max: Fury Road"] == oscars["Dune"] == 6


PRECURSOR_TABLE = Path("data/public/precursor-results.csv")
CRAFTS = [
    "Cinematography",
    "Film Editing",
    "Production Design",
    "Costume Design",
    "Makeup and Hairstyling",
    "Sound",
    "Visual Effects",
    "Original Score",
]


def test_names_match_despite_accents_initials_and_order():
    assert match_key("J. K. Simmons") == match_key("J.K. Simmons")
    assert match_key("Youn Yuh-jung") == match_key("Yuh-Jung Youn")
    assert match_key("Penélope Cruz") == match_key("Penelope Cruz")
    assert match_key("Birdman") == match_key(
        "Birdman or (The Unexpected Virtue of Ignorance)"
    )
    assert match_key("Emma Stone") != match_key("Emma Thompson")


def test_precursors_match_people_for_acting_and_films_for_the_rest(tmp_path):
    rows = [
        "81\t2008\tActing\tACTRESS IN A LEADING ROLE\tA\tX\ttt1\tAnn\tTrue\t",
        "81\t2008\tActing\tACTRESS IN A LEADING ROLE\tA\tY\ttt2\tBea\t\t",
        "81\t2008\tTitle\tBEST PICTURE\tB\tX\ttt1\tP\t\t",
        "81\t2008\tTitle\tBEST PICTURE\tB\tY\ttt2\tP\tTrue\t",
    ]
    path = tmp_path / "sample.tsv"
    path.write_text("\n".join(["\t".join(COLUMNS.split()), *rows]), encoding="utf-8")
    precursors = pd.DataFrame(
        [
            (2009, "SAG", "Best Actress", "X", "Bea", True),
            (2009, "BAFTA", "Best Actress", "Z", "Ann", True),
            (2009, "SAG", "Best Picture", "Z", "Cast", True),
            (2009, "BAFTA", "Best Picture", "Y", "P", True),
            (2009, "BAFTA", "Best Picture", "X", "P", False),
            (2000, "SAG", "Best Actress", "X", "Ann", True),
        ],
        columns=["year", "body", "award", "film", "name", "won"],
    )
    results = precursor_results_table(load_nominations(path), precursors)
    assert results["award"].tolist() == ["Best Picture"] * 2 + ["Best Actress"] * 2
    assert results["body"].tolist() == ["BAFTA", "SAG"] * 2
    assert results["matched"].tolist() == [True, False, True, False]
    assert results["nominated"].tolist() == [True, False, True, True]
    splits = precursor_splits(results, list(ACTING_AWARDS))
    assert splits["agreed"].tolist() == [False]


@pytest.mark.skipif(
    not (RAW_FILE.exists() and PRECURSOR_FILE.exists()), reason="private data"
)
def test_precursor_table_is_current():
    built = precursor_results_table(load_nominations(), pd.read_csv(PRECURSOR_FILE))
    published = pd.read_csv(PRECURSOR_TABLE)
    assert built.to_dict("list") == published.to_dict("list")


def test_published_precursor_findings():
    """The sag-bafta page and strategies.qmd quote these counts in their prose."""
    results = pd.read_csv(PRECURSOR_TABLE)
    recent = results[results["year"] >= 2010]
    hits = recent.groupby(["award", "body"])["matched"].sum()
    assert (hits["Best Picture", "SAG"], hits["Best Picture", "BAFTA"]) == (8, 8)
    for award in ["Sound", "Original Score", "Costume Design"]:
        assert hits[award, "BAFTA"] == 14

    crafts = results[results["award"].isin(CRAFTS)]
    for rows, matched, total, nominated in [
        (crafts[crafts["year"] < 2010], 30, 72, 55),
        (crafts[crafts["year"] >= 2010], 100, 136, 126),
    ]:
        assert (rows["matched"].sum(), len(rows)) == (matched, total)
        assert rows["nominated"].sum() == nominated

    acting = precursor_splits(results, list(ACTING_AWARDS))
    acting["supporting"] = acting["award"].str.contains("Supporting")
    early, late = (acting[acting["year"] < 2010], acting[acting["year"] >= 2010])
    for rows, agreed, won in [(early, 16, 13), (late, 40, 40)]:
        same = rows[rows["agreed"]]
        assert (len(same), same["sag_matched"].sum()) == (agreed, won)
    for rows, supporting, expected in [
        (late, False, (16, 8, 8)),
        (late, True, (12, 9, 2)),
        (early, True, (11, 3, 6)),
    ]:
        split = rows[~rows["agreed"] & (rows["supporting"] == supporting)]
        counts = (split["sag_matched"].sum(), split["bafta_matched"].sum())
        assert (len(split), *counts) == expected
    split = late[~late["agreed"]]
    missed = split[~split["sag_matched"] & ~split["bafta_matched"]]
    assert missed["oscar_winner"].tolist() == ["Regina King"]

    picture = precursor_splits(results, ["Best Picture"])
    both_lost = picture[picture["agreed"] & ~picture["sag_matched"]]
    assert both_lost["year"].tolist() == [2018, 2025]


@needs_raw
def test_past_winners_backed_by_sag_and_bafta_keep_winning():
    """strategies.qmd quotes this count as the exception to avoiding past winners."""
    nominations = load_nominations()
    acting = nominations[nominations["CanonicalCategory"].str.contains("ACTOR|ACTRESS")]
    wins = acting[acting["won"]]
    first_win = wins.groupby(wins["Name"].map(match_key))["ceremony_year"].min()
    picks = precursor_splits(pd.read_csv(PRECURSOR_TABLE), list(ACTING_AWARDS))
    picks = picks[picks["agreed"] & (picks["year"] >= 2010)]
    past_winners = picks[picks["sag"].map(match_key).map(first_win) < picks["year"]]
    assert (len(past_winners), past_winners["sag_matched"].sum()) == (6, 6)


SHORTS_CLUES = Path("data/public/shorts-clues.csv")
SHORTS_AWARDS = Path("data/public/shorts-awards.csv")
SHORTS_WINNERS = Path("data/public/shorts-winners.csv")


def test_shorts_clues_need_an_earlier_nomination_and_cap_the_length():
    nominations = pd.DataFrame(
        [
            (2009, "ACTOR IN A LEADING ROLE", "Old", "tt0", "nm1", False),
            (2010, "SHORT FILM (Animated)", "Long Cut", "tt1", "nm1|nm2", True),
            (2010, "SHORT FILM (Animated)", "Full", "tt2", "nm3", False),
            (2010, "SHORT FILM (Animated)", "Brief", "tt3", "nm3|nm4", False),
        ],
        columns=[
            "ceremony_year",
            "CanonicalCategory",
            "Film",
            "FilmId",
            "NomineeIds",
            "won",
        ],
    )
    lengths = pd.DataFrame({"film_id": ["tt1", "tt2", "tt3"], "minutes": [50, 40, 9]})
    nominees = shorts_nominees(nominations, lengths)
    # Two nominations at the same ceremony don't make someone a past nominee.
    assert nominees["past_nominee"].tolist() == [True, False, False]
    assert nominees["longest"].tolist() == [True, True, False]
    awards = pd.DataFrame(
        [
            (2010, "Annie", "Animated Short", "The Long Cut"),
            (2010, "BAFTA", "Animated Short", "Elsewhere"),
        ],
        columns=["year", "body", "award", "film"],
    )
    results = shorts_awards_table(nominees, awards)
    assert results["matched"].tolist() == [True, False]
    assert results["nominated"].tolist() == [True, False]


@pytest.mark.skipif(
    not (RAW_FILE.exists() and SHORTS_LENGTHS_FILE.exists()), reason="private data"
)
def test_shorts_tables_are_current():
    nominees = shorts_nominees(load_nominations(), pd.read_csv(SHORTS_LENGTHS_FILE))
    awards = shorts_awards_table(nominees, pd.read_csv(SHORTS_AWARDS_FILE))
    for built, path in [
        (shorts_clues_table(nominees), SHORTS_CLUES),
        (awards, SHORTS_AWARDS),
    ]:
        assert built.to_dict("list") == pd.read_csv(path).to_dict("list")
    # The page says which Disney and Pixar film was nominated and won last.
    disney = nominees[nominees["disney"]]
    assert disney.loc[disney["year"].idxmax(), "film"] == "Burrow"
    # The one film without a running time can't have been longer than 40 minutes.
    unknown = nominees[(nominees["year"] >= 2010) & nominees["minutes"].isna()]
    assert unknown["film"].tolist() == ["Island in Between"]


def test_published_shorts_findings():
    """The shorts page and strategies.qmd quote these counts in their prose."""
    clues = pd.read_csv(SHORTS_CLUES).set_index(["clue", "years", "award"])
    for clue, years, award, expected in [
        ("Past nominee", "2010-2026", "Live Action Short", (14, 7, 3.1, 9)),
        ("Past nominee", "2010-2026", "Documentary Short", (27, 9, 5.4, 16)),
        ("Past nominee", "2010-2026", "Animated Short", (17, 2, 3.4, 12)),
        ("Past nominee", "1981-2009", "Live Action Short", (12, 4, 2.8, 11)),
        ("Past nominee", "1981-2009", "Documentary Short", (39, 9, 8.9, 21)),
        ("Longest film", "2010-2026", "Live Action Short", (18, 4, 3.8, 17)),
        ("Longest film", "2010-2026", "Documentary Short", (25, 10, 5.0, 17)),
        ("Longest film", "2010-2026", "Animated Short", (17, 3, 3.4, 17)),
        ("Disney or Pixar", "2010-2026", "Animated Short", (11, 4, 2.2, 11)),
    ]:
        assert tuple(clues.loc[(clue, years, award)]) == expected

    awards = pd.read_csv(SHORTS_AWARDS)
    counts = awards.groupby("body")[["nominated", "matched"]].sum()
    assert counts.loc["Annie"].tolist() == [12, 5]
    assert counts.loc["BAFTA"].tolist() == [4, 1]
    assert counts.loc["Cinema Eye", "matched"] == 1
    animated = awards[awards["award"] == "Animated Short"]
    sweeps = animated[animated.duplicated(["year", "winner"])]
    assert sweeps[["year", "winner", "matched"]].values.tolist() == [
        [2025, "Wander to Wonder", False]
    ]

    winners = pd.read_csv(SHORTS_WINNERS)
    documentaries = winners[winners["award"] == "Documentary Short"]
    assert documentaries["longest"].sum() == 10
    assert not documentaries.loc[documentaries["year"] >= 2025, "longest"].any()
    live = winners[(winners["award"] == "Live Action Short") & winners["past_nominee"]]
    assert live["year"].nunique() == 7
    assert winners.loc[winners["disney"], "film"].tolist()[-1] == "Bao"


GUILD_TABLE = Path("data/public/guild-results.csv")
INTERNATIONAL_TABLE = Path("data/public/international-picture.csv")


def test_guild_winners_and_double_nominees_are_matched_by_film():
    nominations = pd.DataFrame(
        [
            (2010, "BEST PICTURE", "One", "tt1", True),
            (2010, "BEST PICTURE", "Two", "tt2", False),
            (2010, "DIRECTING", "Two", "tt2", True),
            (2010, "INTERNATIONAL FEATURE FILM", "Two", "tt2", True),
            (2010, "INTERNATIONAL FEATURE FILM", "Three", "tt3", False),
            (2011, "INTERNATIONAL FEATURE FILM", "One", "tt1", True),
        ],
        columns=["ceremony_year", "CanonicalCategory", "Film", "FilmId", "won"],
    )
    guilds = pd.DataFrame(
        [(2010, "PGA", "One"), (2010, "PGA", "Two"), (2010, "DGA", "Three")],
        columns=["year", "body", "film"],
    )
    results = guild_results_table(nominations, guilds)
    assert results["matched"].tolist() == [False, True, False]
    assert results["nominated"].tolist() == [False, True, True]
    # A Best Picture nomination in a different year doesn't count.
    assert international_picture_table(nominations)["film"].tolist() == ["Two"]


@pytest.mark.skipif(
    not (RAW_FILE.exists() and GUILDS_FILE.exists()), reason="private data"
)
def test_guild_tables_are_current():
    nominations = load_nominations()
    for built, path in [
        (guild_results_table(nominations, pd.read_csv(GUILDS_FILE)), GUILD_TABLE),
        (international_picture_table(nominations), INTERNATIONAL_TABLE),
    ]:
        assert built.to_dict("list") == pd.read_csv(path).to_dict("list")


def test_published_guild_findings():
    """The big-awards page and strategies.qmd quote these counts in their prose."""
    guilds = pd.read_csv(GUILD_TABLE)
    for body, start, end, hits in [
        ("PGA", 1990, 2009, 13),
        ("PGA", 2010, 2026, 14),
        ("DGA", 1990, 2009, 17),
        ("DGA", 2010, 2026, 15),
    ]:
        rows = guilds[(guilds["body"] == body) & guilds["year"].between(start, end)]
        assert rows["year"].nunique() == end - start + 1
        assert rows.loc[rows["matched"], "year"].nunique() == hits
    directors = guilds[guilds["body"] == "DGA"]
    left_out = directors[~directors["nominated"]]
    assert left_out["winner"].tolist() == ["Apollo 13", "Argo"]

    precursors = pd.read_csv(PRECURSOR_TABLE)
    picture = precursors[
        (precursors["award"] == "Best Picture") & (precursors["year"] >= 2010)
    ].set_index("year")
    champions = picture["oscar_winner"].groupby("year").first().map(match_key)
    directors = directors[directors["year"] >= 2010].set_index("year")["winner"]
    assert (directors.map(match_key) == champions).sum() == 11

    cast = picture.loc[picture["body"] == "SAG", "winner"].map(match_key)
    producers = guilds[(guilds["body"] == "PGA") & (guilds["year"] >= 2010)]
    agreed = producers[
        producers["winner"].map(match_key) == producers["year"].map(cast)
    ]
    assert (len(agreed), agreed["matched"].sum()) == (6, 6)
    missed = set(producers["year"]) - set(producers.loc[producers["matched"], "year"])
    assert missed == {2016, 2017, 2020}
    assert picture[picture["matched"] & picture.index.isin(missed)][
        "winner"
    ].tolist() == ["Spotlight", "Parasite"]

    both = pd.read_csv(INTERNATIONAL_TABLE)
    assert both.groupby("year")["won"].sum().tolist() == [1] * 11
    years = both["year"].unique()
    assert ((years < 2010).sum(), (years >= 2010).sum()) == (3, 8)
    assert set(range(2022, 2027)) <= set(years)
    assert both["year"].value_counts().loc[lambda n: n > 1].index.tolist() == [
        2025,
        2026,
    ]


MORE_TABLE = Path("data/public/more-awards.csv")
TIEBREAKERS_TABLE = Path("data/public/tiebreakers.csv")


def test_agreements_need_the_same_film_in_the_same_award():
    rows = pd.DataFrame(
        [
            (2020, "Original Screenplay", "BAFTA", "Alpha"),
            (2020, "Original Screenplay", "WGA", "Alpha!"),
            (2020, "Adapted Screenplay", "BAFTA", "Beta"),
            (2020, "Adapted Screenplay", "WGA", "Alpha"),
        ],
        columns=["year", "award", "body", "winner"],
    )
    same = agreements(rows, SCREEN_AWARDS, "WGA")
    assert same["winner"].tolist() == ["Alpha"]


@pytest.mark.skipif(
    not (RAW_FILE.exists() and MORE_AWARDS_FILE.exists()), reason="private data"
)
def test_more_awards_tables_are_current():
    nominations = load_nominations()
    more = pd.read_csv(MORE_AWARDS_FILE)
    precursors = pd.read_csv(PRECURSOR_TABLE)
    assert more_awards_table(nominations, more).to_csv(index=False) == (
        MORE_TABLE.read_text()
    )
    assert tiebreakers_table(nominations, precursors, more).to_csv(index=False) == (
        TIEBREAKERS_TABLE.read_text()
    )


def test_published_tiebreaker_findings():
    """sag-bafta.qmd and strategies.qmd quote these counts in their prose."""
    ties = pd.read_csv(TIEBREAKERS_TABLE).set_index(["awards", "clue"])
    critics = "Won the Critics Choice award"
    assert ties.loc[("All", critics)].tolist() == [21, 16, 14]
    assert ties.loc[("Lead", critics), ["decided", "right"]].tolist() == [13, 8]
    splits = precursor_splits(pd.read_csv(PRECURSOR_TABLE), list(ACTING_AWARDS))
    recent = splits[~splits["agreed"] & (splits["year"] >= 2010)]
    assert len(recent) == 28


def test_published_screenplay_and_animation_findings():
    """picture-pairs.qmd, sag-bafta.qmd and strategies.qmd quote these counts."""
    results = pd.concat([pd.read_csv(PRECURSOR_TABLE), pd.read_csv(MORE_TABLE)])
    writing, animated = SCREEN_AWARDS[:2], ["Animated Feature"]
    recent = results[results["year"] >= 2010]
    wins = recent.groupby(["award", "body"])["matched"].sum()
    assert wins[writing].xs("WGA", level="body").sum() == 21
    assert wins["Animated Feature"].to_dict() == {"BAFTA": 12, "PGA": 12, "Annie": 10}

    same = agreements(results, writing, "WGA")
    for rows, total, right in [
        (same[same["year"] >= 2010], 14, 12),
        (same[same["year"] < 2010], 8, 8),
    ]:
        assert (len(rows), rows["matched"].sum()) == (total, right)
    film = agreements(recent, animated, "PGA")
    assert (len(film), film["matched"].sum()) == (10, 9)
    assert film.loc[~film["matched"], ["winner", "nominated"]].values.tolist() == [
        ["The Lego Movie", False]
    ]
    split = recent[
        (recent["award"] == "Animated Feature") & (recent["body"] != "Annie")
    ]
    split = split[~split["year"].isin(film["year"])]
    assert split.groupby("body")["matched"].sum().to_dict() == {"BAFTA": 3, "PGA": 3}


@needs_raw
def test_writers_guild_against_the_best_picture_film():
    """picture-pairs.qmd compares three ways to pick the screenplay winner."""
    nominations = load_nominations()
    nominations = nominations.assign(key=nominations["Film"].map(match_key))
    category = nominations["CanonicalCategory"]
    picture = nominations[(category == "BEST PICTURE") & nominations["won"]]
    champion = picture.set_index("ceremony_year")["key"]
    guilds = pd.read_csv(GUILD_TABLE)
    guilds = guilds[guilds["body"] == "PGA"]
    results = pd.concat([pd.read_csv(PRECURSOR_TABLE), pd.read_csv(MORE_TABLE)])
    same = agreements(results, SCREEN_AWARDS[:2], "WGA")
    agreed = {(row.year, row.award): row for row in same.itertuples()}
    scores = {"picture": [], "wga": [], "pga": []}
    clashes = []
    for award in SCREEN_AWARDS[:2]:
        kind = nominations[category.str.startswith(f"WRITING ({award.split()[0]}")]
        wga = results[(results["body"] == "WGA") & (results["award"] == award)]
        wga = wga.set_index("year")["matched"]
        for year in range(2001, 2027):
            field = kind[kind["ceremony_year"] == year]
            won = set(field.loc[field["won"], "key"])
            backed = guilds.loc[guilds["year"] == year, "winner"].map(match_key)
            backed = [film for film in backed if film in set(field["key"])]
            pick = agreed.get((year, award))
            if pick and any(film != match_key(pick.winner) for film in backed):
                clashes.append(pick.matched)
            if year < 2010:
                continue
            if champion[year] in set(field["key"]):
                scores["picture"].append(champion[year] in won)
                scores["wga"].append(bool(wga[year]))
            scores["pga"] += [film in won for film in backed]
    assert {name: (sum(hits), len(hits)) for name, hits in scores.items()} == {
        "picture": (13, 17),
        "wga": (11, 17),
        "pga": (11, 17),
    }
    assert (len(clashes), sum(clashes)) == (4, 3)


def test_homepage_strategies_come_from_the_full_list():
    """The homepage repeats six strategies, so both pages have to say the same."""
    details = re.compile(r"<summary>(.*?)</summary>(.*)</details>")
    label = re.compile(r'<span><span class="rating \w+">[^<]*</span>(.*)</span>')
    full = {
        label.sub(r"\1", name): rest
        for name, rest in details.findall(Path("strategies.qmd").read_text())
    }
    top = dict(details.findall(Path("index.qmd").read_text()))
    assert (len(top), len(full)) == (6, 21)
    assert "all 21 strategies" in Path("index.qmd").read_text()
    assert top.items() <= full.items()
