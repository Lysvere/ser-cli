# Watch progress

A natural finish marks a movie or episode watched. On quit or stop, ser-cli
compares the final position and duration in milliseconds. The threshold is
**95% for movies** and **85% for episodes**. For example, a two-hour movie
counts at 1:54:00 and a 40-minute episode counts at 34:00. An unknown duration
keeps the resume position. Errors and cancellations leave prior progress intact.

Press **W** to toggle watched status without moving the highlight. Marking a
partly watched episode or movie hides its resume time. Pressing **W** again
restores it, even after a restart. Unmarking a title completed through playback
starts it from the beginning. Start a filter with **/** to
type a shortcut letter. Esc clears the filter.

![Episode list with watched count and W shortcut](episodes.png)

Home lists up to three recent titles from **Continue watching**. Unfinished
movies and series share the list. On a movie, **Enter** opens Sources.
Choose any matching release to resume at the [saved position](movies.md#playback-and-completion).
Watched movies leave the list and stay in Watchlist if saved there.

On a series, press **S** for seasons or **Enter** to resume the latest
episode. If finished, Enter skips watched episodes to the next release,
including across seasons. If none follows, it resumes an older unfinished
episode if available, otherwise it opens the season list.

![Continue watching with a resume time, next episode and completed show](continue.png)

The local history database caches released season and episode numbers when
opening a show. Home can display the last known status offline. Enter checks
for new releases before deciding what to open. Older completed shows may
display as caught up until first refreshed.
