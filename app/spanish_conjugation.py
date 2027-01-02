"""The forms of a Spanish verb, made by rule.

The irregular ones, and the ones whose vowel changes («pienso», «vuelvo», «pido») or takes
an accent («envío»), are in the lists below; the spelling («busqué», «empiece», «cojo») comes
out by rule. What isn't said of a verb, like the «yo» of llover, comes empty.
"""
import re
from functools import lru_cache

# family: prefixes ("·" is the verb itself) = present (yo, or the six) | simple past (stem) | future | participle | order (tú)
_FAMILIES = """
ser: · = soy eres es somos sois son | fu | | sido | sé
estar: · = estoy estás está estamos estáis están | estuv | | | está
haber: · = he has ha hemos habéis han | hub | habr | |
ir: · = voy vas va vamos vais van | fu | | ido | ve
dar: · = doy das da damos dais dan | d | | dado | da
ver: · = veo ves ve vemos veis ven | v | | visto | ve
prever: · = preveo prevés prevé prevemos prevéis prevén | prev | | previsto | prevé
entrever: · = entreveo entrevés entrevé entrevemos entrevéis entrevén | entrev | | entrevisto | entrevé
tener: · man de con ob re sos abs entre a = tengo tienes tiene tenemos tenéis tienen | tuv | tendr | | ten
venir: · con pre inter pro sobre contra de re a = vengo vienes viene venimos venís vienen | vin | vendr | | ven
poner: · com su pro dis ex im o re ante contra inter descom indis presu sobre super tras yuxta recom = pongo | pus | pondr | puesto | pon
salir: · sobre = salgo | | saldr | | sal
valer: · equi pre = valgo | | valdr | |
hacer: · des contra = hago | hic | har | hecho | haz
rehacer: · = rehago | rehic | rehar | rehecho | rehaz
satisfacer: · = satisfago | satisfic | satisfar | satisfecho | satisfaz
decir: · = digo dices dice decimos decís dicen | dij | dir | dicho | di
decir: contra des = digo dices dice decimos decís dicen | dij | dir | dicho | dice
decir: pre = digo dices dice decimos decís dicen | dij | | dicho | dice
decir: ben mal = digo dices dice decimos decís dicen | dij | | decido | dice
traer: · a dis con ex sus abs re de = traigo | traj | | |
caer: · de re = caigo | | | |
oír: · des = oigo oyes oye oímos oís oyen | | | | oye
saber: · = sé | sup | sabr | |
caber: · = quepo | cup | cabr | |
poder: · = puedo puedes puede podemos podéis pueden | pud | podr | |
querer: · = quiero quieres quiere queremos queréis quieren | quis | querr | |
andar: · des = ando | anduv | | |
errar: · = yerro yerras yerra erramos erráis yerran | | | |
oler: · = huelo hueles huele olemos oléis huelen | | | |
erguir: · = yergo yergues yergue erguimos erguís yerguen | | | |
"""
_IE = set("""pensar repensar cerrar encerrar empezar comenzar recomenzar sentar asentar despertar calentar recalentar confesar atravesar acertar apretar
arrendar atender desatender ascender descender condescender trascender defender encender entender sobreentender malentender extender tender perder verter
gobernar helar deshelar congelar manifestar merendar negar renegar denegar regar fregar refregar plegar desplegar replegar segar sosegar nevar quebrar
resquebrar recomendar encomendar remendar enmendar reventar sembrar temblar tropezar enterrar desenterrar escarmentar alentar desalentar serrar aserrar
tentar sentir consentir disentir presentir resentir asentir mentir desmentir hervir preferir sugerir referir herir malherir transferir diferir conferir
proferir inferir interferir divertir advertir convertir invertir revertir pervertir subvertir controvertir arrepentir digerir ingerir injerir requerir
adherir heder contender distender reventar desmembrar restregar tentar emparentar subarrendar autogobernar""".split()) - {"congelar", "emparentar"}
_UE = set("""contar recontar descontar encontrar reencontrar mostrar demostrar recordar acordar concordar discordar volver devolver envolver revolver
desenvolver resolver disolver absolver mover remover promover conmover dormir morir costar probar aprobar desaprobar comprobar reprobar soñar sonar resonar
rogar colgar descolgar almorzar forzar esforzar reforzar acostar recostar apostar avergonzar consolar desconsolar volar sobrevolar rodar soltar tronar
llover morder remorder torcer retorcer contorsionar cocer escocer doler condoler moler demoler soler desollar degollar poblar repoblar despoblar renovar
colar tostar trocar volcar revolcar denostar holgar amoblar asolar""".split()) - {"contorsionar", "asolar"}
_EI = set("""pedir despedir impedir expedir servir seguir conseguir perseguir proseguir repetir vestir desvestir revestir travestir investir embestir medir
elegir reelegir corregir regir reír sonreír freír refreír sofreír competir derretir gemir rendir concebir teñir desteñir reñir ceñir estreñir constreñir
preconcebir colegir henchir engreír desleír""".split())
# «envío», «continúo»: the accent of the last vowel; and «reúno», «prohíbo»: that of the one before
_ACCENT = set("""enviar reenviar confiar desconfiar fiar guiar criar malcriar recriar variar desviar vaciar enfriar resfriar espiar fotografiar ampliar
ansiar esquiar liar desafiar porfiar rociar extraviar hastiar telegrafiar contrariar aliar averiar chirriar ataviar piar inventariar repatriar expatriar
biografiar cartografiar autografiar radiografiar actuar interactuar continuar situar evaluar reevaluar devaluar acentuar efectuar graduar habituar
deshabituar insinuar puntuar tatuar perpetuar exceptuar fluctuar atenuar usufructuar desvirtuar valuar individuar menstruar conceptuar""".split())
_ACCENT_BEFORE = {"reunir": "reún", "prohibir": "prohíb", "cohibir": "cohíb", "aislar": "aísl", "aullar": "aúll", "maullar": "maúll", "rehusar": "rehús",
                  "ahumar": "ahúm", "enraizar": "enraíz", "desenraizar": "desenraíz", "europeizar": "europeíz", "ahijar": "ahíj", "airar": "aír",
                  "aunar": "aún", "rehilar": "rehíl", "arcaizar": "arcaíz", "sobrehilar": "sobrehíl", "rehuir": "rehúy"}
_PARTICIPLES = {"abrir": "abierto", "cubrir": "cubierto", "escribir": "escrito", "morir": "muerto", "romper": "roto", "volver": "vuelto",
                "solver": "suelto", "freír": "frito", "imprimir": "impreso", "proveer": "provisto", "pudrir": "podrido"}
# Only of «él»: «llueve»
_WEATHER = {"llover", "nevar", "granizar", "lloviznar", "tronar", "diluviar", "relampaguear"}
# The ones that look like one: «un collar»
_NO_VERB = set("particular collar azar muscular angular lunar estelar solar villar server star".split())
_NO_ORDERS = {"haber", "poder", "soler", "caber", "doler", "gustar", "ocurrir", "suceder", "acontecer", "atañer", "concernir"}
_ONE_SYLLABLE = {"huir", "fluir"}                 # «hui», «huis»: no accent, since 2010
_VOS = {"ser": ("sos", "sé"), "ir": ("vas", "andá"), "dar": ("das", "da"), "ver": ("ves", "ve"), "haber": ("has", ""), "estar": ("estás", "está")}
_PLAIN = str.maketrans("áéíóú", "aeiou")


def _families() -> dict:
    out = {}
    for row in _FAMILIES.strip().splitlines():
        head, parts = row.split(" = ")
        base, prefixes = head.split(": ")
        for p in prefixes.split():
            p = "" if p == "·" else p
            present, *rest = (x.split() for x in parts.split("|"))
            out[p + base] = ([p + x for x in present], *(p + x[0] if x else "" for x in rest))
    return out


_KNOWN = _families()
_NONE = ([], "", "", "", "")


def _spelled(stem: str, end: str, verb: str) -> str:
    """Stem and ending, written so that they sound the same: «busqu-é», «coj-o», «venz-o»."""
    ar, front = verb.endswith("ar"), end[0] in "eéií"
    if ar and front:
        for a, b in (("gu", "gü"), ("qu", "qu"), ("g", "gu"), ("c", "qu"), ("z", "c")):
            if stem.endswith(a):
                return stem.removesuffix(a) + b + end
    if not ar and not front:
        for a, b in (("gu", "g"), ("qu", "c"), ("g", "j"), ("c", "z")):
            if stem.endswith(a):
                return stem.removesuffix(a) + b + end
    return stem + end


def _strong(verb: str, stem: str) -> str:
    """The stem when the voice falls on it: «piens», «vuelv», «pid», «enví»."""
    if verb in _ACCENT_BEFORE:
        return _ACCENT_BEFORE[verb]
    if verb in _ACCENT:
        return stem[:-1] + {"i": "í", "u": "ú"}[stem[-1]]
    for verbs, old, new in ((_IE, "e", "ie"), (_UE, "o", "ue"), (_EI, "e", "i")):
        if verb in verbs:
            i = stem.rindex(old)
            new = "üe" if new == "ue" and stem[:i].endswith("g") else new
            return stem[:i] + new + stem[i + 1:]
    if verb.endswith("jugar"):
        return stem.replace("jug", "jueg")
    if verb in ("adquirir", "inquirir"):
        return stem[:-2] + "ier"
    if re.search("[^gq]uir$", verb):
        return stem + "y"
    return stem


def _weak(verb: str, stem: str) -> str:
    """And when there is an i after it: «sint-ió», «durm-iendo», «pid-amos»."""
    if not verb.endswith(("ir", "ír")):
        return stem
    if verb in _EI or verb in _IE:
        i = stem.rindex("e")
        return stem[:i] + "i" + stem[i + 1:]
    return {"dormir": "durm", "morir": "mur", "erguir": "irgu"}.get(verb, stem)


def _with_i(stem: str, end: str) -> str:
    """«le» and «ió» make «leyó»; «tiñ», «tiñó»; and «ri», «rio»."""
    if stem.endswith("i"):
        return stem[:-1] + end
    if stem[-1] in "aeou" and not stem.endswith(("gu", "qu")):
        return stem + "y" + end[1:]
    return stem + (end[1:] if stem.endswith(("ñ", "ll")) else end)


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "es")


def _accent_last(word: str) -> str:
    """«mantén», «compón»: the order of a verb with a prefix."""
    return re.sub("[eo](?=n$)", lambda m: {"e": "é", "o": "ó"}[m[0]], word)


@lru_cache(maxsize=512)
def conjugate(verb: str) -> dict:
    """{tense: [yo, tú, él, nosotros, vosotros, ellos], "vos": (present, order), "participle": …,
    "gerund": …}, or {} if it isn't a verb."""
    verb = re.sub("([aeo])ir$", r"\1ír", verb.strip().lower())                 # «oir», «reir»
    if verb not in _KNOWN and (verb in _NO_VERB or len(verb) < 4 or not re.search(r"[aeiouáéíóú][^\W\d_]*(?:ar|er|ir|ír)$", verb)):
        return {}
    first, past, future, participle, order = _KNOWN.get(verb, _NONE)
    kind, stem = verb[-2].translate(_PLAIN), verb[:-2]
    opens = bool(stem) and stem[-1] in "aeo" and kind != "a"                 # le-er, o-ír: the i takes an accent
    if not participle:
        tail = next((t for t in sorted(_PARTICIPLES, key=len, reverse=True) if verb.endswith(t) and verb not in ("corromper", "prever")), "")
        participle = verb.removesuffix(tail) + _PARTICIPLES[tail] if tail else stem + ("ado" if kind == "a" else "ído" if opens else "ido")
    if verb not in _KNOWN and max(_zipf(participle), _zipf(participle[:-1] + "a")) < 1.5:
        return {}                                                            # «mujer»: nobody says «mujido»
    strong, weak = _strong(verb, stem), _weak(verb, stem)
    out = {"participle": participle}

    # ---- present, and the subjunctive that comes from its «yo»
    if len(first) == 6:
        out["present"] = first
    else:
        yo = first[0] if first else (stem[:-1] + "zco" if re.search("[aeiou]c[ei]r$", verb) and verb not in _UE | {"mecer", "remecer"}
                                     else _spelled(strong, "o", verb))
        a, e, i = {"a": ("as", "a", "an"), "e": ("es", "e", "en"), "i": ("es", "e", "en")}[kind]
        we, you = {"a": ("amos", "áis"), "e": ("emos", "éis"), "i": ("ímos" if opens else "imos", "ís")}[kind]
        out["present"] = [yo, strong + a, strong + e, stem + we, stem + you, strong + i]
        if verb in _ONE_SYLLABLE:
            out["present"][4] = stem + "is"
    sub = {"ser": "sea", "estar": "esté", "ir": "vaya", "haber": "haya", "saber": "sepa", "dar": "dé", "ver": "vea"}.get(verb)
    yo = out["present"][0]
    if sub == "esté" or sub == "dé":
        out["subjunctive"] = "esté estés esté estemos estéis estén".split() if sub == "esté" else "dé des dé demos deis den".split()
    elif kind == "a":
        out["subjunctive"] = [*(_spelled(strong, x, verb) for x in ("e", "es", "e")), _spelled(stem, "emos", verb), _spelled(stem, "éis", verb),
                              _spelled(strong, "en", verb)]
        if verb == "errar":
            out["subjunctive"] = "yerre yerres yerre erremos erréis yerren".split()
    else:
        s = sub[:-1] if sub else yo.removesuffix("o")
        # «volvamos», «sintamos», and «tengamos», «conozcamos»
        w = _spelled(weak, "a", verb)[:-1] if (verb in _IE or verb in _UE or verb in ("poder", "querer", "oler", "erguir", "adquirir", "inquirir")
                                              or verb in _ACCENT_BEFORE and verb != "rehuir") else s
        if verb in ("reír", "sonreír", "freír", "sofreír", "refreír", "engreír", "desleír"):
            w = s.translate(_PLAIN)
        out["subjunctive"] = [s + "a", s + "as", s + "a", w + "amos", w + "áis", s + "an"]
    if verb in ("reír", "sonreír", "freír", "sofreír", "refreír", "engreír", "desleír"):
        b = stem[:-1] + "í"
        out["present"] = [b + "o", b + "es", b + "e", stem + "ímos", stem + "ís", b + "en"]
        out["subjunctive"] = [b + "a", b + "as", b + "a", b[:-1] + "iamos", b[:-1] + ("iais" if len(verb) < 6 else "iáis"), b + "an"]

    # ---- imperfect
    out["imperfect"] = {"ser": "era eras era éramos erais eran", "ir": "iba ibas iba íbamos ibais iban"}.get(verb, "").split() or (
        [stem + x for x in ("aba", "abas", "aba", "ábamos", "abais", "aban")] if kind == "a"
        else [(stem + "e" if verb.endswith("ver") and verb in _KNOWN else stem) + x for x in ("ía", "ías", "ía", "íamos", "íais", "ían")])

    # ---- simple past, and the subjunctive that comes from its «ellos»
    if verb.endswith("ducir"):
        past = verb.removesuffix("cir") + "j"
    if past.endswith("fu"):
        out["past"] = [past + x for x in ("i", "iste", "e", "imos", "isteis", "eron")]
    elif verb in ("dar", "ver"):
        out["past"] = [past + x for x in ("i", "iste", "io", "imos", "isteis", "ieron")]
    elif past.endswith("v") and verb.endswith("ver"):                        # prever, entrever
        out["past"] = [past + x for x in ("í", "iste", "ió", "imos", "isteis", "ieron")]
    elif past:
        out["past"] = [past + x for x in ("e", "iste", "o", "imos", "isteis", "eron" if past.endswith("j") else "ieron")]
        if past.endswith("hic") or past.endswith("fic"):
            out["past"][2] = past[:-1] + "zo"
        if verb == "rehacer":
            out["past"][0], out["past"][2] = "rehíce", "rehízo"
    elif kind == "a":
        out["past"] = [_spelled(stem, "é", verb), *(stem + x for x in ("aste", "ó", "amos", "asteis", "aron"))]
    else:
        i = "í" if opens else "i"
        out["past"] = [stem + "í", stem + i + "ste", _with_i(weak, "ió"), stem + i + "mos", stem + i + "steis", _with_i(weak, "ieron")]
        if verb in ("reír", "freír"):
            out["past"][2] = out["past"][2].replace("ó", "o")                # «rio», of one syllable
        if verb in _ONE_SYLLABLE:
            out["past"][0] = stem + "i"
    base = out["past"][5].removesuffix("ron")
    out["subjunctive_past"] = [base + x for x in ("ra", "ras", "ra")] + [
        base[:-1] + {"a": "á", "e": "é"}[base[-1]] + "ramos", base + "rais", base + "ran"]

    # ---- future
    f = future or verb.translate(_PLAIN)
    out["future"] = [f + x for x in ("é", "ás", "á", "emos", "éis", "án")]
    out["conditional"] = [f + x for x in ("ía", "ías", "ía", "íamos", "íais", "ían")]

    # ---- gerund
    gerunds = {"ir": "yendo", "poder": "pudiendo", "ser": "siendo", "ver": "viendo"}
    if verb in gerunds:
        out["gerund"] = gerunds[verb]
    elif kind == "a":
        out["gerund"] = stem + "ando"
    elif verb.endswith("venir"):
        out["gerund"] = verb.removesuffix("venir") + "viniendo"
    elif verb.endswith("decir"):
        out["gerund"] = verb.removesuffix("decir") + "diciendo"
    else:
        out["gerund"] = _with_i(weak, "iendo")

    # ---- orders, and «vos»
    p, s = out["present"], out["subjunctive"]
    if order.endswith(("ten", "ven", "pon")) and order not in ("ten", "ven", "pon"):
        order = _accent_last(order)
    vosotros = (stem + "í" if opens and kind == "i" else verb[:-1].translate(_PLAIN)) + "d"
    out["imperative"] = ["", order or p[2], s[2], "vamos" if verb == "ir" else s[3], vosotros, s[5]]
    vos = stem + {"a": "ás", "e": "és", "i": "ís"}[kind]
    out["vos"] = _VOS.get(verb, (vos, vos[:-1]))
    if verb in _NO_ORDERS:
        out["imperative"], out["vos"] = [""] * 6, (out["vos"][0], "")
    if verb == "soler":
        for t in ("past", "future", "conditional"):
            out[t] = [""] * 6
    if verb == "haber":
        out["present"] = [*p[:2], "ha, hay", *p[3:]]
    if verb in _WEATHER:
        out = {t: f if isinstance(f, str) else ("", "") if t == "vos" else [""] * 6 if t == "imperative" else ["", "", f[2], "", "", ""]
               for t, f in out.items()}
    return out


_VOWELS = "aeiouáéíóúü"


def _nuclei(word: str) -> list[tuple[int, int]]:
    """Where its syllables have their vowels: «sien-ta», [(1, 3), (5, 6)]."""
    out, i = [], 0
    while i < len(word):
        if word[i] == "u" and i and word[i - 1] in "qg" and word[i + 1:i + 2] in tuple("eiéí"):
            i += 1                                            # «quéda-te», «sígue-te»: it isn't heard
            continue
        if word[i] not in _VOWELS:
            i += 1
            continue
        j = i + 1
        while j < len(word) and word[j] in _VOWELS and not (word[j] in "aeoáéó" and word[j - 1] in "aeoáéó") \
                and word[j] not in "íú" and word[j - 1] not in "íú":
            j += 1
        out.append((i, j))
        i = j
    return out


def with_pronoun(order: str, pronoun: str) -> str:
    """An order and its pronoun, with the accent it then needs: «levanta», «levántate»; «pon», «ponte»."""
    nuclei = _nuclei(order)
    if re.search("[áéíóú]", order):
        plain = order.translate(_PLAIN)
        # «mantén», «mantente»; «está», «estate»: the voice is now on the last but one
        return (plain if re.search("[áéíóú]n?$", order) else order) + pronoun
    if order[-1] in "aeiouns" and len(nuclei) > 1:
        i, j = nuclei[-2]
        at = next((k for k in range(i, j) if order[k] in "aeo"), j - 1)
        order = order[:at] + {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}[order[at]] + order[at + 1:]
    return order + pronoun
