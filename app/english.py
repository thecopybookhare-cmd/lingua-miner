"""English as the language the meanings are in, for whoever studies Spanish.

The translated line decides which sense is highlighted, and that means telling that «He took me
home» says "take" and «the kids» says "kid". These are the questions spanish.py answers for
Spanish, with the same names: main.py and expressions.py ask whichever is in use (tongue()).
"""
import math
import re
from functools import lru_cache

_IRREGULAR = {base: row.split() for base, row in (line.split(" = ") for line in """
be = am is are was were been being m re
have = has had having ve
do = does did done doing
go = goes went gone going gonna
say = said
get = got gotten getting gotta
make = made making
know = knew known
think = thought
take = took taken taking
see = saw seen
come = came coming
want = wanna
find = found
give = gave given giving
tell = told
feel = felt
become = became becoming
leave = left leaving
put = putting
mean = meant
keep = kept
let = letting
begin = began begun beginning
show = shown
hear = heard
run = ran running
hold = held
bring = brought
write = wrote written writing
sit = sat sitting
stand = stood
lose = lost losing
pay = paid
meet = met
lead = led
understand = understood
speak = spoke spoken
spend = spent
grow = grew grown
win = won winning
teach = taught
buy = bought
send = sent
build = built
fall = fell fallen
cut = cutting
sell = sold
break = broke broken
catch = caught
drive = drove driven driving
draw = drew drawn
choose = chose chosen choosing
wear = wore worn
beat = beaten
eat = ate eaten
drink = drank drunk
sleep = slept
fight = fought
throw = threw thrown
wake = woke woken waking
forget = forgot forgotten forgetting
steal = stole stolen
ring = rang rung
sing = sang sung
swim = swam swum swimming
fly = flew flown flies
hide = hid hidden hiding
bite = bit bitten biting
shoot = shot
hit = hitting
hurt = hurting
shut = shutting
set = setting
bet = betting
quit = quitting
split = splitting
spread = spreading
cost = costing
lie = lay lain lying
lay = laid
die = dying
tie = tying
ride = rode ridden riding
rise = rose risen rising
shake = shook shaken shaking
freeze = froze frozen freezing
tear = tore torn
swear = swore sworn
bend = bent
lend = lent
dig = dug digging
stick = stuck
strike = struck
hang = hung hanged
shine = shone shining
sink = sank sunk
smell = smelt
spill = spilt
burn = burnt
learn = learnt
dream = dreamt
spoil = spoilt
feed = fed
bleed = bled
breed = bred
deal = dealt
blow = blew blown
sew = sewn
swell = swollen
stink = stank stunk
spit = spat spitting
spin = spun spinning
slide = slid sliding
sweep = swept
weep = wept
creep = crept
kneel = knelt
light = lit
seek = sought
fit = fitting
bear = bore borne
forgive = forgave forgiven forgiving
can = could
will = ll would
may = might
shall = should
child = children
man = men
woman = women
person = people
foot = feet
tooth = teeth
mouse = mice
goose = geese
wife = wives
knife = knives
life = lives
leaf = leaves
thief = thieves
half = halves
wolf = wolves
shelf = shelves
loaf = loaves
scarf = scarves
good = better best
bad = worse worst
far = further furthest farther
him = em
them = em
not = t
""".strip().splitlines())}
_BASE: dict[str, list[str]] = {}
for _b, _row in _IRREGULAR.items():
    for _f in _row:
        _BASE.setdefault(_f, []).append(_b)
_VOWEL = "aeiou"
# These double their last consonant: «stopped», «bigger». The others that end like them don't
_DOUBLE = re.compile(r"^(?:[^aeiou]|qu)*[aeiou][bdgklmnprt]$")
_DOUBLE_TOO = set("admit begin commit control forget occur permit prefer refer regret submit upset babysit cancel travel kidnap".split())
_COMPARED = set("""big small old young tall short long high low fast slow hard soft easy early late nice happy sad angry funny pretty ugly cheap
 rich poor strong weak clean dirty heavy light dark bright hot cold warm cool dry wet thin thick fat wide narrow deep near close great
 smart clever dumb stupid crazy lazy busy lucky hungry thirsty sleepy quiet loud simple safe fair fine new large tiny sweet salty tough rough
 quick healthy wise brave kind mean rude calm sick tight loose full empty fresh few little""".split())
_ONLY_PLURAL = set("""glasses pants trousers scissors clothes news jeans shorts pajamas handcuffs cuffs thanks goods stairs sunglasses tights
 groceries earnings savings surroundings outskirts headquarters politics physics mathematics economics series species congratulations
 balls guts nuts nerves looks manners feelings fireworks underpants panties sweets leftovers belongings tweezers binoculars this is
 bus gas boss glass class dress kiss mess loss cross grass yes his its us plus minus always besides perhaps afterwards sometimes
 damages remains regards greetings customs arms briefs boxers lentils beans chills parents siblings in-laws""".split())

# They are in almost any sentence: «the» being there says nothing
TINY = {"a", "an", "the", "s", "t", "d", "ll", "m", "re", "ve"}
# Nor do these, unless the sense is one of the first, by hand: «to» doesn't say that «a» is "to"
ANYWHERE = {"be", "have", "do", "go", "get", "can", "will", "make", "may", "it", "to", "of", "in", "on", "at", "for", "with", "by",
            "from", "up", "out", "i", "you", "he", "she", "we", "they", "me", "him", "her", "us", "them", "this", "that", "what",
            "not", "no", "so", "and", "or", "if", "as", "there", "one", "some", "any", "all", "my", "your", "his", "its", "our", "their"}
ARTICLE = re.compile(r"^(?:the|an?) ")
PARTICIPLE = re.compile(r"(?!)")            # «Estoy embarazada» isn't a problem in English
HAVE: set[str] = set()
PEOPLE: set[str] = set()
# What an idiom has and the meaning of the word alone doesn't: "be hungry" for «hambre»
LIGHT = TINY | ANYWHERE | {"very", "much", "more", "someone", "something", "somebody", "am", "is", "are", "was", "were", "been", "has", "had",
                           "feel", "does", "did", "too"}


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", text.lower()))


fold = str.lower


@lru_cache(maxsize=20000)
def _forms(word: str) -> frozenset[str]:
    out = {word, *_IRREGULAR.get(word, ())}
    if len(word) < 3 or word in _BASE and word not in ("lay", "found"):
        return frozenset(out)
    more = ("er", "est") if word in _COMPARED else ()
    if word.endswith("y") and word[-2] not in _VOWEL:
        out |= {word[:-1] + end for end in ("ies", "ied", *("i" + m for m in more))} | {word + "ing"}
    elif word.endswith("e"):
        out |= {word + end for end in ("s", "d", *(m[1:] for m in more))} | {word[:-1] + "ing"}
    else:
        out |= {word + end for end in ("es" if re.search(r"(?:s|x|z|ch|sh|o)$", word) else "s", "s", "ed", "ing", *more)}
    if _DOUBLE.match(word) or word in _DOUBLE_TOO:
        out |= {word + word[-1] + end for end in ("ed", "ing", *more)}
    if word.endswith("f"):
        out.add(word[:-1] + "ves")
    return frozenset(out - _NOT_FORMS.get(word, frozenset()))


# What looks like a form of it and is another word
_NOT_FORMS = {"new": {"news"}, "see": {"seed"}, "bore": {"bored", "boring"}, "interest": {"interested", "interesting"}, "tire": {"tired", "tiring"},
              "need": {"needy"}, "off": {"offs"}, "one": {"ones", "oned", "oning"}, "mean": {"means", "meaning"}, "will": {"wills"}}


def inflected(word: str, line: set[str]) -> bool:
    """Is this dictionary word, in any of its forms, among the words of the line?"""
    return not line.isdisjoint(_forms(word.lower()))


def says(verb: str, line: set[str]) -> bool:
    return inflected(verb, line)


def longest(senses: list[str], at: int, line: str) -> int:
    """If the line says more than that sense, the one that says it all: «too much» and not «too»,
    and «put on» in "Put your coat on", but not in "Put it on the table"."""
    said = re.findall(r"[^\W\d_]+|[^\w\s]", line.lower())

    def length(en: str) -> int:
        parts = tidy(en).split()
        if len(parts) < 2 or not words(senses[at]) < words(en):
            return 0
        for i, word in enumerate(said):
            if inflected(parts[0], {word}):
                if said[i + 1:i + len(parts)] == parts[1:]:
                    return len(parts)
                apart = next((j for j in range(i + 2, min(i + 6, len(said))) if said[j] == parts[1]), 0) if len(parts) == 2 and parts[1] in _APART else 0
                if apart and all(w.isalpha() for w in said[i + 1:apart]) and (apart + 1 == len(said) or not said[apart + 1].isalpha()):
                    return 2
        return 0
    best = max(range(len(senses)), key=lambda i: (length(senses[i]), -i))
    return best if length(senses[best]) else at


_APART = {"on", "off", "up", "down", "out", "in", "away", "back", "over"}


def related(en: str, word: str) -> bool:
    """Do they start with the same five letters? "decision" and "decide"."""
    return " " not in en and len(en) >= 5 and fold(en)[:5] == fold(word)[:5]


def alike(en: str, word: str) -> bool:
    """Does the word of the line start as this one? "annoyance" and "annoying", but not "rest" and "restaurant"."""
    need = max(5, math.ceil(0.75 * len(en)))
    return word[:need] == en[:need] and need <= len(word) <= len(en) + 3


def tidy(en: str) -> str:
    """Some senses of WikDict say "to dance" and others "dance": here, always the second."""
    return re.sub(r"^to (?=[a-z]{2})", "", en)


def is_infinitive(word: str) -> bool:
    """It can't be told from a noun; only that it isn't one of these."""
    return not re.search(r"(?:ing|ed|tion|sion|ness|ment|ity)$", word)


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "en")


def singular(word: str) -> list[str]:
    """What a dictionary may have for it: "knives" → knife, "boxes" → box."""
    out = [word, *(b for b in _BASE.get(word, ()) if b in ("child", "man", "woman", "person", "foot", "tooth", "mouse", "goose") or b.endswith(("f", "fe")))]
    if word.endswith("s") and not word.endswith("ss"):
        out += [word[:-3] + "y"] if word.endswith("ies") else []
        out += [word[:-1], *([word[:-2]] if word.endswith("es") else [])]
    return out


def one(word: str) -> str:
    """The singular, if it is a word people say: "debts" → debt, but "glasses" and "news"."""
    if word in _ONLY_PLURAL or len(word) < 4:
        return word
    found = [w for w in singular(word)[1:] if len(w) > 2]
    best = max(found, key=_zipf, default=word)
    return best if _zipf(best) >= max(2.5, _zipf(word) - 1.2) else word


def infinitives(form: str) -> list[str]:
    """The verbs it could be a form of, whether they exist or not: whoever asks knows which do."""
    word = form.lower()
    out = [b for b in _BASE.get(word, ()) if b not in ("good", "bad", "far", "not", "him", "them", "child", "man", "woman", "person")] + [word]
    for end in ("ies", "ied", "es", "ed", "ing", "s", "d"):
        if word.endswith(end) and len(stem := word[:-len(end)]) > 1:
            out += [stem + "y"] if end in ("ies", "ied") else [stem, stem + "e", *([stem[:-1]] if stem[-1:] == stem[-2:-1] else [])]
    return [v for v in dict.fromkeys(out) if v == word or word in _forms(v)]


def _verb(word: str) -> str:
    """"realized" → realize, "left" → leave."""
    if word in _BASE and (known := [b for b in infinitives(word) if b != word]):
        return known[0]
    found = [v for v in infinitives(word) if v != word and _zipf(v) >= 2.5]
    return max(found, key=_zipf) if found and re.search(r"(?:s|ed|ing)$", word) and not word.endswith("ss") else word


_LEAD = re.compile(r"^(?:(?:i|you|he|she|it|we|they|there)(?:['’](?:m|re|s|ve|d|ll))?|let['’]s|to|don['’]t)\s+", re.I)
_TAIL = re.compile(r"\s+(?:it|him|her|them|me|you|that|this)$")


def entry(text: str, verb: bool, noun: bool = False) -> str:
    """What the translator says of a word alone, as a dictionary has it: "He's back." → be back,
    "You dare." → dare, "Finish it." → finish, "The children" → child."""
    text = text.strip(" .!?,;:\"“”").replace("’", "'")
    if not verb:
        text = ARTICLE.sub("", text[:1].lower() + text[1:])
        return one(text) if noun and " " not in text else text
    lead = _LEAD.match(text)
    being = bool(lead and re.search(r"'(?:m|re|s)\s", lead.group().lower()) and not lead.group().lower().startswith("let"))
    rest = _TAIL.sub("", text[lead.end():] if lead else text).lower()
    first, *more = rest.split(" ") or [""]
    if being and not first.endswith("ing"):
        return "be " + rest
    return " ".join([_verb(first), *more])
