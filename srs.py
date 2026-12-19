"""When a card comes back. A ladder of intervals: up on success, to the start on a miss."""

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


def schedule(stage: int, known: bool, now: datetime) -> tuple[int, datetime]:
    """The card's new stage and due time after one answer."""
    if not known:
        return 0, now + RETRY
    stage = min(stage + 1, len(INTERVALS) - 1)
    return stage, now + INTERVALS[stage]
