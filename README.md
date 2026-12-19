# Japanese for NetSanctum

Teaches Japanese in Russian, aiming at JLPT N5: spaced repetition for kana and words, lessons
with their own word cards (every listed word belongs to one lesson), grammar, texts, checked
exercises whose answers are kept, kanji tasks for the words of each lesson, review lessons,
reading and listening practice, and cheat sheets with links. Speech uses the device's Japanese
voice.

The material is written in kana, which answers and speech use. Pages show the words the list
knows in ordinary writing (`spelling.py`), with kanji where Japanese texts use them, and a tap
on a word opens its reading in hiragana.

A module for [NetSanctum](https://github.com/YatsenkoYura/NetSanctum). Paste this address into
the Control Center and rebuild:

```
https://github.com/YatsenkoYura/netsanctum-japanese.git
```

Or add it to `NETSANCTUM_EXTERNAL_MODULES` in `.env` and rebuild the image. Append
`#<tag or commit>` to pin a version. The repository root is the module folder
`app/modules/japanese`.

## The material

The lessons and word meanings are an unofficial draft that no teacher or native speaker has
reviewed. The N5 kanji list in `content/n5/kanji.txt` carries readings from KANJIDIC2, © Electronic Dictionary Research and Development
Group, CC BY-SA 4.0.

Exercises marked "Konomi" are adapted from Emiko Konomi, *Beginning Japanese for Professionals:
Book 1* (Portland State University), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/):
written in kana, with some words and forms changed. They may not be used commercially.

## Checks

Enable them once after cloning: `pre-commit install`.
