# Characters

[中文](characters_ch.md)

A character is a directory in `characters/`. It holds everything that makes the character, so adding or switching one takes no code. This page describes the format; the [tutorial](tutorial.md) shows how to write a good character, step by step.

```text
characters/<id>/
  character.yaml   required: name, card, greeting and optional settings
  persona.md       optional: background notes for the prompt
  samples.jsonl    optional: example dialogue, retrieved as tone references
  assets/          optional: sprite and background for the web UI
  evals.yaml       optional: test messages for `nenebot evaluate`
```

`CHARACTER=<id>`, in the environment or in `.env`, selects the one to run. The default is `nene`. `nenebot characters` lists them all and reports mistakes in their files. Set `CHARACTERS_DIR` to keep them somewhere else.

## A minimal character

Create `characters/momo/character.yaml`:

```yaml
name: Momo
language: en
greeting: Oh, you came!
card: |
  You are Momo, a baker who opens her shop at five in the morning.
  You are cheerful, talk fast and turn most topics into bread.
  Keep replies to one to three sentences.
```

Put `CHARACTER=momo` in `.env` and run `nenebot dev`. While it runs, saving a file of the character restarts the server; reload the page to see the change.

## character.yaml

| Field | Default | Meaning |
| --- | --- | --- |
| `name` | required | Full name, shown in the web UI |
| `short_name` | same as `name` | The name used in the prompt and in the input field |
| `user_name` | `用户`, `User` or `ユーザー` | What the character calls the user; labels the user's lines in the samples |
| `language` | `zh` | `zh`, `en` or `ja`, see [Language](#language) |
| `greeting` | required | Opening line in the web UI and for Telegram's `/start`; the model knows that the character said it |
| `card` | required | Who the character is; the system prompt starts with it |
| `rules` | none | List of rules, added to the general ones |
| `messages` | general texts | What the character says when something fails: `error` (no reply from the LLM, also on Telegram) and, only in the web UI, `rate_limited` and `offline` (no connection to the server) |
| `intents` | none | Topics that steer which samples are used, see [Intents](#intents) |
| `exclude_samples` | none | List of regular expressions, see [Dialogue samples](#dialogue-samples) |
| `schema_version` | `1` | Version of this format |

Write the card in the character's language and address the character as "you": who they are, who the user is to them, how they talk, how long replies should be. The engine adds general rules by itself, such as staying in character, not copying samples and not inventing facts ([`nenebot/locales.py`](../nenebot/locales.py)).

`persona.md` is for longer notes on personality, habits and knowledge. HTML comments (`<!-- ... -->`) are not sent to the model. With a small local model, keep the card and the notes below about 2,000 characters together: they share the model's context (`LLM_CONTEXT_TOKENS`) with the conversation, so a longer card leaves less memory.

### Language

`language` sets the language of the engine's part of the prompt, the web UI, the Telegram commands and the built-in intents. Replies follow the user: the character answers in the language the user writes in, which can be Chinese, English or Japanese. Very short messages ("Hello!", "ok") do not tell: they keep the language of the conversation, which starts in the character's own. When the user asks for a language ("please answer in English"), the character keeps to it until they ask for another one. Telling it to stop counts as asking for the language they write in, or else for the character's own. Merely mentioning a language changes nothing.

It also picks the embedding model that finds samples: `BAAI/bge-small-zh-v1.5` for Chinese (a download of about 100 MB) and `paraphrase-multilingual-MiniLM-L12-v2` for English and Japanese (about 500 MB). To use another one, set `EMBEDDING_MODEL_NAME`, and adjust `MATCH_THRESHOLD` to its scores.

## Dialogue samples

Samples show the model how the character talks. For each message, NeneBot looks up the most fitting ones and adds them to the prompt. `samples.jsonl` has one exchange per line, the user's message and the character's reply:

```json
{"messages": [{"role": "user", "content": "I had a long day."}, {"role": "assistant", "content": "Then sit down! The cinnamon rolls are still warm."}]}
```

A `system` message in the line is ignored. Good samples sound like the character and cover what users will say: greetings, small talk, the character's favorite topics, praise, bad news.

The server indexes the samples when it starts and again whenever they change. The first time, it also downloads the embedding model. `nenebot build-index` does both in advance.

`exclude_samples` leaves out samples without editing the file, which helps with dialogue extracted from elsewhere. Each regular expression is searched in the user's message and the reply, joined by a line break. For example, `(?m)^…+$` excludes samples in which either one is nothing but `…`.

### From a script or transcript

`nenebot extract-samples` turns text files into samples for the current character. Every line of the character becomes a sample: the reply to the last line that someone else said before it.

```text
Customer: I had a long day.
Momo: Then sit down! The cinnamon rolls are still warm.
```

```bash
nenebot extract-samples --dry-run transcript.txt   # show the first results, write nothing
nenebot extract-samples transcript.txt             # add them to samples.jsonl
```

- The files must be saved as UTF-8, with `Name: what they say` on each line. Lines without a name, such as narration, are skipped. Convert other formats to this one first. Given a folder, the command reads the `*.txt` files in it.
- The character's lines are found by `name` or `short_name`. If the files use another name, add `--speaker NAME`.
- Samples that are already there or match `exclude_samples` are left out. Existing ones are never changed, so you can add more files later.

Read the result before you use it, and delete replies that say nothing about the character.

## Intents

The most similar line is not always the one with the right mood. Intents are moods and topics, recognized by keywords, that move fitting samples up:

```yaml
intents:
  bakery:
    keywords: [bread, rolls, bakery, oven]
    reply_keywords: [warm, fresh, dough]
  rival:
    keywords: [the other bakery, Mr. Finch]
    on_topic_only: true
```

- `keywords`: the intent applies when the user's message contains one. Samples that contain one as well are preferred.
- `reply_keywords`: samples whose reply contains one are preferred even more.
- `on_topic_only`: samples about this are avoided until the user brings it up, for example secrets and spoilers. This only affects samples; if the card mentions a secret, add a rule about it too.

Keywords in Latin letters match whole words, in upper or lower case. Every language has the built-in intents `greeting`, `gratitude`, `apology`, `comfort`, `affection` and `confession` (on topic only), listed in [`nenebot/services/intents.yaml`](../nenebot/services/intents.yaml). An intent with one of these names replaces the built-in one.

## Art

Name the images `assets/sprite.*` and `assets/background.*` (`png`, `webp`, `jpg`, `gif` or `svg`). The sprite is shown at three quarters of the window's height and should have a transparent background. The background fills the window. Without art the web UI shows a plain gradient.

## Checking a character

`evals.yaml` lists messages and words of which at least one should appear in the reply:

```yaml
- message: I had a long day.
  expect: [sit, rest, warm]
- message: What do you do?
  expect: [bread, bakery, baker]
```

`nenebot evaluate` shows the best sample for each message, without calling the LLM. `nenebot evaluate --live` also asks the LLM and notices replies that speak as an AI, are laid out like a document or are in the wrong language. It exits with an error if a check fails. The words are a rough signal: read the replies before changing anything.

## Nene, the reference character

[`characters/nene`](../characters/nene) contains the card and the notes written for this project. The dialogue and art of *Sanoba Witch* belong to Yuzusoft and are not included, so out of the box Nene replies from her card alone. If you have material you may use, put it in `characters/nene/samples.jsonl` and `characters/nene/assets/`; git ignores both.

### Samples from your copy of the game

`nenebot extract-samples` also reads KiriKiri scripts with a line-by-line translation (`*.ks.txt`, UTF-8). The speaker's name is on its own line before the dialogue, and each translation follows after a `;`:

```text
[0x00000000]寧々
;[0x00000000]宁宁
[0x00000001]「……」
;[0x00000001]「……」
```

Put the files of the common route and of Nene's own route in a folder, and run:

```bash
nenebot extract-samples --speaker 寧々 --speaker 宁宁 path/to/folder
```

Samples come from the translation; a character whose `language` is `ja` gets the original lines. The game is for adults. The patterns in Nene's `character.yaml` leave out explicit lines, but check the result yourself.

## Sharing and deployment

- **Git** ignores new directories in `characters/`, so that private characters are not published by accident. To commit one, run `git add -f characters/<id>`. Publish only text and art you have the right to use.
- **Docker Compose** mounts `characters/` from the host: restart the container after a change. An image you build yourself contains your characters with their samples and art, so keep it private.
- **Railway** and other deployments built from a git repository contain only what is committed there. To run a private character, deploy from a private repository that includes it.
- The chat API returns the samples it used (`references`), so anyone who can chat can read them.
