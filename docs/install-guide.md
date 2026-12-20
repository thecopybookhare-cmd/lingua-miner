# Installing LinguaMiner, step by step

This guide assumes you have **never opened a terminal**. There is exactly one
line to copy and paste. Everything else is clicking.

Total time: about 10 minutes, most of it waiting for downloads.

---

## What you are installing

LinguaMiner runs **on your own computer**. There is no account, no server and
no subscription — which is also why there is no `.dmg` to double-click: the
installer has to fetch the pieces (the translator, the dictionaries, the
speech-to-text model) and wire them up for your machine.

You will also want **Anki**, the flashcard app the cards are sent to. That one
*is* a normal installer.

---

## macOS

### 1. Open Terminal

Press `⌘ Space`, type `terminal`, press `Enter`. A window with white or black
text appears. That is it — it's just a place to paste one line.

### 2. Paste this line and press Enter

```bash
curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
```

Copy it whole, click into the Terminal window, paste (`⌘V`), press `Enter`.

### 3. Wait

Text scrolls for several minutes. That is normal — it is downloading. If macOS
asks you to install "command line developer tools", say **yes** and, once that
finishes, paste the same line again.

When it is done you will see a line telling you the app was created.

### 4. Open the app

Press `⌘ Space`, type `LinguaMiner`, press `Enter`. From now on this is how you
open it — you never need the Terminal again.

---

## Windows

No terminal needed.

### 1. Download the installer

[**LinguaMiner-Setup.cmd**](https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download/LinguaMiner-Setup.cmd)

Your browser may say the file "isn't commonly downloaded". Choose *Keep*.

### 2. Double-click it

Windows asks once whether to run something from the internet. Click
*More info*, then *Run anyway*. That's the only question it asks.

<details><summary>Prefer the terminal, or Windows doesn't let you open the file?</summary>

Press the `Windows` key, type `powershell` and press `Enter`. Paste this line
(right-click pastes) and press `Enter`. It installs Git, from Microsoft's own
catalogue:

```powershell
winget install --id Git.Git -e
```

Close that window, open PowerShell again the same way, and paste these two
lines, one at a time:

```powershell
git clone https://github.com/thecopybookhare-cmd/lingua-miner.git LinguaMiner
```
```powershell
.\LinguaMiner\LinguaMiner-Setup.cmd
```
</details>

### 3. Wait, then open it

Same as above: several minutes of scrolling text. When it finishes you get a
LinguaMiner shortcut — use that from now on.

---

## First launch

The app opens on **Your library**, with a *Getting started* card that walks you
through the three steps and shows what is still downloading. Two things worth
knowing:

- **The interface picks your system language** (English, Spanish or Catalan).
  You can change it any time under **Settings → Language → Interface language**.
- **Pick the language you're learning first**, in the *Getting started* card.
  The app downloads what that language needs, and nothing else.
- **The first transcription downloads its model** (about 0.5 GB) the first time
  you press *Transcribe*. The default is the fast one: a 45-minute episode takes
  roughly ten minutes on a recent laptop, and the bar tells you how long is
  left. The *best quality* models are much slower — hours per episode.

---

## Anki (where the flashcards go)

**The easy way:** install [Anki](https://apps.ankiweb.net), and when you've
mined some cards, open **Settings → Anki → Cards to .apkg → Export**. Open the file
and Anki imports it — on your computer, in AnkiDroid, or in AnkiMobile on the
iPhone. Importing the same file again updates the cards, it doesn't duplicate
them.

**The automatic way**, so cards go straight into Anki as you mine and the words
you know stop being highlighted:

1. Install [Anki](https://apps.ankiweb.net) — normal installer, click through it.
2. Open Anki → *Tools* → *Add-ons* → *Get Add-ons…*
3. Paste the code `2055492159` and press OK. That is **AnkiConnect**, the bridge
   LinguaMiner talks to.
4. **Restart Anki.**

Keep Anki open while you mine. If it is closed, cards queue up inside
LinguaMiner and send themselves the next time it sees Anki running — nothing
is lost.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `command not found: git` (macOS) | Run `xcode-select --install`, wait for it to finish, then paste the install line again |
| Windows says the installer is a trojan, or deletes it | Versions up to 1.41.0 did this: Defender didn't like how they downloaded the app. Download [the current one](https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download/LinguaMiner-Setup.cmd) again. If it still happens, leave your antivirus on and [tell us](https://github.com/thecopybookhare-cmd/lingua-miner/issues) the name it gives, from *Windows Security → Protection history* |
| The Anki badge is red or says "Anki…" | Open Anki, check AnkiConnect is installed, then click the badge to re-check |
| Translations are empty | Open **Library** and press *Download translator and dictionaries* in the *Getting started* card, or run `./install.sh` again |
| Transcription seems stuck | It isn't — analysing a 50-minute episode takes a minute or two before the bar moves; then it shows how long is left. Press *Transcribe* **once** and let it work |
| A video won't play | `.mkv` files get converted automatically when you import them; give it a moment |

Still stuck? [Open an issue](https://github.com/thecopybookhare-cmd/lingua-miner/issues)
and paste what the terminal printed.

---

## Updating later

Open **Settings → Updates → Check for updates**. It updates itself; no terminal
needed. Once in a while an update needs new pieces: on Mac and Linux the app
installs them itself, and on Windows it asks you to close it and double-click
**LinguaMiner-Setup.cmd** again.
