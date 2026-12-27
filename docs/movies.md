# Movie support

## Catalog

Movie searches use [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) without an account. A movie keeps its Wikidata item ID even if its title changes. TVmaze still handles series. Search checks up to 15 candidates across film types, including animation, and puts exact titles first. Include a year to help find a particular remake. If a title has no English label, the default label can supply its name.

The English Wikipedia introduction is optional. The article must point to the same Wikidata item. If the article is missing, mismatched or unavailable, the Wikidata description can still identify the film. Search loads previews in batches. Moving the highlight makes no network requests.

[Wikidata structured data](https://www.wikidata.org/wiki/Wikidata:Licensing) is CC0. Shortened introductions credit Wikipedia contributors through the article URL and use [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The [catalog cache](library.md) stores the article link with the preview and supports the same offline fallback and clearing controls as series.

## Shared library

Watchlist and Continue watching mix movies and series. The newest favorites come first. Continue watching and the three Home shortcuts follow the latest progress updates. Unfinished films disappear from Continue watching when marked watched. Hiding a film keeps its position. Playing it again brings it back.

The local `history.db` keeps existing series rows unchanged and adds `movie_progress` and `movie_watchlist`. Both use Wikidata IDs such as `Q222720`. Each list assigns a common order to new movie and series writes. Clearing watch history removes progress for both kinds of title and keeps favorites. Older releases only manage series data.

## Sources

The movie path searches enabled Bay, Knaben and Torrents.csv providers by title. EZTV remains specific to series. The existing provider switches stay off by default. Enable only sources you are authorized to use.

Matching checks title boundaries, aliases, years and episode markers. A conflicting year, sequel or episode is excluded. A title with no comparable year carries a **? Uncertain** label. Confirmed matches stay first under Ranked, Seeds and Size. Duplicate hashes retain the strongest match before comparing seed counts. The label describes the available title and year evidence and cannot guarantee the contents of a release.

## Playback and completion

Choose a release that contains one identifiable feature. ser-cli ignores samples, trailers, extras and subtitles. It rejects conflicting years, unsafe paths and ambiguous cuts. A generic filename such as `video.mkv` needs a folder that identifies the movie.

All releases of a film share a single resume position. A different cut can put the same time in a different scene. If a saved position lies beyond the end of the new cut, playback keeps the old position. Starting over only replaces it after successful playback.

A natural finish marks the movie watched. Quitting or stopping at 95% or later also counts. Episodes keep their 85% rule. With an unknown duration, quitting keeps progress. A cancellation, error or quit at zero leaves prior progress intact.
