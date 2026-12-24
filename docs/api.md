# The local API

While LinguaMiner is open, it answers on your own computer at
`http://127.0.0.1:8977`. The app's page uses that address for everything it does, so
a script of yours can do the same: look up a word, read a transcript, make a card,
take your words somewhere else.

It isn't a stable interface. The routes exist for the app and change when the app
needs it, without notice. If you build something on them, say so in the
[discussions](https://github.com/thecopybookhare-cmd/lingua-miner/discussions), so we
know somebody would miss them.

Every route is listed at <http://127.0.0.1:8977/docs>, where you can also try them.
That page needs the internet, because it loads its design from outside. The same list
as plain data is at `/openapi.json`.

The examples below are for a terminal on Mac or Linux. In PowerShell, write
`curl.exe` instead of `curl`, and put the JSON in a file, `-d "@body.json"`. They
assume you are studying Catalan; the language is always the one chosen in the app.

## Look up a word

The sentence decides which meaning goes first, so send it if you have it.

```bash
curl -s http://127.0.0.1:8977/api/lookup \
  -H 'Content-Type: application/json' \
  -d '{"selection": "gos", "sentence": "El gos corre per la casa."}'
```

The answer has, among other things, `lemma` (the dictionary form), `senses` (the
meanings, `[{"es": "perro", "pos": "n"}]`), `sentence_es` (the sentence translated) and
`freq_rank` (how common it is). If `pending` is true, a dictionary is still
downloading and there may be more in a minute.

`_es` in a name means the language you translate into. It is English if that is what
you chose.

## Bring in a text and read it back

Send a `.txt` or an `.epub`. Anything slow answers with a job, and you ask for the job
until its `status` is `done` or `error`.

```bash
curl -s http://127.0.0.1:8977/api/sessions/text -F file=@story.txt
# {"job_id": "3f9a1c02"}

curl -s http://127.0.0.1:8977/api/jobs/3f9a1c02
# {"status": "done", "progress": 1.0, "result": {"session_id": "…"}, …}

curl -s http://127.0.0.1:8977/api/sessions/SESSION_ID
```

A session has a `transcript`, a list of lines. Each line has its `tokens`: `t` is the
text, `lemma` the dictionary form, `pos` the part of speech, `is_word` is false for
punctuation, and `zipf` says how common it is, from 0 to about 8. Videos are sessions
too. `GET /api/sessions` lists them all.

## Read and change what you know

```bash
curl -s http://127.0.0.1:8977/api/words/status \
  -H 'Content-Type: application/json' -d '{"lemma": "gos", "status": "known"}'

curl -s 'http://127.0.0.1:8977/api/words?status=known&limit=100'

curl -s http://127.0.0.1:8977/api/words/export > words.json
```

The status is `unknown`, `learning`, `known`, `ignored` or `tracking`. The list gives
at most 500 words at a time; use `offset` for the next ones. The export has all the
words of the language you are studying, but doesn't say which language that is.

## Make a card

```bash
curl -s http://127.0.0.1:8977/api/cards/mine \
  -H 'Content-Type: application/json' \
  -d '{"session_id": "SESSION_ID", "segment_index": 0, "selection": "casa"}'
```

`segment_index` is the position of the line, counting from 0. This makes a real card.
With Anki open it goes there (`sent_now` is true); if not, it waits for you to open it.
If you already had that card, `duplicate` is true.

## Take the cards without Anki

```bash
curl -s http://127.0.0.1:8977/api/cards/counts
curl -s 'http://127.0.0.1:8977/api/cards/export.apkg?all=1' -o cards.apkg
```

`all=1` brings every card, and `all=0` only the ones that haven't been sent to Anki.

## When something fails

The status is 400 or above and the answer looks like this:

```json
{"error": "…", "error_key": "err.bad_url", "error_args": []}
```

Go by `error_key`. The text in `error` is in Spanish whatever language you use, and
the app translates it from the key. Some errors have no key yet, and a request with a
missing field gets a 422 from FastAPI, with its own format.

## Who can call it

Only programs on your computer. A web page can't: its writes are refused with a 403,
and the browser won't let it read the answers. If you turn on *Share*, other devices
on your network get in through port 8978, where they can watch and mine but not delete
or change settings. There is no password, so think twice before opening either port to
anything wider.
