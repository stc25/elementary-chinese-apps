# HSK reference lists (2021 standard, GF 0025-2021)

| Files | Contents |
|---|---|
| `hsk30-band1.txt` … `hsk30-band6.txt` | Vocabulary lists, CSV: `id,band,word,pinyin,official_entry,official_pinyin` (500 / 772 / 973 / 1,000 / 1,071 / 1,140 entries) |
| `hsk30-band7-9.txt` | Advanced vocabulary, Bands 7–9 together (5,636 entries); the tools count it as band 7 and show it as "7–9" |
| `HSK 1.txt` … `HSK 6.txt` | Grammar points, A.1–A.6 (48 / 81 / 81 / 76 / 71 / 67 items), each tagged like `【四01】` or `【六01】` and followed by example sentences |

A word can appear in more than one band when it has several senses (83 such words).

## How the course uses these lists

*Reading Chinese* is **loosely based on** the HSK lists. Learners only need to recognise words, so the
course moves faster than a four-skills course: core words come mainly from Bands 4–6, theme and
register words reach into Bands 7–9. It is not an HSK preparation course:

- The lists guide the choice and level of vocabulary and grammar. Complete coverage is not a goal.
- Words and structures beyond the lists are welcome when a unit's genre or texts call for them,
  especially the formal written register (书面语) of official and academic texts.
- Bands 1–3 are a reference for what learners probably know. They are used to estimate how hard the
  texts are, not as a strict list of allowed words.

## Known OCR slips in the grammar files

The grammar files were converted from the published standard and contain some recognition errors. The
tools in `tools/hsk.py` work around the code errors; the text errors are corrected wherever we quote them.

| File | As printed | Should read |
|---|---|---|
| `HSK 3.txt` | 【二06】, 【二31】, 【二32】, 【二35】, 【二44】, 【二52】, 【二68】, 【二72】, 【二74】, 【二75】 | 【三…】 (Level 3 codes) |
| `HSK 4.txt` | 【四29］ | 【四29】 |
| `HSK 6.txt` | 【六47］ | 【六47】 |
| `HSK 4.txt` | 【四54】无论⋯⋯，者15/也⋯⋯ | 无论⋯⋯，都/也⋯⋯ |
| `HSK 5.txt` | 【五02】名重词 | 名量词 |
| `HSK 5.txt` | 【五45】尽管⋯⋯，名声/可是⋯⋯ | 尽管⋯⋯，但是/可是⋯⋯ |
