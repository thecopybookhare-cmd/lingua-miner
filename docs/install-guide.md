# Installing LinguaMiner, step by step

For people who have never installed anything like this. Allow about 10 minutes,
most of it waiting. [En español](es/install-guide.md)

- [Windows](#windows): download a file and open it.
- [Mac](#macos): paste one line.
- [Anki](#anki-where-the-flashcards-go): where your cards go.
- [Netflix and Disney+](netflix.md): only if you want to use it there.

## What your computer needs

| | |
|---|---|
| **Windows** | 64-bit Windows 10 (version 1809) or Windows 11, and about 1.5 GB free |
| **Mac** | Apple silicon (M1 or later), macOS 14 or later, and about 1.5 GB free |

Each language takes a few hundred MB more, and transcribing videos that have no
subtitles, at least another 500.

## How the pieces fit

| Piece | What it does | Do you need it? |
|---|---|---|
| **LinguaMiner** | Plays the video, shows the words and makes the cards. It runs on your own computer, with no account. | Yes |
| **Anki** | Keeps the cards and decides when you review them. | Yes, but it can wait until you have cards |
| **The browser extension** | Puts LinguaMiner's subtitles on top of the video, and records the voice and the picture of each card. | Only for Netflix and Disney+ |
| **asbplayer** | Gets the subtitles of Disney+. It is somebody else's extension, and free. | Only for Disney+ |

---

## Windows

### 1. Download the installer

[**LinguaMiner-Setup.exe**](https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download/LinguaMiner-Setup.exe)

Your browser may say the file "isn't commonly downloaded". Choose *Keep*.

### 2. Open it

Windows may show a blue window that says *Windows protected your PC*. Click
*More info*, then *Run anyway*.

It appears because the installer isn't signed yet: a signature is a certificate
that tells Windows who made the file ([code signing policy](code-signing.md)). It doesn't mean something was found in it.
The [code that builds it](https://github.com/thecopybookhare-cmd/lingua-miner/tree/main/installer/windows) is public, and GitHub builds it,
not somebody's computer. If your antivirus names a specific threat, that is
different: leave it on and [tell us](https://github.com/thecopybookhare-cmd/lingua-miner/issues).

### 3. Press Install and wait

It downloads what the app needs, which takes a few minutes. Then it opens
LinguaMiner and leaves an icon on your desktop and in the Start menu. You don't
need administrator permission.

To remove it: *Settings → Apps → LinguaMiner → Uninstall*. It asks before
deleting your words and cards.

<details><summary>Do you have an older copy, installed with LinguaMiner-Setup.cmd?</summary>

It keeps working and updating as before. If you want the new icon and window,
close it and install the .exe: your words, cards and settings are kept outside
the app, and both use the same ones. Then you can delete the old `LinguaMiner`
folder inside your user folder.
</details>

<details><summary>Prefer the terminal?</summary>

Press the `Windows` key, type `powershell` and press `Enter`. Paste this line and
press `Enter`. It installs Git, from Microsoft's own catalogue:

```powershell
winget install --id Git.Git -e
```

Close that window, open PowerShell again, and paste these two lines, one at a
time:

```powershell
git clone https://github.com/thecopybookhare-cmd/lingua-miner.git LinguaMiner
```
```powershell
.\LinguaMiner\LinguaMiner-Setup.cmd
```
</details>

---

## macOS

You need a Mac with Apple silicon (M1 or later) and macOS 14 or later. To check,
open the Apple menu → *About This Mac*. Intel Macs aren't supported for now.

### 1. Open Terminal

Press `⌘ Space`, type `terminal`, press `Enter`. A window with white or black
text appears. That is it — it's just a place to paste one line, and you only need
it this once.

### 2. Paste this line and press Enter

```bash
curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
```

Copy it whole, click into the Terminal window, paste (`⌘V`), press `Enter`.

macOS may show an alert that says *Possible malware, Paste blocked*. Click *Paste
Anyway*. It appears when somebody who hardly ever uses Terminal pastes something
copied from a web page, whatever the text says, because some scams work that way.
It is right to be careful, so here is
[the script that line runs](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/bootstrap.sh):
it downloads LinguaMiner from this project's page on GitHub, checks that the file
is the published one, and puts it in your Applications folder. It never asks for
your password.

### 3. Wait for the app

LinguaMiner opens in its own window and downloads what it needs, which takes a few
minutes. You can close Terminal. When it finishes, the app opens by itself.

### 4. Open it another day

Press `⌘ Space`, type `LinguaMiner`, press `Enter`.

### To remove it

1. Quit LinguaMiner. In Finder, press `⇧ ⌘ G`, paste `~/Applications` and press
   `Enter`. Move *LinguaMiner* to the Trash.
2. Press `⇧ ⌘ G` again, paste `~/Library/Application Support` and press `Enter`.
   Move the *LinguaMinerProgram* folder to the Trash: it is what the app downloaded.
3. Your words, cards and videos, and the downloaded models, are in the *LinguaMiner*
   folder next to it. Leave it there if you may come back. What you already sent to
   Anki stays in Anki.

<details><summary>Do you have an older copy, with a LinguaMiner folder inside your user folder?</summary>

It keeps working and updating as before. If you want the new app, paste the line
above: your words, cards and settings are kept outside the app, and both use the
same ones. Then you can delete that old `LinguaMiner` folder. If you loaded the
browser extension from it, load it again first: the **Streaming** page opens the new
folder.
</details>

---

## First launch

The app opens on **Library** with a guide. It explains what each piece does, asks
which language you're learning and helps you make your first card. Then it connects
Anki and, if you want Netflix or Disney+, adds the browser extension. Each step ticks
itself when it's done.

![The guide: how it works, your language, Netflix, your first card and Anki](tutorial/00-guide.webp)

You can close it and open it again from **Tutorials**. Worth knowing:

- **The interface picks your system language** (English, Spanish or Catalan).
  You can change it any time under **Settings → Language → Interface language**.
- **Pick the language you're learning first**, in the guide.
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
| On a Mac, the window says the download didn't finish | Check your connection and press *Try again*, or open LinguaMiner again later: it continues where it left off |
| Windows says the installer is a trojan, or deletes it | Leave your antivirus on and [tell us](https://github.com/thecopybookhare-cmd/lingua-miner/issues) the name it gives, from *Windows Security → Protection history* |
| The Windows installer says the download didn't finish | Check your connection and press *Retry*, or open the installer again later: it continues where it left off |
| The app says *Anki is not responding* | Open Anki, check AnkiConnect is installed, then click that message to check again |
| Translations are empty | Open **Tutorials → Open the setup guide**, go to *Language* and press *Download* |
| Transcription seems stuck | It isn't — analysing a 50-minute episode takes a minute or two before the bar moves; then it shows how long is left. Press *Transcribe* **once** and let it work |
| A video won't play | `.mkv` files get converted automatically when you import them; give it a moment |

Still stuck? [Open an issue](https://github.com/thecopybookhare-cmd/lingua-miner/issues),
or write to [linguaminer@gmail.com](mailto:linguaminer@gmail.com).

---

## Updating later

Open **Settings → Updates → Check for updates**. It updates itself. On Windows
and on a Mac the app closes for a few minutes and opens again by itself.
