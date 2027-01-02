# Everything LinguaMiner does

The short version is in the [README](https://github.com/thecopybookhare-cmd/lingua-miner#readme). This is the whole list.

- 🌐 **Over the video of any page**: click the extension's icon and LinguaMiner goes on top
  of the page's own player, with the page's subtitles. If it has none, it can write them
  there while you watch, by listening, look for some on OpenSubtitles, or use a .srt or .vtt
  of your own.
  [What works and what doesn't](netflix.md#any-other-page).
- 🧭 **Where to find something to watch**: the start page lists sites with free videos in the
  language you study, and opens them in Chrome.
- 🎙️ **Transcription** with Whisper (fine-tuned Catalan model, or generic
  large-v3 / small) — or use the video's own `.srt` / YouTube subtitles.
- 📼 **The subtitles inside your video files**: an .mkv or .mp4 that carries them in the
  language you study opens with them on, and **⋯ → The video's subtitles…** changes to
  another of its tracks. Those that are pictures (DVD, Blu-ray) can't be read.
- 🔎 **Subtitles from OpenSubtitles**: if a film has none in the language you study, look for the
  ones other people uploaded, in the app or over the page. LinguaMiner listens to a bit of the
  film and puts them on time.
- 🔀 **Opened with the wrong language?** If a video's subtitles are in another language than the
  one you are studying, LinguaMiner says so, and one click changes the video to theirs. The
  cards you had made stay as they are.
- 🖱️ **One-click mining**: click any subtitle word (or drag to select an
  expression) → editable Anki card with segment audio (ffmpeg-trimmed), video
  frame, sentence + translation, and the word's Wiktionary definition on the
  back. The card takes the whole sentence even when the subtitles split it
  across lines, and under **Settings → Anki → Card context** you can add the sentence
  before (and after) for more context.
- 📝 **Room for more on the back**: the editor shows the definition (editable),
  up to 3 other sentences with the same word from your own videos and books
  (**Settings → Anki → Examples from your videos**), and a free **Notes** field for
  whatever you want to remember.
- 🍿 **Netflix and Disney+ with LinguaMiner's subtitles**: they can't be downloaded
  (DRM), so LinguaMiner works on top of them, like Language Reactor. The
  *LinguaMiner: Interactive Subtitles* extension (in [`extension/`](https://github.com/thecopybookhare-cmd/lingua-miner/tree/main/extension)) shows
  LinguaMiner's line over the video, with the usual popup, colours and player
  keys, and records each line's audio and image for the cards.
  [How to set it up](netflix.md).
- 👂 **Listening cards**: under **Settings → Anki → Card front** you can put only the
  image and the audio on the front, so you answer by ear instead of by
  reading; the text waits on the back.
- 📝 **Sentence cards**: under the word, choose **Word** or **Sentence**. A sentence card
  has only the sentence in front, with the word marked, and on the back its
  translation and what the word means. They are a note type apart, so the cards you
  already have don't change.
- 📖 **Only the definition**: under **Settings → Anki → Back of the card** you can leave
  the translations out. The definition comes from your own dictionaries or, for
  English, from [Open English WordNet](https://github.com/globalwordnet/english-wordnet), in English. For the other languages
  LinguaMiner's definitions are in Spanish or English, so import a dictionary of
  that language if you want them in it. A word with no definition gets its translation.
- 🗂️ **Your own note type**: do you already have one for mining? Choose it in
  **Settings → Anki** and LinguaMiner works out which field takes the word, the
  sentence, the audio, the picture… You can change any of them. It only adds cards:
  the note type stays as you made it.
- ♻️ **Your old cards, looked up again**: LinguaMiner understands some words better than it
  used to. **Settings → Anki → My old cards** shows the ones that would mean something
  else today, and changes in Anki the ones you tick. Only the meaning changes: your
  reviews stay, what you edited yourself isn't touched, and it can be undone. Only when
  translating into Spanish.
- 🎞️ **The picture as you want it**: light, sharp or HD, in **Settings → Anki**. The
  lighter it is, the less your collection weighs.
- 🖌️ **Your own card design**: change the front, the back or the styling of the
  *LinguaMiner* note type in Anki and it stays that way. **Settings → Anki** puts
  LinguaMiner's if you want it, and keeps yours so you can go back.
- 🌍 **Thirteen languages**: Catalan, **Spanish**, French, English, German,
  European Portuguese, Italian, Dutch, Russian, Mandarin Chinese, Cantonese,
  **Japanese** and **Korean**. Neural
  translation runs offline via CTranslate2 (OPUS-MT, or NLLB-200 for pairs
  OPUS doesn't cover) into **Spanish or English** — pick the base under
  **Settings → Language → Translate to**. Catalan, French, German and Italian
  translate into either. English and, for now, Portuguese translate only into
  Spanish. The rest translate only into English: no →es model exists for them (or,
  for Spanish, it would be translating Spanish into itself). German gets extra help: nouns come with article and
  plural (*Handschuhe* → *der Handschuh (pl. Handschuhe)*), verbs in the
  infinitive (*weiß* → *wissen*), and separable verbs are joined back
  (*fängt … an* → *anfangen*). Japanese words come with their reading
  (*行った* → *行く (いく)*), and on the Anki card the reading of each kanji shows up when the
  mouse is over it (in a phone, on the back). That takes two fields more in
  the note type: after the first one, Anki asks once to upload the whole collection to AnkiWeb. Each language downloads its own translator, spaCy model, Wiktionary
  glosses and Piper voice on first use.
  [Requesting a language?](adding-a-language.md) — that page lists what
  has to exist and where each candidate currently stands.
- 🎨 **Migaku-style word states**: red underline = new · yellow
  highlight = learning · no mark = known · faded = ignored — synced back from your Anki review
  intervals. A chip in the title bar shows the % of the video you already know.
- ⭐ **Smart recommendations (i+1)**: a word is highlighted only when it is
  unknown *and* frequent enough to be worth your time *and* not a proper noun —
  the frequency floor follows your vocabulary level, so you get the words that
  pay off, not every name you happen not to recognise.
- 🏅 **Best words of a video**: the ones most worth a card, each with its meaning
  and the line that teaches it best; tick them and all their cards are made in one
  go. When the film ends, a small notice says how many there are.
- 🌱 **Bring the vocabulary you already have**: coming from Migaku, jpdb,
  LingQ or an Anki deck? Upload their export (txt, csv, tsv or json) or point
  at a deck, and those words start out known instead of red. It never
  overwrites a status you set yourself, and words the export marks as
  *learning* or *new* stay that way.
- 📺 **Watch online**: paste a YouTube / direct / HLS link and it streams
  instantly (yt-dlp resolves the best format); cards cut audio + image
  straight from the stream. Quality selector included. Public broadcasters
  work too: [3Cat](https://www.3cat.cat/3cat/) for Catalan,
  [RTVE Play](https://www.rtve.es/play/) for Spanish (series, documentaries
  and radio, free, no account needed, with the show's own Spanish subtitles
  when it has them). Some programmes can only be watched from some
  countries; the app tells you so instead of opening a silent player.
- ⏯️ **Keep watching**: the library starts with the last things you left half-way, up to three,
  and one click goes on with them. A film you were watching over its page opens there, in Chrome.
  The cards of the list do the same, and have a button to read the film's subtitles in the app.
  If the page starts it from the beginning, LinguaMiner offers to go on from where you were.
- 🔢 **Your videos by how much you understand**: sort them by easiest, hardest or fewest new
  words. It counts the subtitles LinguaMiner has so far, which for some pages is only the
  part you have watched.
- ⏱️ **Subtitles early or late?** Press `Y`. **Sync** listens to two bits of the video,
  compares them with the lines and moves them into place, also when they drift because they
  were made for the film at another speed: LinguaMiner tells you when it sees it. On a page that doesn't give its sound, it listens to
  what is playing in the tab. Where the sound is protected (Netflix, Disney+),
  **Heard now** does it by hand: press a line just when you start to hear it. Each film
  remembers its own.
- 🌫️ **Translation blurred until you want it**: with **Blur the translation** on (in the
  player's **⋯** menu, in the bar at the top over a page, under **Settings → Subtitles**,
  or `⇧V`), it waits under the line, unreadable. Point at it, tap it or press `V` to see
  it; the next line starts blurred again. Off by default.
- ✍️ **Dictation**: with **Dictation** on (in the player's **⋯** menu, in the bar at the top
  over a page, or `T`), the film says one line with its text hidden, and waits. Write what you
  hear, press Enter and see it word by word: capitals and punctuation don't count, and a
  missing accent is only pointed out. `↓` says it again, `↑` slower, `Esc` leaves.
- 📖 **Read books and articles too**: import a `.txt` or `.epub` and it
  becomes a reading session with the same clickable words, the same popup and
  the same i+1 highlighting — a LingQ-style reader that sends cards to Anki
  with the sentence read aloud by Piper. Pages remember where you left off,
  **sentence mode** puts one sentence in front of you with its audio, and
  turning the page can mark whatever you didn't touch as known — off by
  default, always telling you how many, always undoable.
- 📋 **Paste an article**: **Reader → Paste a text** (or `Ctrl`/`⌘`+`V` on that page) reads what
  you copied from a page or a document like one more book, without its footnote numbers and bullets.
- 🎧 **Condensed audio**: export an MP3 with *only* the dialogue of an
  episode (a 50-min show becomes ~20 min) for passive listening on your
  phone — the immersion-method staple.
- 🎙️ **Podcasts & radio too**: audio-only sources work as sessions, not just
  video.
- 📋 **Words panel**: every lemma in the video grouped by frequency band.
- 📏 **Set your level by looking at words, not at a number**: go through lists
  of the most used words (1–100, 101–200…) until you stop knowing them. The
  app marks the ones you passed as known and tells you roughly how many you know.
- 📖 **Dictionaries, four layers deep**: Wiktionary glosses in your base
  language (Spanish *or* English), Apertium bilingual senses, the neural
  translation of the word in context, and **your own dictionaries** — import
  any StarDict (`.ifo`) or Yomitan (`.zip`) file and its definitions show up in
  the same popup, Migaku-style. For Chinese and Cantonese the definitions come
  from CC-CEDICT and CC-Canto.
  For French with a Spanish base there is also **slang**: *vénère*, *relou*,
  *galère*… come labelled (slang, verlan, informal) from the English Wiktionary,
  translated on your computer (one 59 MB download).
- 🧩 **Expressions**: click *semblant* in *il fait toujours semblant* and the popup leads with
  *faire semblant: fingir, simular*; **Q** makes the card for the whole expression. It works
  offline with the expressions each language's dictionary has: about 24,000 for English and
  23,000 for French to Spanish, a few thousand for Catalan and German.
  The everyday ones, such as *make up your mind* or *avoir beau*, come from a list written by
  hand with the Spanish somebody would say: about 1,570 for English, 4,100 for French, 3,470 for
  German and 4,550 for Catalan. For Spanish, in English: about 3,100, from Spain and Latin
  America, such as *caer bien*, *echar de menos* or *qué onda*.
- 🍎 **Your Mac's own translator**: on macOS 26 or later, sentences are translated by macOS,
  free and offline, once you download the languages in System Settings → General →
  Language & Region → Translation Languages. Otherwise the app's own model does it
- 🔑 **DeepL, if you want it**: with a key of your own, which the app helps you get in three
  drawn steps, the lines you look up and the sentences on your cards are translated by DeepL. Off by default; without a key
  nothing leaves your computer. [How to get one](next-level.md#1-better-translations-with-deepl).
- 💬 **"Explain it", if you want it**: a button in the word popup tells you what the word means
  in that line and why it is said that way, with Google's Gemini (it has a free plan), Claude,
  any service that speaks like OpenAI's or a model on your computer (Ollama), and keeps it in
  the notes of its card. [How to set it up](next-level.md#2-have-an-ai-explain-it-with-gemini). Off by default; one press sends
  that line and the two next to it. It can also go in every card you make, if you turn that on.
- 🔤 Conjugation tables for Catalan, French and Spanish, offline: the form you
  clicked is marked, and each tense says what it means in your language
- 🔊 Neural TTS pronunciation (Piper), IPA, remappable
  shortcuts, daily DB backups.
- 📱 **Installable PWA + share mode**: serve the app on your LAN or
  [Tailscale](https://tailscale.com) so a friend or your phone can use it in
  a browser (off by default, no password — share only with people you trust).


## The same thing, on books

![Reading a book, with the same word colours as the subtitles](screenshots/reader.webp)

Import a `.txt` or `.epub` and it becomes a reading session: same colours, same
popup, same cards — with the sentence read aloud by a neural voice instead of
cut from a soundtrack.

![Sentence mode: one sentence at a time, with its audio](screenshots/reader-sentence.webp)

*Sentence mode puts one sentence in front of you, and reads it out loud.*


## Keyboard shortcuts

`A`/`←` previous sentence · `D`/`→` next ·
`S`/`↓` replay · `Q` mine word under cursor · `⇧Q` open card editor ·
`1-5` word status · `W` hide subs · `E` dual subtitles ·
`V` see the blurred translation · `⇧V` blur it or not · `K` condensed
playback · `G` subtitle browser · `P` pause at each line · `T` dictation · `F` fullscreen ·
`space` play/pause · `⏎` send card · `Esc` close. All remappable under **Settings → Keyboard shortcuts**.

