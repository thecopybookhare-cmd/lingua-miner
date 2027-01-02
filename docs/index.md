---
title: Learn a language from the videos you love
---

# Learn a language from the videos you love

Click a word in the subtitles and it becomes an Anki card, with the scene and the
speaker's voice. Free and open source, for Windows, Mac and Linux.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="screenshots/demo-light.webp">
  <img src="screenshots/demo.webp" alt="Click a word, read what it means, get the card" width="100%">
</picture>

## Install

**Windows:** open PowerShell, paste this line and press Enter. For 64-bit Windows 10
or 11 ([step by step](install-guide.html#windows)).

```powershell
winget install --id Git.Git -e --source winget --accept-source-agreements --accept-package-agreements; $env:Path += ";$env:ProgramFiles\Git\cmd;$env:LOCALAPPDATA\Programs\Git\cmd"; git clone --depth 1 https://github.com/thecopybookhare-cmd/lingua-miner "$HOME\LinguaMiner"; git -C "$HOME\LinguaMiner" pull --ff-only; & "$HOME\LinguaMiner\LinguaMiner-Setup.cmd"
```

**Mac and Linux:** open Terminal, paste this line and press Enter. The Mac needs
Apple silicon (M1 or later) and macOS 14 or later. If macOS warns you about
pasting, click *Paste Anyway* ([why it appears](install-guide.html#macos)).

```bash
curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
```

You will also want [Anki](https://apps.ankiweb.net), which is free, and Chrome for videos on
the web: the [checklist](install-guide.html#checklist) has everything, with its links.

The [step-by-step guide](install-guide.html) is written for people who have never
done this ([en español](es/install-guide.html)). There is also [Docker](docker.html).

## How it works

1. **Bring a video.** A file of yours, a YouTube link,
   [Netflix and Disney+](netflix.html), or [the video of another
   page](netflix.html#any-other-page). Books and podcasts work too.
2. **Get the subtitles.** It uses the video's own, or writes them by listening to
   it, on your computer.
3. **Click the word you don't know.** You see what it means in that sentence.
4. **Press Q.** The card goes to [Anki](https://apps.ankiweb.net), the free
   flashcard app that decides when you review it.

### What the card looks like

![The two sides of a card in Anki. Front: the word, its sentence, the scene and the voice. Back: the same, with the translation, the definition, and where it comes from](screenshots/anki-card-sides.webp)

On the front, the word in its sentence, with the scene and the speaker's voice. On the
back, what it means, the sentence translated, and the video and minute it comes from.

## Why it helps

- **It knows which words you know.** New, learning and known words look different,
  and that comes from your real reviews in Anki. You see how much of a video you
  understand before you watch it.
- **It tells you which word to learn next:** one you don't know, common enough to
  be worth it, and not somebody's name.
- **You don't start from zero.** Bring the words you already have in Migaku, jpdb,
  LingQ or an Anki deck.
- **It reads books too.** A `.txt` or an `.epub` gets the same clickable words, and
  a voice that reads each sentence.

Thirteen languages: Catalan, Spanish, French, English, German, Portuguese,
Italian, Dutch, Russian, Mandarin, Cantonese, Japanese and Korean, translated into
Spanish or English. The most polished are Catalan, French, German and English for Spanish
speakers, and Spanish for English speakers. If you
study another one and want it to get better, [ask for it](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=better_language.yml).

## Your things stay with you

It runs on your own computer, with no account and no subscription. What you watch
and the words you look up are not sent to the developer. Translating with DeepL
and having words explained by an AI model are optional, and you set them up yourself.
[Privacy policy](privacy.html)

## All the pages

### Using it

- [Install it, step by step](install-guide.html) ([en español](es/install-guide.html))
- [How to use it](tutorial.html) ([en español](es/tutorial.html)), with a clip for each part
- [Take it to the next level](next-level.html) ([en español](es/next-level.html)): better
  translations with DeepL, and an AI that explains each word
- [Everything it does](features.html)
- [Netflix and Disney+](netflix.html) ([en español](es/netflix.html)), and
  [what the browser extension does](extension.html)
- [Docker](docker.html)
- [Privacy policy](privacy.html) and [code signing policy](code-signing.html)
- [3-minute video](https://youtu.be/_Iu7WcnNXAo), recorded on an earlier version

### Helping, or building on it

- [Ways to help](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/CONTRIBUTING.md),
  most of them without writing code
- [Roadmap](roadmap.html): what comes next, and where a hand would matter most
- [Adding a language](adding-a-language.html)
- [How it is built](architecture.html)
- [The local API](api.html), to use it from a script of yours
- [Source code](https://github.com/thecopybookhare-cmd/lingua-miner)

### Getting an answer

- [If something goes wrong while installing](install-guide.html#if-something-goes-wrong)
- [Ask a question](https://github.com/thecopybookhare-cmd/lingua-miner/discussions), or
  [report a problem](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new/choose)
- [linguaminer@gmail.com](mailto:linguaminer@gmail.com)
