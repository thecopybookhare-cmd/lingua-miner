"""Language profiles: everything specific to a language lives here.

A profile can be activated when it has a validated translator (translate_repo).
French is set up but inactive until its →es translator is validated.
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
        "translate_dir": "translate-cat-spa",     # compat with earlier installs
        "bidix_url": config.BIDIX_URL,
        "bidix_file": "apertium-spa-cat.dix",     # compat
        "forms_url": config.FORMS_URL,
        "wikdict_url": ("https://kaikki.org/eswiktionary/Catal%C3%A1n/"
                        "kaikki.org-dictionary-Catal%C3%A1n.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Catalan/kaikki.org-dictionary-Catalan.jsonl",
        # Piper neural voice (ONNX) for pronunciation; path in rhasspy/piper-voices
        "piper_voice": "ca/ca_ES/upc_ona/x_low/ca_ES-upc_ona-x_low.onnx",
        "sources": [
            {"name": "3Cat", "kind": "tv",
             "url": "https://www.3cat.cat/3cat/",
             "note": "Series, películas y programas de la televisión pública catalana",
             "note_en": "Series, films and shows from Catalan public TV"},
            {"name": "À Punt", "kind": "tv",
             "url": "https://www.apuntmedia.es/",
             "note": "Televisión pública valenciana: series, noticias y documentales",
             "note_en": "Valencian public TV: series, news and documentaries"},
            {"name": "IB3", "kind": "tv",
             "url": "https://totib3.org/",
             "note": "Televisión pública balear, en el catalán de las islas",
             "note_en": "Balearic public TV, in the Catalan of the islands"},
            {"name": "RTVA", "kind": "tv",
             "url": "https://www.rtva.ad/",
             "note": "Informativos y programas de la televisión de Andorra",
             "note_en": "News and shows from Andorran TV"},
            {"name": "betevé", "kind": "tv",
             "url": "https://beteve.cat/",
             "note": "Televisión de Barcelona: noticias, cultura y entrevistas",
             "note_en": "Barcelona's local TV: news, culture and interviews"},
            {"name": "SX3", "kind": "tv",
             "url": "https://www.3cat.cat/tv3/sx3/",
             "note": "Dibujos y series infantiles, más fáciles de seguir",
             "note_en": "Cartoons and children's series, easier to follow"},
            {"name": "VilaWeb TV", "kind": "film",
             "url": "https://www.vilaweb.cat/tv/",
             "note": "Reportajes y entrevistas sobre cultura",
             "note_en": "Reports and interviews about culture"},
            {"name": "3Cat Podcasts", "kind": "pod",
             "url": "https://www.3cat.cat/3cat/podcasts/",
             "note": "Podcasts de Catalunya Ràdio",
             "note_en": "Podcasts from Catalunya Ràdio"},
        ],
        # alternative base languages: study→base translator (besides es)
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
        # OPUS-MT fr→es converted to CTranslate2 (Marian → needs </s>).
        "translate_repo": "gaudi/opus-mt-fr-es-ctranslate2",
        "translate_eos": True,
        "translate_dir": "translate-fra-spa",
        "bidix_url": ("https://raw.githubusercontent.com/apertium/apertium-fr-es/"
                      "master/apertium-fra-spa.fra-spa.dix"),
        "bidix_file": "apertium-fra-spa.dix",
        "bidix_src": "l",                         # <l>=fra, <r>=spa (fra→spa)
        "forms_url": None,                        # spaCy fr_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Franc%C3%A9s/"
                        "kaikki.org-dictionary-Franc%C3%A9s.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/French/kaikki.org-dictionary-French.jsonl",
        # The bidix (27,000 entries) and the Spanish Wiktionary extract
        # (7,600 words) don't have «sournois», «ficeler» or «kiffer»; WikDict
        # does (13 MB, from the French Wiktionary via DBnary, CC BY-SA).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/fr-es.sqlite3"},
        # Slang and colloquial («vénère», «relou», «galère»): the Spanish-language
        # sources don't have it. 59 MB compressed, once (see slang.py).
        "slang_url": {"es": "https://kaikki.org/dictionary/French/kaikki.org-dictionary-French.jsonl"},
        "piper_voice": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx",
        "sources": [
            {"name": "Arte.tv", "kind": "tv",
             "url": "https://www.arte.tv/fr/",
             "note": "Documentales, series y cine gratis, con subtítulos; algunos no se ven en todos los países",
             "note_en": "Free documentaries, series and films, subtitled; some don't play in every country"},
            {"name": "franceinfo", "kind": "tv",
             "url": "https://www.franceinfo.fr/replay-jt/",
             "note": "Los telediarios de France 2 y France 3, enteros y con subtítulos",
             "note_en": "The France 2 and France 3 news, in full and subtitled"},
            {"name": "france.tv", "kind": "tv",
             "url": "https://www.france.tv/",
             "note": "Televisión pública francesa; pide cuenta gratuita y una parte solo se ve desde Francia",
             "note_en": "French public TV; needs a free account, and part of it only plays from France"},
            {"name": "TV5MONDE", "kind": "learn",
             "url": "https://apprendre.tv5monde.com/fr",
             "note": "Vídeos cortos para aprender francés, ordenados por nivel",
             "note_en": "Short videos for learning French, sorted by level"},
            {"name": "Lumni", "kind": "learn",
             "url": "https://www.lumni.fr/toutes-les-videos",
             "note": "Vídeos educativos para estudiantes, de primaria a bachillerato",
             "note_en": "Educational videos for school students of every age"},
            {"name": "ONF", "kind": "film",
             "url": "https://www.onf.ca/",
             "note": "Cine y animación de Canadá en francés, gratis",
             "note_en": "Films and animation from Canada in French, free"},
            {"name": "INA", "kind": "archive",
             "url": "https://www.ina.fr/",
             "note": "El archivo de la televisión y la radio francesas",
             "note_en": "The archive of French TV and radio"},
            {"name": "Euronews", "kind": "tv",
             "url": "https://fr.euronews.com/video",
             "note": "Noticias en vídeos de un minuto",
             "note_en": "News in one-minute videos"},
            {"name": "Radio France", "kind": "pod",
             "url": "https://www.radiofrance.fr/podcasts",
             "note": "Podcasts de France Inter, France Culture…",
             "note_en": "Podcasts from France Inter, France Culture…"},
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
        "bidix_url": None,                        # senses via Wiktionary
        "bidix_file": "apertium-eng-spa.dix",
        "forms_url": None,                        # spaCy en_core_web_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Ingl%C3%A9s/"
                        "kaikki.org-dictionary-Ingl%C3%A9s.jsonl"),
        # The Spanish Wiktionary extract falls short on phrasal verbs and
        # expressions («run out of», «put up with»): it has about 800. WikDict,
        # 24,000 (17 MB, CC BY-SA).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/en-es.sqlite3"},
        # English explained in English, for the cards with only the definition: Open English
        # WordNet (9 MB, WordNet licence and CC BY 4.0). Only downloaded for them.
        "definitions_url": ("https://github.com/globalwordnet/english-wordnet/releases/download/"
                            "2026-edition/english-wordnet-2026-json.zip"),
        "piper_voice": "en/en_US/amy/low/en_US-amy-low.onnx",
        "sources": [
            {"name": "TED Talks", "kind": "tv",
             "url": "https://www.ted.com/talks",
             "note": "Charlas de 5 a 20 minutos con subtítulos",
             "note_en": "Talks of 5 to 20 minutes with subtitles"},
            {"name": "The Guardian", "kind": "film",
             "url": "https://www.theguardian.com/documentaries",
             "note": "Documentales premiados, con subtítulos",
             "note_en": "Award-winning documentaries, with subtitles"},
            {"name": "PBS NewsHour", "kind": "tv",
             "url": "https://www.pbs.org/newshour/",
             "note": "El informativo de la televisión pública de Estados Unidos",
             "note_en": "The news programme of US public TV"},
            {"name": "Democracy Now!", "kind": "tv",
             "url": "https://www.democracynow.org/",
             "note": "Una hora diaria de noticias y entrevistas, con subtítulos",
             "note_en": "An hour of news and interviews every day, with subtitles"},
            {"name": "BBC Learning English", "kind": "learn",
             "url": "https://www.bbc.co.uk/learningenglish",
             "note": "Vídeos y audios de la BBC para aprender inglés",
             "note_en": "BBC videos and audio for learning English"},
            {"name": "Aeon", "kind": "film",
             "url": "https://aeon.co/videos",
             "note": "Cortos documentales sobre ciencia, arte e ideas",
             "note_en": "Short documentaries on science, art and ideas"},
            {"name": "NASA+", "kind": "tv",
             "url": "https://plus.nasa.gov/",
             "note": "Series y documentales de la NASA, gratis",
             "note_en": "Series and documentaries from NASA, free"},
            {"name": "NFB", "kind": "film",
             "url": "https://www.nfb.ca/",
             "note": "Cine y animación de Canadá, gratis y con subtítulos",
             "note_en": "Films and animation from Canada, free and subtitled"},
            {"name": "Archive.org", "kind": "archive",
             "url": "https://archive.org/details/feature_films",
             "note": "Películas de dominio público",
             "note_en": "Public-domain films"},
        ],
    },
    "es": {
        "name": "Español",
        "wordfreq": "es",
        "espeak": "es",
        "spacy": "es_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # Studying Spanish only makes sense with an English base: the Spanish base
        # would be translating the language into itself.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-spa-eng",
        "bidix_url": None,
        "bidix_file": "apertium-spa-eng.dix",
        "forms_url": None,                    # spaCy es_core_news_sm lemmatises
        "wikdict_url": None,
        # kaikki's English extract for Spanish weighs ~1 GB (the language with
        # most entries in Wiktionary); WikDict packs the same es→en translations
        # into an 11 MB sqlite.
        "wikdict_url_en": "https://download.wikdict.com/dictionaries/sqlite/2/es-en.sqlite3",
        "verb_purpose": "para {v}",           # «quedar» alone came out as "We're here."
        "piper_voice": "es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
        "sources": [
            {"name": "RTVE Play", "kind": "tv",
             "url": "https://www.rtve.es/play/",
             "note": "Series, cine y documentales con subtítulos; una parte solo se ve desde España",
             "note_en": "Series, films and documentaries with subtitles; part of it only plays from Spain"},
            {"name": "DW Español", "kind": "tv",
             "url": "https://www.dw.com/es/",
             "note": "Reportajes y documentales con subtítulos, desde cualquier país",
             "note_en": "Reports and documentaries with subtitles, from any country"},
            {"name": "RTVCPlay", "kind": "tv",
             "url": "https://rtvcplay.co/",
             "note": "Series y documentales de la televisión pública de Colombia",
             "note_en": "Series and documentaries from Colombian public TV"},
            {"name": "Canal Once", "kind": "tv",
             "url": "https://canalonce.mx/",
             "note": "Televisión pública mexicana: cultura, series y entrevistas",
             "note_en": "Mexican public TV: culture, series and interviews"},
            {"name": "Euronews", "kind": "tv",
             "url": "https://es.euronews.com/video",
             "note": "Noticias en vídeos de un minuto",
             "note_en": "News in one-minute videos"},
            {"name": "Radio Ambulante", "kind": "pod",
             "url": "https://radioambulante.org/",
             "note": "Historias reales de toda América Latina",
             "note_en": "True stories from all over Latin America"},
            {"name": "RTVE Play Radio", "kind": "pod",
             "url": "https://www.rtve.es/play/radio/",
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
        "forms_url": None,                        # spaCy de_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Alem%C3%A1n/"
                        "kaikki.org-dictionary-Alem%C3%A1n.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/German/kaikki.org-dictionary-German.jsonl",
        # WikDict's de→es sqlite has 65,544 German words; the Spanish Wiktionary
        # extract, 3,920. Both are used: definitions where there are any and
        # translations for everything else (Kühlschrank, doch, anfangen…).
        "wikdict_extra": {"es": "https://download.wikdict.com/dictionaries/sqlite/2/de-es.sqlite3"},
        # Gender and forms of ~100,000 nouns (German Wiktionary, CC BY-SA) to show
        # «der Handschuh» when «Handschuhe» is tapped. Pinned to a commit.
        "noun_lexicon": ("https://raw.githubusercontent.com/gambolputty/german-nouns/"
                         "8386d23dcf1847906f0f2988d3b0b82ef46975aa/german_nouns/nouns.csv"),
        "noun_articles": {"m": "der", "f": "die", "n": "das"},
        "noun_indefinite": {"m": "ein", "f": "eine", "n": "ein"},   # for translating
        # «Der Film fängt um acht an» is «anfangen», not «fangen»
        "separable_particles": True,
        "separable_purpose": "um {p}zu{v}",   # for translating: «um aufzustehen»
        "verb_purpose": "um zu {v}",          # and the rest: «um zu wissen»
        "verb_infinitive_check": True,        # «komm» → «kommen» in the key
        "piper_voice": "de/de_DE/thorsten/medium/de_DE-thorsten-medium.onnx",
        "sources": [
            {"name": "DW Deutsch lernen", "kind": "learn",
             "url": "https://learngerman.dw.com/de/",
             "note": "Cursos en vídeo gratis, como «Nicos Weg», desde cero",
             "note_en": "Free video courses such as “Nicos Weg”, from scratch"},
            {"name": "DW", "kind": "tv",
             "url": "https://www.dw.com/de/",
             "note": "Reportajes que se ven desde cualquier país, muchos con subtítulos",
             "note_en": "Reports you can watch from any country, many subtitled"},
            {"name": "Arte.tv", "kind": "tv",
             "url": "https://www.arte.tv/de/",
             "note": "Documentales, series y cine gratis, con subtítulos; algunos no se ven en todos los países",
             "note_en": "Free documentaries, series and films, subtitled; some don't play in every country"},
            {"name": "tagesschau", "kind": "tv",
             "url": "https://www.tagesschau.de/multimedia",
             "note": "El telediario más visto de Alemania, en 15 minutos",
             "note_en": "Germany's most watched news, in 15 minutes"},
            {"name": "ZDF", "kind": "tv",
             "url": "https://www.zdf.de/",
             "note": "Series y programas; algunos solo se ven desde Alemania",
             "note_en": "Series and shows; some only play from Germany"},
            {"name": "ARD Mediathek", "kind": "tv",
             "url": "https://www.ardmediathek.de/",
             "note": "Televisión pública con subtítulos; una parte solo se ve desde Alemania",
             "note_en": "Public TV with subtitles; part of it only plays from Germany"},
            {"name": "KiKA", "kind": "tv",
             "url": "https://www.kika.de/",
             "note": "Televisión infantil pública, más fácil de seguir",
             "note_en": "Public children's TV, easier to follow"},
            {"name": "Euronews", "kind": "tv",
             "url": "https://de.euronews.com/video",
             "note": "Noticias en vídeos de un minuto",
             "note_en": "News in one-minute videos"},
            {"name": "Nachrichtenleicht", "kind": "pod",
             "url": "https://www.deutschlandfunk.de/podcast-nachrichtenleicht-der-wochenrueckblick-in-einfacher-sprache-100.html",
             "note": "Las noticias de la semana en alemán sencillo, 5 minutos",
             "note_en": "The week's news in simple German, 5 minutes"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-de-en-ctranslate2",
                   "dir": "translate-deu-eng", "eos": True},
        },
    },
    "pt": {
        "name": "Português",
        "wordfreq": "pt",
        "espeak": "pt",                       # espeak-ng: pt = European (pt-br = BR)
        "spacy": "pt_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # There is no bilingual OPUS-MT pt→es nor a ready-made CT2; the Romance
        # multilingual model (itc-itc) is used: the Marian zip is downloaded and
        # converted to CT2 (torch-free) with the target token >>spa<<.
        "translate_repo": None,
        "translate_zip": ("https://object.pouta.csc.fi/Tatoeba-MT-models/"
                          "itc-itc/opus-2020-07-07.zip"),
        "translate_token": ">>spa<<",
        "translate_eos": True,
        "translate_dir": "translate-por-spa",
        "bidix_url": None,                    # senses via Wiktionary (Spanish)
        "bidix_file": "apertium-spa-por.dix",
        "forms_url": None,                    # spaCy pt_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Portugu%C3%A9s/"
                        "kaikki.org-dictionary-Portugu%C3%A9s.jsonl"),
        # European neural voice (pt_PT), not Brazilian
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Portuguese/kaikki.org-dictionary-Portuguese.jsonl",
        "piper_voice": "pt/pt_PT/tug%C3%A3o/medium/pt_PT-tug%C3%A3o-medium.onnx",
        "sources": [
            {"name": "RTP Play", "kind": "tv",
             "url": "https://www.rtp.pt/play/",
             "note": "Televisión pública portuguesa; algunos programas solo se ven desde Portugal",
             "note_en": "Portuguese public TV; some shows only play from Portugal"},
            {"name": "TV Brasil", "kind": "tv",
             "url": "https://tvbrasil.ebc.com.br/",
             "note": "Televisión pública de Brasil: noticias, cultura e infantiles",
             "note_en": "Brazilian public TV: news, culture and children's shows"},
            {"name": "RTP Ensina", "kind": "learn",
             "url": "https://ensina.rtp.pt/",
             "note": "Vídeos cortos sobre historia, ciencia y literatura",
             "note_en": "Short videos on history, science and literature"},
            {"name": "RTP Arquivos", "kind": "archive",
             "url": "https://arquivos.rtp.pt/",
             "note": "Décadas de televisión portuguesa, gratis",
             "note_en": "Decades of Portuguese TV, free"},
            {"name": "Euronews", "kind": "tv",
             "url": "https://pt.euronews.com/video",
             "note": "Noticias en vídeos de un minuto",
             "note_en": "News in one-minute videos"},
            {"name": "Antena 1", "kind": "pod",
             "url": "https://www.rtp.pt/antena1/",
             "note": "Radio pública portuguesa: programas y podcasts",
             "note_en": "Portuguese public radio: shows and podcasts"},
        ],
    },
    "it": {
        "name": "Italiano",
        "wordfreq": "it",
        "espeak": "it",
        "spacy": "it_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # same Romance multilingual model as Portuguese (itc-itc), only the target
        # token changes; if you already downloaded it for pt, it is reused
        "translate_repo": None,
        "translate_zip": ("https://object.pouta.csc.fi/Tatoeba-MT-models/"
                          "itc-itc/opus-2020-07-07.zip"),
        "translate_token": ">>spa<<",
        "translate_eos": True,
        "translate_dir": "translate-ita-spa",
        "bidix_url": None,                    # senses via Wiktionary (Spanish)
        "bidix_file": "apertium-spa-ita.dix",
        "forms_url": None,                    # spaCy it_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Italiano/"
                        "kaikki.org-dictionary-Italiano.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Italian/kaikki.org-dictionary-Italian.jsonl",
        "piper_voice": "it/it_IT/paola/medium/it_IT-paola-medium.onnx",
        "sources": [
            {"name": "RaiPlay", "kind": "tv",
             "url": "https://www.raiplay.it/",
             "note": "Televisión pública italiana; muchas series piden cuenta o verse desde Italia",
             "note_en": "Italian public TV; many series ask for an account or play only from Italy"},
            {"name": "Arte.tv", "kind": "tv",
             "url": "https://www.arte.tv/it/",
             "note": "Documentales, series y cine gratis, con subtítulos; algunos no se ven en todos los países",
             "note_en": "Free documentaries, series and films, subtitled; some don't play in every country"},
            {"name": "RSI", "kind": "tv",
             "url": "https://www.rsi.ch/play/tv",
             "note": "Televisión suiza en italiano; las series, solo desde Suiza",
             "note_en": "Swiss TV in Italian; series only play from Switzerland"},
            {"name": "La7", "kind": "tv",
             "url": "https://www.la7play.it/",
             "note": "Noticias, debates y programas de actualidad",
             "note_en": "News, debates and current affairs"},
            {"name": "Sky TG24", "kind": "tv",
             "url": "https://tg24.sky.it/video",
             "note": "Noticias en vídeos cortos",
             "note_en": "News in short videos"},
            {"name": "Euronews", "kind": "tv",
             "url": "https://it.euronews.com/video",
             "note": "Noticias en vídeos de un minuto",
             "note_en": "News in one-minute videos"},
            {"name": "RaiPlay Sound", "kind": "pod",
             "url": "https://www.raiplaysound.it/",
             "note": "Radio, podcasts y audiolibros de la RAI",
             "note_en": "RAI radio, podcasts and audiobooks"},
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
        # There is no OPUS-MT ru→es in CT2 nor a Marian zip on Tatoeba (checked:
        # rus-spa/ returns 404). This language only offers an English base; as
        # soon as a ru→es exists it is added here and bases() picks it up.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-rus-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-rus.dix",
        "forms_url": None,                    # spaCy ru_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Ruso/"
                        "kaikki.org-dictionary-Ruso.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Russian/kaikki.org-dictionary-Russian.jsonl",
        "piper_voice": "ru/ru_RU/irina/medium/ru_RU-irina-medium.onnx",
        "sources": [
            {"name": "Rutube", "kind": "tv",
             "url": "https://rutube.ru/",
             "note": "Vídeos de todo tipo, muchos con subtítulos en ruso",
             "note_en": "Videos of every kind, many with Russian subtitles"},
            {"name": "DW на русском", "kind": "tv",
             "url": "https://www.dw.com/ru/",
             "note": "Noticias y reportajes con subtítulos, desde Alemania",
             "note_en": "News and reports with subtitles, from Germany"},
            {"name": "Настоящее Время", "kind": "tv",
             "url": "https://www.currenttime.tv/",
             "note": "Noticias y documentales en ruso, hechos fuera de Rusia",
             "note_en": "News and documentaries in Russian, made outside Russia"},
            {"name": "ПостНаука", "kind": "learn",
             "url": "https://postnauka.org/video",
             "note": "Científicos que explican su tema en 15 minutos",
             "note_en": "Scientists explaining their subject in 15 minutes"},
            {"name": "Мосфильм", "kind": "film",
             "url": "https://www.mosfilm.ru/cinema/",
             "note": "Películas clásicas del estudio, algunas de pago",
             "note_en": "The studio's classic films, some of them paid"},
            {"name": "Смотрим", "kind": "tv",
             "url": "https://smotrim.ru/",
             "note": "Series, cine y programas de la televisión estatal rusa",
             "note_en": "Series, films and shows from Russian state TV"},
        ],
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
        # English base only: there is no ready-made CT2 nl→es nor a Marian zip on
        # Tatoeba (nld-spa/ returns 404). nl→en does exist converted.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-nld-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-nld.dix",
        "forms_url": None,                    # spaCy nl_core_news_sm lemmatises
        "wikdict_url": ("https://kaikki.org/eswiktionary/Neerland%C3%A9s/"
                        "kaikki.org-dictionary-Neerland%C3%A9s.jsonl"),
        # glosses in English (EN Wiktionary via kaikki)
        "wikdict_url_en": "https://kaikki.org/dictionary/Dutch/kaikki.org-dictionary-Dutch.jsonl",
        "piper_voice": "nl/nl_NL/mls/medium/nl_NL-mls-medium.onnx",
        "sources": [
            {"name": "NPO Start", "kind": "tv",
             "url": "https://npo.nl/start",
             "note": "Televisión pública neerlandesa, con subtítulos",
             "note_en": "Dutch public TV, with subtitles"},
            {"name": "Schooltv", "kind": "learn",
             "url": "https://schooltv.nl/",
             "note": "Vídeos educativos de 5 a 15 minutos, con subtítulos",
             "note_en": "Educational videos of 5 to 15 minutes, with subtitles"},
            {"name": "NOS", "kind": "tv",
             "url": "https://nos.nl/",
             "note": "Las noticias del día en vídeo",
             "note_en": "The day's news on video"},
            {"name": "Jeugdjournaal", "kind": "tv",
             "url": "https://jeugdjournaal.nl/",
             "note": "El telediario para niños: claro y con palabras sencillas",
             "note_en": "The children's news: clear and in simple words"},
            {"name": "VRT MAX", "kind": "tv",
             "url": "https://www.vrt.be/vrtmax/",
             "note": "Televisión pública flamenca (Bélgica); pide una cuenta gratuita",
             "note_en": "Flemish public TV (Belgium); it asks for a free account"},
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
        # MANDATORY, not optional as in the others: Chinese doesn't separate words
        # with spaces, so without this model the fallback tokeniser returns the
        # whole sentence as a single token and there is nothing to mine. See
        # docs/adding-a-language.md.
        "spacy": "zh_core_web_sm",
        "spacy_required": True,
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        # no zh→es: Tatoeba has no zho-spa (404) and there is no ready-made CT2
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-zho-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-zho.dix",
        "forms_url": None,
        "wikdict_url": None,                  # kaikki's glosses are es→X
        # CC-CEDICT, the one students of Chinese use: 4 MB. The English Wiktionary
        # extract weighs 1.16 GB
        "wikdict_url_en": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip",
        "piper_voice": "zh/zh_CN/huayan/medium/zh_CN-huayan-medium.onnx",
        "sources": [
            {"name": "Bilibili", "kind": "tv",
             "url": "https://www.bilibili.com/",
             "note": "Vídeos, series y anime; muy usado para aprender chino",
             "note_en": "Videos, series and anime; an immersion staple"},
            {"name": "CCTV 央视网", "kind": "tv",
             "url": "https://tv.cctv.com/",
             "note": "Televisión estatal china: noticias, series y documentales",
             "note_en": "Chinese state TV: news, series and documentaries"},
            {"name": "公視+", "kind": "tv",
             "url": "https://www.ptsplus.tv/zh",
             "note": "Televisión pública de Taiwán; algunos programas solo se ven desde allí",
             "note_en": "Taiwan's public TV; some shows only play from there"},
            {"name": "联合早报", "kind": "tv",
             "url": "https://www.zaobao.com.sg/videos",
             "note": "Noticias y reportajes en vídeo desde Singapur",
             "note_en": "Video news and reports from Singapore"},
            {"name": "DW 中文", "kind": "tv",
             "url": "https://www.dw.com/zh/",
             "note": "Noticias en vídeos cortos, desde Alemania",
             "note_en": "News in short videos, from Germany"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-zh-en-ctranslate2",
                   "dir": "translate-zho-eng", "eos": True},
        },
    },
    "ja": {
        "name": "日本語",
        # wordfreq needs MeCab for Japanese; without it, it returns 0 for everything
        # and the i+1 recommendation switches off silently. Hence wordfreq[cjk].
        "wordfreq": "ja",
        "espeak": "ja",
        # mandatory: Japanese doesn't separate words with spaces either
        "spacy": "ja_core_news_sm",
        "spacy_required": True,
        "readings": True,                 # «行く» is «いく»: readings.py
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": None,           # there is no ja→es in CT2
        "translate_zip": None,
        "translate_dir": "translate-jpn-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-jpn.dix",
        "forms_url": None,
        "wikdict_url": None,
        "wikdict_url_en": ("https://kaikki.org/dictionary/Japanese/"
                           "kaikki.org-dictionary-Japanese.jsonl"),
        # No voice, and not for lack of a model: ja_JA-hi_fi_captain exists, but
        # uses phoneme_type "japanese", which needs piper>=1.7 PLUS the
        # pyopenjtalk-plus phonemiser. That package publishes no wheel for macOS
        # Apple Silicon, so adding it would force compiling C++ on most Macs
        # today and would break the install for everyone. See
        # docs/adding-a-language.md.
        "piper_voice": None,              # rhasspy/piper-voices has no ja
        "sources": [
            {"name": "NHKワールド・プレミアム", "kind": "tv",
             "url": "https://www3.nhk.or.jp/nhkworld/ja/",
             "note": "La NHK en japonés para quien vive fuera de Japón, unas 5 horas al día",
             "note_en": "NHK in Japanese for people outside Japan, about 5 hours a day"},
            {"name": "ニコニコ動画", "kind": "tv",
             "url": "https://www.nicovideo.jp/",
             "note": "Vídeos de todo tipo, animación y canciones",
             "note_en": "Videos of every kind, animation and songs"},
            {"name": "TBS NEWS DIG", "kind": "tv",
             "url": "https://newsdig.tbs.co.jp/",
             "note": "Noticias en vídeos de 1 a 3 minutos",
             "note_en": "News in videos of 1 to 3 minutes"},
            {"name": "日テレNEWS", "kind": "tv",
             "url": "https://news.ntv.co.jp/",
             "note": "Noticias en vídeo de Nippon TV",
             "note_en": "Video news from Nippon TV"},
            {"name": "FNNプライムオンライン", "kind": "tv",
             "url": "https://www.fnn.jp/",
             "note": "Noticias y reportajes de Fuji TV",
             "note_en": "News and reports from Fuji TV"},
            {"name": "日本アニメーション映画クラシックス", "kind": "film",
             "url": "https://animation.filmarchives.jp/",
             "note": "Animación japonesa clásica, de 1917 a los años 40",
             "note_en": "Classic Japanese animation, from 1917 to the 1940s"},
            {"name": "NHK ラジオ", "kind": "pod",
             "url": "https://www.nhk.or.jp/radio/",
             "note": "Radio pública; una parte solo se oye desde Japón",
             "note_en": "Public radio; part of it only plays from Japan"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ja-en-ctranslate2",
                   "dir": "translate-jpn-eng", "eos": True},
        },
    },
    "ko": {
        "name": "한국어",
        "wordfreq": "ko",                 # MeCab-ko, via wordfreq[cjk]
        # ko_core_news_sm chains morphemes in the lemma (영화+를); the word status is
        # saved per lemma, so we keep the first one
        "lemma_split": "+",
        "espeak": "ko",
        "spacy": "ko_core_news_sm",
        "whisper_models": {"small": "small", "large-v3": "large-v3"},
        "default_whisper": "small",
        "translate_repo": None,           # there is no ko→es in CT2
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
            {"name": "KBS", "kind": "tv",
             "url": "https://www.kbs.co.kr/",
             "note": "Televisión pública coreana; algunos programas solo se ven desde Corea",
             "note_en": "Korean public TV; some shows only play from Korea"},
            {"name": "EBS", "kind": "tv",
             "url": "https://www.ebs.co.kr/",
             "note": "Cadena educativa pública: documentales e infantiles",
             "note_en": "Public educational channel: documentaries and children's shows"},
            {"name": "MBC 뉴스", "kind": "tv",
             "url": "https://imnews.imbc.com/",
             "note": "El telediario de la noche, noticia a noticia",
             "note_en": "The evening news, story by story"},
            {"name": "YTN", "kind": "tv",
             "url": "https://www.ytn.co.kr/",
             "note": "Canal de noticias: vídeos cortos todo el día",
             "note_en": "News channel: short videos all day"},
            {"name": "KBS WORLD", "kind": "learn",
             "url": "https://world.kbs.co.kr/service/index.htm?lang=k",
             "note": "Noticias y lecciones de coreano para gente de otros países",
             "note_en": "News and Korean lessons for people abroad"},
            {"name": "KMDb", "kind": "film",
             "url": "https://www.kmdb.or.kr/vod/main",
             "note": "Cine clásico coreano de la filmoteca; pide una cuenta",
             "note_en": "Classic Korean films from the national archive; needs an account"},
        ],
        "translate_bases": {
            "en": {"repo": "gaudi/opus-mt-ko-en-ctranslate2",
                   "dir": "translate-kor-eng", "eos": True},
        },
    },
    "yue": {
        "name": "粵語",
        # There is no Cantonese frequency list: wordfreq only has "zh". It works
        # (Chinese covers traditional characters and even Cantonese-only words:
        # 睇 3.38, 唔 4.10) but they are frequencies of Chinese in general, so it
        # underestimates what is everyday in spoken Cantonese. The
        # recommendation works, with that bias. See docs/adding-a-language.md.
        "wordfreq": "zh",
        "espeak": "yue",
        # zh_core_web_sm segments written Cantonese only roughly: it is trained on
        # Mandarin. It is the best there is and without it there would be nothing
        # to mine, because Chinese doesn't separate words with spaces.
        "spacy": "zh_core_web_sm",
        "spacy_required": True,
        # Generic Whisper transcribes Cantonese as if it were Mandarin; these are
        # fine-tuned for Cantonese and already come in CTranslate2.
        "whisper_models": {
            "yue-small": "JackyHoCL/whisper-small-cantonese-yue-english-ct2",
            "yue-large": "JackyHoCL/whisper-large-v3-turbo-cantonese-yue-english-ct2",
            "large-v3": "large-v3",
        },
        "default_whisper": "yue-small",
        # Neither OPUS-MT nor Tatoeba has Cantonese (yue-eng/ returns 404). NLLB-200
        # does cover it as yue_Hant, and there is a CTranslate2 conversion made.
        "translate_repo": None,
        "translate_zip": None,
        "translate_dir": "translate-yue-spa",
        "bidix_url": None,
        "bidix_file": "apertium-spa-yue.dix",
        "forms_url": None,
        "wikdict_url": None,
        # CC-Canto has what is specific to Cantonese and is used with CC-CEDICT,
        # which has the rest. The Wiktionary extract is only pronunciations:
        # Cantonese words are in the Chinese one
        "wikdict_url_en": "https://cantonese.org/cccanto-170202.zip",
        "wikdict_extra": {"en": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"},
        "piper_voice": None,                  # rhasspy/piper-voices has no yue
        "sources": [
            {"name": "RTHK 香港電台", "kind": "tv",
             "url": "https://www.rthk.hk/tv",
             "note": "Televisión pública de Hong Kong; algunas películas solo se ven allí",
             "note_en": "Hong Kong public TV; some films only play there"},
            {"name": "無綫新聞 TVB", "kind": "tv",
             "url": "https://news.tvb.com/tc",
             "note": "Noticias en vídeo y el canal en directo",
             "note_en": "Video news and the live channel"},
            {"name": "Now 新聞", "kind": "tv",
             "url": "https://news.now.com/home",
             "note": "Noticias en vídeos de 1 a 3 minutos",
             "note_en": "News in videos of 1 to 3 minutes"},
            {"name": "ViuTV", "kind": "tv",
             "url": "https://viu.tv/",
             "note": "Series y programas de Hong Kong; la mayoría, solo desde allí",
             "note_en": "Series and shows from Hong Kong; most only play from there"},
            {"name": "RTHK Podcasts", "kind": "pod",
             "url": "https://podcast.rthk.hk/",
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

# base language names for the UI
BASE_NAMES = {"es": "Español", "en": "English"}

# ISO 639-2 codes some sites label subtitles with: ARD Mediathek gives them as
# "deu", and searching only for "de" they were never found.
_ISO3 = {"de": ("deu", "ger"), "es": ("spa",), "ca": ("cat",), "fr": ("fra", "fre"),
         "en": ("eng",), "pt": ("por",), "it": ("ita",), "ru": ("rus",),
         "nl": ("nld", "dut"), "zh": ("zho", "chi", "cmn"), "ja": ("jpn",),
         "ko": ("kor",), "yue": ("yue",)}


def sub_tags(code: str) -> list[str]:
    """Subtitle labels that count for a language: "de", "deu", "ger"."""
    return [code, *(t for t in _ISO3.get(code, ()) if t != code)]


def has_spanish_base(code: str) -> bool:
    """Is there a translator from this language into Spanish? Not all have one:
    for Russian there is neither a ready-made CT2 nor a Marian zip on Tatoeba."""
    p = PROFILES.get(code) or {}
    return bool(p.get("translate_repo") or p.get("translate_zip"))


def available(code: str) -> bool:
    """Can be activated if it has a translator into ANY base, not only Spanish."""
    p = PROFILES.get(code)
    return bool(p and (has_spanish_base(code) or p.get("translate_bases")))


def activable() -> list[str]:
    return [c for c in PROFILES if available(c)]


_HELD: ContextVar[str] = ContextVar("held", default="")


@contextmanager
def held(code: str):
    """While it lasts, the active language is this one and is not read from disk
    again: for whatever asks for it for each of thousands of words."""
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
    """Base languages available for a study language.

    Spanish is no longer taken for granted: a language without a →es translator
    (Russian) only offers the bases it declares in translate_bases.
    """
    c = code or active_code()
    p = PROFILES.get(c) or {}
    out = ["es"] if has_spanish_base(c) else []
    out += [b for b in (p.get("translate_bases") or {}) if b not in out]
    return out or ["es"]


def base_code() -> str:
    """Active base language (the one translated into).

    "auto" (the default on new installs) follows the interface language: only
    those with the interface in Spanish translate into Spanish, the rest into
    English. Before, Spanish was the default for everyone, which makes no sense
    for someone arriving from an English README.

    If the saved value doesn't exist for the current study language, it falls
    back to the first base that does, which is not always Spanish.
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
    """repo/dir/eos of the translator for the active (study, base) pair."""
    return spec_of(profile(), base_code())


def spec_of(p: dict, base: str) -> dict:
    """repo/dir/eos of a profile's translator into a base language."""
    alt = (p.get("translate_bases") or {}).get(base)
    if alt:
        return alt
    return {"repo": p.get("translate_repo"), "zip": p.get("translate_zip"),
            "token": p.get("translate_token"), "dir": p["translate_dir"],
            "eos": bool(p.get("translate_eos"))}


def tongue():
    """The grammar of the language the meanings are in: spanish.py or english.py, with the same questions."""
    from . import english, spanish
    return spanish if base_code() == "es" else english


def line_decides() -> bool:
    """Is the meaning chosen with the translated line and the lists made by hand? Into Spanish,
    always. Into English, only from Spanish: it is where there are lists, and where it was measured."""
    return base_code() == "es" or (active_code(), base_code()) == ("es", "en")


def spanish_sources_active() -> bool:
    """The Apertium senses and the Wiktionary glosses are Spanish-language
    sources: they only make sense with base es."""
    return base_code() == "es"
