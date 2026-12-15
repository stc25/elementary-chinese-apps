# Content format

Each unit's content is stored as YAML files that authors write and reviewers check. The app reads these
files and never changes them. `python3 tools/check_content.py` checks a unit against this format.

## Layout

```
content/
  cast.yaml            the recurring voices (and unit-specific speakers)
  names.yaml           proper nouns that never need a gloss (people, places, dynasties, works)
  rubrics.yaml         shared rubrics for writing and discussion feedback
  syllabus.yaml        active and recognition words and grammar for each unit (the plan)
  pinyin.yaml          course-wide corrections to the automatic pinyin
  traditional.yaml     course-wide corrections to the automatic traditional characters
  units/
    unit01/
      unit.yaml        title, hero image, can-do goals, introduction
      vocab.yaml       active words in themed sets, and recognition words
      reading.yaml     reading texts and questions (2–3 texts)
      extensive.yaml   the extensive-reading text, with a few gist questions
      listening.yaml   listening scripts and questions (2 recordings)
      grammar.yaml     grammar points: explanation, examples, practice
      classical.yaml   classical corner: quotations with a modern version, and practice
      writing.yaml     writing tasks
      chat.yaml        discussions with a chatbot partner
      background.yaml  background note in English
      selfcheck.yaml   can-do self-ratings and a short quiz
      audio/           recordings, added at the end (see "Audio")
```

## Conventions

- **Chinese text** is plain simplified Chinese with full-width punctuation. Don't write pinyin in the text:
  the app generates it.
- **Pinyin corrections.** Readings the automatic pinyin gets wrong everywhere (时差 shíchā, 得 děi
  before a verb) go in `content/pinyin.yaml`, which applies across the whole course. Wrong traditional
  characters (e.g. 发 in 头发 must be 髮) go in `content/traditional.yaml` as same-length phrases.
- **Pinyin overrides.** Where the automatic pinyin would be wrong, add `pinyin_overrides` to the text
  block. It maps a word to its pinyin, e.g. `{得: děi, 行长: hángzhǎng}`. Vocabulary entries always give
  their pinyin explicitly.
- **Bilingual fields** are maps with `zh` and/or `en`, e.g. `title: {zh: 好消息, en: "Good news"}`.
- **Quote English text inside `{…}` and `[…]`.** In these short forms an unquoted comma, colon or question
  mark breaks the entry: `{en: As a postdoc, I …}` silently loses everything after the comma. Chinese
  full-width punctuation (，：？) is safe. The checker reports most of these mistakes.
- **Explanations** (`explanation`, `body`) are Markdown in English. Chinese examples inside them are
  wrapped in `「…」` so the app can show pinyin for them.
- **IDs** (`id:`) must be unique within a unit, use lowercase letters, digits, hyphens and HSK grammar
  codes, and must never change once learners use the unit, because progress is stored against them.
  Convention: `r1` (reading 1), `r1-q2` (its 2nd question), `x1` (extensive reading), `l1`,
  `g-四18-p1` (practice item 1 for 四18), `cl1` and `cl-q1` (classical corner), `w1`, `c1`, `in`
  (introduction), `bg` (background).
- **Characters** are referred to by their id in `cast.yaml` (`suwen`, `gao`, `yeqing`, `fang`, and
  `narrator` for narration).

## Text blocks

Reading texts, extensive-reading texts and listening scripts share one structure:

```yaml
id: r1
kind: email            # narrative | dialogue | email | message | notice | article
title: {zh: 陈教授的邮件, en: "An email from Prof. Chen"}
lines:                 # one entry per paragraph (narrative/email/…) or per turn (dialogue)
  - zh: 尊敬的Alex博士：
  - {speaker: chen, zh: 你好！}        # dialogue turns name the speaker
glosses:               # words learners haven't met yet and that aren't active or recognition words
  - [居民参与, jūmín cānyù, resident participation]
pinyin_overrides: {}   # optional
checked: []            # optional; flagged words the author has checked and accepts here
audio: r1.mp3          # listening only; a file in the unit's audio/ folder (a placeholder plays until it exists)
```

**Vocabulary control.** The checker splits every Chinese line into words. Every word must be one of:
- in HSK Bands 1–3 (assumed known or easy to work out), or
- an active or recognition word of this unit or an earlier one, or
- in `glosses` of the same text block, or
- a name in `names.yaml` or `cast.yaml`.

Anything else is reported, so the author can gloss it, replace it, or add it to the unit's vocabulary.
Splitting text by dictionary sometimes goes wrong (五年前 is read as 五 + 年前 "before New Year"). When a
flagged word is fine in context, list it under `checked` in that text block; it is not shown to learners.

## Exercises

Reading, extensive reading, listening, grammar, the classical corner and the self-check use the same
six types. All of them are marked by the app.

```yaml
- id: r1-q1
  type: multiple_choice
  prompt: {en: Why is Prof. Chen writing?}
  options: [项目获得了资助, 他要去剑桥, 他想请Alex吃饭]
  answer: 0                            # index into options
  explanation: {en: 第二句说项目"已经获得了资助"。}   # optional; shown after answering

- id: r1-q2
  type: true_false
  statement: {zh: 林晓是陈教授的学生。}
  answer: true                         # true | false | not_mentioned

- id: g-四18-p1
  type: gap_fill
  text: "{1}剑桥大学的学者，她经常参加国际会议。"     # {1}, {2}… mark the gaps
  answers: {1: [作为]}                  # accepted answers for each gap
  word_bank: [作为, 关于, 对于]          # optional; without it the learner types

- id: v1-m1
  type: matching
  prompt: {en: Match the words with their meanings.}
  pairs: [[博士后, postdoc], [课题, research topic], [资助, funding]]   # shuffled by the app

- id: g-四18-p2
  type: word_order
  tokens: [作为, 博士生, 林晓, 负责, 联络工作]       # in the correct order
  alternatives:                         # other correct orders (optional)
    - [林晓, 作为, 博士生, 负责, 联络工作]
  translation: {en: As a PhD student, Lin Xiao is in charge of liaison.}

- id: r1-q4
  type: sentence_order
  prompt: {en: Put the parts of the email in order.}
  sentences: [尊敬的Alex博士：, 您好！, 期待您的回复！, 此致敬礼]   # in the correct order
```

Punctuation and spaces are ignored when typed answers are compared.

## File by file

### unit.yaml
```yaml
unit: 1
title: {zh: 饮食文化, en: Food culture}
hero: {image: unit01.jpg, alt: "A podcast presenter interviews a chef …"}   # file in app/static/img/hero/;
                                                    # the placeholder is shown until the image exists
can_do:
  - {id: cd1, en: "I can understand texts about regional food and eating customs."}
intro:
  id: in
  overview: |          # Markdown, English, with 「Chinese」 examples: what the unit is about
    ...
  questions:           # two or three questions to keep in mind while working through the unit
    - {en: "Why are there so many regional cuisines in China?"}
```

### vocab.yaml
```yaml
sets:
  - id: v1
    title: {zh: 学术身份, en: Academic roles}
    words:
      - word: 博士后
        pinyin: bóshìhòu
        pos: n.
        en: postdoctoral researcher
        example: {zh: 她是剑桥大学的博士后。, en: She is a postdoc at Cambridge.}
    exercises: []      # optional practice for this set
```
The words across all sets are the unit's **active** words and must match its entry in `syllabus.yaml`:
HSK `vocab` plus `beyond_vocab`. They join the learner's spaced-repetition review and have audio.

**Recognition words** are listed after the sets. Learners meet them in the texts and need to recognise
them, not use them; they are not drilled. Each names the text where it first appears. They must match
the syllabus `recognition` plus `beyond_recognition`.
```yaml
recognition:
  - {word: 菜系, pinyin: càixì, en: "cuisine, culinary tradition", text: r1}
```

### reading.yaml / listening.yaml
```yaml
texts:                 # listening.yaml uses the same key
  - <text block>
    exercises: [...]
```
Every line of a listening text has a `speaker` (narration uses `narrator`), and the text names an `audio`
file. The transcript is available after the learner has answered.

### extensive.yaml
The same structure as `reading.yaml`, usually with one longer text and two or three gist questions.
Glosses are kept to words learners really need: the text is read for the gist.

### grammar.yaml
```yaml
points:
  - code: 四18                         # HSK code, or `beyond: 之所以……是因为……`
    title: {zh: 作为, en: "作为: as, in the role of"}
    structure: 作为 + noun phrase，…    # pattern shown in a box
    pinyin_overrides: {}               # optional, as in text blocks; applies to the whole point
    explanation: |                      # Markdown
      ...
    examples:
      - {zh: 作为项目负责人，陈教授非常忙。, en: As project leader, Prof. Chen is very busy.}
    exercises: [...]
```
The codes must match the unit's `grammar` in `syllabus.yaml`.

Lower-level points recycled in the unit (the syllabus `review` list) get a short reminder, without
exercises:
```yaml
reviews:
  - code: 三40
    note: |                             # Markdown
      ...
    examples:
      - {zh: 对我来说，中文的声调很难。, en: "For me, Chinese tones are hard."}
```

### writing.yaml
```yaml
tasks:
  - id: w1
    title: {en: Reply to Prof. Chen}
    situation: {en: ...}               # the context, in English
    task: {zh: ..., en: ...}           # what to write
    length: {min: 80, max: 150}        # in Chinese characters
    rubric: email                      # a key in rubrics.yaml
    target_language: [作为, 对…感兴趣, 期待]   # words and patterns the learner should try to use
    model_answer: {zh: ...}            # shown after feedback; also given to the LLM as a reference
```

### chat.yaml
Discussions with a chatbot partner about the unit's theme. (The key is `roleplays`, as in the companion
course; each item is a discussion.)
```yaml
roleplays:
  - id: c1
    character: suwen                   # cast id; the bot plays this person
    title: {en: Food in China and the UK}
    situation: {en: ...}               # shown to the learner
    learner_role: {en: ...}
    goals:                             # talking points shown to the learner; the LLM judges each one
      - {id: g1, en: "Describe a regional dish you have read about."}
    character_brief: |                 # for the LLM only: personality, views, what they know, register
      ...
    opening_line: {zh: ...}            # the character's first message
    target_language: [...]
    max_turns: 12                      # learner turns before the chat wraps up
    rubric: conversation
```
The LLM keeps its own language clear, shares its own views, and doesn't correct the learner during the
chat. Feedback comes at the end. On contested topics it stays factual and presents the main views fairly
(see `BALANCE` in `app/feedback.py`).

### classical.yaml
```yaml
items:
  - id: cl1
    zh: 民以食为天。                     # the classical line (not checked against the word lists)
    source: {zh: 《汉书》, en: "The Book of Han"}
    modern: {zh: 老百姓把吃饭看作最重要的事。, en: "For the people, food is heaven."}
    note: |                            # Markdown: what the line means and where it is used today
      ...
    words: [[以, yǐ, "take as, regard as (classical)"]]   # classical words explained
exercises: [...]                       # one or two items, any of the six types
```

### background.yaml
```yaml
id: bg
title: {zh: ..., en: ...}
body: |                                # Markdown, English, with 「Chinese」 examples
  ...
key_terms: [[菜系, càixì, "cuisine, culinary tradition"]]
further_reading:                       # optional; Markdown, one item each
  - "..."
reflection: {en: ...}                  # optional; a question to think about; not marked
```

### selfcheck.yaml
```yaml
ratings: [cd1, cd2]                    # can-do ids from unit.yaml, rated on a 1–4 scale
quiz: [...]                            # exercises covering the whole unit
```

## The assessment unit

Unit 16 is the formative assessment, weighted towards reading and listening. Its syllabus entry has
`assessment: true` and no vocabulary or grammar; its `unit.yaml` repeats `assessment: true`. It has only
`unit`, `reading`, `listening`, `writing`, `chat` and `selfcheck` files (no introduction page, vocab,
grammar, classical corner or background), and the app adds a **profile** page (`/unit/16/profile`) after
the can-do review.

```yaml
# unit.yaml
assessment: true
intro: {en: "…"}            # shown on the unit page: how the assessment works (Markdown)
can_do:                    # the course aims, rated in the can-do review
  - id: ca1
    en: "I can …"
    units: [2, 3, 4]       # units whose self-check ratings are compared with this rating
    skills: [reading, speaking]   # reading | listening | writing | speaking: scores shown next to it

# reading.yaml / listening.yaml: every exercise says what it draws on
      - id: r3-q3
        type: multiple_choice
        …
        units: [6, 12]           # required: teaching units this question tests
        grammar: [四62, 五09]    # optional: HSK codes taught as points in some unit
```

The profile (`app/profile.py`) shows the learner's best scores by skill, by unit (from `units`; below
70% is marked for revision) and the grammar points of questions not fully right, linked to the unit's
grammar page. `selfcheck.yaml` lists the course aims in `ratings` and normally has no quiz. Goal ids in
`chat.yaml` must be unique across both role-plays (e.g. `c2-g1`).

## LLM feedback (writing and chat)

The app builds the prompt from the task file and the rubric, and asks the model to reply in exactly
this JSON format. It shows the result and doesn't store it after the session.

```json
{
  "summary": "Two or three sentences of overall feedback, in English.",
  "criteria": [
    {"id": "task", "score": 3, "comment": "…"}
  ],
  "goals": [
    {"id": "g1", "achieved": true, "comment": "…"}
  ],
  "corrections": [
    {"original": "我很感兴趣城市规划。", "corrected": "我对城市规划很感兴趣。", "explanation": "…"}
  ],
  "suggestions": ["One or two ways to improve, using the target language."]
}
```
`goals` is used for chat only. Scores use the 1–4 scale of the rubric named in the task.

## Audio

Only the vocabulary audio is generated: `tools/build_audio.py N` (or `all`) makes `audio/vocab/<word>.mp3`
and `audio/vocab/<word>_ex.mp3` (the example sentence) from `vocab.yaml` with edge-tts. Run it again after
changing a word or example; it regenerates only what changed and removes files for deleted words.
All other audio is recorded. Until a recording exists, the app serves one short placeholder sound (`app/static/audio/placeholder.mp3`) for every audio file that doesn't exist yet.
Recordings go in each unit's `audio/` folder under the names the content gives:

- `audio/<file named in the text block>`: each listening text
- `audio/vocab/<word>.mp3` and `audio/vocab/<word>_ex.mp3`: each active word and its example

Each voice in `cast.yaml` should be recorded by the same speaker throughout.

## Tests

`tests/fixtures/content/` holds sample units in this format (based on Unit 1 of *Elementary Chinese*) for
the automated tests. They are not course content.
