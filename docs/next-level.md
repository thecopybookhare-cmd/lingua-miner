# Take LinguaMiner to the next level

LinguaMiner does everything without any of this. But with one or two keys, which you can get for
free, it translates better and explains why each word is said that way.
[En español](es/next-level.md)

| | What you get | What it costs |
|---|---|---|
| [**DeepL**](#1-better-translations-with-deepl) | Better translated sentences, above all the everyday ones | Free to start, no card needed: a million characters, once |
| [**Explain it, with Gemini**](#2-have-an-ai-explain-it-with-gemini) | A button on every word that tells you what it means in that line and why it is said that way | Has a free plan, with a usage limit |
| [**Explain it, with another AI**](#3-or-the-ai-you-prefer) | The same, with Claude, OpenAI, OpenRouter… or a model on your computer | It depends on which one you choose |

Set up one, both or neither, and remove them whenever you like.

![What each one gives you, in Tutorials](tutorial/next-level.webp)

The app takes you there with drawings: press **Turn on, step by step**. It is in **Tutorials**, in
**Settings**, and at the end of the setup guide. Here is the same, with more detail.

**What is an API key?** A long password that a service gives you so that a program, LinguaMiner
in this case, can use it in your name. Don't share it or post it. LinguaMiner keeps it only on
your computer.

## 1. Better translations, with DeepL

DeepL understands context and everyday speech better. With your key, it translates the line of
each word you open and the sentence of each card.

1. Go to [deepl.com/en/developers](https://www.deepl.com/en/developers) and press **Get a free
   API key**. If you already use their translator with an account, sign out of it first: the API
   has its own.
2. Create the account. DeepL doesn't ask for a card on the free plan.
3. In your account, open [**API Keys & Limits**](https://www.deepl.com/your-account/keys) and copy
   the key. If there is none, press **Create key**.
4. Paste it in LinguaMiner. It is checked by itself.

![The three steps of DeepL, in the app](tutorial/next-deepl.webp)

From then on, the sentences it translates say "DeepL" next to them. How much you have used is in
**Settings → Translation with DeepL**.

**How far does it go?** A million characters is about 25,000 subtitle lines. It is a total: it
doesn't renew every month. If it runs out, nothing breaks: the app goes back to translating by
itself.

## 2. Have an AI explain it, with Gemini

When you open a word there will be an **Explain it** button. In two or three sentences it tells
you what the word means in that line and why it is said that way, and keeps it in the notes of
its card.

1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) with your Google
   account and accept the terms.
2. The first time, Google has already made a key for you. If you see none, press **Create API
   key**. Copy it.
3. Paste it in LinguaMiner. It is checked, and the model is put by itself.

![The three steps of Gemini, in the app](tutorial/next-explain.webp)

Open any word and press **Explain it**. If you want another model, it is in **Settings → Explain
it, with AI → Change the AI or the model**.

If you want it in all your cards without pressing anything, turn on **An explanation in every
card**, in the same section. The card is made as fast as always, and the explanation goes into its notes
a moment later.

**Good to know before you use it:**

- Google asks you to be 18 or older, and offers these keys with developers in mind. Here are
  [its terms](https://ai.google.dev/gemini-api/terms).
- On the free plan, Google may use what you send to improve its products, and a person may read
  it. In the European Economic Area, Switzerland and the United Kingdom the data terms of the paid
  plan apply, which don't allow that.
- The free plan has a usage limit, which Google changes from time to time. Yours is in
  [Google AI Studio](https://aistudio.google.com/rate-limit). If you reach it, wait or choose
  another model.

## 3. Or the AI you prefer

"Explain it" doesn't depend on Gemini. In **Settings → Explain it, with AI**, press **Another AI**
and choose under "Who explains it":

**Claude, with your key.** Create one at
[platform.claude.com](https://platform.claude.com/settings/keys), paste it and choose the model.
You pay Anthropic for what you use.

**A model on your computer or another service.** Any that speaks like OpenAI's API will do. Type
its address, your key and the model:

| Service | Address | Key | |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | [Create](https://platform.openai.com/api-keys) | You pay in advance. It is separate from ChatGPT |
| OpenRouter | `https://openrouter.ai/api/v1` | [Create](https://openrouter.ai/settings/keys) | Many models with a single key. Those ending in `:free` are free, with a daily limit |
| Groq | `https://api.groq.com/openai/v1` | [Create](https://console.groq.com/keys) | Has a free plan, with limits |
| Mistral | `https://api.mistral.ai/v1` | [Create](https://console.mistral.ai/api-keys) | See on their site which plan you need |
| [Ollama](https://ollama.com/download) | `http://localhost:11434/v1` | Not needed | On your computer |
| [LM Studio](https://lmstudio.ai) | `http://localhost:1234/v1` | Not needed | On your computer |

With the last two, the model is on your own computer: it is free, works offline and nothing
leaves it. In exchange, you have to download a model of several gigabytes, and small ones explain
things worse.

## If something goes wrong

| What you see | What to do |
|---|---|
| "DeepL doesn't recognise that key" | Copy all of it again from **API Keys & Limits**. It has to be the API's, not your account's password |
| "Your DeepL quota has run out" | The app translates in the meantime. You don't have to do anything |
| "Gemini doesn't accept the key" | If you have just created it, wait a minute and try again: new ones take a moment to work |
| "You have reached Gemini's limit for now" | Try later, or choose another model in Settings |
| "Gemini is too busy right now" | It is the service. Try again in a moment |
| "Your account has run out of credit" | That service is paid in advance: top up your account or choose another one |
| There is no "Explain it" button | Check in Settings that it says "On", and open the word again |

## What is sent

- **To DeepL**, the line of each word you open and the sentence of each card, with the lines next
  to them. In [its terms](https://www.deepl.com/en/pro-license), it keeps the right to store what
  is sent with a free key.
- **To the AI**, only when you press "Explain it", or when you make a card if you turned on "An
  explanation in every card": the word, its line, the one before, the one
  after and your two languages.
- **To the developer of LinguaMiner, nothing.** More in the [privacy policy](privacy.md).

To remove a key: **Settings → Remove key**, for DeepL, or **Remove**, for Explain it. If you
also want it to stop working, delete it on the page where you created it.

The plans, prices and buttons of these services are from December 2026 and may change. If
something is no longer so, [tell us](https://github.com/thecopybookhare-cmd/lingua-miner/issues).
