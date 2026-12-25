# Netflix and Disney+ with LinguaMiner

[En español](es/netflix.md)

LinguaMiner can't open Netflix or Disney+. The video is encrypted (DRM), and breaking
that is off the table. Instead, a browser extension puts LinguaMiner on top of the page
while you watch, with the word colours, the popup, the card editor and the keys of
LinguaMiner's own player.

| | What you need |
|---|---|
| **Netflix** | LinguaMiner's extension. |
| **Disney+** | LinguaMiner's extension and another one, [asbplayer](https://github.com/asbplayer/asbplayer), which is free. |

[Install LinguaMiner](install-guide.md) first. You also need Chrome or a browser made
from it (Edge, Brave…). The **Streaming** page, in LinguaMiner's sidebar, has these same
steps and ticks them off.

## Netflix

### Add the extension (once)

It's on its way to the Chrome Web Store. Once Google publishes it, the **Streaming** page
will have a button to add it. Until then:

1. In Chrome, open `chrome://extensions` and turn on **Developer mode**, at the top right.
2. Click **Load unpacked** and pick the `extension` folder inside your LinguaMiner folder.
   **Open the folder**, on the Streaming page, shows you where it is.
3. Keep its icon in view: click the puzzle piece at the top right of Chrome, then the pin
   next to LinguaMiner. You'll need it for your cards.

When you move to the store's copy, remove this one in `chrome://extensions`: with both
installed, only one works.

### Open an episode

Leave LinguaMiner open and play something in the language you study in LinguaMiner. Its
line shows over the video by itself, and Netflix's own subtitles hide. You can minimise
LinguaMiner, but closing it takes the line away.

### Your first card

Point at a word and press **Q**. A notice asks you to **click LinguaMiner's icon** in
Chrome's toolbar, or to press **Alt+Shift+L** (**Option+Shift+L** on a Mac), which is
handy in full screen. Chrome doesn't let an extension record a tab without that click.

- The first time ever, Chrome also asks for permission. Accept it, and click the icon once
  more if the notice says so.
- After that, it's one click per visit: it lasts while you stay on Netflix in that tab,
  even if you change episode.

The line then plays once while its voice and picture are recorded, and the video goes back
to how you had it.

If you already have asbplayer, you can keep it. Netflix doesn't need it, and it's best
turned off there. While it is connected and you haven't clicked the icon, asbplayer is the
one that records.

## Disney+

There, LinguaMiner's extension can't read the subtitles yet, and asbplayer gets them. You
set it up once:

1. **Load LinguaMiner's extension from its folder**, [as for Netflix](#netflix).
   The store's copy will only work on Netflix at first. If you loaded it before Disney+ was
   added, click its circular arrow in `chrome://extensions` and reload the Disney+ tab.
2. **Install [asbplayer](https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab)**
   (v1.23 or later). It opens a welcome tab: you can close it.
3. **Set it up with a file.** On the **Streaming** page, under *Disney+, with asbplayer*,
   click **LinguaMiner settings for asbplayer** to download it. In Chrome, click the puzzle
   piece, then asbplayer, go to **Settings → Misc → Import Settings** and pick
   `linguaminer-asbplayer.json`. It changes asbplayer's Anki settings and image size, and
   turns off its own subtitles on every site. **If you already use asbplayer with Anki, save
   your settings first** with **Export Settings**, in the same place.
4. **Open an episode** with audio and subtitles in the language you study. If LinguaMiner's
   line doesn't show up, pick the track by hand: **⌃ Control+Shift+F** on a Mac (Control,
   not ⌘), **Ctrl+Shift+F** elsewhere.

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

## Watching

- **Hover a word** to see its meaning. The video pauses, and goes on when you move away.
- **Click a word** to pin the popup, then use ➕ (straight to Anki) or ✏️ (open the editor
  first). The editor opens once the line is recorded, with its voice and picture in it.
- **Move the mouse to the top** of the video to see how much of the episode you understand:
  the words you know (violet), are learning (yellow) and new ones (red), and whether it's at
  your level (90 % or more: comfortable · 75–89 %: at your level · 60–74 %: challenging ·
  under 60 %: hard). Only the words you marked or mined count as known, so you understand
  more than it says.
- **Click the extension's icon** to turn the line off, and again to turn it back on. The one
  time it does something else is when a card is waiting for that click.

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

## When something fails

| What you see | What to do |
|---|---|
| **No line over the video** | Check that LinguaMiner is open and that the extension's icon doesn't say *off*. Then reload the page. |
| **"Netflix has no … subtitles for this title"** | Not every title has them in every language. Try another, or check in **Settings** which language you're studying. |
| **"Netflix only has its … subtitles as pictures"** | They can't be read. Try another title. |
| **"Couldn't read the subtitles"** | Turn them on in Netflix's own menu, in the language you study, and reload the page. |
| **A card without voice or picture** | The click on the icon was missing: the notice waits about 25 seconds. Click it when the next card asks. |
| **"Reload the LinguaMiner extension"** | The app was updated and the extension in the folder wasn't. Click the circular arrow on its card in `chrome://extensions`, then reload the page. Chrome updates the store's copy by itself. |
| **On Disney+, "Connect asbplayer"** | asbplayer is off or not set up: go through [its steps](#disney). |

Netflix and Disney+ change their pages from time to time, and the line can stop showing up
until there is an update.

## Good to know

- **Anki can stay closed.** Cards wait in LinguaMiner, with their voice and picture.
- **If LinguaMiner is closed,** the site works as usual, with a short note to open it. When
  you do, the line comes back by itself.
- **Everything stays on this computer.** Other devices in share mode can't use any of this,
  and neither can web pages.
- **With asbplayer, notes of other types go to Anki untouched.** That covers your own decks
  and anything else that isn't a LinguaMiner note.

## Without the extension

LinguaMiner also works with [asbplayer alone](#disney), on either site. When asbplayer has an
episode's subtitles and the extension isn't showing them, the **Streaming** page says so at
the top, with the title. *Open here* opens them as a session you can read and mine. Clicking
a line's time moves the video there. **`Ctrl+Shift+Z`** on the video captures the line that's
playing, and LinguaMiner jumps to it so you can pick the word. Nothing follows the video,
though, which is why the extension exists.
