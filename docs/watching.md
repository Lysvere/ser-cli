# Episode progress

EOF marks an episode watched. Quitting or stopping at 85% or later also
counts, based on final position and duration in milliseconds. An unknown
duration preserves resume behavior. Errors never mark completion. Existing
history has no duration, so it is left unchanged.

Press **W** to toggle watched status without moving the highlight. Marking a
partly watched episode hides its resume time; pressing **W** again restores
it, even after a restart. Unmarking an episode completed through playback
starts it from the beginning. Start a filter with **/** to
type a shortcut letter. Esc clears the filter.

![Episode list with watched count and W shortcut](episodes.png)

Home lists the three most recently updated shows. Continue watching lists
all of them. Press **S** for seasons or **Enter** to resume the latest
episode. If finished, Enter skips watched episodes to the next release,
including across seasons. If none follows, it resumes an older unfinished
episode if available, otherwise it opens the season list.

![Continue watching with a resume time, next episode and completed show](continue.png)

The local history database caches released season and episode numbers when
opening a show. Home can display the last known status offline. Enter checks
for new releases before deciding what to open. Older completed shows may
display as caught up until first refreshed.
