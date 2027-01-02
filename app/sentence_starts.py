"""The first word of a sentence, when the analyser takes it for somebody's name.

The small spaCy models learnt from news, where a capital nearly always is a name. In a
series sentences are short and half of them start with «Viens», «Oui» or «Mira»: one line
in seven in French, and one in four in Catalan. Those words counted as names, so they
were never suggested, and «viens» as another word than «venir».

What tells them apart is that a name keeps its capital in the middle of a sentence. A line
on its own doesn't say so; the names that are also words are few, and they are listed here.
"""
from . import french_bases

NAMES = {
    "fr": set("adam alex alexis alice anna anne antoine donna greg john julie julia lupin margot rob paris sphinx concha hale "
              "aimé aimée alba alban ambre ange angèle anis aurore avril barbe basile baptiste benjamin benoît bernard "
              "blaise blanche bob bruno camille capucine carole cécile céleste césar chance chantal charlemagne charlot christ "
              "christian christophe claire claude clément clémence colin colombe constance constant cyprien dahlia daisy denis "
              "désiré désirée diane didier dominique églantine élan emma étienne fabien faustine félicité félix fleur florence "
              "france françois françoise franc franck gaspard germain germaine gilles ginette grâce guy guillaume harmonie hector "
              "henri hercule honoré honorine hortense hugo hyacinthe irène iris jacques jade jasmin jean jeanne jeannette jérémie "
              "jérôme jess jules julien juliette juste justin justine kim lance laura laure laurent léa léo léon léonard leslie lila "
              "lilas lily lin lisa lise lolita louis louise luc lucas luce lucie lulu lune madeleine marc marcel marguerite marie "
              "marin marine marius marjolaine marlène marlin martial martin martine mathieu mathurin maure maurice max maxime "
              "mélodie mercedes michel michèle mignon milan modeste moïse monique myrtille narcisse nathalie nicole nicolas noé "
              "noël océane olive olivier oscar pascal pascale patrice patrick paul paula paule pauline perceval perle perrine pétronille "
              "philippe pierre pierrot prosper prudence régis reine rémi renaud rené robert robin roger roland romain roman rosalie "
              "rose roxane sabine sacha salomé sam samson serge séverin séverine simon simone sophie stella sylvain sylvestre "
              "sylvie tanguy thomas tristan urbain ursule valentin valentine valère véronique victoire victor vincent violette virginie "
              "vivien vivienne walter xavier yves zoé europe noir blanc leblanc petitjean".split()),
    "ca": set("aurèlia borja bulli carlota carolina descartes encarna fermí ginebra henry laura lluís margalida mia minerva "
              "pinyó plató regi romeu rosó creu tirant àfrica agnès alba aloma àngel àngela anna aran aurora bàrbara benet berta bet bíblia biel blanca blai blau bonaventura "
              "bruna bruno candela cari carles carme cel cèlia cesc cinta clara clàudia climent concepció concòrdia consol constança "
              "cristina daniel david diana dolors elena elisa emma enric estel estrella eugeni eulàlia fe fèlix ferran flora flor foix "
              "francesc gala gemma gerard gina glòria grau gràcia guerau guillem guiu helena hug iris irene isaac ivan ivet jana jaume "
              "jesús joan joana jordi jordina josep júlia juli julià laia lídia lleó llibert lliri llorenç lluc lluna magda magdalena mar marc "
              "marcel margarida marina marí maria mariona mart martí martina mateu maurici max mercè mercedes mila miquel mireia modest "
              "mònica montse montserrat narcís neus nil noa noel nora núria ofèlia olga oliva oliver olivera olívia ona oriol pascal pasqual "
              "patrici pau paula pep pere pilar pol pons prat puig queralt quim quima quirze ramon raquel remei rita robert roc roig roger "
              "romà rosa rosari roser rossinyol rovira rubèn sabina salvador sara sergi serra sever silvestre sílvia soler sofia sol tecla teo "
              "tomàs toni urbà valent valentí valentina verge víctor victòria violant violeta vidal xavi xavier".split()),
}
# Said on their own. The dictionaries have some of them as nouns, and spaCy, as anything
HELLOS = {
    "fr": set("oui ouais non ah oh eh hé hein bah ben bof euh ouf ouah waouh oups chut hop allô allo salut bonjour bonsoir merci "
              "pardon adieu coucou bravo voilà ok hello hey stop zut mince ciao aïe beurk youpi hourra tchin".split()),
    "ca": set("hola adéu adeu ei ai ah oh eh ui uf ep apa au bé vale bravo gràcies sisplau carai caram ostres òndia hòstia oi uix "
              "ecs xst xut ok hosti bueno joder hombre vaya buah buà esclar merci tranqui apa uau".split()),
}
# Orders that are also a noun, and that at the start are always the order. In French, of
# the first group; the others are told by their form («viens») or by what follows.
# In Catalan, also forms that the dictionary gives to another verb first: «podem», of podar
ORDERS = {
    "fr": set("écoute regarde arrête laisse donne reste demande garde appelle raconte explique lâche dégage dépêche lève tire "
              "pousse monte passe parle aide cherche oublie imagine excuse pardonne avance recule bouge réveille mange saute cache "
              "rentre retourne respire goûte touche tourne entre ramène apporte amène emmène rappelle répète termine enlève attrape "
              "accroche approche embrasse essaye essaie envoie paye paie prépare profite rassure relève relâche sauve "
              "signe surveille trouve vérifie montre pose compte ferme frappe coupe accepte annule baisse change continue concentre "
              "couche danse dégonfle écarte épargne évite fiche filme jure justifie mate note ôte pense prie quitte range "
              "remonte remue repose roule serre souffle tape téléphone tente vire visite vole".split()),
    "ca": {"mira": "mirar", "escolta": "escoltar", "espera": "esperar", "posa": "posar", "para": "parar", "deixa": "deixar",
           "parla": "parlar", "truca": "trucar", "calla": "callar", "agafa": "agafar", "dona": "donar", "porta": "portar",
           "passa": "passar", "obre": "obrir", "tanca": "tancar", "entra": "entrar", "surt": "sortir", "corre": "córrer",
           "prova": "provar", "pensa": "pensar", "perdona": "perdonar", "imagina": "imaginar", "ajuda": "ajudar", "atura": "aturar",
           "apaga": "apagar", "baixa": "baixar", "puja": "pujar", "torna": "tornar", "tira": "tirar", "toca": "tocar",
           "explica": "explicar", "pregunta": "preguntar", "treu": "treure", "beu": "beure", "menja": "menjar", "seu": "seure",
           "vine": "venir", "digues": "dir", "marxa": "marxar", "compra": "comprar", "busca": "buscar", "guarda": "guardar",
           "fixa": "fixar", "calma": "calmar", "recorda": "recordar", "respira": "respirar", "perdoni": "perdonar",
           "miri": "mirar", "esperi": "esperar", "escolti": "escoltar", "passi": "passar", "mireu": "mirar", "escolteu": "escoltar",
           "podem": "poder", "fem": "fer", "fas": "fer", "sou": "ser", "som": "ser", "vas": "anar", "ves": "anar",
           "deus": "deure", "mola": "molar"},
}
_NO_ACCENT = {"ecoute": "écouter", "ecoutez": "écouter", "ecoutes": "écouter", "voila": "voilà"}
_COMMON, _RARER = 4.5, 2.0
_SMALL = {"PRON", "DET", "ADP", "ADV", "AUX", "CCONJ", "SCONJ"}     # the words of the grammar
_ENDS = ".!?…"


def opens(before: str) -> bool:
    """Does a new sentence start after this piece? A dash or a quotation mark too: «- Viens !»."""
    return before[:1] in _ENDS or before[:1] in "-–—«\"“:"


def word(form: str, sentence: str, next_is_name: bool, again) -> tuple[str, str] | None:
    """(base, category) of a first word the analyser calls a name, or None if it may be one.

    again(): what the analyser says of it written in small letters. It is only asked when
    nothing surer settles it."""
    from . import languages, nlp
    code, low = languages.active_code(), form.lower()
    if code not in NAMES or low in NAMES[code] or form[1:] != low[1:]:
        return None
    found = _french(low, sentence, nlp._french_tables()) if code == "fr" else _catalan(low, sentence)
    if found is None:
        return None
    verbs, bases = found
    if verbs:
        return verbs[0], "AUX" if verbs[0] in ("être", "haver") else "VERB"
    if low in HELLOS[code]:
        return low, "INTJ"
    if next_is_name:                                     # «Belle Époque»
        return None
    lemma, pos = again()
    if not bases:                                        # «Moi»: the tables only have words with a dictionary entry
        return (lemma, pos) if lemma == low and pos in _SMALL and nlp._zipf_of(low, low) >= _COMMON else None
    return (lemma, pos) if pos != "PROPN" and lemma in {b for b, _ in bases} else bases[0]


def _french(low: str, sentence: str, tables) -> tuple[list[str], list[tuple[str, str]]] | None:
    from . import nlp, verbforms
    if tables is None:
        return None
    if low in _NO_ACCENT:
        return ([_NO_ACCENT[low]], []) if low != "voila" else ([], [("voilà", "INTJ")])
    if verbforms.sure(low):
        return verbforms.infinitives(low), []
    # its tables have «laisse» as a verb by itself
    real = [v for v in {tables._base(low, "verb"), *verbforms.infinitives(low)}
            if french_bases.INFINITIVE.search(v) and tables.a_verb(v)]
    real.sort(key=lambda v: -nlp._zipf_of(v, v))         # «lève»: lever, and not léver
    if real and (low in ORDERS["fr"] or low.endswith("ez")):
        return real, []
    verbs = [v for v in verbforms.misread(low, sentence, low, "PROPN")
             if v in real and nlp._zipf_of(v, v) >= nlp._zipf_of(low, low) - _RARER]     # «Grève des trains»: not of grever
    return verbs, tables.bases(low)


def _catalan(low: str, sentence: str) -> tuple[list[str], list[tuple[str, str]]]:
    from . import forms, verbforms
    bases = [(lemma.lower(), pos) for lemma, pos in forms.lookup(low) if pos != "PROPN"]
    if low in ORDERS["ca"]:
        return [ORDERS["ca"][low]], bases
    verbs = [b for b, pos in bases if pos in ("VERB", "AUX")]
    return [v for v in verbforms.misread(low, sentence, low, "PROPN") if v in verbs], bases
