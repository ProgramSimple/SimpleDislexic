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

## Natural read-aloud voices

The installers include [Piper](https://github.com/OHF-Voice/piper1-gpl)
(`piper-tts`, GPL-3.0-or-later), which embeds
[espeak-ng](https://github.com/espeak-ng/espeak-ng) (GPL-3.0-or-later), and
[ONNX Runtime](https://onnxruntime.ai) (MIT). Because of Piper and espeak-ng
the installers as a whole are distributed under the GPL-3.0; the
SimpleDislexic source code stays MIT.

Voices are not shipped with the app. Each one is downloaded only when the user
picks it, from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices)
at a pinned commit, together with its `MODEL_CARD` (saved next to the voice as
`<voice>.MODEL_CARD.txt`). Only voices whose whole training chain uses openly
licensed recordings are offered:

| Voice | Recordings | Licence |
|-------|------------|---------|
| Joe (English, man) | [OHF voice datasets](https://github.com/OHF-Voice/voice-datasets); base voice rdh | CC0 |
| Norman (English, man) | LibriVox recordings, voice by Bryce Beattie | Public domain |
| Cori (English, woman) | Cori Samuel, [Hi-Fi TTS](https://www.openslr.org/109/) reader 92 (NVIDIA) | CC BY 4.0 |
| Linda (English, woman) | Linda Johnson, [LJ Speech](https://keithito.com/LJ-Speech-Dataset/) | Public domain |
| Dave (Spanish, man) | [OHF voice datasets](https://github.com/OHF-Voice/voice-datasets); base voice rdh | CC0 |
| Sharvard (Spanish, woman) | [Sharvard corpus](https://datashare.ed.ac.uk/handle/10283/574); base voice Hi-Fi TTS reader 92 | CC BY 3.0 (+ CC BY 4.0 base) |
| SIWIS (French, woman) | [SIWIS French speech database](https://datashare.is.ed.ac.uk/handle/10283/2353); base voice Hi-Fi TTS reader 92 | CC BY 4.0 |
| Pierre (French, man) | [UPMC corpus](https://github.com/marytts/upmc-pierre-data); base voice Hi-Fi TTS reader 92 | CC BY-SA 4.0 (+ CC BY 4.0 base) |

The "base voice" is the voice each one was fine-tuned from. rdh is a Flemish
voice trained on CC0 recordings; Hi-Fi TTS reader 92 is Cori Samuel's voice
from the Hi-Fi Multi-Speaker English TTS Dataset (Bakhturina, Lavrukhin,
Ginsburg and Zhang, Interspeech 2021), CC BY 4.0.
