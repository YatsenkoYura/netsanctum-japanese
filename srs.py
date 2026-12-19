"""When a card comes back. A ladder of intervals: up on success, a few steps down on a miss."""

from datetime import datetime, timedelta

INTERVALS = (
    timedelta(minutes=10),
    timedelta(days=1),
    timedelta(days=3),
    timedelta(days=7),
    timedelta(days=16),
    timedelta(days=35),
    timedelta(days=90),
    timedelta(days=180),
)
# A missed or just shown card returns within the same sitting.
RETRY = timedelta(minutes=1)
# A sitting that has run out of other cards may ask such a card this early.
AHEAD = timedelta(minutes=5)
# From this step a word is known well enough to be asked the other way round.
LEARNED = 2
# A miss costs this many steps, not the whole ladder: a word known for months comes back
# within weeks once it is remembered again.
SETBACK = 3
# "I know it already" puts a new card here: it is asked again in a week.
KNOWN = 3


def schedule(stage: int, known: bool, now: datetime) -> tuple[int, datetime]:
    """The card's new stage and due time after one answer."""
    if not known:
        # Asked again in this sitting; the next success climbs from the lower step.
        return max(stage - SETBACK, 0), now + RETRY
    stage = min(stage + 1, len(INTERVALS) - 1)
    return stage, now + INTERVALS[stage]
