"""Subtitles in another language than the one studied (app/other_language.py): noticing
it, and changing the video to its language."""
import json
import random
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import languages, main, other_language

SAID = {
    "ca": """Bon dia, que has vist la meva germana? No, avui encara no ha vingut.
        M'ha dit que passaria a buscar les claus abans de dinar, però no l'he vista enlloc.
        Potser és a la botiga amb els nens. Doncs ara hi vaig, que tinc pressa.
        Si la trobes, digues-li que em truqui aquesta tarda. D'acord, no et preocupis, ja ho faré.
        I tu què fas aquí tot sol? Estic esperant que obrin, perquè vull comprar una mica de pa.""",
    "es": """Buenos días, ¿has visto a mi hermana? No, hoy todavía no ha venido.
        Me dijo que pasaría a buscar las llaves antes de comer, pero no la he visto por ningún lado.
        A lo mejor está en la tienda con los niños. Pues ahora voy, que tengo prisa.
        Si la encuentras, dile que me llame esta tarde. Vale, no te preocupes, ya lo haré.
        ¿Y tú qué haces aquí tan solo? Estoy esperando a que abran, porque quiero comprar un poco de pan.""",
    "fr": """Bonjour, est-ce que tu as vu ma sœur ? Non, elle n'est pas encore venue aujourd'hui.
        Elle m'a dit qu'elle passerait prendre les clés avant midi, mais je ne l'ai vue nulle part.
        Elle est peut-être au magasin avec les enfants. Bon, j'y vais, je suis pressé.
        Si tu la trouves, dis-lui de m'appeler cet après-midi. D'accord, ne t'inquiète pas, je le ferai.
        Et toi, qu'est-ce que tu fais ici tout seul ? J'attends que ça ouvre, je veux acheter du pain.""",
    "en": """Good morning, have you seen my sister? No, she hasn't come in yet today.
        She told me she would pick up the keys before lunch, but I haven't seen her anywhere.
        Maybe she is at the shop with the children. Well, I'm going there now, I'm in a hurry.
        If you find her, tell her to call me this afternoon. All right, don't worry, I will.
        And what are you doing here all alone? I'm waiting for them to open, I want to buy some bread.""",
    "de": """Guten Morgen, hast du meine Schwester gesehen? Nein, sie ist heute noch nicht gekommen.
        Sie hat mir gesagt, dass sie die Schlüssel vor dem Essen abholt, aber ich habe sie nirgends gesehen.
        Vielleicht ist sie mit den Kindern im Laden. Dann gehe ich jetzt hin, ich habe es eilig.
        Wenn du sie findest, sag ihr, sie soll mich heute Nachmittag anrufen. Gut, mach dir keine Sorgen.
        Und was machst du hier so allein? Ich warte, bis sie aufmachen, ich will ein bisschen Brot kaufen.""",
    "pt": """Bom dia, viste a minha irmã? Não, hoje ainda não veio.
        Disse-me que passava a buscar as chaves antes do almoço, mas não a vi em lado nenhum.
        Talvez esteja na loja com as crianças. Então vou lá agora, que estou com pressa.
        Se a encontrares, diz-lhe que me ligue esta tarde. Está bem, não te preocupes, eu faço isso.
        E tu, o que fazes aqui sozinho? Estou à espera que abram, porque quero comprar um pouco de pão.""",
    "it": """Buongiorno, hai visto mia sorella? No, oggi non è ancora venuta.
        Mi ha detto che passava a prendere le chiavi prima di pranzo, ma non l'ho vista da nessuna parte.
        Forse è al negozio con i bambini. Allora ci vado adesso, che ho fretta.
        Se la trovi, dille di chiamarmi questo pomeriggio. Va bene, non ti preoccupare, lo farò io.
        E tu che cosa fai qui tutto solo? Sto aspettando che aprano, perché voglio comprare un po' di pane.""",
    "nl": """Goedemorgen, heb je mijn zus gezien? Nee, ze is vandaag nog niet gekomen.
        Ze zei dat ze de sleutels voor het eten zou ophalen, maar ik heb haar nergens gezien.
        Misschien is ze in de winkel met de kinderen. Dan ga ik er nu heen, ik heb haast.
        Als je haar vindt, zeg dan dat ze me vanmiddag moet bellen. Goed, maak je geen zorgen, dat doe ik.
        En wat doe jij hier zo alleen? Ik wacht tot ze opengaan, want ik wil een beetje brood kopen.""",
    "ru": """Доброе утро, ты не видел мою сестру? Нет, сегодня она ещё не приходила.
        Она сказала, что зайдёт за ключами до обеда, но я её нигде не видел.
        Может быть, она в магазине с детьми. Тогда я сейчас туда пойду, я очень спешу.
        Если ты её найдёшь, скажи ей, чтобы она мне позвонила. Хорошо, не волнуйся, я всё сделаю.
        А ты что делаешь здесь один? Я жду, когда они откроют, потому что хочу купить немного хлеба.""",
    "ja": """おはよう、妹を見なかった？ううん、今日はまだ来ていないよ。
        お昼の前に鍵を取りに来ると言っていたのに、どこにもいないんだ。
        子どもたちと店にいるのかもしれない。じゃあ、今から行ってみる。急いでいるから。
        会ったら、午後に電話してと伝えて。わかった、心配しないで。
        それで、君は一人でここで何をしているの？店が開くのを待っているんだ。パンを少し買いたいから。""",
    "zh": """早上好，你看见我妹妹了吗？没有，她今天还没来过。
        她跟我说午饭以前会来拿钥匙，可是我到处都没看见她。
        也许她跟孩子们在商店里。那我现在就去，我很着急。
        你要是找到她，就告诉她今天下午给我打电话。好的，别担心，我会说的。
        你一个人在这里做什么呢？我在等他们开门，因为我想买一点面包。""",
    "yue": """早晨，你有冇見到我個妹呀？冇呀，佢今日仲未嚟過。
        佢同我講話食晏之前會嚟攞鎖匙，但係我邊度都搵唔到佢。
        可能佢同啲細路喺舖頭度。噉我而家去啦，我好趕時間㗎。
        如果你見到佢，叫佢今日下晝打電話畀我。好呀，唔使擔心，我會講㗎喇。
        你一個人喺呢度做乜嘢呀？我等緊佢哋開門，因為我想買啲麵包。""",
    "ko": """안녕, 혹시 내 동생 봤어? 아니, 오늘은 아직 안 왔어.
        점심 먹기 전에 열쇠를 가지러 온다고 했는데 어디에도 없네.
        아마 아이들하고 가게에 있을 거야. 그럼 지금 가 볼게, 내가 좀 바빠서.
        만나면 오늘 오후에 나한테 전화하라고 말해 줘. 알았어, 걱정하지 마, 내가 할게.
        그런데 너는 여기서 혼자 뭐 해? 문 열기를 기다리고 있어. 빵을 조금 사고 싶거든.
        그래? 나도 같이 기다릴까? 좋아, 여기 앉아. 오늘은 날씨가 참 좋다.
        그러게, 어제는 하루 종일 비가 왔는데. 내일도 이렇게 맑으면 좋겠다.""",
}

# the app doesn't have these
OTHERS = {
    "sv": """God morgon, har du sett min syster? Nej, hon har inte kommit än i dag.
        Hon sa att hon skulle hämta nycklarna före lunch, men jag har inte sett henne någonstans.
        Hon kanske är i affären med barnen. Då går jag dit nu, jag har bråttom.
        Om du hittar henne, säg att hon ska ringa mig i eftermiddag. Okej, oroa dig inte, det gör jag.""",
    "gl": """Bos días, viches a miña irmá? Non, hoxe aínda non veu.
        Díxome que pasaría a buscar as chaves antes de xantar, pero non a vin por ningures.
        Se cadra está na tenda cos nenos. Pois agora vou, que teño présa.
        Se a atopas, dille que me chame esta tarde. Vale, non te preocupes, xa o farei.""",
    "ro": """Bună dimineața, ai văzut-o pe sora mea? Nu, astăzi încă nu a venit.
        Mi-a spus că trece să ia cheile înainte de prânz, dar nu am văzut-o nicăieri.
        Poate este la magazin cu copiii. Atunci mă duc acum, că mă grăbesc.
        Dacă o găsești, spune-i să mă sune în după-amiaza asta. Bine, nu-ți face griji.""",
    "pl": """Dzień dobry, widziałeś moją siostrę? Nie, dzisiaj jeszcze nie przyszła.
        Powiedziała mi, że przyjdzie po klucze przed obiadem, ale nigdzie jej nie widziałem.
        Może jest w sklepie z dziećmi. To ja tam teraz pójdę, bardzo się spieszę.
        Jeśli ją znajdziesz, powiedz jej, żeby do mnie zadzwoniła. Dobrze, nie martw się.""",
    "uk": """Доброго ранку, ти не бачив мою сестру? Ні, сьогодні вона ще не приходила.
        Вона сказала, що зайде по ключі до обіду, але я її ніде не бачив.
        Мабуть, вона в крамниці з дітьми. Тоді я зараз туди піду, я дуже поспішаю.
        Якщо ти її знайдеш, скажи їй, щоб вона мені подзвонила. Добре, не хвилюйся.""",
    "ar": """صباح الخير، هل رأيت أختي؟ لا، لم تأت اليوم بعد.
        قالت لي إنها ستمر لأخذ المفاتيح قبل الغداء لكنني لم أرها في أي مكان.
        ربما هي في المتجر مع الأطفال. إذن سأذهب الآن لأنني مستعجل.
        إذا وجدتها فقل لها أن تتصل بي بعد الظهر. حسنا، لا تقلق، سأفعل ذلك.""",
}


def lines(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines()]


def seems(text: str, studied: str) -> str | None:
    return other_language.seems(lines(text), studied)


# ---------- noticing it ----------

def test_only_the_list_of_the_language_studied_is_read_when_all_is_well(monkeypatch):
    """Each one takes its time and its memory."""
    import wordfreq
    read, real = [], wordfreq.get_frequency_dict
    monkeypatch.setattr(wordfreq, "get_frequency_dict", lambda code, **k: read.append((code, k)) or real(code, **k))
    assert seems(SAID["ca"], "ca") is None
    assert read == [("ca", {"wordlist": "small"})]


def test_there_is_a_sample_of_every_language():
    assert set(SAID) == set(languages.PROFILES)


@pytest.mark.parametrize("said", SAID)
@pytest.mark.parametrize("studied", SAID)
def test_the_language_they_are_in(studied, said):
    want = None if said == studied else said
    if (studied, said) == ("yue", "zh"):
        want = None                # a film in Cantonese usually has them in standard Chinese
    assert seems(SAID[said], studied) == want


@pytest.mark.parametrize("said", OTHERS)
@pytest.mark.parametrize("studied", SAID)
def test_a_language_the_app_does_not_have_is_not_taken_for_another(studied, said):
    assert seems(OTHERS[said], studied) is None


@pytest.mark.parametrize("studied, other", [("ca", "es"), ("es", "ca"), ("pt", "es"), ("fr", "en"), ("de", "en"), ("it", "es")])
def test_some_dialogue_in_another_language_is_normal(studied, other):
    """Half and half, and still it is one of the language studied."""
    assert seems(SAID[studied] + "\n" + SAID[other], studied) is None


@pytest.mark.parametrize("studied, under", [("zh", "en"), ("ja", "en"), ("ru", "en"), ("ja", "zh"), ("en", "zh"), ("en", "ko")])
def test_two_languages_in_each_line(studied, under):
    """Each line with its translation underneath, as they often go around."""
    both = "\n".join(f"{a} {b}" for a, b in zip(lines(SAID[studied]), lines(SAID[under]), strict=False))
    assert seems(both, studied) is None


def test_a_few_words_are_not_enough():
    few = " ".join(SAID["fr"].split()[:30])
    assert seems(few, "en") is None
    assert other_language.seems([], "en") is None
    assert seems("12 - 34\n\n♪ ♪\n...", "en") is None
    assert seems("你好。再见。", "en") is None


@pytest.mark.parametrize("studied", SAID)
def test_names_say_nothing(studied):
    names = "Anna! Marc? John. Mary! David, Maria. Peter! Paul. Carlos? Laura. Thomas! Emma. Hans. Pierre! Sofia. Michael."
    assert seems("\n".join([names] * 5), studied) is None


@pytest.mark.parametrize("studied", SAID)
def test_a_song_that_says_the_same_all_along_says_nothing(studied):
    assert seems("\n".join(["La la la la, oh, la la la, oh oh."] * 20), studied) is None


def test_it_looks_at_the_whole_film_and_not_only_at_how_it_begins():
    film = lines(SAID["en"]) + lines(SAID["fr"]) * 12
    assert other_language.seems(film, "fr") is None
    assert other_language.seems(film, "en") == "fr"


def test_capital_letters_do_not_matter():
    assert seems(SAID["fr"].upper(), "en") == "fr"
    assert seems(SAID["en"].upper(), "en") is None


def test_it_is_fast_also_with_a_whole_book():
    book = random.Random(1).choices(lines(SAID["fr"]), k=20_000)
    other_language.seems(book, "en")               # the first time it reads the word lists
    t = time.perf_counter()
    assert other_language.seems(book, "en") == "fr"
    assert time.perf_counter() - t < 0.1


# ---------- what the page is told, and changing the video to its language ----------

GUEST = ("192.168.1.77", 5000)


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "en"})
    return c


def segs(said: str, times: int = 2, **more) -> list[dict]:
    """A film that says that, several times: a long one is not judged by a few words."""
    return [{"start": float(i), "end": i + 0.9, "text": x, "words": [], "tokens": [], **more}
            for i, x in enumerate(lines(SAID[said]) * times)]


def film(said="fr", lang="en", **kw):
    what = {"title": "Film", "source_type": "local", "media_path": "/x.mp4", "srt_source": "srt", "model_size": "-",
            "duration_secs": 5400.0, "transcript_json": json.dumps(segs(said)), "language": lang,
            "tok_version": main.nlp.TOK_VERSION}
    return main.db.create_session(main.CON, **{**what, **kw})


def row(sid):
    return main.db.get_session(main.CON, sid)


def told(c, sid):
    return c.get(f"/api/sessions/{sid}").json()["seems"]


def move(c, sid, code):
    return c.post(f"/api/sessions/{sid}/language", json={"language": code})


def test_the_page_is_told(api):
    assert told(api, film("fr")) == "fr"
    assert told(api, film("en")) == ""
    assert told(api, film(transcript_json="[]")) == ""


def test_a_long_film_is_not_judged_by_its_first_words(api):
    """Its lines are still arriving, and it may begin with a song in English."""
    some = json.dumps(segs("fr", 1)[:3])
    assert told(api, film(transcript_json=some)) == ""
    assert told(api, film(transcript_json=some, duration_secs=90.0)) == "fr"


def test_a_book_is_not_a_video(api):
    assert told(api, film("fr", source_type="text", srt_source="text", media_path="")) == ""


def test_a_guest_is_not_offered_what_only_the_host_can_do(api):
    sid = film("fr")
    guest = TestClient(main.app, client=GUEST)
    assert told(guest, sid) == ""
    r = move(guest, sid, "fr")
    assert r.status_code == 403 and r.json()["error_key"] == "err.host_only"
    assert row(sid)["language"] == "en"


def test_left_as_it_is_it_is_not_said_again(api):
    sid, other = film("fr"), film("fr")
    assert move(api, sid, "en").json() == {"ok": True}
    assert told(api, sid) == "" and row(sid)["language"] == "en"
    assert told(api, other) == "fr", "only for that video"
    assert api.get("/api/settings").json()["language"] == "en"


def test_the_video_changes_to_its_language(api):
    sid = film("fr", transcript_json=json.dumps(segs("fr", text_es="Good morning", es_b="es", es_v=2, es_by="deepl")))
    main.db.create_card(main.CON, session_id=sid, segment_index=0, paraula="sœur", lema="sœur", pos="NOUN", paraula_es="sister",
                        frase="As-tu vu ma sœur ?", frase_es="", freq_rank=1, audio_file="", image_file="", font="", language="en")
    before = main.CON.execute("SELECT * FROM cards").fetchall()
    assert move(api, sid, "fr").json() == {"ok": True}
    assert api.get("/api/settings").json()["language"] == "fr"
    assert row(sid)["tok_version"] == 0, "its words are split again on opening it"
    s = api.get(f"/api/sessions/{sid}").json()
    assert s["language"] == "fr" and s["seems"] == ""
    assert s["tok_version"] == main.nlp.TOK_VERSION and s["transcript"][0]["tokens"]
    assert not {"text_es", "es_b", "es_v", "es_by"} & set(s["transcript"][0])
    assert [x["id"] for x in api.get("/api/sessions").json()] == [sid]
    assert [tuple(c) for c in main.CON.execute("SELECT * FROM cards")] == [tuple(c) for c in before]


def test_its_deck_changes_as_with_the_menu(api):
    api.post("/api/settings", json={"deck": "Mine::English"})
    sid = film("fr")
    move(api, sid, "fr")
    assert api.get("/api/settings").json()["deck"] != "Mine::English"
    api.post("/api/settings", json={"language": "en"})
    assert api.get("/api/settings").json()["deck"] == "Mine::English"


def test_what_was_transcribed_and_kept_changes_too(api):
    kept = {"lines": segs("fr", text_es="x", es_b="es", es_v=2), "model": "small", "done": "[[0, 9]]", "tok": 7}
    sid = film("fr")
    main.CON.execute("UPDATE sessions SET whisper_kept=? WHERE id=?", (json.dumps(kept), sid))
    move(api, sid, "fr")
    now = json.loads(row(sid)["whisper_kept"])
    assert now["tok"] == 0 and now["model"] == "small" and now["done"] == "[[0, 9]]"
    assert all("text_es" not in x and x["text"] for x in now["lines"])


@pytest.mark.parametrize("code, key", [("xx", "err.lang_unavailable"), ("", "err.lang_unavailable")])
def test_only_to_a_language_there_is(api, code, key):
    sid = film("fr")
    r = move(api, sid, code)
    assert r.status_code == 400 and r.json()["error_key"] == key
    assert row(sid)["language"] == "en" and api.get("/api/settings").json()["language"] == "en"


def test_a_video_that_is_not_there(api):
    assert move(api, "nope", "fr").status_code == 404
    assert api.get("/api/settings").json()["language"] == "en"


def test_a_translation_on_its_way_is_not_saved_in_the_new_language(api, monkeypatch):
    """It was made as if it were English, and it takes a few seconds."""
    sid = film("fr")

    def slow(_text):
        move(api, sid, "fr")
        return "nonsense"
    monkeypatch.setattr(main, "_sentence_es", slow)
    main._segment_es_at(sid, 0)
    assert "text_es" not in json.loads(row(sid)["transcript_json"])[0]


def test_a_transcription_under_way_stops(api):
    """It is being listened to in the wrong language."""
    sid, go = film("fr", srt_source="whisper", model_size="small"), threading.Event()
    jid = main.jobs.start(lambda _jid: go.wait(5), label=f"transcribe:{sid}")
    try:
        move(api, sid, "fr")
        assert sid in main._TR_STOP
        with pytest.raises(main.jobs.JobError):
            main._stop_if_replaced(sid)
    finally:
        go.set()
        main._TR_STOP.discard(sid)
        while main.jobs.get(jid)["status"] == "running":
            time.sleep(0.01)


# ---------- over a page ----------

ASK = "/api/streaming/session?site=web&episode=k3v9x"


def test_over_a_page_it_is_remembered_what_the_page_calls_its_subtitles(api):
    """They are French and it says they are English: to have them again another day they
    are asked for as English."""
    sid = film("fr", source_type="asbplayer", media_path="web:k3v9x", srt_source="web")
    assert api.get(ASK).json().get("label") is None
    move(api, sid, "fr")
    got = api.get(ASK).json()
    assert got["session_id"] == sid and got["label"] == "en"
    api.post("/api/settings", json={"language": "en"})
    move(api, sid, "en")
    assert api.get(ASK).json().get("label") is None, "as the page says"


def test_a_file_of_ones_own_says_nothing_of_what_the_page_has(api):
    sid = film("fr", source_type="asbplayer", media_path="web:k3v9x", srt_source="srt")
    move(api, sid, "fr")
    assert api.get(ASK).json().get("label") is None
