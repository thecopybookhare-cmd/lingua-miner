"""The small words, by their form, into Spanish.

Pronouns, articles and particles are in every line, and looked up by their base they all
meant the same: «mich», «mir» and «ich» said «yo», and «vosaltres», «tú». On their own the
translator takes them for anything («teus»: yew trees; «seu»: a venue; «ens»: an entity).
The German ones with da- («daran», «davor») had the meaning of a place: «al lado».

Up to four lists for each language, with the format of basics.py, "word = Spanish, Spanish":
- "grammar": only if the analyser says it is a pronoun, an article, a preposition…
- "pron": the same, when it is a pronoun and that changes it («le»: el, lo).
- "any": whatever it says.
- "alone": said between two pauses, where it is no longer the verb it looks like: «Va.»,
  «Tiens,», «Komm!».
All by hand. The line still decides which of them, and the dictionary goes after.
"""
import re

from . import spanish_words

TEXTS = {
    ("ca", "pron"): """
el = lo, le
la = la
els = los, les
les = las
en = de eso, de ahí
ne = de eso
un = uno
una = una
""",
    ("ca", "grammar"): """
jo = yo
mi = mí
em = me
me = me
tu = tú
et = te
te = te
ell = él
ella = ella
ells = ellos
elles = ellas
vostè = usted
vostès = ustedes
nosaltres = nosotros
vosaltres = vosotros, ustedes
ens = nos
nos = nos
us = os
vos = os
es = se
se = se
li = le
el = el
la = la
els = los
les = las
los = los, les
ho = lo
hi = ahí, allí
un = un
una = una
uns = unos
unes = unas
meu = mi, mío
meva = mi, mía
meus = mis, míos
meves = mis, mías
teu = tu, tuyo
teva = tu, tuya
teus = tuyos, tus
teves = tuyas, tus
seu = su, suyo
seva = su, suya
seus = sus, suyos
seves = sus, suyas
nostre = nuestro
nostra = nuestra
nostres = nuestros
vostre = vuestro
vostra = vuestra
vostres = vuestros
aquest = este
aquesta = esta
aquests = estos
aquestes = estas
aquell = aquel, ese
aquella = aquella, esa
aquells = aquellos, esos
aquelles = aquellas, esas
al = al
als = a los
del = del
dels = de los
pel = por el
pels = por los
si = si
lo = el
""",
    ("ca", "any"): """
l' = el, la, lo
m' = me
t' = te
s' = se
n' = de eso
d' = de
'm = me
't = te
's = se
'ns = nos
'us = os
'l = lo
'ls = los, les
'n = de eso
-me = me
-te = te
-se = se
-li = le
-ho = lo
-hi = ahí, allí
""",
    ("ca", "alone"): """
va = venga, vamos, va
vinga = venga, vamos
anem = vamos
val = vale
vale = vale
home = hombre, hombre claro
dona = mujer
mira = mira
escolta = oye, escucha
escolti = oiga, perdone
perdona = perdona, perdón
perdoni = perdone
digues = dime
digui = dígame, diga
tio = tío
tia = tía
calla = calla, anda ya
""",
    ("de", "pron"): """
das = eso, esto
die = esa, esos, la, los
der = ese, él
den = ese, lo
dem = ese, le
denen = ellos, los que
deren = cuyo, de ella
dessen = cuyo, de él
ihr = vosotros, ella, le
eure = vuestro
""",
    ("de", "grammar"): """
mich = me, mí
mir = me, a mí
dich = te, ti
dir = te, ti
ihn = lo, él
ihm = le, él
ihnen = les, ellos, usted
uns = nos, nosotros
euch = os, ustedes, vosotros
sie = ella, ellos, usted, la, los
es = lo, eso
man = se, uno
eure = vuestra, vuestro, su
euer = vuestro, su
euren = vuestro, su
eurem = vuestro, su
eurer = vuestra, su
seine = su, sus
seinen = su, sus
seinem = su
seiner = su, suyo
seines = su
ihre = su, sus
ihren = su, sus
ihrem = su
ihrer = su
das = el, lo
den = el, los
dem = el
die = la, los, las
der = el, la
am = en el, al
im = en el
ins = al, en el
zum = al, para el
zur = a la, al
vom = del
beim = en el, al
alle = todos
dieser = este
dieses = este, esto
ihr = su, vuestro
""",
    ("de", "any"): """
daran = en eso, en ello, de eso
darauf = en eso, a eso, encima
daraus = de eso, de ello
dabei = en eso, con eso, a la vez
dadurch = por eso, así, con eso
dafür = para eso, por eso, a favor
dagegen = contra eso, en contra, en cambio
dahinter = detrás, detrás de eso
damit = con eso, para que
danach = después
daneben = al lado
darin = en eso, dentro
darüber = de eso, sobre eso, encima
darum = por eso, de eso
darunter = debajo, entre ellos
davon = de eso, de ello
davor = de eso, antes, delante
dazu = a eso, para eso, además
woran = en qué, de qué
worauf = a qué, en qué
woraus = de qué
wofür = para qué, por qué
womit = con qué
worüber = de qué, sobre qué
worum = de qué
wovon = de qué
wovor = de qué
wozu = para qué
doch = sí, pero, que sí
denn = pues, entonces, porque
eh = de todos modos, eh
ey = oye, eh
ähm = eh, em
äh = eh
hm = mm, eh
ach = ay, ah
ah = ah
oh = oh, ay
boah = hala, guau
nee = no
nö = no
ne = ¿no?, una, no
""",
    ("de", "alone"): """
komm = venga, vamos, ven
los = vamos, venga
bleib = quédate, quieto
warte = espera
moment = un momento, espera
bitte = por favor, de nada, toma
genau = exacto, eso es
stimmt = es verdad, cierto
klar = claro
echt = ¿en serio?, ¿de verdad?
mensch = hombre, jo
mann = tío, hombre
alter = tío, colega
schön = qué bien, qué bonito
gut = bien, bueno
entschuldigung = perdón, disculpa
verzeihung = perdón
verstanden = entendido
richtig = exacto, correcto
hör = oye, escucha
schau = mira
guck = mira
sag = dime, oye
ruhe = silencio
quatsch = tonterías, qué va
""",
    ("en", "pron"): """
her = la, ella, le
his = suyo
""",
    ("en", "grammar"): """
you = tú, usted, ustedes, te, le
me = me, mí
him = lo, le, él
her = su
us = nos, nosotros
them = los, les, ellos
his = su
hers = suyo
its = su
mine = mío
yours = tuyo, suyo
ours = nuestro
theirs = suyo
they = ellos, ellas
she = ella
it = lo, eso, ello
myself = yo mismo, me
yourself = tú mismo, te
himself = él mismo, se
herself = ella misma, se
itself = sí mismo, se
ourselves = nosotros mismos, nos
themselves = ellos mismos, se
who = quién, que, quien
whom = quién, a quien
whose = de quién, cuyo
up = arriba, levantado, hacia arriba
out = fuera, hacia fuera
off = fuera, apagado
down = abajo, hacia abajo
""",
    ("en", "any"): """
'm = ser, estar
've = haber
gonna = ir a
wanna = querer
gotta = tener que
'cause = porque
cuz = porque
y'all = ustedes, vosotros
ain't = no ser, no estar, no tener
""",
    ("en", "alone"): """
well = bueno, pues
look = mira
listen = oye, escucha
right = vale, claro, ¿verdad?
man = tío, hombre
boy = vaya, madre mía
dude = tío
fine = vale, está bien
okay = vale
sure = claro, vale
see = ¿ves?
say = oye
shoot = adelante, vaya
come = ven, vamos
please = por favor
""",
    ("fr", "pron"): """
il = él
ils = ellos
le = lo, el
la = la
les = los, las
en = de eso, de ahí
un = uno
ce = eso, lo
tout = todo
leur = les, su
""",
    ("fr", "grammar"): """
je = yo
me = me
tu = tú
te = te
lui = él, le
elle = ella
eux = ellos
elles = ellas
leur = su, les
leurs = sus
nous = nosotros, nos
vous = vosotros, usted, os, ustedes, le
se = se
le = el
la = la
les = los, las
y = ahí, allí
ça = eso, esto
ce = este, ese
cet = este, ese
cette = esta, esa
ces = estos, estas, esos
celui = el, aquel
celle = la, aquella
ceux = los, aquellos
celles = las, aquellas
mon = mi
ma = mi
mes = mis
ton = tu
ta = tu
tes = tus
son = su
sa = su
ses = sus
notre = nuestro
votre = vuestro, su
vos = vuestros, sus
nos = nuestros
au = al
aux = a los
du = del
des = unos, de los
un = un
une = una
dont = del que, cuyo
quelque = algún, alguna
quelques = algunos, unos
quoi = qué
on = se, uno, nosotros
puis = luego, después
entre = entre
cela = eso, esto
""",
    ("fr", "any"): """
j' = yo
m' = me
t' = te
s' = se
l' = lo, la, el
c' = eso, esto
d' = de
n' = no
qu' = que, qué
toi = tú, ti, te
moi = yo, mí, me
parce = porque
ah = ah
oh = oh, ay
hein = ¿eh?, ¿no?
ca = eso, esto
cela = eso, esto
bah = bueno, pues
""",
    ("fr", "alone"): """
allez = venga, vamos
tiens = mira, toma, vaya
tenez = tome, mire
voyons = a ver, vamos
dis = oye, dime
dites = oiga, díganme
attends = espera
attendez = espere, esperen
écoute = oye, escucha
écoutez = oiga, escuche
regarde = mira
bon = bueno
enfin = por fin, en fin
putain = joder
mince = vaya, jolín
quoi = qué, ¿no?
bref = en fin, resumiendo
d'accord = vale, de acuerdo
pardon = perdón
arrête = para, basta
arrêtez = pare, basta
""",
}


def _read(text: str) -> dict[str, list[str]]:
    return {word: es.split(", ") for word, es in (line.split(" = ") for line in text.strip().splitlines())}


_LISTS = {key: _read(text) for key, text in TEXTS.items()} | {("es", kind): _read(text) for kind, text in spanish_words.SMALL.items()}
# The small words of the grammar; X and SYM are how it calls the ones it can't place
_SMALL = {"ADP", "DET", "PRON", "CCONJ", "SCONJ", "PART", "X", "SYM"}
_AFTER_THAT = (r"(?:ich|du|er|sie|es|wir|ihr|man|mich|dich|sich|uns|euch|mir|dir|ihm|ihn|ihnen|da|hier|dort|nicht|nie|immer|so|auch|"
               r"jetzt|gerade|schon|noch|in|im|auf|mit|an|am|bei|zu|von|für|aus|nach|vor)\b")
_RELATIVE = {"der", "die", "das", "den", "dem"}


def _by_itself(word: str, sentence: str) -> bool:
    return bool(re.search(rf"(?:^|[.!?…,;:—–«»“”\"(]|(?:^|\s)-)\s*{re.escape(word)}\s*(?:$|[.!?…,;:—–«»“”\")])", sentence, re.I))


# «Hem de conviure», «I have to go»: what it means isn't «tener» or «haber»
_MUST = {
    "ca": (re.compile(r"h(?:e|as|a|em|eu|an|avi(?:a|es|en)|avíe[mu]|aur(?:é|às|à|em|eu|an|i(?:a|es|en)|íe[mu])|ag(?:i|is|in)"
                      r"|[aà]gi[mu]|agué(?:s|ssi[mu])|aguessi[ns]|aver|avent)"), r"\s+d(?:e\s+|')(?:no\s+)?\w+re?(?:['-]\w+)*(?![\w'])"),
    "en": (re.compile("have|has|had|having"), r"\s+to\s+\w"),
}
_GOT = r"(?:\b(?:have|has|had)|'(?:ve|s|d))\s+got\s+"


# In Spanish, what comes after changes the verb: «hace dos años», «lleva tres días aquí», «tiene veinte años»
_LONG = r"(?:tiempo|rato|siglos?|años?|mes(?:es)?|semanas?|días?|horas?|minutos?|segundos?|noches?|décadas?|(?:la|una|toda)\s+vida|toda\s+la\s+(?:vida|noche|tarde|mañana)|todo\s+el\s+día)\b"
_COUNT = r"\s+(?:(?:ya|casi|unos|unas|más|menos|como|de|apenas|sólo|solo|mucho|muchos|muchas|poco|pocos|pocas|un|una|varios|varias|bastante|tanto|demasiado|algún|algo|par|\w+)\s+){0,3}"
_ES = (
    (re.compile(r"hace|hacía|hará"), re.compile(rf"{_COUNT}{_LONG}[^.,;?!]*\bque\b|\s+(?:mucho|poco|nada|tiempo)\s+que\b", re.I), ["for", "since", "ago"]),
    (re.compile(r"hace|hacía|hará"), re.compile(rf"{_COUNT}{_LONG}|\s+(?:mucho|poco|nada)\b(?!\s+(?:frío|calor|viento|sol|ruido|daño|caso))", re.I), ["ago", "for"]),
    (re.compile(r"llev(?:o|as|a|amos|áis|an|aba|abas|ábamos|aban|aría|ará|e|es|en)"), re.compile(rf"{_COUNT}{_LONG}", re.I), ["have been", "have been for", "have spent"]),
    (re.compile(r"ten(?:go|emos|éis|ía|ías|íamos|ían|drá|drás|dría|ga|gas|er)|tien(?:e|es|en)|tuve|tuvo|cumpl(?:o|e|es|en|ió|í)"),
     re.compile(r"\s+(?:\w+\s+){1,4}?(?:años|añitos|meses)\b(?!\s+(?:de|para|en|sin|con|por|que|trabaj|viv))", re.I), ["be", "turn"]),
)
# «¿Me dejas tu coche?», «¿me dejas entrar?»; «ponte el abrigo», «te pones muy pesado»
_LEAVE = (
    (re.compile(r"\b(?:me|nos)\s+dej\w+\s+(?:tu|tus|su|sus|vuestro|vuestra)\b", re.I), ["lend", "leave"]),
    (re.compile(r"\bd[eé]j\w*\s+(?:que\b|(?:\w+\s+)?\w+[aeií]r(?:me|te|se|nos|os|l[aeo]s?){0,2}\b)", re.I), ["let"]),
)
_ONESELF = r"(?:\b(?:me|te|se|nos|os)\s+p[ou]\w+|\bp[oó]\w+(?:me|te|se|nos|os)\b)"
_PUT = (
    (re.compile(r"\bp[oó]n(?:ga)?(?:me|nos)\s+(?:un|una|dos|tres|cuatro|otro|otra|medio|media)\b", re.I), ["give", "get"]),       # in a bar
    (re.compile(r"\b(?:qué|aquí|ahí|allí|lo que)\s+pone\b|\bpone\s+que\b", re.I), ["say", "put"]),             # on a sign
    (re.compile(rf"\b(?:qué|nada que)\s+{_ONESELF}", re.I), ["put on", "wear"]),
    (re.compile(rf"{_ONESELF}\s+(?:otra vez\s+)?(?:el|la|los|las|un|una|unos|unas|tu|mi|su|tus|mis|sus)\s+(?!sol\b)", re.I), ["put on", "wear"]),
    (re.compile(rf"{_ONESELF}\s+(?:(?:muy|tan|más|un poco|bastante|demasiado|todo|toda|así de|siempre)\s+)*(?:nervios|trist|content|roj|enferm|mal[oa]|buen[oa]|seri|celos|furios|"
                r"pesad|loc[oa]|histéric|cómod|guap|insoportable|violent|tens|colorad|blanc|pálid|viol|bord|chul|feliz|fe[oa]\b|así)", re.I), ["get", "go"]),
)
_MANAGE = re.compile(r"(?:\b(?:me|te|se|nos|os)\s+las\s+(?:arregl|apañ)|(?:arregl|apañ)\w+(?:me|te|se|nos|os)las\b)", re.I)
_HAVE = {"he", "has", "ha", "hemos", "habéis", "han"}
_HAD = {"había", "habías", "habíamos", "habíais", "habían", "hubiera", "hubieras", "hubieran", "hubiéramos", "hubiese", "hubo", "habrá", "habría", "haya", "hayas",
        "hayan", "hayamos", "habré", "habrás", "habrán", "habrías", "habrían", "haber"}
_DONE = r"(?:\s+(?:me|te|se|nos|os|l[aeo]s?|ya|no|siempre|nunca|todavía|sido))*\s+\w*(?:[aií]d[oa]s?|hecho|dicho|visto|puesto|escrito|abierto|roto|muerto|vuelto|cubierto|suelto)\b"
_THERE = {"hay": ["there is", "there are", "is there", "are there"], "hubo": ["there was", "there were"], "había": ["there was", "there were", "had"],
          "habían": ["there were", "had"], "habrá": ["there will be", "will have"], "habría": ["there would be", "would have"], "haya": ["there is", "there are", "have"],
          "hubiera": ["there was", "there were", "had"], "haber": ["there to be", "be", "have"]}


def _in_spanish(word: str, sentence: str) -> list[str]:
    """What a verb means for what follows it: «hace dos años», "ago"; «hay», "there is"; «ha ido», "have"."""
    here = re.search(rf"\b{re.escape(word)}\b", sentence, re.I)
    if not here:
        return _THERE.get(word, [])
    if word in _HAVE:
        return ["have to", "must"] if re.match(r"\s+de\s+\w+[aei]r", sentence[here.end():], re.I) else ["have"]
    if word in _HAD and re.match(_DONE, sentence[here.end():], re.I):
        return {"habrá": ["will have", "must have"], "habré": ["will have"], "habrás": ["will have", "must have"], "habrán": ["will have", "must have"],
                "habría": ["would have"], "habrías": ["would have"], "habrían": ["would have"], "haya": ["have"], "hayas": ["have"], "hayan": ["have"], "hayamos": ["have"],
                "haber": ["have", "having"]}.get(word, ["had", "would have"])
    if word in _THERE:
        return _THERE[word]
    if re.match(r"(?:dej|déj)", word) and (found := next((found for after, found in _LEAVE if after.search(sentence, max(0, here.start() - 9))), [])):
        return found
    if re.match(r"p[oóuú][ns]|p[oó]ng", word) and (found := next((found for after, found in _PUT if after.search(sentence, max(0, here.start() - 9))), [])):
        return found
    if re.match(r"arregl|apañ", word):
        return ["manage", "get by"] if _MANAGE.search(sentence) else []
    return next((found for form, after, found in _ES if form.fullmatch(word) and after.match(sentence, here.end())), [])


def _must(code: str, word: str, sentence: str) -> list[str]:
    said = sentence.replace("’", "'")
    if code == "es":
        return _in_spanish(word, said)
    if code == "en" and word == "got" and (have := re.search(_GOT + r"(to|an?|the|some|any|no|my|your|his|her|our|their|two|three)\b", said, re.I)):
        return ["tener que", "deber"] if have[1].lower() == "to" else ["tener"]
    forms, after = _MUST.get(code, (None, ""))
    if forms and forms.fullmatch(word) and re.search(rf"\b{word}{after}", said, re.I):
        return ["tener que", "haber de" if code == "ca" else "deber"]
    return []


def senses(code: str, form: str, pos: str, sentence: str = "") -> list[str]:
    """What the word means in that form, the most usual first; [] if it isn't one of these."""
    word = form.strip().lower().replace("’", "'")
    if found := _must(code, word, sentence):
        return found
    if code == "es" and word == "consigo" and pos in ("VERB", "AUX"):
        return []                            # «no consigo dormir»
    if (found := _LISTS.get((code, "alone"), {}).get(word)) and sentence and _by_itself(form.strip(), sentence):
        return found
    if code == "fr" and pos == "NOUN" and word in ("ton", "son") and not re.search(rf"\b(?:l|d'un|un|du|de|ce|au|quel|m[êe]me|bon|le)\s+{word}\b", sentence, re.I):
        pos = "DET"                          # «Regarde, ton copain»: it took it for a tone of voice
    if code == "ca" and word == "en" and re.search(r"\b(?:no|que|se|us|te|me|jo|tu|ja)\s+en\b", sentence, re.I):
        pos = "PRON"                         # «No en vull»: it took it for the preposition
    kinds = ("pron", "grammar") if pos == "PRON" else ("grammar",) if pos in _SMALL else ()
    if found := next((x for kind in kinds if (x := _LISTS.get((code, kind), {}).get(word))), None):
        # «der Mann, der kam», «das Haus, in dem…»
        after = "" if pos == "PRON" else rf"\s+{_AFTER_THAT}"          # «der Mann, der da steht», but «Hans, der Bäcker»
        if code == "de" and word in _RELATIVE and re.search(rf",\s*(?:\w+\s+)?{word}\b{after}", sentence, re.I):
            return ["que", *found]
        return found
    return _LISTS.get((code, "any"), {}).get(word, [])
