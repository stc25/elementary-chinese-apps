# Content format

Each unit's content is stored as YAML files that authors write and reviewers check. The app reads these
files and never changes them. `python3 tools/check_content.py` checks a unit against this format.

## Layout

```
content/
  rubrics.yaml         shared rubrics for LLM feedback (English tasks and the text tutor)
  syllabus.yaml        core and theme words, morphemes and structures for each unit (the plan)
  pinyin.yaml          course-wide corrections to the automatic pinyin
  traditional.yaml     course-wide corrections to the automatic traditional characters
  names.yaml           optional: proper nouns that never need a gloss
  units/
    unit01/
      unit.yaml        title, hero image, can-do goals, overview
      vocab.yaml       core words in sets, theme words, word building
      skill.yaml       the unit's reading skill: explanation, examples, practice (optional)
      reading.yaml     the intensive-reading texts (2–3) with before-reading and comprehension questions
      language.yaml    language and structure points: explanation, examples, practice
      task.yaml        English tasks on a text, with LLM feedback
      tutor.yaml       text-tutor sessions, with LLM feedback (optional)
      extensive.yaml   the extensive-reading text(s): timed, with a few gist questions
      selfcheck.yaml   can-do self-ratings and a short quiz
```

There is no audio in this course.

## Conventions

- **Chinese text** is plain Chinese with full-width punctuation. Don't write pinyin in the text: the app
  generates it. Texts are in simplified characters unless the text block says `script: trad`.
- **Simplified and traditional.** Every page carries both forms; the learner chooses *As written*,
  *Simplified* or *Traditional* in the header. Simplified text is converted to traditional (Taiwan
  standard) automatically; wrong conversions (发 in 头发 must be 髮) go in `content/traditional.yaml` as
  same-length phrases. A text written in traditional characters is converted to simplified character
  by character, so its vocabulary stays as written (軟體 → 软体, not 软件).
- **Pinyin corrections.** Readings the automatic pinyin gets wrong everywhere (时差 shíchā, 得 děi
  before a verb) go in `content/pinyin.yaml`. For a single text, add `pinyin_overrides` to the text
  block: a map from word to pinyin with one syllable per character, e.g. `{行长: háng zhǎng}`. Pinyin
  is taken from the simplified form, so write overrides in simplified characters.
- **Bilingual fields** are maps with `zh` and/or `en`, e.g. `title: {zh: 公共文字, en: "Public texts"}`.
- **Quote English text inside `{…}` and `[…]`.** In these short forms an unquoted comma, colon or question
  mark breaks the entry: `{en: As a rule, …}` silently loses everything after the comma. Chinese
  full-width punctuation (，：？) is safe. The checker reports most of these mistakes.
- **Explanations** (`explanation`, `overview`, `before`, model answers) are Markdown in English. Chinese
  inside them is wrapped in `「…」` so the app can show pinyin for it.
- **IDs** (`id:`) must be unique within a unit, use lowercase letters, digits, hyphens and HSK grammar
  codes, and must never change once learners use the unit, because progress is stored against them.
  Convention: `v1` (vocabulary set 1), `wb-q1` (word building), `sk-q1` (reading skill), `r1` (reading
  text 1), `r1-pre` (its before-reading question), `r1-q2` (its 2nd question), `l1-q1` (language point),
  `t1` (English task), `tu1` (tutor session), `e1` (extensive reading), `s-q1` (self-check quiz),
  `in` (overview).

## Text blocks

Reading and extensive-reading texts share one structure:

```yaml
id: r1
kind: notice           # sign | notice | banner | headline | news | email | message | article | abstract |
                       # report | policy | essay | story | dialogue | table | list | letter | review | post
genre: "University notice"          # optional; shown under the title
title: {zh: 图书馆通知, en: "A library notice"}
script: trad           # optional; the text is written in traditional characters
layout: vertical       # optional; shown in vertical columns, right to left (pinyin hidden)
source: "Adapted from …, CC BY 4.0."   # optional; shown below the text (required for adapted texts)
before: "Look at the heading and the last line. Who wrote the notice?"   # optional; Markdown
pre_exercises: [...]   # optional; before-reading questions, shown above the text
lines:                 # one entry per paragraph, sign, banner, headline or turn
  - {zh: 图书馆开放时间调整通知, heading: true}   # a heading, shown centred and bold
  - zh: 因设备维修，图书馆将于五月一日至五月三日暂停开放。
  - {who: 校园横幅, zh: 文明出行，安全第一}       # a label before the line (speaker, place, sign type)
glosses:               # words learners haven't met and that aren't core or theme words
  - [敬请谅解, jìng qǐng liàngjiě, "we ask for your understanding"]
pinyin_overrides: {}   # optional
checked: []            # optional; flagged words the author has checked and accepts here
exercises: [...]       # comprehension questions, shown after the text
```

**Charts and tables.** A line can be a `figure` instead of `zh`: a chart or table that is part of the
text (statistical bulletins, reports). The app draws it (`app/charts.py`); its Chinese (title, unit,
legend, labels, cells, source, note) gets pinyin and tap-to-gloss, is counted in the text's length and
is checked for vocabulary. Every chart has a tooltip on each bar or point and its figures as a table.

```yaml
  - figure:
      type: bar                    # bar | line | parts | table
      title: 图1　临江市2019—2026年出生人口
      unit: 万人                   # optional; shown as 单位：万人
      x: [2019年, 2020年, 2021年]  # bar and line: the categories
      values: [10.2, 9.0, 8.3]     # one series; for a line chart with 2–3 series use
                                   # series: [{name: 城镇, values: [...]}, {name: 农村, values: [...]}]
      source: 临江市统计局          # optional; shown as 资料来源：…
      note: …                      # optional; shown as 注：…
  - figure:
      type: parts                  # one whole in 2–3 parts (percentages adding up to 100),
      title: 图3　出生人口按孩次分布   # drawn as a segmented bar instead of a pie chart
      parts: [[一孩, 48.5], [二孩, 39.2], [三孩及以上, 12.3]]
  - figure:
      type: table
      title: 表1　流动人口选择的城市类型
      columns: [城市类型, 占比（%）]
      rows: [[一线城市, 24.5], [新一线城市, 31.8]]
```

Values are drawn from zero on one axis. Two measures with different units (births and the birth
rate) go in two charts, never one chart with two axes. Write decimals as they should appear (`9.0`).

In a text with `script: trad`, write glosses in traditional characters too; the app looks them up in
their simplified form.

**Tap to gloss.** Every word in a text can be tapped. The app shows the unit's own meaning first (core
and theme words, word-building examples, glosses) and then CC-CEDICT.

**Vocabulary control.** The checker splits every Chinese line into words (traditional texts in their
simplified form). Every word must be one of:
- in HSK Bands 1–3 (assumed known or easy to work out), or
- a core or theme word of this unit or an earlier one, or a word in a structure's `focus`, or
- in `glosses` of the same text block, or
- a name in `names.yaml`.

Anything else is reported as a warning, so the author can gloss it, replace it, or add it to the
syllabus. Splitting text by dictionary sometimes goes wrong; when a flagged word is fine in context,
list it under `checked` in that text block. Learners don't see `checked`.

Examples outside texts can't have glosses, but they come with an English translation. To accept a
flagged word there, add `checked: [...]` to the vocabulary entry, the skill or language point, or the
single exercise (e.g. radicals such as 氵 in a quiz question).

## Exercises

Every section uses the same seven types. All of them are marked by the app; correct answers never go
into the page.

```yaml
- id: r1-q1
  type: multiple_choice
  prompt: {en: "Why will the library be closed?"}
  options: ["Equipment repairs", "A holiday", "A new building"]
  answer: 0                            # index into options
  explanation: {en: "「因设备维修」: because of equipment repairs."}   # optional; shown after answering

- id: r1-q2
  type: true_false
  statement: {en: "The library will be closed for three days."}   # zh or en
  answer: true                         # true | false | not_mentioned

- id: l1-q1
  type: gap_fill
  text: "{1}进入图书馆的读者，都要遵守规定。"   # {1}, {2}… mark the gaps
  answers: {1: [凡是, 凡]}               # accepted answers for each gap
  word_bank: [凡是, 但是, 只是]          # optional; without it the learner types

- id: v1-q1
  type: matching
  prompt: {en: "Match the words with their meanings."}
  pairs: [[禁止, "to prohibit"], [遵守, "to observe (rules)"]]   # shuffled by the app

- id: l1-q2
  type: word_order
  tokens: [凡是, 读者, 都, 要, 遵守规定]    # in the correct order
  alternatives: []                       # other correct orders (optional)
  translation: {en: "All readers must observe the rules."}

- id: r2-q3
  type: sentence_order
  prompt: {en: "Put the paragraphs in order."}
  sentences: [第一段, 第二段, 第三段]      # in the correct order

- id: r1-q3
  type: select_word
  prompt: {en: "Select the main verb of the sentence."}
  tokens: [图书馆, 将, 于, 五月一日至五月三日, 暂停, 开放]   # the sentence in reading order
  answer: 4                              # index of the right token, or a list of accepted indexes
```

`select_word` is for sentence structure: finding the main verb, the subject, the head noun of a long
modifier, or the word a connective links. The tokens stay in reading order.

Punctuation and spaces are ignored when typed answers are compared.

## File by file

### unit.yaml

```yaml
unit: 1
title: {zh: 公共文字, en: "Public texts"}
hero: {image: unit01.jpg, alt: "…"}    # a file in app/static/img/hero/; the alt text describes it
can_do:
  - {id: cd1, en: "I can understand common signs and prohibitions."}
intro:
  id: in
  genre: "Signs, notices and slogan banners"      # shown in the overview's unit facts
  theme: "Daily life in a Chinese city and on campus"
  skill: "Recognising set formulas; scanning a notice"
  overview: |                                     # Markdown
    …
  questions:                                      # questions to keep in mind while working
    - {en: "What do public notices have in common?"}
```

### vocab.yaml

```yaml
sets:                                  # CORE words, in themed sets: these join spaced-repetition review
  - id: v1
    title: {zh: 禁止和要求, en: "Prohibitions and requirements"}
    words:
      - {word: 禁止, pinyin: jìnzhǐ, pos: v., en: "to prohibit",
         example: {zh: 图书馆内禁止吸烟。, en: "Smoking is prohibited in the library."}}   # example optional
    exercises: [...]
theme:                                 # THEME words: listed for reference, glossed in the texts, not drilled
  - {word: 横幅, pinyin: héngfú, en: "banner", text: r2}   # text: where it first appears (optional)
word_building:
  intro: "Many words for public life contain 「公」 (public)."
  morphemes:
    - morpheme: 公
      pinyin: gōng
      meaning: "public; common"
      explanation: "…"                 # Markdown, optional
      examples:
        - [公告, gōnggào, "public notice"]
  exercises: [...]
```

Every core and theme word must be in the unit's syllabus entry (`core`/`beyond_core`,
`theme`/`beyond_theme`). Words join the learner's review when they start the unit, at most 20 new a
day. From Unit 8 the review cards also show the traditional form.

### skill.yaml and language.yaml

```yaml
points:
  - code: 六51                          # language.yaml: an HSK grammar code, or
    # beyond: "禁止 / 严禁 / 请勿 / 不得 + verb"   # a structure outside the lists, as in the syllabus
    title: {zh: 凡是……都……, en: "凡是……，都……: all …, without exception"}
    structure: 凡是……，都……             # optional; shown as a pattern
    explanation: |                     # Markdown
      …
    examples:
      - {zh: 凡是进入图书馆的读者，都要遵守规定。, en: "All readers entering the library must observe the rules."}
    exercises: [...]
```

`skill.yaml` uses the same structure without `code`; its points teach the unit's reading skill
(skimming headlines, scanning a table, following connectives, reading an abstract). Each point of
`language.yaml` must be a structure in the unit's syllabus entry; the page anchors are `g-<code>`.

### reading.yaml and extensive.yaml

```yaml
texts: [...]                           # text blocks, see above
```

The extensive-reading page has a timer: the learner starts it, reads, and stops it. The app saves the
latest time for each text and shows characters per minute on the page and in the profile. Only Chinese
characters are counted. Extensive texts have a few gist questions, not detailed ones.

### task.yaml

```yaml
tasks:
  - id: t1
    title: {en: "What the notice says"}
    text: r1                           # the text the task is about (reading or extensive)
    task: {en: "Explain in English what the notice says and what readers should do."}
    length: {min: 30, max: 80}         # English words
    rubric: summary                    # a rubric in rubrics.yaml
    key_points:                        # what a good answer contains; reported as found or not found
      - {id: k1, en: "The library is closed from 1 to 3 May."}
    model_answer:
      en: "The library will be closed … (「设备维修」) …"   # Markdown; shown after feedback
```

Learners answer in English and may quote Chinese. The feedback judges their understanding of the text,
never their English.

### tutor.yaml

```yaml
sessions:
  - id: tu1
    title: {en: "The library notice"}
    text: r1                           # the text discussed; shown next to the conversation
    focus: {en: "Find the key information in the notice."}
    opening: {en: "Let's read the notice together. …"}     # the tutor's first message
    questions:                         # what the tutor works through, one at a time, with hints
      - "What is the notice about?"
    goals:                             # reported as reached or not reached in the feedback
      - {id: g1, en: "The library is closed from 1 to 3 May."}
    rubric: tutor
    max_turns: 8                       # optional; learner turns before the tutor wraps up (default 12)
```

The tutor writes in English and quotes the Chinese text. It asks questions and gives hints rather than
translating the text.

### selfcheck.yaml

```yaml
ratings: [cd1, cd2]                    # can-do ids from unit.yaml, rated on a 1–4 scale
quiz: [...]                            # exercises covering the whole unit
```

## The assessment unit

Unit 16 is the formative assessment. Its syllabus entry has `assessment: true` and no words or
structures; its `unit.yaml` repeats `assessment: true`. It has only `unit`, `reading`, `extensive`,
`task` and `selfcheck` files, and the app adds a **profile** page (`/unit/16/profile`) after the
can-do review.

```yaml
# unit.yaml
assessment: true
intro: {en: "…"}            # shown on the unit page: how the assessment works (Markdown)
can_do:                    # the course aims, rated in the can-do review
  - id: ca1
    en: "I can …"
    units: [2, 3, 4]       # units whose self-check ratings are compared with this rating
    skills: [gist, detail] # focus keys (below) whose scores are shown next to it

# reading.yaml / extensive.yaml: every question says what it tests
      - id: r3-q3
        type: multiple_choice
        …
        focus: [argument, written]   # required: gist | scanning | detail | words | structure |
                                     # argument | written | traditional | english
        units: [6, 12]               # required: teaching units this question tests
        structures: [六51]           # optional: HSK codes or `beyond` texts taught in some unit
```

Questions on a text with `script: trad` count towards *Traditional characters* automatically; the
English task counts as `english`. The profile (`app/profile.py`) shows best scores by skill, by unit
(below 70% is marked for revision), the structures of questions not fully right (linked to the unit's
language page) and the learner's reading speeds. `selfcheck.yaml` lists the course aims in `ratings`
and normally has no quiz.

## LLM feedback (English task and text tutor)

The app builds the prompt from the task or session, the Chinese text and the rubric, and asks the model
to reply in this JSON format. It shows the result and stores only the score; the learner's answer and
the conversation are never stored.

```json
{
  "summary": "Two or three sentences of overall feedback, in English.",
  "criteria": [{"id": "understanding", "score": 3, "comment": "…"}],
  "goals": [{"id": "k1", "achieved": true, "comment": "…"}],
  "corrections": [
    {"original": "the building is being painted", "corrected": "equipment is being repaired",
     "explanation": "「设备维修」 means equipment repairs."}
  ],
  "suggestions": ["One or two ways to read the text more closely."]
}
```

`goals` are the task's `key_points` or the session's `goals`. `corrections` (English task only) are
misreadings: each must quote the learner's answer, or the app drops it. Scores use the 1–4 scale of
the rubric named in the task or session.

## Tests

`tests/fixtures/content/` holds two small sample units in this format for the automated tests. They
are not course content.
