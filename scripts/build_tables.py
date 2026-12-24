"""Rebuild data/public/ from the private Kaggle file.

Run this locally after changing an experiment's table, then commit the CSVs.
The site renders from those CSVs, so CI never needs the raw data.
"""

from pathlib import Path

import pandas as pd

from oscar_patterns.data import (
    GUILDS_FILE,
    MORE_AWARDS_FILE,
    PRECURSOR_FILE,
    SHORTS_AWARDS_FILE,
    SHORTS_LENGTHS_FILE,
    SHORTS_START,
    award_matches_table,
    featured_matches_table,
    guild_results_table,
    international_picture_table,
    load_honorary_ids,
    load_nominations,
    long_waits_table,
    more_awards_table,
    most_nominated_table,
    overdue_groups_table,
    overdue_nominees_table,
    picture_crafts_table,
    picture_director_table,
    picture_pairs_table,
    precursor_results_table,
    shorts_awards_table,
    shorts_clues_table,
    shorts_nominees,
    tiebreakers_table,
    winless_films_table,
    winless_people_table,
)

OUTPUT = Path("data/public")


def main() -> None:
    OUTPUT.mkdir(exist_ok=True)
    nominations = load_nominations()
    most_nominated_table(nominations).to_csv(OUTPUT / "most-nominated.csv", index=False)
    picture_director_table(nominations).to_csv(
        OUTPUT / "picture-director.csv", index=False
    )
    overdue_groups_table(nominations).to_csv(OUTPUT / "overdue-groups.csv", index=False)
    overdue_nominees_table(nominations).to_csv(
        OUTPUT / "overdue-nominees.csv", index=False
    )
    picture_pairs_table(nominations).to_csv(OUTPUT / "picture-pairs.csv", index=False)
    award_matches_table(nominations).to_csv(OUTPUT / "award-matches.csv", index=False)
    featured_matches_table(nominations).to_csv(
        OUTPUT / "featured-matches.csv", index=False
    )
    winless_people_table(nominations, load_honorary_ids()).to_csv(
        OUTPUT / "winless-people.csv", index=False
    )
    winless_films_table(nominations).to_csv(OUTPUT / "winless-films.csv", index=False)
    long_waits_table(nominations).to_csv(OUTPUT / "long-waits.csv", index=False)
    picture_crafts_table(nominations).to_csv(OUTPUT / "picture-crafts.csv", index=False)
    precursors = precursor_results_table(nominations, pd.read_csv(PRECURSOR_FILE))
    precursors.to_csv(OUTPUT / "precursor-results.csv", index=False)
    more = pd.read_csv(MORE_AWARDS_FILE)
    more_awards_table(nominations, more).to_csv(OUTPUT / "more-awards.csv", index=False)
    tiebreakers_table(nominations, precursors, more).to_csv(
        OUTPUT / "tiebreakers.csv", index=False
    )
    guild_results_table(nominations, pd.read_csv(GUILDS_FILE)).to_csv(
        OUTPUT / "guild-results.csv", index=False
    )
    international_picture_table(nominations).to_csv(
        OUTPUT / "international-picture.csv", index=False
    )
    shorts = shorts_nominees(nominations, pd.read_csv(SHORTS_LENGTHS_FILE))
    shorts_clues_table(shorts).to_csv(OUTPUT / "shorts-clues.csv", index=False)
    shorts_awards_table(shorts, pd.read_csv(SHORTS_AWARDS_FILE)).to_csv(
        OUTPUT / "shorts-awards.csv", index=False
    )
    winners = shorts[shorts["won"] & (shorts["year"] >= SHORTS_START)]
    winners.drop(columns=["won", "expected"]).to_csv(
        OUTPUT / "shorts-winners.csv", index=False
    )


if __name__ == "__main__":
    main()
