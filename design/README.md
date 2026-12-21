# Design sources

`stills/` holds the source images for the film strip at the top of every page.
They come from the Library of Congress set
[Free to Use: Motion Picture Theaters](https://www.loc.gov/free-to-use/motion-picture-theaters/)
(public domain or no known restrictions). The number in each file name is the
image's position in that set.

To rebuild `assets/film-strip.jpg`, list the stills in the order you want:

    uv run python scripts/make_film_strip.py design/stills/loc-theaters-01.jpg design/stills/loc-theaters-05.jpg ...

Each photo is credited, with a link to its Library of Congress record, in the "About the film strip" list on `about.qmd`. Update that list (and the footer in `_quarto.yml` if the source changes) whenever you change the strip.
