# Experiments

One question per page: the guess, one chart, the answer, and a short "how I counted."

## Published

- Does the most-nominated film win Best Picture?
- Are Best Picture and Best Director splitting more often?
- Is "overdue" real, or do voters not care how many times you've lost?
- Which other Oscar goes hand in hand with Best Picture?
- Which awards tend to go to the same film?
- Who has had the worst luck in Oscar history?
- Do films with mostly craft nominations struggle to win Best Picture?
- How well do the SAG and BAFTA awards predict the Oscars?
- Is there any way to predict the Oscar shorts?
- What are the best clues for Best Picture, Best Director and International Feature?

## Next

- **Can a simple cheat sheet win your Oscar pool?** Write the rules down before the March 14, 2027 ceremony (recheck the date), then score them live.
- **Do the Oscar shorts follow a formula?** Tearjerkers, inspiring profiles, comedies. Write the definitions first, then label every nominee from a synopsis with the winners hidden.

## Before relying on numbers

- PGA and DGA winners come from `scripts/collect_guilds.py`. Run it again after each year's awards.
- Golden Globe, Critics Choice, WGA and animation winners come from `scripts/collect_more_awards.py`. Run it again after each year's awards. The WGA sometimes holds its awards after the Oscars, as it did in 2024.
- Shorts running times and awards come from `scripts/collect_shorts.py`. The Cinema Eye winners are typed into that script, so add the new one each year.
- SAG and BAFTA winners come from Wikipedia's award lists, collected by `scripts/collect_precursors.py`. After the 2027 awards, run it again, then rebuild the tables. BAFTA's own database wasn't used because its terms weren't clear.
- Spot-check against the Academy's database. `data/curated/spot_check_kaggle_v13.csv` (private) lists cases to check.
- The loader drops rows the file marks as unofficial, unless they won or are from ceremony 2, which never announced nominees.
- The Academy's terms for its data haven't been reviewed. Publish summaries and small tables only, and keep raw files private.

## Shelved

The forecast model, its policy and the precursor, pundit and box-office source audits are preserved at the `forecast-era` git tag. Model code is on the local `draft-features` branch.
