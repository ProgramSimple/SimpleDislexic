# Third-party data

The source code is MIT licensed (see `LICENSE`). The word lists shipped in
`simpledislexic/data/lang/` and the downloadable language packs are derived
from other projects and keep their licences:

| File | Source | Licence |
|------|--------|---------|
| `*.tsv.gz` word lists (frequencies) | [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer | CC BY-SA 4.0 |
| `en.fixes.tsv.gz` misspelling → correction pairs | [Wikipedia: Lists of common misspellings](https://en.wikipedia.org/wiki/Wikipedia:Lists_of_common_misspellings/For_machines) | CC BY-SA 4.0 |
| `tools/extra_fixes/en.txt` | written for this project | CC BY-SA 4.0 (to match the above) |

Hunspell dictionaries (en_US, and the French/Spanish dictionaries from
[wooorm/dictionaries](https://github.com/wooorm/dictionaries)) are used only at
build time to remove misspelled entries; they are not redistributed.

The optional local AI runs through [Ollama](https://ollama.com) (MIT) with a
model chosen by the user; the default is Google's Gemma 3 1B, which is covered
by the Gemma terms of use and is downloaded by Ollama, not shipped with this app.
