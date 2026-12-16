# ser-cli — Native TUI with search preview

## Approaches
The user chose B's keyboard-first native layout with C's contextual search preview. A keeps fzf but limits control over rows and persistent navigation. C's full media layout spends too much list space on artwork. Use Python curses; no poster support, required icon font or new third-party UI dependency.

## Screens and navigation
Replace interactive fzf lists and the bare search prompt with one responsive terminal layout. Keep the existing CLI entry points, initial queries, Airing today, Continue watching, selection memory, playback and provider behavior. Use a breadcrumb, full-width highlighted row with a visible pointer and bottom key guide. Use terminal palette equivalents of the mockup's Catppuccin colors and legible monochrome fallback. Arrow keys move, Enter selects, Esc clears filtering or backs out, Ctrl-C quits. Support type-to-filter on lists and editable series search. Keep selection visible after resizing. Restore terminal state on exit, failure and before handing off to playback.

Home shows the three actions and latest unfinished episode if available. Align results by title and year; hide internal IDs. Seasons and episodes show watched counts and distinguish watched, unfinished and unwatched with symbols plus color. Use saved elapsed time when total duration is unknown; never invent completion percentages. Show a bar only with a known duration. Align source quality, seeds, size, provider and release, keeping the full selected filename accessible and P2P notice visible. Drop optional columns before truncating essential information.

## Search preview
At 100 columns and 16 rows or larger, devote roughly 40% of search results to a right pane. Show the highlighted title, premiere year, genres, TVmaze rating and wrapped plain-text synopsis from the existing search response. Strip markup, decode entities and remove terminal controls. Omit missing fields, show a short fallback for missing synopsis and clear stale details on empty results. Update immediately on movement or filtering without network calls. Below the threshold collapse to a single list without losing selection. No separate focus or extra keypress to open a show.

## Verification
Exercise narrow and wide layouts, resize, long Unicode labels, missing metadata, filtering and back navigation with offline fixtures. Verify terminal restoration and keyboard flow in a pseudo-terminal, update dependency documentation and run the project offline suite before implementation commits.
