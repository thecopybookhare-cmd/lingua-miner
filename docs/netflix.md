# Netflix with LinguaMiner

LinguaMiner can't open Netflix. The video is encrypted (DRM), and breaking
that is off the table. Language Reactor and Migaku don't download it either.
They are browser extensions that work on top of the Netflix page while you
watch.

LinguaMiner does the same with two extensions in Chrome:

- **LinguaMiner for Netflix** (in this repo, in the `extension` folder) puts
  LinguaMiner's subtitle line on top of the video. It has the word colours,
  the popup and the card editor you already use, and the same keys as
  LinguaMiner's player.
- **[asbplayer](https://github.com/asbplayer/asbplayer)** (free, open source)
  reads Netflix's subtitle track and records each line's audio and image
  for the cards.

The cards are the same as from any other video in LinguaMiner: the word, its
translation, the sentence and its translation, the definition, the actor's
voice and the scene.

## Setup (once)

1. **Chrome** (or another Chromium browser). In Firefox, asbplayer can't
   record audio from DRM video.
2. Install [asbplayer](https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab)
   (v1.23 or later).
3. In LinguaMiner, open ⚙️ *Settings → Netflix and other sites*. It shows two
   addresses and the note type to use.
4. In asbplayer's settings:
   - **Misc → Enable WebSocket client**: on. **WebSocket Server URL**:
     `ws://127.0.0.1:8977/ws`. LinguaMiner's settings then say *● asbplayer
     connected*.
   - **Anki → AnkiConnect URL**: `http://127.0.0.1:8977/ankiconnect`.
   - **Anki → Note type**: the one LinguaMiner shows, usually `LinguaMiner`.
     If you installed before the rename it's `CatalaMiner`, with the same
     fields.
   - **Anki → Card fields**:

     | asbplayer | LinguaMiner note field |
     |---|---|
     | Sentence | `Frase` |
     | Word | `Paraula` |
     | Definition | `Definicio` |
     | Audio | `Audio` |
     | Image | `Imatge` |
     | Source | `Font` |

   - **Auto-load detected subtitles**: on. asbplayer then picks the subtitle
     track for each episode by itself.
   - **Display subtitles**: off. LinguaMiner shows the line; asbplayer's
     would appear twice.
   - The **image format**: animated **WebP**. The card's image then moves,
     like the GIFs LinguaMiner makes from your own videos.
5. Load **LinguaMiner for Netflix**:
   1. Open `chrome://extensions` and turn on **Developer mode** (top right).
   2. Click **Load unpacked** and pick the `extension` folder inside your
      LinguaMiner folder.
6. In LinguaMiner, the study language must be the show's language. If the
   subtitles are in another one, LinguaMiner warns you.

Keep LinguaMiner open while you watch. You can minimise it, but closing it
turns the subtitles off. Anki can stay closed: cards wait in the queue, with
their audio and image.

## Watching

Open an episode on netflix.com with subtitles in the language you study. If
asbplayer doesn't pick the track by itself, choose it once with its track
picker (`Ctrl+Shift+F`). The LinguaMiner line then shows over the video.
Netflix's own subtitles hide while it's there.

- **Hover a word** to see its meaning. The video pauses and resumes when you
  move away, as in LinguaMiner.
- **Click a word** to pin the popup, then use ➕ (straight to Anki) or ✏️
  (open the editor first).
- The editor opens once asbplayer has recorded the line, a few seconds
  later, with its audio and image already in it.

The extension's icon in Chrome's toolbar turns the LinguaMiner line on and
off. When it's off, Netflix and its keys work as usual.

## Keys

The same as in LinguaMiner's player, including any you changed in ⚙️:

| Key | What it does |
|---|---|
| Space | Play / pause |
| A or ← · D or → | Previous / next line |
| S or ↓ | Repeat the line |
| W or ↑ (Shift: the translation) | Hide the subtitle |
| Q / Shift+Q | Card straight to Anki / open the editor (with the word under the mouse) |
| 1–5 | Word status |
| E | Translation under the line |
| P | Pause at the end of every line |
| R | Next recommended sentence |
| C | Copy the line |
| G | All the episode's lines, on the right |
| F | Netflix fullscreen |
| [ / ] | Shift the subtitles 0.1 s |
| K | Condensed: skip the silences |
| ? | All the keys |

While the LinguaMiner line is on, these keys are LinguaMiner's. Netflix's
←/→ (10 s) and ↑/↓ (volume) come back when you turn the line off with the
icon. Typing in Netflix's search box works as usual.

## What to expect

- **Each card replays its line once.** asbplayer records the audio by
  playing the line, which takes 2–5 seconds. The LinguaMiner line hides
  meanwhile: asbplayer records the tab as it looks, so it would end up in the
  card's image.
- **If LinguaMiner is closed,** Netflix works as usual, with a short note to
  open it. When you do, the line comes back by itself.
- **If asbplayer isn't connected,** the line waits for it. A card mined
  without it has no audio or image, and LinguaMiner says so.
- **Netflix changes its page from time to time.** asbplayer usually needs an
  update; check its releases if the subtitles stop showing up. When
  LinguaMiner updates, reload the extension in `chrome://extensions` (the
  circular arrow on its card).
- **Only this computer can use any of this.** Other devices in share mode
  can't, and neither can web pages. Only browser extensions, asbplayer's own
  site and localhost get through.
- **Notes of other types go to Anki untouched.** That covers your own decks
  and anything else that isn't a LinguaMiner note.

## Without the extension

LinguaMiner also works with asbplayer alone. **🍿 Netflix** in the library
opens the episode's subtitles as a session you can read and mine. Clicking a
line's time moves Netflix there. **`Ctrl+Shift+Z`** in Netflix captures the
line that's playing, and LinguaMiner jumps to it so you can pick the word.
Nothing follows the video, though, which is why the extension exists.
