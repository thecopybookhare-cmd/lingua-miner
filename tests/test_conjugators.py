"""The verb tables of French and Spanish, made by rule: no dictionary, no network."""
import pytest

from app import config, conjugation, french_conjugation, spanish_conjugation


@pytest.fixture(autouse=True)
def _as_it_was():
    before = config.read_settings()
    yield
    config.write_settings({k: before.get(k) for k in ("language", "base_language")})


def _forms(module, verb, tense):
    return " ".join(f or "-" for f in module.conjugate(verb)[tense])


@pytest.mark.parametrize("verb, tense, forms", [
    ("parler", "present", "parle parles parle parlons parlez parlent"),
    ("parler", "past", "parlai parlas parla parlâmes parlâtes parlèrent"),
    ("manger", "imperfect", "mangeais mangeais mangeait mangions mangiez mangeaient"),
    ("commencer", "present", "commence commences commence commençons commencez commencent"),
    ("appeler", "present", "appelle appelles appelle appelons appelez appellent"),
    ("appeler", "future", "appellerai appelleras appellera appellerons appellerez appelleront"),
    ("acheter", "future", "achèterai achèteras achètera achèterons achèterez achèteront"),
    ("lever", "subjunctive", "lève lèves lève levions leviez lèvent"),
    ("préférer", "present", "préfère préfères préfère préférons préférez préfèrent"),
    ("préférer", "future", "préférerai préféreras préférera préférerons préférerez préféreront"),
    ("créer", "present", "crée crées crée créons créez créent"),
    ("essayer", "present", "essaie essaies essaie essayons essayez essaient"),
    ("nettoyer", "future", "nettoierai nettoieras nettoiera nettoierons nettoierez nettoieront"),
    ("envoyer", "future", "enverrai enverras enverra enverrons enverrez enverront"),
    ("étudier", "imperfect", "étudiais étudiais étudiait étudiions étudiiez étudiaient"),
    ("finir", "present", "finis finis finit finissons finissez finissent"),
    ("finir", "past", "finis finis finit finîmes finîtes finirent"),
    ("partir", "present", "pars pars part partons partez partent"),
    ("venir", "past", "vins vins vint vînmes vîntes vinrent"),
    ("devenir", "future", "deviendrai deviendras deviendra deviendrons deviendrez deviendront"),
    ("prendre", "subjunctive", "prenne prennes prenne prenions preniez prennent"),
    ("apprendre", "present", "apprends apprends apprend apprenons apprenez apprennent"),
    ("attendre", "present", "attends attends attend attendons attendez attendent"),
    ("interrompre", "present", "interromps interromps interrompt interrompons interrompez interrompent"),
    ("être", "present", "suis es est sommes êtes sont"), ("être", "imperfect", "étais étais était étions étiez étaient"),
    ("être", "subjunctive", "sois sois soit soyons soyez soient"), ("avoir", "subjunctive", "aie aies ait ayons ayez aient"),
    ("aller", "subjunctive", "aille ailles aille allions alliez aillent"), ("faire", "present", "fais fais fait faisons faites font"),
    ("dire", "present", "dis dis dit disons dites disent"), ("interdire", "present", "interdis interdis interdit interdisons interdisez interdisent"),
    ("vouloir", "subjunctive", "veuille veuilles veuille voulions vouliez veuillent"), ("pouvoir", "subjunctive", "puisse puisses puisse puissions puissiez puissent"),
    ("recevoir", "present", "reçois reçois reçoit recevons recevez reçoivent"), ("connaître", "present", "connais connais connaît connaissons connaissez connaissent"),
    ("craindre", "present", "crains crains craint craignons craignez craignent"), ("falloir", "present", "- - faut - - -"),
    ("ouvrir", "imperative", "- ouvre - ouvrons ouvrez -"), ("aller", "imperative", "- va - allons allez -"),
    ("parler", "imperative", "- parle - parlons parlez -"), ("être", "imperative", "- sois - soyons soyez -"),
])
def test_french(verb, tense, forms):
    assert _forms(french_conjugation, verb, tense) == forms


@pytest.mark.parametrize("verb, participle, gerund", [
    ("parler", "parlé", "parlant"), ("manger", "mangé", "mangeant"), ("finir", "fini", "finissant"), ("prendre", "pris", "prenant"),
    ("être", "été", "étant"), ("avoir", "eu", "ayant"), ("savoir", "su", "sachant"), ("ouvrir", "ouvert", "ouvrant"), ("devoir", "dû", "devant")])
def test_french_participles(verb, participle, gerund):
    made = french_conjugation.conjugate(verb)
    assert (made["participle"], made["gerund"]) == (participle, gerund)


@pytest.mark.parametrize("verb, tense, forms", [
    ("hablar", "present", "hablo hablas habla hablamos habláis hablan"), ("comer", "past", "comí comiste comió comimos comisteis comieron"),
    ("vivir", "present", "vivo vives vive vivimos vivís viven"), ("vivir", "subjunctive_past", "viviera vivieras viviera viviéramos vivierais vivieran"),
    ("buscar", "past", "busqué buscaste buscó buscamos buscasteis buscaron"), ("llegar", "subjunctive", "llegue llegues llegue lleguemos lleguéis lleguen"),
    ("empezar", "subjunctive", "empiece empieces empiece empecemos empecéis empiecen"), ("averiguar", "past", "averigüé averiguaste averiguó averiguamos averiguasteis averiguaron"),
    ("pensar", "present", "pienso piensas piensa pensamos pensáis piensan"), ("volver", "present", "vuelvo vuelves vuelve volvemos volvéis vuelven"),
    ("dormir", "subjunctive", "duerma duermas duerma durmamos durmáis duerman"), ("sentir", "past", "sentí sentiste sintió sentimos sentisteis sintieron"),
    ("pedir", "present", "pido pides pide pedimos pedís piden"), ("jugar", "present", "juego juegas juega jugamos jugáis juegan"),
    ("seguir", "present", "sigo sigues sigue seguimos seguís siguen"), ("coger", "present", "cojo coges coge cogemos cogéis cogen"),
    ("conocer", "subjunctive", "conozca conozcas conozca conozcamos conozcáis conozcan"), ("vencer", "present", "venzo vences vence vencemos vencéis vencen"),
    ("conducir", "past", "conduje condujiste condujo condujimos condujisteis condujeron"), ("construir", "present", "construyo construyes construye construimos construís construyen"),
    ("leer", "past", "leí leíste leyó leímos leísteis leyeron"), ("enviar", "present", "envío envías envía enviamos enviáis envían"),
    ("cambiar", "present", "cambio cambias cambia cambiamos cambiáis cambian"), ("continuar", "present", "continúo continúas continúa continuamos continuáis continúan"),
    ("reunir", "present", "reúno reúnes reúne reunimos reunís reúnen"), ("reír", "present", "río ríes ríe reímos reís ríen"),
    ("reír", "past", "reí reíste rio reímos reísteis rieron"), ("tener", "future", "tendré tendrás tendrá tendremos tendréis tendrán"),
    ("detener", "past", "detuve detuviste detuvo detuvimos detuvisteis detuvieron"), ("ir", "past", "fui fuiste fue fuimos fuisteis fueron"),
    ("ir", "subjunctive_past", "fuera fueras fuera fuéramos fuerais fueran"), ("ser", "imperfect", "era eras era éramos erais eran"),
    ("ver", "imperfect", "veía veías veía veíamos veíais veían"), ("decir", "subjunctive_past", "dijera dijeras dijera dijéramos dijerais dijeran"),
    ("dar", "subjunctive", "dé des dé demos deis den"), ("estar", "subjunctive", "esté estés esté estemos estéis estén"),
    ("oír", "present", "oigo oyes oye oímos oís oyen"), ("oler", "present", "huelo hueles huele olemos oléis huelen"),
    ("llover", "present", "- - llueve - - -"), ("teñir", "past", "teñí teñiste tiñó teñimos teñisteis tiñeron"),
    ("hablar", "imperative", "- habla hable hablemos hablad hablen"), ("poner", "imperative", "- pon ponga pongamos poned pongan"),
    ("contradecir", "future", "contradiré contradirás contradirá contradiremos contradiréis contradirán"),
    ("sonreír", "subjunctive", "sonría sonrías sonría sonriamos sonriáis sonrían"), ("oir", "past", "oí oíste oyó oímos oísteis oyeron"),
    ("prever", "present", "preveo prevés prevé prevemos prevéis prevén"), ("caer", "imperative", "- cae caiga caigamos caed caigan"),
    ("mantener", "imperative", "- mantén mantenga mantengamos mantened mantengan"), ("ir", "imperative", "- ve vaya vamos id vayan"),
])
def test_spanish(verb, tense, forms):
    assert _forms(spanish_conjugation, verb, tense) == forms


@pytest.mark.parametrize("verb, participle, gerund", [
    ("hablar", "hablado", "hablando"), ("leer", "leído", "leyendo"), ("dormir", "dormido", "durmiendo"), ("pedir", "pedido", "pidiendo"),
    ("escribir", "escrito", "escribiendo"), ("devolver", "devuelto", "devolviendo"), ("ir", "ido", "yendo"), ("decir", "dicho", "diciendo"),
    ("reír", "reído", "riendo"), ("construir", "construido", "construyendo"), ("gruñir", "gruñido", "gruñendo"), ("traer", "traído", "trayendo")])
def test_spanish_participles(verb, participle, gerund):
    made = spanish_conjugation.conjugate(verb)
    assert (made["participle"], made["gerund"]) == (participle, gerund)


@pytest.mark.parametrize("verb, present, order", [("hablar", "hablás", "hablá"), ("tener", "tenés", "tené"), ("venir", "venís", "vení"),
                                                  ("ser", "sos", "sé"), ("ir", "vas", "andá"), ("dar", "das", "da"), ("decir", "decís", "decí")])
def test_vos(verb, present, order):
    """Half of the Spanish series come from where people say «vos»."""
    assert spanish_conjugation.conjugate(verb)["vos"] == (present, order)


@pytest.mark.parametrize("module, word", [(french_conjugation, w) for w in ("plaisir", "papier", "danger", "olivier", "particulier", "cher", "hier", "roger", "déstruire", "réprendre", "avenir", "libre", "soir", "maison", "", "clore")]
                         + [(spanish_conjugation, w) for w in ("mujer", "lugar", "taller", "casa", "mar", "par", "star", "particular", "collar", "azar", "desponer", "")])
def test_what_is_no_verb_has_no_table(module, word):
    """Better none than a made-up one."""
    assert module.conjugate(word) == {}


def _table(code, name):
    config.write_settings({"language": code, "base_language": "es" if code != "es" else "en"})
    return conjugation.table(name)


def _rows(table, mood, tense):
    return [" ".join(r).replace("' ", "'").strip() for m in table["moods"] if m["mood"] == mood for t in m["tenses"] if t["tense"] == tense for r in t["rows"]]


def test_the_french_table_says_who():
    t = _table("fr", "aimer")
    assert _rows(t, "Indicatif", "Présent")[:3] == ["j'aime", "tu aimes", "il/elle/on aime"]
    assert _rows(t, "Indicatif", "Passé composé")[0] == "j'ai aimé"
    assert _rows(t, "Subjonctif", "Présent")[0] == "que j'aime"
    assert _rows(t, "Impératif", "Présent") == ["(tu) aime", "(nous) aimons", "(vous) aimez"]
    assert _rows(_table("fr", "haïr"), "Indicatif", "Présent")[0] == "je hais"
    assert _rows(_table("fr", "habiter"), "Indicatif", "Présent")[0] == "j'habite"


def test_the_french_past_with_etre():
    assert _rows(_table("fr", "aller"), "Indicatif", "Passé composé") == [
        "je suis allé(e)", "tu es allé(e)", "il/elle/on est allé(e)", "nous sommes allé(e)s", "vous êtes allé(e)s", "ils/elles sont allé(e)s"]
    sortir = _table("fr", "sortir")
    assert _rows(sortir, "Indicatif", "Passé composé")[0] == "je suis sorti(e)"
    assert sortir["with_object"] == "j'ai sorti" and "with_object" not in _table("fr", "aller")


def test_what_one_does_to_oneself():
    lever = _table("fr", "se lever")
    assert lever["lemma"] == "se lever"
    assert _rows(lever, "Indicatif", "Présent")[:4] == ["je me lève", "tu te lèves", "il/elle/on se lève", "nous nous levons"]
    assert _rows(lever, "Indicatif", "Passé composé")[1] == "tu t'es levé(e)"
    assert _rows(lever, "Impératif", "Présent") == ["(tu) lève-toi", "(nous) levons-nous", "(vous) levez-vous"]
    assert _table("fr", "s'appeler")["lemma"] == "s'appeler"
    t = _table("es", "levantarse")
    assert t["lemma"] == "levantarse" and _rows(t, "Indicativo", "Presente")[:2] == ["yo me levanto", "tú te levantas"]
    assert _rows(t, "Indicativo", "Pretérito perfecto")[0] == "yo me he levantado"
    assert _rows(t, "Imperativo", "Afirmativo") == ["(tú) levántate", "(vos) levantate", "(usted) levántese", "(nosotros) levantémonos",
                                                    "(vosotros) levantaos", "(ustedes) levántense"]
    assert _rows(t, "Imperativo", "Negativo")[0] == "(tú) no te levantes"


@pytest.mark.parametrize("verb, tu, vosotros", [("irse", "vete", "idos"), ("ponerse", "ponte", "poneos"), ("vestirse", "vístete", "vestíos"),
                                                ("sentarse", "siéntate", "sentaos"), ("quedarse", "quédate", "quedaos"), ("caerse", "cáete", "caeos"),
                                                ("cuidarse", "cuídate", "cuidaos"), ("reírse", "ríete", "reíos"), ("seguirse", "síguete", "seguíos")])
def test_the_accent_of_an_order(verb, tu, vosotros):
    rows = _rows(_table("es", verb), "Imperativo", "Afirmativo")
    assert rows[0] == f"(tú) {tu}" and rows[4] == f"(vosotros) {vosotros}"


def test_the_spanish_table():
    t = _table("es", "haber")
    assert "él/ella/usted ha, hay" in _rows(t, "Indicativo", "Presente") and not _rows(t, "Imperativo", "Afirmativo")
    assert [n["name"] for n in t["nonfinite"]] == ["Infinitivo", "Gerundio", "Participio"]
    assert "(vos) hablá" in _rows(_table("es", "hablar"), "Imperativo", "Afirmativo")
    assert _rows(_table("es", "llover"), "Indicativo", "Presente") == ["llueve"]


def test_which_languages_have_a_table():
    for code, verb in (("fr", "aller"), ("es", "ir")):
        config.write_settings({"language": code, "base_language": "en"})
        assert conjugation.verb_of(verb, "VERB") == verb and conjugation.verb_of(verb, "NOUN") == ""
    assert conjugation.verb_of("sentarse", "VERB") == "sentarse"
    config.write_settings({"language": "fr", "base_language": "es"})
    assert conjugation.verb_of("lever", "VERB", itself=True) == "se lever" and conjugation.verb_of("habiller", "VERB", itself=True) == "s'habiller"
    config.write_settings({"language": "de", "base_language": "es"})
    assert conjugation.verb_of("gehen", "VERB") == "" and conjugation.table("gehen") == {}
