# The player bench

Pages that imitate the ways a web player can be made, and a script that opens them
in a real Chrome with the extension and looks at what comes out. It is for the
"any page" part of the extension: Netflix and Disney+ have their own tests.

Nothing here comes from a real site. The film is a test card with a beep, and the
shape of each page was taken from looking at public players in December 2026: Plyr,
Video.js, hls.js, dash.js, Vidstack, JW Player (inside a shadow root at
archive.org), MediaElement.js, Fluid Player, Vimeo, Wistia, Brightcove, PeerTube,
TED, Wikimedia, Arte and others.

```bash
mkdir -p /tmp/bench/hls && cd /tmp/bench
ffmpeg -f lavfi -i "testsrc2=s=640x360:r=12:d=122" -f lavfi -i "sine=440:d=122" -c:v libx264 -profile:v baseline -g 24 -pix_fmt yuv420p -c:a aac -movflags +faststart film.mp4
ffmpeg -i film.mp4 -c copy -hls_time 6 -hls_playlist_type vod -hls_segment_type fmp4 -hls_segment_filename "hls/s%03d.m4s" hls/film.m3u8
ffmpeg -f lavfi -i "color=red:s=640x360:r=12:d=6" -f lavfi -i "sine=900:d=6" -c:v libx264 -profile:v baseline -pix_fmt yuv420p -c:a aac ad.mp4
node scripts/player_bench/server.mjs /tmp/bench
```

Then, with a separate app (never your own one: the bench opens sessions in it) and a
copy of the extension that points at its port:

```bash
node scripts/player_bench/run.mjs --chrome "<Chrome for Testing>" --ext <copy of extension/> --app 8979 --shots /tmp/bench/shots
```

The `hear-…` pages ask the app to transcribe the film, so they need more: the same film
with a voice that says its 30 lines ("The one house is on the hill.", one every 4 seconds
from second 2) in `/tmp/bench/spoken`, as `film.mp4`, `film.m3u8` with `s000.m4s…`, and
`dash.mpd`; the Whisper model already downloaded in the app's folder; and an app that takes
the bench's addresses for the internet's. It refuses the ones of your own computer
(`stream.is_public`), so start it with a script of yours that lets `*.localhost:8971`
through.

`hear-varied` and `hear-slow` need another film, in `/tmp/bench/varied/film.mp4`: a minute
and a half of a voice telling something with no repeated sentences, and the index at the
front (`-movflags +faststart`). Repeated ones make Whisper several times slower. The slow
page gives it out little by little, as some archives do. Run the `hear-…` pages one at a
time: with several listening at once, their times say nothing.

Add the names of some pages at the end to run only those. `hard` marks the cases
that may not be possible; they don't count as failures.

To add a player, add its page to `pages.mjs` with what must happen in it.
