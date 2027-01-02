# How to use LinguaMiner

A walkthrough of everything the app does, in the order you'll meet it. Each
section has a clip, so you can skim the pictures and only read what you need.
[En español](es/tutorial.md)

Haven't installed it yet? Start with the
[step-by-step install guide](install-guide.md), then come back.

- [1. Getting a video in](#1-getting-a-video-in)
- [2. Getting subtitles](#2-getting-subtitles)
- [3. Reading the colours](#3-reading-the-colours)
- [4. Making a card](#4-making-a-card)
- [5. Reading books and articles](#5-reading-books-and-articles)
- [6. Jumping around with the transcript](#6-jumping-around-with-the-transcript)
- [7. The words panel and your level](#7-the-words-panel-and-your-level)
- [8. Condensed audio](#8-condensed-audio)
- [9. Bringing in words you already know](#9-bringing-in-words-you-already-know)
- [10. Settings worth knowing](#10-settings-worth-knowing)
- [11. Better translations, and an AI that explains](#11-better-translations-and-an-ai-that-explains)
- [12. Keyboard shortcuts](#12-keyboard-shortcuts)

---

## 1. Getting a video in

![The library](tutorial/01-library.webp)

**In Chrome, on any page.** This is the main way. Netflix, Disney+ or any page with a
player: with the [browser extension](netflix.md), LinguaMiner goes over the video, with
the page's subtitles or, if it has none, with the ones it writes by listening. On Netflix
and Disney+ it comes by itself; anywhere else, click its icon.

**Where to find content**, on the start page, lists sites with videos in the language
you're studying. Click one and it opens in Chrome. They're only ideas: any other page works
the same way.

If you have the file or the link, there are three more ways, further down in **Library**:

**Open file** takes an mp4, mkv, mp3 or a subtitle file from your disk.

**Watch online** takes a YouTube link, a direct `.mp4`, or an HLS `.m3u8`
stream. Nothing is downloaded — it plays straight from the source and the
cards cut the audio and the frame out of the stream. This is the fastest way
to try the app.

**Import** downloads the video first, with a progress bar. Use it when you want
offline HD, or when the stream is flaky.

Podcasts and radio work too: copy the episode's link and paste it into *Watch online*.
Audio-only sources become normal sessions; you
just get no video frame on the card.

## 2. Getting subtitles

If the video already has subtitles, LinguaMiner uses them and you can start
mining immediately. The card on the library page tells you where they came
from — YouTube subs, YouTube auto-captions, your own `.srt`, or nothing yet.

If there are none, hit **Transcribe**. If there are and you don't like them, open **More** and
choose **Transcribe instead of these subtitles**.

- Pick **small** for a quick test. It's noticeably worse but finishes fast.
- **large-v3** is more accurate but very slow: hours per episode on most
  computers. Catalan also gets a model of its own, just as slow.
- The first run downloads the model: about 0.5 GB for small and 3 GB for
  large-v3. After that it's local.

**Transcribing replaces whatever subtitles were there.** That's deliberate — if
the auto-captions are useless, you don't have to delete the video and start
over. Your word statuses are stored per word, not per subtitle file, so
re-transcribing never costs you vocabulary you'd already marked.

> **Lines arrive while you watch.** Whisper starts from where the video is and
> goes on to the end; what you have already watched goes last. Only in the first
> quarter of the film does it fill that in sooner, once there are lines for the
> next ten minutes. The first lines show up in about a minute (the first time
> also loads the model) and the rest keep arriving as you keep watching — you
> don't have to wait for the percentage. Press Transcribe **once**; if you
> jump ahead, it follows you. Closing the video doesn't lose anything: pressing
> Transcribe again resumes where it left off.

You can also attach your own `.srt` at any time with **⋯ → Attach subtitles…**,
which is what you want when you find a better subtitle file than the site ships.
Attaching your own subtitles stops a transcription that is running: yours win.

## 3. Reading the colours

![Word states and recommendations](tutorial/02-colors.webp)

Every word in the subtitle is coloured by what you know:

| Look | Meaning |
|---|---|
| red underline | new — you've never marked this word |
| yellow highlight | learning — it's in Anki but not mature yet |
| no mark | known |
| faded | ignored — you told the app to stop asking |
| **green underline on a light marker** | **recommended: mine this one** |

The green marker is the part worth understanding. A word gets highlighted only
when three things are true at once: you don't know it, it's **frequent enough
to be worth your time**, and it's **not a proper noun**.

That last rule matters more than it sounds. Frequency data will happily tell
you that a character's name is one of the most common words in the show — true,
and useless. The version of this feature that only checked "one unknown word in
the sentence" spent its time recommending names.

How frequent counts as frequent enough follows your own level. Set it under
**Settings → Recommendations → Recommended words**, from **Very frequent** (only the highest-value words)
down to **All but names**. Start strict and loosen it as your vocabulary grows.

The chip in the title bar at the top of the window shows what percentage of the whole video you already know, plus
how many new words are left.

## 4. Making a card

![Mining a word](tutorial/03-mining.webp)

Point at a word, or click it. You get a popup with what it means, its part of
speech, how common it is and the sentence translated. If it's part of a whole
expression, that comes first. Verbs in Catalan, French and Spanish have a
**Conjugation** button, with the form you clicked marked in the table. **More
about this word** has example sentences from your own videos.

From there:

- **Q** or **Make card** sends it straight to Anki.
- Clicking one of the meanings makes the card with that one.
- **⇧Q** or **Edit first** opens the editor, if you want to fix a field. There,
  **⏎** sends it.
- The **1–5** keys set the word's status without making a card, for when you
  realise you already know it.
- Drag across several words to mine a whole expression instead of one word.

The card arrives in Anki with the audio of that sentence cut out by ffmpeg, a
frame from the video, the sentence, the translation, and the word's lemma and
part of speech.

**If Anki is closed, nothing is lost.** Cards queue up locally and send
themselves the next time the app sees Anki running.


### What lands in Anki

![The card: word, sentence, the scene and the voice in front, the translation behind](screenshots/anki-card.webp)

The front has the sentence, an **animated clip** of the moment (not a
still) and the audio of that line. The back adds the word and sentence
in your language, the episode and timestamp it came from, and how
common the word is.

**A card for the word or for the sentence.** Under the word's meanings, choose **Word** or
**Sentence**. A sentence card asks the whole sentence, with the word marked. It stays that
way for the next ones until you change it.

**Definitions instead of translations.** In **Settings → Anki → Back of the card**, choose
**Only the definition**. If you study English, it is in English.

**Your own note type.** If you already have one, choose it in **Settings → Anki**, and check
that each thing goes in the right field.

**Your old cards, checked again.** LinguaMiner now understands some words better than it used
to. If you translate into Spanish, **Settings → Anki → My old cards → Check** shows the ones
that would say something else today; tick the ones you want and change them in Anki. Your
reviews stay as they are, and it can be undone.

## 5. Reading books and articles

![Reading a book, with the same word colours as the subtitles](screenshots/reader.webp)

Everything above works on text too. **Open a book**, on the **Reader** page, takes a
`.txt` or an `.epub` and turns it into a session like any other — the same
colours from section 3, the same popup from section 4, the same cards into
Anki.

An EPUB is read in spine order, so chapters come out in the order the book
intends rather than the order the file happens to store them. Scripts, styles
and markup are stripped; you get the prose.

Text is split into sentences and laid out in **pages**, with paragraphs kept
together so it reads like a book and not like a list of subtitles. The page you
stopped on is remembered, so reopening a novel puts you back where you were.

### Cards from a book

Identical to section 4, with two differences: there is no video frame, and the
audio of the sentence is spoken by the **Piper** neural voice instead of being
cut out of a soundtrack. The card footer carries the book title and the
sentence number instead of a timestamp.

### Sentence mode

![Sentence mode: one sentence, with its audio](screenshots/reader-sentence.webp)

The speech-bubble button puts one sentence in front of you at a time, and the
speaker button next to it reads it aloud. Useful when a paragraph is dense and
you want to slow down. `S` (or `↓`) replays it.

### Turning the page

The switch under the page — **Turning the page marks the rest as known** — is
the mechanic LingQ is built on: once you've read a page, whatever you didn't
click is presumably something you understood, so it goes to *known* and the
next page shows you only what's genuinely new.

It's **off by default**, and when it's on it behaves differently from LingQ's
in three ways that matter:

- It tells you how many words it changed, every time.
- The notice has an **Undo** button.
- It never touches a status you set yourself. A word you marked *learning*
  stays *learning*.

LingQ does this silently, which is why its users end up not trusting their own
known-word count. If you'd rather keep marking by hand, leave the switch off
and nothing happens.

### Keys

The same map as the player: `A`/`←` and `D`/`→` turn the page, `1`–`5` set the
word's status, `Q` mines the word under the cursor, `S` reads the sentence.

### What it doesn't take

`.pdf`, `.docx` and `.mobi` aren't supported. For a PDF, export or copy the
text into a `.txt` first.

## 6. Jumping around with the transcript

![The subtitle browser](tutorial/04-transcript.webp)

Press **G** for the full transcript in a side panel. Click any line to jump
straight there. Lines with a recommended word are marked, so you can scroll and
pick the worthwhile ones instead of watching linearly.

**R** jumps to the next recommended sentence directly, which is the fastest way
to mine an episode you've already watched.

Other movement: **A** and **D** step back and forward one sentence, **S**
replays the current one, **P** stops at the end of each line:
**S** plays it again, as many times as you need, and **D** goes on to the next one.

## 7. The words panel and your level

![The words panel](tutorial/05-words.webp)

The **Words** tab lists every word in the video, grouped by how common it is in
the language — rank 1–100, 101–300, and so on.

Left-click a word for its dictionary entry. Right-click flips it between known
and new.

**Set vocabulary level** is the big one for a new user. It shows you the most
used words of the language in lists: 1–100, 101–200 and so on, up to 15,000. Tap the ones you
don't know and move on, until a list is mostly new to you. Then mark the ones
you passed as known, so the app stops highlighting *the*, *and* and *because* on
day one. It also tells you roughly how many words you know. You can undo it, and
next time it opens where you left off.

The lists are grouped from A1 to C2, and you can jump to any of them. Take the
levels as a rough guide. Up to B2 they follow Milton and Alexiou's measurements
of English learners (2009), and C1 and C2 follow Milton (2022): about 1,500 words
for A1, 2,500 for A2, 3,500 for B1, 5,000 for B2, 8,000 for C1 and more for C2.
Other languages can need fewer words for the same level.

## 8. Condensed audio

**Condensed audio** exports an MP3 containing only the dialogue of an episode,
with the silence and the music cut out. A 50-minute show usually lands around
20 minutes.

It's for passive listening — headphones on the way to work, second pass through
material you've already mined. You need a transcript first, since that's what
tells the app where the speech is.

There's also a **K** toggle in the player that does the same thing live: it
skips the gaps between lines while you watch.

## 9. Bringing in words you already know

If you already study this language in Anki, don't start from zero. Go to the
**Your level** page, find *Load what you already know*, and under
*From your Anki deck* pick one of your decks. Only the cards you've
studied count: with an interval of 21 days or more the word becomes known, with
less it becomes learning. New cards are left out.

You don't have to say which field holds the word. For each note type the app
picks the field whose entries are words in the language you study, so a deck
that starts with a card number, or whose front is the translation, works too.
When it's done it tells you which field it read.

It doesn't touch words that already have a status, with one exception: if you
import the deck again later, words you were learning whose cards have matured
become known. Words you mine in the app keep syncing from your Anki reviews on
their own, but words from an imported deck only update when you import it
again. If you set a word's status by hand, that sync leaves it as you put it.

Rather start from frequency? The same section has **By frequency → Choose…**: go
through lists of the most used words until you stop knowing them (the player's
*Words* tab has it too, as **Set vocabulary level**). Coming from Migaku, jpdb or LingQ?
**Import a word list** takes their vocabulary export.

## 10. Settings worth knowing

![Settings](tutorial/06-settings.webp)

**Interface language** follows your system by default. English, Spanish and
Catalan are available.

**Study language** is what you're learning. Change it here or at the top of the
sidebar, next to its flag: your videos, words and cards of each language are kept
apart. Each one downloads its own translator, dictionary and voice the first time
you pick it. If yours is missing, see [adding a language](adding-a-language.md).

**Translate to** is the language on the back of your cards. English or Spanish,
depending on what the study language supports. Russian is English-only, because
no Russian→Spanish model exists.

**Recommended words** is the frequency threshold from section 3.

**Share mode** serves the app to your local network or your Tailscale, so your
phone or a friend can use it in a browser. It's off by default and has no
password: whoever opens the address sees your library and can mark words and
make cards in it, but can't change the settings or delete videos. Only turn it
on for people you trust.

**Updates** pulls the latest version without touching a terminal. When there is a new one, a
window says so as you open the app, and updates it from there.

**Translation with DeepL** and **Explain it, with AI** are in the next chapter.

## 11. Better translations, and an AI that explains

![What each one gives you, in Tutorials](tutorial/next-level.webp)

The app does everything without this. But two keys, which you can start using for free, let you
get more out of each sentence:

- **DeepL** translates better, above all the way people talk. The sentence it translates says
  "DeepL" next to it.
- **Gemini**, Google's AI, puts an **Explain it** button on every word: it tells you what it
  means in that line and why it is said that way, and keeps it in the notes of the card.

Press **Turn on, step by step**, in **Tutorials** or in **Settings**. A window opens with the
three steps drawn: open their page, copy the key, paste it. It is checked by itself.

![The three steps, in the app](tutorial/next-explain.webp)

Before the key goes in, the window says what is sent to each service and what the free plan
gives. [Everything in detail, and how to use Claude, OpenAI or a model on your own
computer](next-level.md).

## 12. Keyboard shortcuts

Migaku's layout, all remappable under **Settings → Keyboard shortcuts**.

| Key | Does |
|---|---|
| `A` / `←` | previous sentence |
| `D` / `→` | next sentence |
| `S` / `↓` | replay this sentence |
| `Q` | mine the word under the cursor |
| `⇧Q` | open the card editor |
| `1`–`5` | set word status |
| `R` | jump to the next recommended sentence |
| `W` | hide subtitles |
| `E` | dual subtitles |
| `V` | see the translation of this line, when it's blurred |
| `⇧V` | blur the translation, or stop blurring it |
| `K` | condensed playback |
| `G` | transcript panel |
| `P` | stop at the end of each line |
| `T` | dictation: write each line as you hear it |
| `F` | fullscreen |
| `space` | play / pause |
| `[` `]` | nudge subtitle timing |
| `Y` | subtitles early or late: sync them |
| `⏎` | send the card |
| `Esc` | close whatever's open |
| `?` | this list, in the app |

**In the reader** the same keys turn the page, set word states, mine and read
the sentence aloud. The ones that need a video — pause, subtitles, condensed
playback, fullscreen — simply do nothing there.

---

**There is a narrated tour too**, three minutes long:
[youtu.be/_Iu7WcnNXAo](https://youtu.be/_Iu7WcnNXAo). It was recorded on an
earlier version, so some buttons have moved since.

Something unclear, or the app does something this page doesn't explain?
[Open an issue](https://github.com/thecopybookhare-cmd/lingua-miner/issues) —
gaps in this guide are bugs too.
