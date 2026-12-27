"""Where the lines of a subtitle really fall, from a little of what is said in the film.

Subtitles found around are often a few seconds early or late, and some drift: they were
made for the film at another speed. Whisper hears a stretch, and the words it hears are
looked for in the lines: the difference that most of them agree on is the delay. Heard
in two places far apart, it also says whether it drifts.

Everything here is arithmetic; the listening is done by whoever calls (app/main.py)."""
import re
from bisect import bisect_left
from collections import Counter
from statistics import median

LISTEN = 45.0        # seconds of each stretch
TRIES = 6            # stretches at most: each one has to be downloaded and heard
_AGREE = 0.8         # seconds around the delay within which two words say the same
_LEAST = 6           # words that have to agree
_COMMON = 12         # a pair of words said more times than this says nothing
_EVEN = 1.0          # seconds between two places that are still the same delay
# How much longer the film lasts than the one the lines were made for: cinema (24),
# American television (23.976) and European (25 frames per second).
_FPS = (24000 / 1001, 24.0, 25.0)
RATES = sorted({a / b for a in _FPS for b in _FPS})
# The ones that are nearly always behind a drift: between 23.976 and 24 there are four
# seconds an hour, and what is heard in a minute or two can't tell one from the other.
_USUAL = (_FPS[0] / _FPS[2], 1.0, _FPS[2] / _FPS[0])
_TELLS = 0.028       # two speeds further apart than this aren't the same, in a single stretch

# scripts written without spaces: Chinese, Japanese, Thai, Lao, Khmer, Burmese
_SIGN = r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]"
_WORD = re.compile(rf"{_SIGN}|(?:(?!{_SIGN})\w)+")


def words(text: str) -> list[str]:
    """Its words without marks, or its signs where there are no spaces."""
    text = re.sub(r"(?<=\w)['’\-·](?=\w)", "", text.lower())
    return _WORD.findall(text)


def _said(segs: list[dict]) -> list[tuple[str, float]]:
    """Each word of the lines, and about when it is said."""
    out = []
    for s in segs:
        ws = words(s["text"])
        out += [(w, s["start"] + (s["end"] - s["start"]) * i / len(ws)) for i, w in enumerate(ws)]
    return out


def find(heard: list[tuple[str, float]], segs: list[dict]) -> tuple[float, float] | None:
    """heard: what was heard, [(word, second of the film)]. → (second of the lines,
    how much later it is said), or None if it can't be told."""
    lines = _said(segs)
    at: dict[tuple, list[int]] = {}
    for i in range(len(lines) - 1):
        at.setdefault((lines[i][0], lines[i + 1][0]), []).append(i)
    pairs = []                          # (difference, which word heard, which one of the lines)
    for i in range(len(heard) - 1):
        found = at.get((heard[i][0], heard[i + 1][0]), [])
        if len(found) <= _COMMON:
            pairs += [(heard[i][1] - lines[j][1], i, j) for j in found]
    if not pairs:
        return None
    pairs.sort()
    diffs = [p[0] for p in pairs]

    def around(d: float) -> list[tuple]:
        return pairs[bisect_left(diffs, d - _AGREE):bisect_left(diffs, d + _AGREE)]

    votes = [(len({i for _, i, _ in around(d)}), d) for d in diffs]
    most, best = max(votes)
    if most < _LEAST:
        return None
    # what another delay gets is chance: the good one stands out
    other = max((n for n, d in votes if abs(d - best) > 3 * _AGREE), default=0)
    if most < 2 * other:
        return None
    # All the words, and not only the ones that open a line: whoever made the subtitles
    # brings each line in a bit before or after the voice, up to a second.
    good = around(median(d for d, _, _ in around(best)))
    return float(median(lines[j][1] for _, _, j in good)), float(median(d for d, _, _ in good))


def pace(heard: list[tuple[str, float]], segs: list[dict], here: tuple[float, float]) -> float | None:
    """How fast what is heard goes against the lines, within one stretch: 1.04 is a film
    that lasts 4 % longer than theirs. here: what `find` said of it. None if there is too
    little to tell. Good to about a hundredth."""
    lines, at = _said(segs), {}
    for i in range(len(lines) - 1):
        at.setdefault((lines[i][0], lines[i + 1][0]), []).append(lines[i][1])
    both = []                           # (second of the line, second of the film)
    for i in range(len(heard) - 1):
        near = [s for s in at.get((heard[i][0], heard[i + 1][0]), []) if abs(heard[i][1] - s - here[1]) < 2]
        if len(near) == 1:
            both.append((near[0], heard[i][1]))
    if not both or max(both)[0] - min(both)[0] < LISTEN * .45:
        return None
    slopes = [(d - b) / (c - a) for k, (a, b) in enumerate(both) for c, d in both[k + 1:] if c - a >= 10]
    return float(median(slopes)) if len(slopes) >= 30 else None


def usual(pace: float | None) -> float | None:
    """The speed that explains what was heard in one stretch, if there is one."""
    if pace is None:
        return None
    rate = min(_USUAL, key=lambda r: abs(pace - r) if r != 1 else abs(pace - r) - .014)
    return rate if abs(pace - rate) <= _TELLS else None


def fit(one: tuple[float, float], two: tuple[float, float]) -> tuple[float, float] | None:
    """What was found in two places → (offset, rate): a line at `s` is said at
    s * rate + offset. None if no speed explains both: the film has other cuts."""
    def apart(rate: float) -> float:
        a, b = (s + late - s * rate for s, late in (one, two))
        return abs(a - b)
    rate = 1.0 if apart(1.0) <= _EVEN else min(RATES, key=lambda r: apart(r) + (0 if r in _USUAL else .3))
    if apart(rate) > _EVEN:
        return None
    return sum(s + late - s * rate for s, late in (one, two)) / 2, rate


def _talk(segs: list[dict], length: float) -> list[tuple[float, int]]:
    """The stretches of the film, one every third of LISTEN, with the words in each."""
    last = max(0.0, min(length, segs[-1]["end"] + LISTEN) - LISTEN)
    count = Counter()
    step = LISTEN / 3
    for s in segs:
        n = len(words(s["text"]))
        for k in range(max(0, int((s["start"] - LISTEN) // step) + 1), int(s["start"] // step) + 1):
            count[k] += n
    return [(k * step, n) for k, n in sorted(count.items()) if k * step <= last] or [(0.0, 1)]


def _apart(places: list[float]) -> list[float]:
    out = []
    for a in places:
        if all(abs(a - b) >= LISTEN for b in out):
            out.append(a)
    return out


def _enough(talk: list[tuple[float, int]]) -> list[tuple[float, int]]:
    """Those where people talk: at least half as much as where they talk most, roughly."""
    much = sorted(n for _, n in talk)[int(len(talk) * .9)]
    return [(a, n) for a, n in talk if n >= much / 2] or talk


def places(segs: list[dict], t: float, length: float) -> list[float]:
    """Where to listen, best first: where people talk, from `t` outwards."""
    return _apart([a for a, _ in sorted(_enough(_talk(segs, length)), key=lambda x: abs(x[0] + LISTEN / 2 - t))])


def again(here: tuple[float, float], before: list[tuple[float, float]], span: float,
          rate: float = 1.0, pace: float | None = None, frames: float | None = None) -> tuple[float, float, bool]:
    """With a single stretch heard, and what was found in others at other times (`before`):
    (offset, rate, whether it is good for the whole film). rate: the one they had, which
    stays if there is nothing better; span: how long the lines go on; pace: what the
    stretch itself says of the speed; frames: the speed there is between the frames the
    lines are timed on and the film's (static/sync.js), which is likely and not certain.
    It is always right where it has just been heard."""
    line, late = here
    other = max(before, key=lambda x: abs(x[0] - line), default=here)
    apart = abs(other[0] - line)
    both = fit(other, here) if apart >= LISTEN else None
    # so close, a couple of seconds may also be a cut
    if both and apart < 2 * LISTEN and pace is not None and abs(pace - both[1]) > _TELLS:
        both = None
    seen = both[1] if both else usual(pace)
    if both:
        rate = both[1]
    elif frames is not None and (pace is None or abs(pace - frames) <= _TELLS):
        rate = frames
    elif pace is not None and abs(pace - rate) > _TELLS:
        rate = seen or rate
    # the frames and the voices say the same: there is nothing left to check. Except between
    # 24 and 23.976, which so little sound can't confirm
    agreed = frames is not None and seen is not None and abs(seen - frames) < .003 and not 0 < abs(frames - 1) < .003
    return line + late - line * rate, rate, agreed or (both is not None and apart >= span * .3)


def far(segs: list[dict], a: float, length: float) -> list[float]:
    """The second place: far from `a`, for a drift to be told from the subtitles being a
    bit uneven, and where they talk most. The credits don't help."""
    span = segs[-1]["end"] - segs[0]["start"]
    talk = [x for x in _enough(_talk(segs, length)) if x[0] <= segs[0]["start"] + span * .92]
    most = max((abs(p - a) for p, _ in talk), default=0)
    good = [x for x in talk if abs(x[0] - a) >= max(most * .7, LISTEN)]
    return _apart([p for p, _ in sorted(good, key=lambda x: -x[1])])
