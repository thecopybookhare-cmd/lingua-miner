"""The forms of a French verb, made by rule.

There is no list of forms of French to download that a user would need for just this, and
the rules fit in a page: the verbs in -er with their changes of spelling, the ones like
finir, and the families below, from which every tense comes out. A verb that is in none
of them gets no table: better none than a made-up one.
"""
import re
from functools import lru_cache

# family: prefixes ("·" is the verb itself) = present (je, nous, ils; or the six) | future
# (without it, the infinitive) | participle | simple past
_FAMILIES = """
avoir: · = ai as a avons avez ont | aur | eu | eu
être: · = suis es est sommes êtes sont | ser | été | fu
aller: · = vais vas va allons allez vont | ir | allé | alla
faire: · re dé satis contre par = fais fais fait faisons faites font | fer | fait | fi
dire: · re = dis dis dit disons dites disent | | dit | di
dire: inter contre pré mé dé = dis disons disent | | dit | di
maudire: · = maudis maudissons maudissent | | maudit | maudi
lire: · é re réé = lis lisons lisent | | lu | lu
crire: é réé ré dé ins réins pres sous trans retrans circons pros = cris crivons crivent | | crit | crivi
rire: · sou = ris rions rient | | ri | ri
suivre: · pour en = suis suivons suivent | | suivi | suivi
vivre: · sur re = vis vivons vivent | | vécu | vécu
boire: · = bois buvons boivent | | bu | bu
croire: · = crois croyons croient | | cru | cru
croître: · = croîs croîs croît croissons croissez croissent | | crû | crû
croître: ac dé = crois crois croît croissons croissez croissent | | cru | cru
connaître: · re mé = connais connais connaît connaissons connaissez connaissent | | connu | connu
paraître: · ap dis com re réap trans = parais parais paraît paraissons paraissez paraissent | | paru | paru
naître: · = nais nais naît naissons naissez naissent | | né | naqui
plaire: · dé com = plais plais plaît plaisons plaisez plaisent | | plu | plu
taire: · = tais taisons taisent | | tu | tu
duire: con recon pro repro copro surpro tra ré sé intro réintro dé in en écon = duis duisons duisent | | duit | duisi
cuire: · re = cuis cuisons cuisent | | cuit | cuisi
truire: cons recons décons ins autodé dé = truis truisons truisent | | truit | truisi
nuire: · = nuis nuisons nuisent | | nui | nuisi
luire: · re = luis luisons luisent | | lui | luisi
aindre: cr pl contr = ains aignons aignent | | aint | aigni
eindre: p rep dép t dét ét att c g enfr f restr astr empr = eins eignons eignent | | eint | eigni
oindre: j rej adj enj conj disj = oins oignons oignent | | oint | oigni
vaincre: · con = vaincs vainquons vainquent | | vaincu | vainqui
résoudre: · = résous résolvons résolvent | | résolu | résolu
soudre: ab dis = sous solvons solvent | | sous |
coudre: · dé re = couds cousons cousent | | cousu | cousi
moudre: · = mouds moulons moulent | | moulu | moulu
clure: con ex = clus cluons cluent | | clu | clu
clure: in oc = clus cluons cluent | | clus | clu
traire: · dis ex sous abs = trais trayons traient | | trait |
suffire: · = suffis suffisons suffisent | | suffi | suffi
foutre: · re = fous foutons foutent | | foutu |
rompre: · cor inter = romps rompons rompent | | rompu | rompi
battre: · a ra com dé é re = bats battons battent | | battu | batti
mettre: · per pro re ad com sou trans é dé o compro retrans entre = mets mettons mettent | | mis | mi
prendre: · com ap re sur entre mé é dé désap = prends prenons prennent | | pris | pri
venir: · re de rede sou ressou par inter pro sur con sub contre pré circon discon = viens venons viennent | viendr | venu | vin
tenir: · re ob main appar con sou dé entre abs = tiens tenons tiennent | tiendr | tenu | tin
partir: · re dé = pars partons partent | | parti | parti
sortir: · res = sors sortons sortent | | sorti | sorti
sentir: · res con pres = sens sentons sentent | | senti | senti
mentir: · dé = mens mentons mentent | | menti | menti
repentir: · = repens repentons repentent | | repenti | repenti
dormir: · en ren = dors dormons dorment | | dormi | dormi
servir: · des res = sers servons servent | | servi | servi
ouvrir: · r entr = ouvre ouvrons ouvrent | | ouvert | ouvri
couvrir: · dé re redé = couvre couvrons couvrent | | couvert | couvri
ffrir: o sou = ffre ffrons ffrent | | ffert | ffri
cueillir: · ac re = cueille cueillons cueillent | cueiller | cueilli | cueilli
saillir: as tres = saille saillons saillent | | sailli | sailli
défaillir: · = défaille défaillons défaillent | | défailli | défailli
courir: · par se re ac con dis en = cours courons courent | courr | couru | couru
mourir: · = meurs mourons meurent | mourr | mort | mouru
quérir: ac con re en recon = quiers quérons quièrent | querr | quis | qui
fuir: · en = fuis fuyons fuient | | fui | fui
bouillir: · = bous bouillons bouillent | | bouilli | bouilli
vêtir: · re dé = vêts vêtons vêtent | | vêtu | vêti
haïr: · = hais haïssons haïssent | | haï | haï
savoir: · = sais savons savent | saur | su | su
pouvoir: · = peux pouvons peuvent | pourr | pu | pu
vouloir: · = veux voulons veulent | voudr | voulu | voulu
devoir: · = dois devons doivent | devr | dû | du
voir: · re entre = vois voyons voient | verr | vu | vi
prévoir: · = prévois prévoyons prévoient | prévoir | prévu | prévi
pourvoir: · dé = pourvois pourvoyons pourvoient | pourvoir | pourvu | pourvu
cevoir: re dé aper con per = çois cevons çoivent | cevr | çu | çu
valoir: · équi pré = vaux valons valent | vaudr | valu | valu
mouvoir: · = meus mouvons meuvent | mouvr | mû | mu
mouvoir: é pro = meus mouvons meuvent | mouvr | mu | mu
asseoir: · r = assieds asseyons asseyent | assiér | assis | assi
"""
# These go like vendre: the stem, and -s, -, -ons
_LIKE_VENDRE = set("""vendre revendre rendre perdre attendre entendre descendre redescendre pendre dépendre suspendre tendre étendre
prétendre détendre sous-entendre défendre fendre pourfendre répondre correspondre fondre confondre refondre pondre tondre mordre démordre
tordre retordre distordre répandre épandre condescendre retendre morfondre""".split())
# And these like finir. Any other in -ir may not even be a verb: «plaisir»
_LIKE_FINIR = set("""abolir aboutir abrutir accomplir accroupir adoucir affaiblir affranchir agir agrandir aguerrir ahurir aigrir alanguir alourdir
amaigrir amincir amoindrir amollir amortir anéantir aplatir appauvrir appesantir applaudir approfondir arrondir assagir assainir
asservir assombrir assortir assoupir assouplir assourdir assouvir assujettir atterrir attendrir attiédir avachir avertir avilir bannir bâtir
bénir blanchir blêmir blondir bondir brandir brunir chérir choisir compatir convertir crépir croupir définir déglutir
dégarnir dégourdir déguerpir démolir démunir dépérir désemplir désobéir dessaisir divertir durcir ébahir éblouir éclaircir élargir embellir
emboutir emplir endolorir endurcir enfouir engloutir engourdir enhardir enlaidir ennoblir enorgueillir enrichir ensevelir envahir
épaissir épanouir équarrir estourbir établir étourdir évanouir faiblir faillir farcir finir fléchir flétrir fleurir forcir
fournir fraîchir franchir frémir garantir garnir gémir grandir grossir guérir hennir honnir impartir infléchir intervertir investir jaillir
jaunir jouir languir lotir maigrir meurtrir mincir moisir mollir mugir munir mûrir noircir nourrir obéir obscurcir ourdir pâlir
périr pervertir pétrir polir pourrir punir raccourcir radoucir rafraîchir ragaillardir raidir rajeunir ralentir ramollir ravir réagir
rebâtir rebondir refroidir réfléchir régir réinvestir rejaillir réjouir remplir renchérir répartir resplendir ressaisir resurgir rétablir
retentir rétrécir réunir réussir reverdir rosir rôtir rougir roussir rugir saisir salir sévir surenchérir surgir subir subvertir
ternir tiédir trahir unir verdir vernir vieillir vomir vrombir""".split())
# «j'achète», and not «j'achette»
_WITH_GRAVE = set("""acheter racheter geler dégeler congeler surgeler décongeler regeler peler modeler remodeler marteler démanteler écarteler
ciseler celer déceler receler harceler crocheter fureter haleter fileter corseter""".split())
_SUBJUNCTIVE = {"être": ("soi", "soy"), "avoir": ("ai", "ay"), "aller": ("aill", "all"), "pouvoir": ("puiss", "puiss"), "savoir": ("sach", "sach"),
                "vouloir": ("veuill", "voul"), "valoir": ("vaill", "val"), "équivaloir": ("équivaill", "équival")}
_ORDERS = {"être": "sois soyons soyez", "avoir": "aie ayons ayez", "savoir": "sache sachons sachez", "vouloir": "veuille veuillons veuillez"}
_GERUND = {"être": "étant", "avoir": "ayant", "savoir": "sachant"}
# The ones that look like one: «c'est cher»
_NO_VERB = set("cher amer hier inter roger olivier super hyper peter arreter".split())
# Only said of «il»: present, imperfect, future, subjunctive, participle, simple past
_ONLY_IL = {"falloir": "faut fallait faudra faille fallu fallut", "pleuvoir": "pleut pleuvait pleuvra pleuve plu plut"}
_WEATHER = {"neiger", "grêler", "bruiner", "venter"}
# The past with être: «je suis venu»
ETRE = set("""aller venir revenir devenir redevenir parvenir intervenir survenir provenir arriver partir repartir entrer rester tomber retomber
mourir décéder naître éclore advenir""".split())
# and the ones that take it or avoir, depending on whether there is an object: «j'ai sorti le chien»
BOTH = set("monter descendre sortir rentrer retourner passer remonter redescendre ressortir repasser".split())
_ENDS = {"future": "ai as a ons ez ont", "imperfect": "ais ais ait ions iez aient", "subjunctive": "e es e ions iez ent", "a": "ai as a âmes âtes èrent"}
_ASPIRATED = set("""haïr hurler heurter hausser hanter haleter harceler handicaper hacher hisser hocher hasarder huer harponner hâter happer
hâler haler héler hérisser honnir houspiller humer hennir haranguer harasser hacker hiérarchiser harnacher""".split())


def _families() -> dict:
    out = {}
    for row in _FAMILIES.strip().splitlines():
        head, parts = row.split(" = ")
        base, prefixes = head.split(": ")
        for p in prefixes.split():
            p = "" if p == "·" else p
            present, future, participle, past = (x.split() for x in parts.split("|"))
            out[p + base] = ([p + x for x in present], *(p + x[0] if x else "" for x in (future, participle, past)))
    return out


_KNOWN = _families()


def _six(present: list[str]) -> list[str]:
    """je, nous, ils → the six."""
    if len(present) == 6:
        return present
    je, nous, ils = present
    if je.endswith("e"):
        tu, il = je + "s", je
    else:
        bare = re.sub("[sx]$", "", je)
        tu, il = je, bare if bare[-1] in "dtc" else bare + "t"
    return [je, tu, il, nous, nous.removesuffix("ons") + "ez", ils]


def _past(stem: str) -> list[str]:
    if not stem:
        return [""] * 6
    if stem.endswith("a"):                                   # parla, mangea, commença
        return _add(stem[:-1], _ENDS["a"])
    hat = re.sub(r"[iu](?=n?$)", lambda m: {"i": "î", "u": "û"}[m[0]], stem)
    return [stem + "s", stem + "s", stem + "t", hat + "mes", hat + "tes", stem + "rent"]


def _add(stem: str, ends: str) -> list[str]:
    return [stem + e for e in ends.split()]


def _er(verb: str) -> dict:
    """The verbs in -er, with what the spelling makes them change."""
    stem = verb[:-2]

    def before(end: str) -> str:
        if end[0] in "aâo":
            return stem[:-1] + "ç" if stem.endswith("c") else stem + "e" if stem.endswith("g") else stem
        return stem

    mute = stem                                              # before an «e» that isn't heard: «je lève»
    if re.search("[aou]y$", stem):
        mute = stem[:-1] + "i"
    elif re.search("e[lt]$", stem) and verb not in _WITH_GRAVE and not stem.endswith(("eel", "eet")):
        mute = stem + stem[-1]
    elif re.search("(?<!e)e(?:[bcdfgklmnprstvz]|vr)$", stem):
        mute = re.sub("e([^e]+)$", r"è\1", stem)
    closed = re.sub(r"é((?:[bcdfgjklmnprstvxz]|[bcdfgptv][lr]|ch|gn|gu|qu))$", r"è\1", stem)
    present = closed if closed != stem else mute
    future = {"envoyer": "enverr", "renvoyer": "renverr"}.get(verb, mute + "er")
    return {"present": [present + "e", present + "es", present + "e", before("ons") + "ons", stem + "ez", present + "ent"],
            "imperfect": [before(e) + e for e in _ENDS["imperfect"].split()],
            "past": [before(e) + e for e in _ENDS["a"].split()],
            "future": _add(future, _ENDS["future"]), "conditional": _add(future, _ENDS["imperfect"]),
            "subjunctive": [present + "e", present + "es", present + "e", stem + "ions", stem + "iez", present + "ent"],
            "participle": stem + "é", "gerund": before("ant") + "ant"}


def _from_parts(verb: str, present: list[str], future: str, participle: str, past: str) -> dict:
    six = _six(present)
    nous = six[3].removesuffix("ons")
    future = future or re.sub("e$", "", verb)
    ils, we = _SUBJUNCTIVE.get(verb, (six[5].removesuffix("ent"), nous))
    if verb.endswith("faire"):
        ils = we = verb.removesuffix("faire") + "fass"
    sub = {"être": "sois sois soit soyons soyez soient", "avoir": "aie aies ait ayons ayez aient"}.get(verb, "").split() or [
        *_add(ils, "e es e"), *_add(we, "ions iez"), ils + "ent"]
    return {"present": six, "imperfect": _add("ét" if verb == "être" else nous, _ENDS["imperfect"]), "past": _past(past),
            "future": _add(future, _ENDS["future"]), "conditional": _add(future, _ENDS["imperfect"]),
            "subjunctive": sub, "participle": participle, "gerund": _GERUND.get(verb, nous + "ant")}


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "fr")


@lru_cache(maxsize=512)
def conjugate(verb: str) -> dict:
    """{tense: [je, tu, il, nous, vous, ils], "participle": …, "gerund": …}, or {} if it isn't
    a verb that is known here. What isn't said comes empty."""
    verb = re.sub("(?<=[aoO])itre$", "ître", verb.strip().lower())       # «connaitre», since 1990
    if verb[:1] == "e" and _zipf("é" + verb[1:]) > _zipf(verb) + 1:
        verb = "é" + verb[1:]                                            # «ecouter»
    if verb in _ONLY_IL:
        *tenses, participle, past = _ONLY_IL[verb].split()
        out = {t: ["", "", f, "", "", ""] for t, f in zip(("present", "imperfect", "future", "subjunctive", "past"), (*tenses, past), strict=True)}
        return out | {"conditional": ["", "", tenses[2].removesuffix("a") + "ait", "", "", ""], "imperative": [""] * 6, "participle": participle, "gerund": ""}
    if verb in _KNOWN:
        out = _from_parts(verb, *_KNOWN[verb])
    elif verb in _LIKE_VENDRE:
        stem = verb[:-2]
        out = _from_parts(verb, [stem + "s", stem + "ons", stem + "ent"], "", stem + "u", stem + "i")
    elif verb in _LIKE_FINIR:
        stem = verb[:-1]
        out = _from_parts(verb, [stem + "s", stem + "ssons", stem + "ssent"], "", "béni" if verb == "bénir" else stem, stem)
    elif verb not in _NO_VERB and re.search(r"[^\W\d_]{2,}er$", verb) and max(_zipf(verb[:-2] + "é"), _zipf(verb[:-2] + "ée")) > 1:
        out = _er(verb)
        if not max(map(_zipf, (out["gerund"], out["imperfect"][2], out["present"][4], out["future"][2]))):
            return {}                                        # «danger»: nobody says «dangeant»
    else:
        return {}
    six = out["present"]
    tu = six[1].removesuffix("s") if six[1].endswith(("es", "as")) else six[1]
    orders = _ORDERS[verb].split() if verb in _ORDERS else [tu, *six[3:5]]
    out["imperative"] = [""] * 6 if verb == "pouvoir" else ["", orders[0], "", *orders[1:], ""]
    if verb in _WEATHER:
        out = {t: f if isinstance(f, str) else [""] * 6 if t == "imperative" else ["", "", f[2], "", "", ""] for t, f in out.items()}
    return out


def elided(word: str, verb: str) -> bool:
    """Is it «j'» before it? «j'habite», and «je hais»."""
    return word[:1] in "aâàeéèêiîoôuûhœ" and verb not in _ASPIRATED
