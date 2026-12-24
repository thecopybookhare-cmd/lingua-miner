# Netflix and Disney+ with LinguaMiner

[En español](es/netflix.md)

LinguaMiner can't open Netflix or Disney+. The video is encrypted (DRM), and breaking
that is off the table. Language Reactor and Migaku don't download it either.
They are browser extensions that work on top of the page while you watch.

LinguaMiner does the same with two extensions in Chrome:

- **LinguaMiner: Interactive Subtitles** (in this repo, in the `extension` folder) puts
  LinguaMiner's subtitle line on top of the video. It has the word colours,
  the popup and the card editor you already use, and the same keys as
  LinguaMiner's player.
- **[asbplayer](https://github.com/asbplayer/asbplayer)** (free, open source)
  reads the site's subtitle track and records each line's audio and image
  for the cards.

The cards are the same as from any other video in LinguaMiner: the word, its
translation, the sentence and its translation, the definition, the actor's
voice and the scene.

| | What you need |
|---|---|
| **Netflix** | The steps below. |
| **Disney+** | The same steps, with the LinguaMiner extension loaded from its folder (step 4). The store's copy will only cover Netflix at first. If you had loaded the extension before Disney+ was added, click its circular arrow in `chrome://extensions` and reload the Disney+ tab. |

## Setup (once)

The **Streaming** page in LinguaMiner's sidebar opens a guide with these steps. Each
one ticks itself off once LinguaMiner sees it done.

1. **Chrome** (or another Chromium browser). In Firefox, asbplayer can't
   record audio from DRM video.
2. Install [asbplayer](https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab)
   (v1.23 or later; Chrome keeps it up to date). It opens a welcome tab: you
   can close it.
3. **Set up asbplayer in one step.** In the guide (the **Streaming** page in the sidebar), click **LinguaMiner settings for asbplayer**. In
   asbplayer (the puzzle piece at the top right of Chrome, then asbplayer),
   open **Settings → Misc → Import Settings** and pick the file
   (`linguaminer-asbplayer.json`). asbplayer only changes the settings in
   the file and keeps everything else. Those are its Anki settings (address,
   note type and fields) and the image size, and it turns off asbplayer's own
   subtitles on every site. **If you already use asbplayer with Anki, save
   your settings first** with **Settings → Misc → Export Settings**.
   The **Streaming** page then says *● asbplayer connected*.
4. Install **LinguaMiner: Interactive Subtitles**. It's on its way to the Chrome
   Web Store; once Google publishes it, the guide shows a button to add it from
   there. Until then, load it from its folder:
   1. Open `chrome://extensions` and turn on **Developer mode** (top right).
   2. Click **Load unpacked** and pick the `extension` folder inside your
      LinguaMiner folder. The guide's **Open the folder** button shows it.

   This copy works on Netflix and Disney+. When you move to the store's, remove the one from the folder in
   `chrome://extensions`. With both installed, only one of them works.
5. In LinguaMiner, the study language must be the show's language. If the
   subtitles are in another one, LinguaMiner warns you.

### What the settings file sets (or set it by hand)

The guide shows the same values, with copy buttons, under *Set it up by
hand*.

- **Misc → Enable WebSocket client**: on. **WebSocket Server URL**:
  `ws://127.0.0.1:8977/ws`.
- **Anki → Anki Connect URL**: `http://127.0.0.1:8977/ankiconnect`.
- **Anki → Note Type**: the one LinguaMiner shows, usually `LinguaMiner`.
  If you installed before the rename it's `CatalaMiner`, with the same
  fields.
- **Anki → fields**:

  | asbplayer | LinguaMiner note field |
  |---|---|
  | Sentence Field | `Frase` |
  | Word Field | `Paraula` |
  | Definition Field | `Definicio` |
  | Audio Field | `Audio` |
  | Image Field | `Imatge` |
  | Source Field | `Font` |

- **Streaming Video → Auto-load detected subtitles**: on. asbplayer then
  picks the subtitle track for each episode by itself.
- **Streaming Video → Display subtitles**: off. LinguaMiner shows the line;
  asbplayer's would appear twice.
- **Streaming Video → Capture format**: Animated WebP, **Animated image
  FPS**: 25. The card's image moves, like the GIFs LinguaMiner makes from
  your own videos.
- **Mining → Image capture → Max capture width**: 420 (height: 0, no
  limit). Without it asbplayer records the whole window (3420×2148 on a
  retina Mac), and compressing each frame takes it about half a second: the
  image comes out at ~2 fps whatever the fps setting, and weighs 0.6–1.5 MB.
  At 420 px a 3-second line at 25 fps weighs about 450 KB. If an image
  arrives wider than 800 px, LinguaMiner says so.

Keep LinguaMiner open while you watch. You can minimise it, but closing it
turns the subtitles off. Anki can stay closed: cards wait in the queue, with
their audio and image.

## Watching

Open an episode on Netflix or Disney+ with subtitles in the language you study. If
asbplayer doesn't pick the track by itself, choose it once with its track
picker: **⌃ Control+Shift+F** on a Mac (Control, not ⌘), **Ctrl+Shift+F**
elsewhere. The LinguaMiner line then shows over the video. The site's own
subtitles hide while it's there.

- **Hover a word** to see its meaning. The video pauses and resumes when you
  move away, as in LinguaMiner. The line stays on screen while the popup is
  open, even if you reached the word at the very end of the line.
- **Move the mouse to the top** of the video to see how much of the episode
  you understand: the bar shows the words you know (violet), are learning
  (yellow) and new ones (red), the % known and whether the episode is at
  your level (90 % or more: comfortable · 75–89 %: at your level · 60–74 %:
  challenging · under 60 %: hard). Only the words you marked or mined count
  as known, so you understand more than it says.
- **Click a word** to pin the popup, then use ➕ (straight to Anki) or ✏️
  (open the editor first).
- The editor opens once asbplayer has recorded the line, a few seconds
  later, with its audio and image already in it.

The extension's icon in Chrome's toolbar turns the LinguaMiner line on and
off. When it's off, the site and its keys work as usual.

## Keys

The same as in LinguaMiner's player, including any you changed under **Settings → Keyboard shortcuts**:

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
| F | Full screen |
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
  LinguaMiner updates, an extension loaded from the folder needs a reload in
  `chrome://extensions` (the circular arrow on its card); Chrome updates the
  store's copy by itself. If the extension is older than the app needs, a note
  over Netflix says so.
- **Only this computer can use any of this.** Other devices in share mode
  can't, and neither can web pages. Only browser extensions, asbplayer's own
  site and localhost get through.
- **Notes of other types go to Anki untouched.** That covers your own decks
  and anything else that isn't a LinguaMiner note.

## Without the extension

LinguaMiner also works with asbplayer alone. When asbplayer has an episode's
subtitles and the extension isn't showing them, the **Streaming** page says so at
the top, with the title. *Open here* opens them as a session you can read and
mine. Clicking a
line's time moves Netflix there. **`Ctrl+Shift+Z`** in Netflix captures the
line that's playing, and LinguaMiner jumps to it so you can pick the word.
Nothing follows the video, though, which is why the extension exists.
