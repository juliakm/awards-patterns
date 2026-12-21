# Design sources

`stills/` holds the source images for the film strip at the top of every page.
They come from the Library of Congress set
[Free to Use: Motion Picture Theaters](https://www.loc.gov/free-to-use/motion-picture-theaters/)
(public domain or no known restrictions). The number in each file name is the
image's position in that set.

To rebuild `assets/film-strip.jpg`, list the stills in the order you want:

    uv run python scripts/make_film_strip.py design/stills/loc-theaters-01.jpg design/stills/loc-theaters-05.jpg ...

Update the credit in `_quarto.yml` (`page-footer`) if you add images from another source.
