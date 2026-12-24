"""Perfiles de idioma: todo lo específico de un idioma vive aquí.

Un perfil es activable cuando tiene traductor validado (translate_repo).
El francés queda preparado pero inactivo hasta validar su traductor →es.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from . import config

PROFILES = {
    "ca": {
        "name": "Català",
        "wordfreq": "ca",
        "espeak": "ca",
        "spacy": "ca_core_news_sm",
        "whisper_models": config.WHISPER_MODELS,
        "default_whisper": config.DEFAULT_WHISPER,
        "translate_repo": config.TRANSLATE_REPO,
        "translate_dir": "translate-cat-spa",     # compat con instalaciones previas
        "bidix_url": config.BIDIX_URL,
        "bidix_file": "apertium-spa-cat.dix",     # compat
        "forms_url": config.FORMS_URL,
        "wikdict_url": ("https://kaikki.org/eswiktionary/Catal%C3%A1n/"
                        "kaikki.org-dictionary-Catal%C3%A1n.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Catalan/kaikki.org-dictionary-Catalan.jsonl",
        # voz neural Piper (ONNX) para la pronunciación; ruta en rhasspy/piper-voices
        "piper_voice": "ca/ca_ES/upc_ona/x_low/ca_ES-upc_ona-x_low.onnx",
        "sources": [
            {"name": "3Cat", "kind": "tv", "url": "https://www.3cat.cat/3cat/",
             "note": "Series y programas de la TV pública catalana", "note_en": "Series and shows from Catalan public TV"},
            {"name": "3Cat Podcasts", "kind": "pod",
             "url": "https://www.3cat.cat/3cat/podcasts/",
             "note": "Podcasts de Catalunya Ràdio", "note_en": "Podcasts from Catalunya Ràdio"},
        ],
        # idiomas base alternativos: traductor estudio→base (además del es)
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ca-en-ctranslate2",
                   "dir": "translate-cat-eng", "eos": True},
        },
    },
    "fr": {
        "name": "Français",
        "wordfreq": "fr",
        "espeak": "fr",
        "spacy": "fr_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # OPUS-MT fr→es convertido a CTranslate2 (Marian → necesita </s>).
        "translate_repo": "gaudi/opus-mt-fr-es-ctranslate2",
        "translate_eos": True,
        "translate_dir": "translate-fra-spa",
        "bidix_url": ("https://raw.githubusercontent.com/apertium/apertium-fr-es/"
                      "master/apertium-fra-spa.fra-spa.dix"),
        "bidix_file": "apertium-fra-spa.dix",
        "bidix_src": "l",                         # <l>=fra, <r>=spa (fra→spa)
        "forms_url": None,                        # spaCy fr_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Franc%C3%A9s/"
                        "kaikki.org-dictionary-Franc%C3%A9s.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/French/kaikki.org-dictionary-French.jsonl",
        # El bidix (27.000 entradas) y el extracto del Wikcionario español
        # (7.600 palabras) no traen «sournois», «ficeler» ni «kiffer»; WikDict
        # sí (13 MB, del Wikcionario francés vía DBnary, CC BY-SA).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/fr-es.sqlite3"},
        # Argot y coloquial («vénère», «relou», «galère»): las fuentes en
        # español no lo traen. 59 MB comprimidos, una vez (ver slang.py).
        "slang_url": {"es": "https://kaikki.org/dictionary/French/kaikki.org-dictionary-French.jsonl"},
        "piper_voice": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx",
        "sources": [
            {"name": "france.tv", "kind": "tv", "url": "https://www.france.tv/",
             "note": "Televisión pública francesa", "note_en": "French public television"},
            {"name": "Arte.tv", "kind": "tv", "url": "https://www.arte.tv/fr/",
             "note": "Películas, series y documentales gratis",
             "note_en": "Free films, series and documentaries"},
            {"name": "Radio France", "kind": "pod",
             "url": "https://www.radiofrance.fr/podcasts",
             "note": "Podcasts de France Inter, Culture…", "note_en": "Podcasts from France Inter, France Culture…"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-fr-en-ctranslate2",
                   "dir": "translate-fra-eng", "eos": True},
        },
    },
    "en": {
        "name": "English",
        "wordfreq": "en",
        "espeak": "en",
        "spacy": "en_core_web_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": "michaelfeil/ct2fast-opus-mt-en-es",   # OPUS-MT en→es CT2
        "translate_eos": True,
        "translate_dir": "translate-eng-spa",
        "bidix_url": None,                        # sentidos vía Wikcionario
        "bidix_file": "apertium-eng-spa.dix",
        "forms_url": None,                        # spaCy en_core_web_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Ingl%C3%A9s/"
                        "kaikki.org-dictionary-Ingl%C3%A9s.jsonl"),
        # El extracto del Wikcionario español se queda corto con los phrasal
        # verbs y las expresiones («run out of», «put up with»): trae unas 800.
        # WikDict, 24.000 (17 MB, CC BY-SA).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/en-es.sqlite3"},
        "piper_voice": "en/en_US/amy/low/en_US-amy-low.onnx",
        "sources": [
            {"name": "TED Talks", "kind": "tv", "url": "https://www.ted.com/talks",
             "note": "Charlas con subtítulos y transcripción", "note_en": "Talks with subtitles and transcripts"},
            {"name": "Archive.org", "kind": "archive",
             "url": "https://archive.org/details/feature_films",
             "note": "Películas de dominio público", "note_en": "Public-domain films"},
        ],
    },
    "es": {
        "name": "Español",
        "wordfreq": "es",
        "espeak": "es",
        "spacy": "es_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # Estudiar español solo tiene sentido con base inglesa: la base
        # española sería traducir el idioma a sí mismo.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-spa-eng",
        "bidix_url": None,
        "bidix_file": "apertium-spa-eng.dix",
        "forms_url": None,                    # spaCy es_core_news_sm lematiza
        "wikdict_url": None,
        # El extracto inglés de kaikki para el español pesa ~1 GB (el idioma
        # con más entradas del Wikcionario); WikDict empaqueta las mismas
        # traducciones es→en en un sqlite de 11 MB.
        "wikdict_url_en": "https://download.wikdict.com/dictionaries/sqlite/2/es-en.sqlite3",
        "piper_voice": "es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
        "sources": [
            {"name": "RTVE Play", "kind": "tv", "url": "https://www.rtve.es/play/",
             "note": "Televisión pública española: series, documentales y cine, gratis y casi todo con subtítulos",
             "note_en": "Spanish public TV: series, documentaries and films, free and mostly subtitled"},
            {"name": "RTVE Play Radio", "kind": "pod", "url": "https://www.rtve.es/play/radio/",
             "note": "Programas y podcasts de Radio Nacional",
             "note_en": "Shows and podcasts from Spanish national radio"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-es-en-ctranslate2",
                   "dir": "translate-spa-eng", "eos": True},
        },
    },
    "de": {
        "name": "Deutsch",
        "wordfreq": "de",
        "espeak": "de",
        "spacy": "de_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": "gaudi/opus-mt-de-es-ctranslate2",     # OPUS-MT de→es CT2
        "translate_eos": True,
        "translate_dir": "translate-deu-spa",
        "bidix_url": None,
        "bidix_file": "apertium-deu-spa.dix",
        "forms_url": None,                        # spaCy de_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Alem%C3%A1n/"
                        "kaikki.org-dictionary-Alem%C3%A1n.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/German/kaikki.org-dictionary-German.jsonl",
        # El sqlite de WikDict de→es trae 65.544 palabras alemanas; el extracto
        # del Wikcionario español, 3.920. Van los dos: definiciones donde las
        # hay y traducciones para todo lo demás (Kühlschrank, doch, anfangen…).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/de-es.sqlite3"},
        # Género y formas de ~100.000 sustantivos (Wikcionario alemán, CC BY-SA)
        # para mostrar «der Handschuh» al tocar «Handschuhe». Fijado a un commit.
        "noun_lexicon": ("https://raw.githubusercontent.com/gambolputty/german-nouns/"
                         "8386d23dcf1847906f0f2988d3b0b82ef46975aa/german_nouns/nouns.csv"),
        "noun_articles": {"m": "der", "f": "die", "n": "das"},
        "noun_indefinite": {"m": "ein", "f": "eine", "n": "ein"},   # para traducir
        # «Der Film fängt um acht an» es «anfangen», no «fangen»
        "separable_particles": True,
        "separable_purpose": "um {p}zu{v}",   # para traducir: «um aufzustehen»
        "verb_purpose": "um zu {v}",          # y el resto: «um zu wissen»
        "verb_infinitive_check": True,        # «komm» → «kommen» en la clave
        "piper_voice": "de/de_DE/thorsten/medium/de_DE-thorsten-medium.onnx",
        "sources": [
            {"name": "DW", "kind": "tv", "url": "https://www.dw.com/de/",
             "note": "Vídeos y reportajes de la emisora internacional alemana: se ven desde cualquier país, muchos con subtítulos",
             "note_en": "Videos and reports from Germany's international broadcaster: watchable from any country, many subtitled"},
            {"name": "Nachrichtenleicht", "kind": "pod",
             "url": "https://www.deutschlandfunk.de/podcast-nachrichtenleicht-der-wochenrueckblick-in-einfacher-sprache-100.html",
             "note": "Noticias de la semana en alemán sencillo, 5 minutos (Deutschlandfunk). Pega el enlace de la página y se abre el episodio más reciente",
             "note_en": "The week's news in simple German, 5 minutes (Deutschlandfunk). Paste the page link and the latest episode opens"},
            {"name": "ZDF", "kind": "tv", "url": "https://www.zdf.de/",
             "note": "Televisión pública alemana; algunos programas solo se ven desde Alemania",
             "note_en": "German public television; some shows only play from Germany"},
            {"name": "ARD Mediathek", "kind": "tv",
             "url": "https://www.ardmediathek.de/",
             "note": "Televisión pública alemana, con subtítulos; parte del catálogo solo se ve desde Alemania",
             "note_en": "German public television, with subtitles; part of the catalogue only plays from Germany"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-de-en-ctranslate2",
                   "dir": "translate-deu-eng", "eos": True},
        },
    },
    "pt": {
        "name": "Português",
        "wordfreq": "pt",
        "espeak": "pt",                       # espeak-ng: pt = europeo (pt-br = BR)
        "spacy": "pt_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # No existe un OPUS-MT pt→es bilingüe ni un CT2 pre-hecho; se usa el
        # modelo multilingüe romance (itc-itc): se baja el zip Marian y se
        # convierte a CT2 (torch-free) con el token de destino >>spa<<.
        "translate_repo": None,
        "translate_zip": ("https://object.pouta.csc.fi/Tatoeba-MT-models/"
                          "itc-itc/opus-2020-07-07.zip"),
        "translate_token": ">>spa<<",
        "translate_eos": True,
        "translate_dir": "translate-por-spa",
        "bidix_url": None,                    # sentidos vía Wikcionario (español)
        "bidix_file": "apertium-spa-por.dix",
        "forms_url": None,                    # spaCy pt_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Portugu%C3%A9s/"
                        "kaikki.org-dictionary-Portugu%C3%A9s.jsonl"),
        # voz neural europea (pt_PT), no brasileña
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Portuguese/kaikki.org-dictionary-Portuguese.jsonl",
        "piper_voice": "pt/pt_PT/tug%C3%A3o/medium/pt_PT-tug%C3%A3o-medium.onnx",
        "sources": [
            {"name": "RTP Play", "kind": "tv", "url": "https://www.rtp.pt/play/",
             "note": "Televisión pública portuguesa", "note_en": "Portuguese public television"},
            {"name": "RTP Arquivos", "kind": "archive",
             "url": "https://arquivos.rtp.pt/",
             "note": "Archivo histórico de la RTP", "note_en": "RTP's historical archive"},
            {"name": "Antena 1", "kind": "pod",
             "url": "https://www.rtp.pt/antena1/",
             "note": "Radio pública: programas y podcasts", "note_en": "Public radio: shows and podcasts"},
        ],
    },
    "it": {
        "name": "Italiano",
        "wordfreq": "it",
        "espeak": "it",
        "spacy": "it_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # mismo modelo romance multilingüe que el portugués (itc-itc), solo
        # cambia el token de destino; si ya lo bajaste para pt, se reaprovecha
        "translate_repo": None,
        "translate_zip": ("https://object.pouta.csc.fi/Tatoeba-MT-models/"
                          "itc-itc/opus-2020-07-07.zip"),
        "translate_token": ">>spa<<",
        "translate_eos": True,
        "translate_dir": "translate-ita-spa",
        "bidix_url": None,                    # sentidos vía Wikcionario (español)
        "bidix_file": "apertium-spa-ita.dix",
        "forms_url": None,                    # spaCy it_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Italiano/"
                        "kaikki.org-dictionary-Italiano.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Italian/kaikki.org-dictionary-Italian.jsonl",
        "piper_voice": "it/it_IT/paola/medium/it_IT-paola-medium.onnx",
        "sources": [
            {"name": "RaiPlay", "kind": "tv", "url": "https://www.raiplay.it/",
             "note": "Televisión pública italiana", "note_en": "Italian public television"},
            {"name": "RaiPlay Sound", "kind": "pod",
             "url": "https://www.raiplaysound.it/",
             "note": "Radio y podcasts de la RAI", "note_en": "RAI radio and podcasts"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-it-en-ctranslate2",
                   "dir": "translate-ita-eng", "eos": True},
        },
    },
    "ru": {
        "name": "Русский",
        "wordfreq": "ru",
        "espeak": "ru",
        "spacy": "ru_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # No hay OPUS-MT ru→es en CT2 ni zip Marian en Tatoeba (comprobado:
        # rus-spa/ da 404). Este idioma solo ofrece base inglesa; en cuanto
        # exista un ru→es se añade aquí y bases() lo recoge solo.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-rus-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-rus.dix",
        "forms_url": None,                    # spaCy ru_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Ruso/"
                        "kaikki.org-dictionary-Ruso.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Russian/kaikki.org-dictionary-Russian.jsonl",
        "piper_voice": "ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx",
        "sources": [],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ru-en-ctranslate2",
                   "dir": "translate-rus-eng", "eos": True},
        },
    },
    "nl": {
        "name": "Nederlands",
        "wordfreq": "nl",
        "espeak": "nl",
        "spacy": "nl_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # Solo base inglesa: no hay CT2 nl→es pre-hecho ni zip Marian en
        # Tatoeba (nld-spa/ da 404). El nl→en sí existe convertido.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-nld-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-nld.dix",
        "forms_url": None,                    # spaCy nl_core_news_sm lematiza
        "wikdict_url": ("https://kaikki.org/eswiktionary/Neerland%C3%A9s/"
                        "kaikki.org-dictionary-Neerland%C3%A9s.jsonl"),
        # glosas en inglés (Wikcionario EN vía kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Dutch/kaikki.org-dictionary-Dutch.jsonl",
        "piper_voice": "nl/nl_NL/mls/medium/nl_NL-mls-medium.onnx",
        "sources": [
            {"name": "NPO Start", "kind": "tv", "url": "https://npo.nl/start",
             "note": "Televisión pública neerlandesa",
             "note_en": "Dutch public television"},
            {"name": "VRT MAX", "kind": "tv", "url": "https://www.vrt.be/vrtmax/",
             "note": "Televisión pública flamenca (Bélgica)",
             "note_en": "Flemish public television (Belgium)"},
            {"name": "NPO Radio 1", "kind": "pod",
             "url": "https://www.nporadio1.nl/podcasts",
             "note": "Podcasts de la radio pública",
             "note_en": "Podcasts from Dutch public radio"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-nl-en-ctranslate2",
                   "dir": "translate-nld-eng", "eos": True},
        },
    },
    "zh": {
        "name": "中文",
        "wordfreq": "zh",
        "espeak": "cmn",
        # OBLIGATORIO, no opcional como en los demás: el chino no separa las
        # palabras con espacios, así que sin este modelo el tokenizador de
        # reserva devuelve la frase entera como un solo token y no hay nada
        # que minar. Ver docs/adding-a-language.md.
        "spacy": "zh_core_web_sm",
        "spacy_required": True,
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # sin zh→es: Tatoeba no tiene zho-spa (404) ni hay CT2 pre-hecho
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-zho-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-zho.dix",
        "forms_url": None,
        "wikdict_url": None,                  # las glosas de kaikki son es→X
        # CC-CEDICT, el de los estudiantes de chino: 4 MB. El extracto del
        # Wikcionario inglés pesa 1,16 GB
        "wikdict_url_en": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip",
        "piper_voice": "zh/zh_CN/huayan/medium/zh_CN-huayan-medium.onnx",
        "sources": [
            {"name": "CCTV 央视网", "kind": "tv", "url": "https://tv.cctv.com/",
             "note": "Televisión pública china", "note_en": "Chinese public television"},
            {"name": "Bilibili", "kind": "tv", "url": "https://www.bilibili.com/",
             "note": "Vídeos con subtítulos, muy usado para inmersión",
             "note_en": "Videos with subtitles, an immersion staple"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-zh-en-ctranslate2",
                   "dir": "translate-zho-eng", "eos": True},
        },
    },
    "ja": {
        "name": "日本語",
        # wordfreq necesita MeCab para el japonés; sin él devuelve 0 para todo
        # y la recomendación i+1 se apaga en silencio. De ahí wordfreq[cjk].
        "wordfreq": "ja",
        "espeak": "ja",
        # obligatorio: el japonés tampoco separa palabras con espacios
        "spacy": "ja_core_news_sm",
        "spacy_required": True,
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": None,           # no hay ja→es en CT2
        "translate_zip": None,
        "translate_dir": "translate-jpn-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-jpn.dix",
        "forms_url": None,
        "wikdict_url": None,
        "wikdict_url_en": ("https://kaikki.org/dictionary/Japanese/"
                           "kaikki.org-dictionary-Japanese.jsonl"),
        # Sin voz, y no por falta de modelo: existe ja_JA-hi_fi_captain, pero usa
        # phoneme_type "japanese", que necesita piper>=1.7 MÁS el fonemizador
        # pyopenjtalk-plus. Ese paquete no publica rueda para macOS Apple
        # Silicon, así que añadirlo obligaría a compilar C++ en la mayoría de
        # los Mac de hoy y reventaría la instalación para todos. Ver
        # docs/adding-a-language.md.
        "piper_voice": None,              # rhasspy/piper-voices no trae ja
        "sources": [
            {"name": "NHK", "kind": "tv", "url": "https://www.nhk.or.jp/",
             "note": "Televisión pública japonesa",
             "note_en": "Japanese public broadcaster"},
            {"name": "NHK ラジオ", "kind": "pod",
             "url": "https://www.nhk.or.jp/radio/",
             "note": "Radio y podcasts de la NHK",
             "note_en": "NHK radio and podcasts"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ja-en-ctranslate2",
                   "dir": "translate-jpn-eng", "eos": True},
        },
    },
    "ko": {
        "name": "한국어",
        "wordfreq": "ko",                 # MeCab-ko, vía wordfreq[cjk]
        # ko_core_news_sm encadena morfemas en el lema (영화+를); el estado de
        # la palabra se guarda por lema, así que nos quedamos con el primero
        "lemma_split": "+",
        "espeak": "ko",
        "spacy": "ko_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": None,           # no hay ko→es en CT2
        "translate_zip": None,
        "translate_dir": "translate-kor-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-kor.dix",
        "forms_url": None,
        "wikdict_url": None,
        "wikdict_url_en": ("https://kaikki.org/dictionary/Korean/"
                           "kaikki.org-dictionary-Korean.jsonl"),
        "piper_voice": "ko/ko_KR/kss/medium/ko_KR-kss-medium.onnx",
        "sources": [
            {"name": "KBS", "kind": "tv", "url": "https://www.kbs.co.kr/",
             "note": "Televisión pública coreana",
             "note_en": "Korean public broadcaster"},
            {"name": "EBS", "kind": "tv", "url": "https://www.ebs.co.kr/",
             "note": "Cadena educativa pública",
             "note_en": "Public educational channel"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ko-en-ctranslate2",
                   "dir": "translate-kor-eng", "eos": True},
        },
    },
    "yue": {
        "name": "粵語",
        # No hay lista de frecuencias cantonesa: wordfreq solo trae "zh". Sirve
        # (el chino cubre el carácter tradicional y hasta palabras propias del
        # cantonés: 睇 3.38, 唔 4.10) pero son frecuencias de chino en general,
        # así que subestima lo que en cantonés hablado es cotidiano. La
        # recomendación funciona, con ese sesgo. Ver docs/adding-a-language.md.
        "wordfreq": "zh",
        "espeak": "yue",
        # zh_core_web_sm segmenta cantonés escrito de forma aproximada: está
        # entrenado en mandarín. Es lo mejor que hay y sin él no habría nada
        # que minar, porque el chino no separa palabras con espacios.
        "spacy": "zh_core_web_sm",
        "spacy_required": True,
        # Whisper genérico transcribe cantonés como si fuera mandarín; estos
        # están afinados para cantonés y ya vienen en CTranslate2.
        "whisper_models": {
            "yue-small": "JackyHoCL/whisper-small-cantonese-yue-english-ct2",
            "yue-large": "JackyHoCL/whisper-large-v3-turbo-cantonese-yue-english-ct2",
            "large-v3": "large-v3",
        },
        "default_whisper": "yue-small",
        # Ni OPUS-MT ni Tatoeba tienen cantonés (yue-eng/ da 404). NLLB-200 sí
        # lo cubre como yue_Hant, y hay conversión CTranslate2 hecha.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-yue-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-yue.dix",
        "forms_url": None,
        "wikdict_url": None,
        # CC-Canto trae lo propio del cantonés y se usa con CC-CEDICT, que trae
        # lo demás. El extracto del Wikcionario son solo pronunciaciones: las
        # palabras cantonesas están en el del chino
        "wikdict_url_en": "https://cantonese.org/cccanto-170202.zip",
        "wikdict_extra": {"en": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"},
        "piper_voice": None,                  # rhasspy/piper-voices no trae yue
        "sources": [
            {"name": "RTHK 香港電台", "kind": "tv", "url": "https://www.rthk.hk/",
             "note": "Radiotelevisión pública de Hong Kong",
             "note_en": "Hong Kong public broadcaster"},
            {"name": "RTHK Podcasts", "kind": "pod",
             "url": "https://www.rthk.hk/podcast",
             "note": "Programas de radio en cantonés",
             "note_en": "Radio shows in Cantonese"},
        ],
        "translate_bases": {
            "en": {"repo": "JustFrederik/nllb-200-distilled-600M-ct2-int8",
                   "dir": "translate-nllb-600m",
                   "nllb": {"src": "yue_Hant", "tgt": "eng_Latn"}},
        },
    },
}

# nombres de los idiomas base para la UI
BASE_NAMES = {"es": "Español", "en": "English"}

# Códigos ISO 639-2 con que algunos sitios etiquetan los subtítulos: ARD
# Mediathek los da como «deu», y buscando solo «de» no se encontraban nunca.
_ISO3 = {"de": ("deu", "ger"), "es": ("spa",), "ca": ("cat",), "fr": ("fra", "fre"),
         "en": ("eng",), "pt": ("por",), "it": ("ita",), "ru": ("rus",),
         "nl": ("nld", "dut"), "zh": ("zho", "chi", "cmn"), "ja": ("jpn",),
         "ko": ("kor",), "yue": ("yue",)}


def sub_tags(code: str) -> list[str]:
    """Etiquetas de subtítulos que valen para un idioma: «de», «deu», «ger»."""
    return [code, *(t for t in _ISO3.get(code, ()) if t != code)]


def has_spanish_base(code: str) -> bool:
    """¿Existe traductor de este idioma al español? No todos lo tienen: para
    el ruso no hay ni CT2 pre-hecho ni zip Marian en Tatoeba."""
    p = PROFILES.get(code) or {}
    return bool(p.get("translate_repo") or p.get("translate_zip"))


def available(code: str) -> bool:
    """Activable si tiene traductor a CUALQUIER base, no solo al español."""
    p = PROFILES.get(code)
    return bool(p and (has_spanish_base(code) or p.get("translate_bases")))


def activable() -> list[str]:
    return [c for c in PROFILES if available(c)]


_HELD: ContextVar[str] = ContextVar("held", default="")


@contextmanager
def held(code: str):
    """Mientras dure, el idioma activo es este y no se vuelve a leer del disco:
    para lo que lo pregunta por cada una de miles de palabras."""
    token = _HELD.set(code)
    try:
        yield
    finally:
        _HELD.reset(token)


def active_code() -> str:
    if _HELD.get():
        return _HELD.get()
    try:
        s = config.read_settings()
        code = s.get("language", "ca")
    except Exception:
        code = "ca"
    return code if available(code) else "ca"


def profile() -> dict:
    return PROFILES[active_code()]


def bases(code: str | None = None) -> list[str]:
    """Idiomas base disponibles para un idioma de estudio.

    El español ya no se da por hecho: un idioma sin traductor →es (el ruso)
    solo ofrece las bases que declare en translate_bases.
    """
    c = code or active_code()
    p = PROFILES.get(c) or {}
    out = ["es"] if has_spanish_base(c) else []
    out += [b for b in (p.get("translate_bases") or {}) if b not in out]
    return out or ["es"]


def base_code() -> str:
    """Idioma base activo (al que se traduce).

    "auto" (por defecto en instalaciones nuevas) sigue al idioma de interfaz:
    solo quien tenga la interfaz en español traduce a español, el resto a
    inglés. Antes el español era el valor por defecto para todo el mundo, lo
    que no tiene sentido para quien llega desde un README en inglés.

    Si el valor guardado no existe para el idioma de estudio actual, cae a la
    primera base que sí exista — que no siempre es el español.
    """
    try:
        s = config.read_settings()
        b = s.get("base_language", "auto")
        if b == "auto":
            b = "es" if s.get("ui_lang") == "es" else "en"
    except Exception:
        b = "en"
    avail = bases(active_code())
    return b if b in avail else avail[0]


def translate_spec() -> dict:
    """repo/dir/eos del traductor del par (estudio, base) activo."""
    return spec_of(profile(), base_code())


def spec_of(p: dict, base: str) -> dict:
    """repo/dir/eos del traductor de un perfil hacia un idioma base."""
    alt = (p.get("translate_bases") or {}).get(base)
    if alt:
        return alt
    return {"repo": p.get("translate_repo"), "zip": p.get("translate_zip"),
            "token": p.get("translate_token"), "dir": p["translate_dir"],
            "eos": bool(p.get("translate_eos"))}


def spanish_sources_active() -> bool:
    """Las acepciones Apertium y las glosas del Wikcionario son fuentes en
    español: solo tienen sentido con base es."""
    return base_code() == "es"
