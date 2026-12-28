# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use
[**Report a vulnerability**](https://github.com/thecopybookhare-cmd/lingua-miner/security/advisories/new)
instead: only the maintainer can read it. In English, Spanish or Catalan.

Say what you did, what happened, and the version (**Settings → Report a
problem** shows it). This is a one-person project, so expect an answer in days,
not hours. You will be told when it's fixed, and credited if you want.

## Which versions get fixes

The latest one. The app updates from **Settings → Updates**.

## What to look at

LinguaMiner is a small web server on your own computer (`127.0.0.1:8977`). These
are the parts where a mistake would matter most:

- requests that come from other websites or other computers;
- share mode, which opens the app to your network when you turn it on;
- files you import: books, dictionaries, subtitles and word lists;
- links you paste, which go to yt-dlp and ffmpeg;
- the updater and the Windows installer.
