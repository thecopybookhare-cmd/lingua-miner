"""What is said to «tu», in Catalan: «vols», «saps», «dius», «passes».

The analyser learned with the news, where nobody says «tu»: in the subtitles of a series
every «vols» was a noun (the flights), and nearly every «dius». Most of these forms are
also the plural of a noun that the same verb gives («vol», «passa», «porta»): which one it
is, the word in front says («et passes», «les passes»)."""
import re

from . import forms

_SAID_TO_YOU = re.compile(r"V.[ISC].2S")
_A_SINGULAR = re.compile(r"N..[SN]|A...[SN]")
_MASCULINE, _FEMININE = re.compile(r"N.[MCN]|A..[MCN]"), re.compile(r"N.[FCN]|A..[FCN]")

# Only a verb goes after these
_BEFORE_A_VERB = set("tu et t' no em m' me ens ho hi n' 'n li 'm 'l 't que què qui on quan si com ja mai perquè encara "
                     "també".split())
# Only a noun
_BEFORE_A_NOUN = set(
    "un una uns unes aquest aquesta aquests aquestes aquell aquella aquells aquelles quin quina quins quines molts moltes "
    "tants tantes quants quantes pocs poques cada algun alguns alguna algunes cap altres tots totes ambdós ambdues diversos "
    "diverses diferents mateixos mateixes dos dues tres quatre cinc sis set vuit nou deu vint trenta cent mil "
    "de d' del dels a al als amb per pel pels sense sobre entre segons contra fins "
    "meu meva meus meves teu teva teus teves seu seva seus seves nostre nostra nostres vostre vostra vostres bons bones mals males nous noves millors grans petits petites "
    "bonics boniques primers primeres últims últimes".split())
# «un ambient tens», «està tens»
_BEFORE_AN_ADJECTIVE = set("és està estic estàs estava estan estar estaves molt tan massa més bastant força ambient clima "
                           "moment sembla sembles".split())
# With any other word in front, the more usual of the two, by hand where the frequency of
# the words doesn't tell: «vol» is so common because it is also «he wants»
_VERB = set("vols dius saps tens vas fots fas veus creus quedes deus pots prens surts treus marxes".split())
_NOUN = set("dones converses finances veres suspens esculls designis empres col·loquis llences participis adonis millores "
            "tanques talles cries rebaixes llances violes conserves fundes jutgesses preguntes signes disculpes queixes "
            "consultes tapes disputes banyes combats sumes captures cremes reculls animes feres pintes manes reclutes vares "
            "fosses".split())
# Not «tu», but the same mistake: the clog, the beech and the scout. The last ones can
# also be a noun after «el» or «la»
_ALSO = {"soc": "ser", "faig": "fer", "feu": "fer", "ves": "anar", "fot": "fotre", "surt": "sortir", "mola": "molar",
         "sou": "ser", "escolta": "escoltar", "espera": "esperar", "cau": "caure", "creu": "creure"}
_A_NOUN_TOO = {"sou", "escolta", "espera", "cau", "creu"}
_INFINITIVE = re.compile(r"[^\W\d_](?:r|re)(?:['’-].*)?$")
_CLEARLY = 0.3             # in the zipf scale: twice as common


def verb(form: str, pos: str, before: str, after: str, common) -> tuple[str, str] | None:
    """(infinitive, category) if this word, not a verb for the analyser, is said to «tu».
    common(lemma, category): how much a word is said."""
    word, before = form.lower(), before.replace("’", "'")
    start = not re.search(r"\w", before)
    if pos in ("VERB", "AUX", "DET", "PRON") or pos == "PROPN" and form != word and not start:
        return None
    rows = forms.readings(form)
    if (base := _ALSO.get(word)) and any(lemma == base for lemma, *_ in rows):
        noun = before in _BEFORE_A_NOUN or word in _A_NOUN_TOO and before in ("el", "la", "l'", "l")
        return None if noun else (base, "VERB")
    verbs = {lemma.lower() for lemma, _, tag in rows if _SAID_TO_YOU.match(tag)}
    nouns = [(lemma, kind, tag) for lemma, kind, tag in rows if kind in ("NOUN", "ADJ")]
    if not verbs or not nouns:
        return None
    base = max(verbs, key=lambda v: common(v, "VERB"))
    if word == "vas":
        past = bool(_INFINITIVE.search(after))
        glass = before in _BEFORE_A_NOUN or before == "el" and not past
        return None if glass else (base, "AUX" if past else "VERB")
    more = common(base, "VERB") - max(common(lemma, kind) for lemma, kind, _ in nouns)
    if before in _BEFORE_A_NOUN or before in _BEFORE_AN_ADJECTIVE and any(kind == "ADJ" for _, kind, _ in nouns):
        said = False
    elif before in ("el", "la", "l'"):               # «la saps»: «la» goes with no plural
        said = more > -2 and not any(_A_SINGULAR.match(tag) for *_, tag in nouns)
    elif before in ("els", "les"):                   # «les passes» are steps, and «els passes»?
        gender = _MASCULINE if before == "els" else _FEMININE
        said = more > -2 and not any(gender.match(tag) for *_, tag in nouns)
    elif before in _BEFORE_A_VERB:
        said = more > -1
    else:
        said = word in _VERB or word not in _NOUN and more >= _CLEARLY
    return (base, "VERB") if said else None
