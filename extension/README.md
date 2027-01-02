# LinguaMiner: Interactive Subtitles (browser extension)

LinguaMiner's subtitles on top of Netflix and Disney+, in Chrome. Hover or click a word
for its meaning, and mine cards with the same keys as LinguaMiner's player.
The cards get the actor's audio and the scene.

This folder works on both, and over the video of any other page when you click its icon. The store's package asks for Netflix only for now (`STORE_SITES` in `scripts/build_extension.py`).

Nothing here downloads or decrypts any video. The extension reads
the `<video>` element's time, plays, pauses and seeks it, and shows LinguaMiner in a
transparent layer over it. It reads the text of the site's subtitles, and when you make a
card it records the tab while that sentence plays. On other pages, **Sync** can also listen to
the tab, for up to 45 seconds, to put the subtitles on time.

## Install

**From the Chrome Web Store:** it's on its way. The link goes here and in
[docs/netflix.md](../docs/netflix.md) once Google publishes it. Chrome keeps that
copy up to date.

**From this folder** (until then, or to work on it):

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and pick this `extension` folder.
3. Keep LinguaMiner open and play something on Netflix or Disney+.

When LinguaMiner updates, click the reload arrow on the extension's card in
`chrome://extensions` (or restart Chrome). Don't keep both copies: only one of
them works.

## Development

- Test it without Netflix with the [harness](../scripts/netflix_harness/README.md).
- `python scripts/build_extension.py` checks the folder and makes the store's .zip
  in `dist/`. Only the files in its `FILES` list go in: add yours there.
- If the store already has this version, changing anything here means raising the
  version number. [CONTRIBUTING.md](../CONTRIBUTING.md) has the rule.
- Publishing, step by step: [docs/store/README.md](../docs/store/README.md)
  (in Spanish).

## Files

| File | What it does |
|---|---|
| `content.js` | Mounts the layer while an episode is open, sends the video's state and the keys, runs LinguaMiner's commands. What each site does its own way is in `NETFLIX` and `DISNEY`, at the top. |
| `page.js` | Runs inside the page to seek with Netflix's own player (setting `currentTime` crashes Netflix). |
| `page-disney.js` | The same for Disney+, whose `<video>` doesn't know the film's time: its player gives the time, seeks, plays and pauses. |
| `page-subs.js` | Finds Netflix's subtitles in the language being studied, and reads their text. |
| `page-disney-subs.js` | The same for Disney+, where a film's text comes in many files: it reads them all and joins them. |
| `web-video.js` | On any other page, after a click on the icon: which `<video>` is being watched, in each frame of the tab. |
| `web-site.js` | The same as `NETFLIX` and `DISNEY`, for any other page: which film it is, where the overlay goes, when the keys are LinguaMiner's. |
| `page-web-subs.js` | Finds the subtitles of any other page. |
| `record.js` | Takes the video to the line of a card, records it, and leaves the video as it was. It also listens to a bit of what is playing, to put the subtitles on time. |
| `recorder.html`, `recorder.js`, `webp.js` | The page nobody sees that does the recording, and the moving picture it makes. |
| `overlay.html`, `overlay.js` | The extension page inside the layer. It loads LinguaMiner (`http://127.0.0.1:8977/?embed=netflix`) and passes the messages. |
| `background.js` | The toolbar icon turns the layer on and off, and lets a card record its line. On any other page, it finds the frame with the video and asks for permission if it is another site's, or for all sites if that one wasn't enough. When it is installed and when Chrome starts, it tells LinguaMiner that it is there. |
| `options.html` | LinguaMiner's port, 8977 unless you changed it. |
