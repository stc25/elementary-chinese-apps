# CC-CEDICT

`cedict_ts.u8.gz` is CC-CEDICT, the community-maintained Chinese–English dictionary, compressed with gzip.
The app uses it for tap-to-gloss (meanings of words that the unit's own word lists don't explain) and
to split Chinese text into words.

- Source: https://www.mdbg.net/chinese/dictionary?page=cc-cedict (file `cedict_1_0_ts_utf-8_mdbg.zip`)
- Version in this folder: published 9 December 2026 (125,565 entries)
- Licence: Creative Commons Attribution-ShareAlike 4.0 International,
  https://creativecommons.org/licenses/by-sa/4.0/ — the app credits it in the page footer.
- Referenced work: CEDICT, Copyright (C) 1997, 1998 Paul Andrew Denisowski

The file is not changed. On first use the app builds an index from it (`instance/dictionary.sqlite`);
to update the dictionary, replace the file and delete that index.
