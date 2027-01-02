# LinguaMiner

**Learn a language from the videos you love. Click a word in the subtitles and
it becomes an Anki card, with the scene and the speaker's voice.**

[![CI](https://github.com/thecopybookhare-cmd/lingua-miner/actions/workflows/ci.yml/badge.svg)](https://github.com/thecopybookhare-cmd/lingua-miner/actions)
[![version](https://img.shields.io/github/v/release/thecopybookhare-cmd/lingua-miner?color=6f5cf0&label=version)](https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest)
![license](https://img.shields.io/badge/license-MIT-blue)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/demo-light.webp">
  <img src="docs/screenshots/demo.webp" alt="Click a word, read what it means, get the card" width="100%">
</picture>

Free and open source, for Windows, Mac and Linux. It runs on your own computer:
no account and no subscription. One person looks after it, and
[help is welcome](#want-to-help).

**It works over almost any video on the web.** Click the extension, and the page's
subtitles become LinguaMiner's:

![A film on a web page. One click on the extension, and its subtitles become LinguaMiner's; pointing at a word shows what it means](docs/screenshots/film-subtitles.webp)

<sub>Film: [Tears of Steel](https://mango.blender.org), (CC) Blender Foundation, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).</sub>

## Install

| | |
|---|---|
| **Windows** | Open PowerShell, paste the first line below and press Enter ([step by step](docs/install-guide.md#windows)). For 64-bit Windows 10 or 11. |
| **Mac** | Open Terminal, paste the second line below and press Enter. For Apple silicon (M1 or later) and macOS 14 or later. If macOS warns you about pasting, click *Paste Anyway* ([why it appears](docs/install-guide.md#macos)). |
| **Linux** | The same line as on a Mac, or [Docker](docs/docker.md). |

**Windows**

```powershell
winget install --id Git.Git -e --source winget --accept-source-agreements --accept-package-agreements; $env:Path += ";$env:ProgramFiles\Git\cmd;$env:LOCALAPPDATA\Programs\Git\cmd"; git clone --depth 1 https://github.com/thecopybookhare-cmd/lingua-miner "$HOME\LinguaMiner"; git -C "$HOME\LinguaMiner" pull --ff-only; & "$HOME\LinguaMiner\LinguaMiner-Setup.cmd"
```

**Mac and Linux**

```bash
curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
```

You will also want [Anki](https://apps.ankiweb.net), which is free, and Chrome for videos on
the web: the [checklist](docs/install-guide.md#checklist) has everything, with its links.

First time doing something like this? The
[illustrated guide](docs/install-guide.md) goes one step at a time, and it is also
[in Spanish](docs/es/install-guide.md).

## How it works

1. **Open a video.** Netflix, Disney+ or any page with a player: the
   [browser extension](docs/netflix.md) puts LinguaMiner over it. Your own files, YouTube
   links, books and podcasts work too.
2. **Get the subtitles.** It uses the video's own, or writes them by listening
   to it, on your computer.
3. **Click the word you don't know.** You see what it means in that sentence.
4. **Press Q.** The card goes to [Anki](https://apps.ankiweb.net), the free
   flashcard app that decides when you review it.

### What the card looks like

![The two sides of a card in Anki. Front: the word, its sentence, the scene and the voice. Back: the same, with the translation, the definition, and where it comes from](docs/screenshots/anki-card-sides.webp)

On the front, the word in its sentence, with the scene and the speaker's voice. On the
back, what it means, the sentence translated, and the video and minute it comes from.

## What you get

- **Thirteen languages:** Catalan, Spanish, French, English, German, Portuguese,
  Italian, Dutch, Russian, Mandarin, Cantonese, Japanese and Korean, translated
  into Spanish or English. The most polished are Catalan, French, German and English
  for Spanish speakers, and Spanish for English speakers; the others work, with more
  mistakes. Want yours to get better? [Ask for it](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=better_language.yml).
- **Colours that follow you:** new, learning and known words look different, and
  the ones worth learning next stand out.
- **Dictionaries, slang and whole expressions:** *faire semblant* is one thing,
  not two words.
- **Cards your way:** a card for a word or for the whole sentence, with the translation
  or only the definition, in LinguaMiner's note type or in your own.
- **Books and articles:** import a `.txt` or `.epub` and read with the same
  clickable words.
- **Your words, wherever they come from:** import what you already know from
  Migaku, jpdb, LingQ or an Anki deck.

**Want more from it?** With a DeepL key it translates better, and with an AI of your choice
(Gemini, Claude, OpenAI, one on your own computer…) it explains why each word is said that
way. You can start free: [take it to the next level](docs/next-level.md)
([en español](docs/es/next-level.md)).

[Everything it does](docs/features.md) · [Guide with clips](docs/tutorial.md) ·
[3-minute video](https://youtu.be/_Iu7WcnNXAo)

### How is it different from asbplayer?

[asbplayer](https://github.com/asbplayer/asbplayer) is a very good free extension for the same
thing, with years of work in it. If your videos already have good subtitles, and you have it
set up with [Yomitan](https://yomitan.wiki) and Anki the way you like, you may not need
anything else. For Japanese it also does more: it can show the readings over each word, and
the pitch accent.

LinguaMiner is for when you would like some of this done for you:

- **There are no subtitles.** It listens to the video and writes them, on your computer.
- **They are out of time.** It listens to a bit and puts them in their place.
- **You don't want to set anything up.** The dictionaries, the translation and the card
  design come with it, in thirteen languages. Change the language, and your library, your
  words and the Anki deck change with it.

In exchange, it is a program to install and not just an extension. You don't have to choose:
[they can work together](docs/netflix.md#with-asbplayer).

## Privacy

What you watch and the words you look up stay on your computer. Nothing is sent
to the developer. Translating with DeepL and having words explained by an AI model are
optional, and you set them up yourself.
[Privacy policy](docs/privacy.md) · [Code signing policy](docs/code-signing.md) · [Report a security problem](SECURITY.md)

## Help

- [Something went wrong while installing](docs/install-guide.md#if-something-goes-wrong)
- In the app, **Settings → Report a problem** writes the report for you. You read
  it and decide whether to send it.
- Questions and ideas: [Discussions](https://github.com/thecopybookhare-cmd/lingua-miner/discussions)

## Want to help?

Nobody can check thirteen languages alone. If you speak one of them, the most
useful thing you can do is [tell us when a meaning is wrong](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=wrong_meaning.yml),
or [ask for the language you study to be improved](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=better_language.yml):
it helps us choose what comes next.
Trying the app on Windows or Linux and saying what went badly helps nearly as
much. Neither needs any code.

If you do write code, it's FastAPI, SQLite and plain JavaScript, with no build
step. [CONTRIBUTING.md](CONTRIBUTING.md) has the setup,
[How it is built](docs/architecture.md) shows you around, and the
[roadmap](docs/roadmap.md) says where a hand would make a difference.

Thank you to [ihonomic](https://github.com/ihonomic), who wrote the listening
cards and fixed five bugs, and to [brimalval](https://github.com/brimalval), who
found a security hole and closed it. To
[daichunghy](https://github.com/daichunghy),
[moaedsamer](https://github.com/moaedsamer) and
[langrenlibai](https://github.com/langrenlibai), who fixed what the open issues asked for, and
to [jmanuellb](https://github.com/jmanuellb), who wrote the tutorial in Spanish. And to
[huwhowell](https://github.com/huwhowell),
[Programmedtokill](https://github.com/Programmedtokill),
[Rene-V](https://github.com/Rene-V) and
[ansidalia-lansi](https://github.com/ansidalia-lansi): dictionaries, the Windows
installer, YouTube and transcription work today because they wrote to say they
didn't.

## Licence and fair use

Code under the [MIT licence](LICENSE); other people's work it uses is listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). It is for personal study:
respect copyright and each platform's terms, and don't redistribute what you
download.
