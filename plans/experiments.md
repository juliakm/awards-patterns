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

## Next

- **How well do the SAG and BAFTA awards predict the Oscars, and in which categories?** Needs new data: we don't have either set of winners. SAG covers acting plus its cast award, which has no exact Oscar match. BAFTA covers most categories, but its categories and voting have changed over the years. Count how often the winners match, and what happens when SAG and BAFTA disagree. Check each site's terms before collecting anything. The source notes at the `forecast-era` tag list the [SAG archive](https://www.sagawards.org/awards/nominations-and-recipients) and [BAFTA database](https://awards.bafta.org/), but neither was collected or cleared.
- **Can a simple cheat sheet win your Oscar pool?** Write the rules down before the March 14, 2027 ceremony (recheck the date), then score them live.

## Before relying on numbers

- Spot-check against the Academy's database. `data/curated/spot_check_kaggle_v13.csv` (private) lists cases to check.
- The loader drops rows the file marks as unofficial, unless they won or are from ceremony 2, which never announced nominees.
- The Academy's terms for its data haven't been reviewed. Publish summaries and small tables only, and keep raw files private.

## Shelved

The forecast model, its policy and the precursor, pundit and box-office source audits are preserved at the `forecast-era` git tag. Model code is on the local `draft-features` branch.
