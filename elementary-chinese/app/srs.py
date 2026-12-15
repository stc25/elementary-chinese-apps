"""Spaced repetition for vocabulary: a simplified SM-2 schedule.

Each word a learner is studying has an interval (days until it is due again) and an ease factor. After
seeing a word the learner grades their recall:
  again  forgot it        -> seen again in this session; interval starts over
  hard   recalled slowly  -> interval grows a little; ease drops
  good   recalled         -> interval grows by the ease factor (1 day, then 3, then interval × ease)
  easy   instant          -> interval grows faster; ease rises
"""

from datetime import date, timedelta

GRADES = ("again", "hard", "good", "easy")
START_EASE = 2.5
MIN_EASE = 1.3
MAX_INTERVAL = 365
NEW_PER_DAY = 20        # new words introduced per day
SESSION_SIZE = 60       # most cards in one session (due words first, then new ones)


def schedule(reps, interval, ease, grade):
    """Return (reps, interval in days, ease) after a review. Interval 0 means "again today"."""
    if grade not in GRADES:
        raise ValueError(grade)
    if grade == "again":
        return 0, 0, max(MIN_EASE, ease - 0.2)
    if grade == "hard":
        interval = 1 if reps == 0 else max(interval + 1, round(interval * 1.2))
        ease = max(MIN_EASE, ease - 0.15)
    elif grade == "good":
        interval = 1 if reps == 0 else 3 if reps == 1 else max(interval + 1, round(interval * ease))
    else:  # easy
        interval = 4 if reps == 0 else max(interval + 2, round(interval * ease * 1.3))
        ease += 0.15
    return reps + 1, min(interval, MAX_INTERVAL), round(ease, 2)


def previews(reps, interval, ease):
    """The interval each grade would give, for the buttons ("3 days")."""
    return {g: schedule(reps, interval, ease, g)[1] for g in GRADES}


def due_date(interval, today=None):
    return (today or date.today()) + timedelta(days=interval)
