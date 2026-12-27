# Movie support

ser-cli 0.6.0 adds movie search and playback. Upgrading keeps your series favorites, progress and settings. The first launch creates the movie tables in your existing library automatically.

Choose **Search movies** on Home or run `ser-cli --movie fargo`. With no title, `ser-cli --movie` opens the movie prompt. **Search series**, `ser-cli fargo` and **Airing today** still use TVmaze. The prompts share recent search terms and their retention setting. Each keeps a separate results selection and filter.

**Enter** on a movie opens Sources from search results, Watchlist, Continue watching or a Home shortcut. Choose a release to play it. Opening Sources may start peer discovery. A completed movie returns to the list you opened it from, even with episode autoplay enabled.

| Key on a movie | Action |
| --- | --- |
| **F** | Save to Watchlist or confirm removal. |
| **W** | Toggle watched status. Undoing a manual mark restores partial progress. |
| **R** | Confirm a reset to unwatched at 0:00. |
| **I** | Read movie information, including the source and license of a Wikipedia preview. |
| **F5** | Refresh results or the highlighted saved film. |
| **D** | Hide a recent movie after confirmation. |
| **?** | See shortcuts for this screen. |
| **/** | Filter the list. Press **Esc** to clear the filter and use shortcuts again. |

Browsing and library actions work with all source providers off. Information for a saved title can use the network when you press **I**. If metadata is unavailable, the saved title, year and watch status remain accessible.

![Search results with a movie preview and the year of each film](movies.png)

## Catalog

Movie searches use [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) without an account. A movie keeps its Wikidata item ID even if its title changes. TVmaze still handles series. Search checks up to 15 candidates across film types, including animation, and puts exact titles first. Include a year to help find a particular remake. If a title has no English label, the default label can supply its name.

The English Wikipedia introduction is optional. The article must point to the same Wikidata item. If the article is missing, mismatched or unavailable, the Wikidata description can still identify the film. Search loads previews in batches. Moving the highlight makes no network requests.

[Wikidata structured data](https://www.wikidata.org/wiki/Wikidata:Licensing) is CC0. Shortened introductions credit Wikipedia contributors through the article URL and use [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The [catalog cache](library.md) stores the article link with the preview and supports the same offline fallback and clearing controls as series.

## Shared library

Watchlist and Continue watching mix movies and series. The newest favorites come first. Continue watching and the three Home shortcuts follow the latest progress updates. Unfinished films disappear from Continue watching when marked watched. Hiding a film keeps its position. Playing it again brings it back.

![Watchlist with the movie and series versions of Fargo](watchlist.png)

The local `history.db` keeps existing series rows unchanged and adds `movie_progress` and `movie_watchlist`. Both use Wikidata IDs such as `Q222720`. Each list assigns a common order to new movie and series writes. Clearing watch history removes progress for both kinds of title and keeps favorites. Older releases only manage series data.

## Sources

The movie path searches enabled Bay, Knaben and Torrents.csv providers by title. EZTV remains specific to series. The existing provider switches stay off by default. Enable only sources you are authorized to use.

Matching checks title boundaries, aliases, years and episode markers. A year inside an alternate title still counts as evidence. A number in the film’s own name, such as *1917*, stays part of the title. A conflicting year, sequel or episode is excluded. A title with no comparable year carries a **? Uncertain** label. Confirmed matches stay first under Ranked, Seeds and Size. Duplicate hashes retain the strongest match before comparing seed counts. The label describes the available title and year evidence and cannot guarantee the contents of a release.

In this example with sample releases, the undated release has the most seeds and appears last.

![Two dated North Pier releases followed by an uncertain match](movie-sources.png)

## Playback and completion

Choose a release that contains one identifiable feature. ser-cli ignores samples, trailers, extras and subtitles. It rejects conflicting years, unsafe paths and ambiguous cuts. Supported video extensions are `.mp4`, `.m4v`, `.mkv` and `.webm`. A generic filename such as `video.mkv` needs a folder that identifies the movie.

All releases of a film share a single resume position. A different cut can put the same time in a different scene. If a saved position lies beyond the end of the new cut, playback keeps the old position. Starting over only replaces it after successful playback.

A natural finish marks the movie watched. Quitting or stopping at 95% or later also counts. Episodes keep their 85% rule. With an unknown duration, quitting keeps progress. A cancellation, error or quit at zero leaves prior progress intact.
