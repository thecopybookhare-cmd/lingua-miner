# LinguaMiner: Interactive Subtitles (browser extension)

LinguaMiner's subtitles on top of Netflix, in Chrome. Hover or click a word
for its meaning, and mine cards with the same keys as LinguaMiner's player.
The cards get the actor's audio and the scene, recorded by
[asbplayer](https://github.com/asbplayer/asbplayer).

Nothing here downloads or decrypts Netflix. The extension reads the
`<video>` element's time, plays, pauses and seeks it, and shows LinguaMiner
in a transparent layer over it.

## Install (once)

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and pick this `extension` folder.
3. Keep LinguaMiner open. Set up asbplayer as described in
   [docs/netflix.md](../docs/netflix.md).

When LinguaMiner updates, click the reload arrow on the extension's card in
`chrome://extensions` (or restart Chrome).

## Files

| File | What it does |
|---|---|
| `content.js` | Mounts the layer on `/watch` pages, sends the video's state and the keys, runs LinguaMiner's commands. |
| `page.js` | Runs inside the page to seek with Netflix's own player (setting `currentTime` crashes Netflix). |
| `overlay.html`, `overlay.js` | The extension page inside the layer. It loads LinguaMiner (`http://127.0.0.1:8977/?embed=netflix`) and passes the messages. |
| `background.js` | The toolbar icon turns the layer on and off. |
| `options.html` | LinguaMiner's port, 8977 unless you changed it. |
