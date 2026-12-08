# SimpleDislexic (desktop app)

A free, open-source word predictor for people with dyslexia — an alternative to
Lexibar™. No account, no tracking, and it works offline. Built with Python and
Qt (PySide6 / Qt Quick) for **Windows 11, Debian/Ubuntu and Fedora**.

## Features

- **Word prediction that understands dyslexic spelling.** Prefix completion plus
  "sounds-like" and "looks-like" matching: `becuase → because`, `fone → phone`,
  `enuf → enough`, `dinasor → dinosaur`, b/d/p/q and m/n swaps, missing double
  letters and apostrophes. About 54 000 modern English words, checked against
  Hunspell so misspellings are never suggested.
- **Similar words**: select a word to see words that look or sound like it
  (`their / there / they're`).
- **Learns from you** (only correctly spelled words), **favourite words**,
  **your own words** (names, slang) and **hidden words** — all stored locally.
- **Read aloud** with the system's voices, adjustable speed and voice.
- **Languages**: English built in; French and Spanish download once from this
  GitHub repository (the repository must be public for that to work).
- **Local AI mode** (optional, via [Ollama](https://ollama.com)): improve a
  sentence, define a word, translate a word (one word at a time) into many
  languages (Russian, German, Japanese…). Follows the device tier: off on
  low-end, on demand on mid-range, stays ready on high-end until idle.
- **Exam mode**: hard-disables every AI feature, shows `EXAM MODE` on the bar,
  and pops a system notification if AI is attempted.
- **Themes**: follows the OS light/dark mode and accent colour, or light, dark,
  custom colours; any font (Lexend, OpenDyslexic…), text size, interface size,
  extra letter spacing, animation speed or animations off.
- **First-time setup** that recommends a device tier from your hardware.
- **Never forces updates** — "Check for updates" in the ⋮ menu only.

## Run it from source

Python 3.10 or newer.

```bash
python3 -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e .
simpledislexic                  # or: python -m simpledislexic
```

On **Windows** (PowerShell), from the SimpleDislexic folder:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m simpledislexic
```

(Calling `.venv\Scripts\python` directly avoids PowerShell's script-execution
block on `Activate.ps1`.)

On Fedora you can reuse the system Qt: `sudo dnf install python3-pyside6` then
create the venv with `--system-site-packages`.

### Optional system packages (Linux)

| Feature | Fedora | Debian / Ubuntu |
|---------|--------|-----------------|
| Read aloud | `speech-dispatcher espeak-ng` | `speech-dispatcher espeak-ng` |
| Qt on X11 | (included) | `libxcb-cursor0` |
| Notifications fallback | `libnotify` | `libnotify-bin` |

**AI mode** needs [Ollama](https://ollama.com/download). The first AI action
offers to download the default model (`gemma3:1b`, about 815 MB); after that it
works offline. Any Ollama model can be chosen in *Settings → AI mode*.

## Using it

- Type in the writing box. Pick a word with a **click**, **Tab** (first word)
  or **Ctrl/Alt + 1–9**. The ⋮ menu has AI actions, read aloud, add-word and
  update check. **Ctrl+,** opens Settings.
- Words shown in amber are corrections of a known misspelling.
- **Every app mode** (*Settings → Typing & language*): suggestions follow your
  typing in other programs and a click types the word there. Works on Windows
  and on Linux **X11** sessions. Wayland (default on Fedora and Ubuntu) does not
  allow apps to watch typing in other windows, so the option is greyed out there
  — use the writing box and Copy, or log in with an X11 session.
  *Privacy:* only the last ~120 typed characters are kept, in memory, to predict
  the current word. Nothing is written to disk or sent anywhere.

Settings live in `~/.config/SimpleDislexic/` (Windows: `%APPDATA%\SimpleDislexic\config`),
personal words and downloaded languages in `~/.local/share/SimpleDislexic/`.
Set `SIMPLEDISLEXIC_HOME=/some/dir` to keep everything in one folder (handy for
testing or a portable copy).

## Development

```bash
pip install -e ".[dev]"
pytest                          # 98 tests: predictor, settings, AI policy, network, real QML UI (offscreen)
```

### Project layout

```
simpledislexic/
  app.py              Qt application + Python<->QML bridge (Backend, Settings map)
  config.py           names, paths, UPDATE_REPO, default AI model
  core/               settings (validated JSON), device tier detection
  predictor/          lexicon, dyslexia-aware fuzzy matching, ranking engine, personal dictionary
  ai/                 Ollama client, prompts, tier/exam policy
  textinput/          system-wide typing (pynput hooks + pure tracker), Wayland detection
  langpacks.py        verified language-pack downloads
  updates.py          manual GitHub release check
  tts.py, notify.py   read aloud, system notifications
  qml/                Main bar, Settings, First-run wizard, components (iPhone-style switch…)
  data/               bundled English lexicon, pinned pack checksums, icons
tools/build_lexicon.py  rebuilds word lists from wordfreq + Hunspell (+ misspelling lists)
```

### Rebuilding word lists

```bash
pip install wordfreq            # plus the `hunspell` command and dictionaries
python tools/build_lexicon.py en --hunspell en=/usr/share/hunspell/en_US \
    --fixes en=wiki_misspellings.txt --out simpledislexic/data/lang
python tools/build_lexicon.py fr es --hunspell fr=/path/to/fr es=/path/to/es --out dist/lang
cp dist/lang/manifest.json simpledislexic/data/langpacks.json   # pin checksums
```

`wiki_misspellings.txt` is the raw text of
`https://en.wikipedia.org/w/index.php?title=Wikipedia:Lists_of_common_misspellings/For_machines&action=raw`.
Offensive words listed in `tools/sensitive/` are flagged so they are only
suggested after four exactly-typed letters and never as a "did you mean".

### Publishing

1. `UPDATE_REPO` in `simpledislexic/config.py` names the GitHub repository
   (`ProgramSimple/SimpleDislexic`). It must be public for language downloads
   and update checks to work.
2. Language packs are downloaded from the repository itself: the files in
   `dist/lang/` at the git tag `langpacks-v1`, for example
   `https://raw.githubusercontent.com/ProgramSimple/SimpleDislexic/langpacks-v1/dist/lang/fr.tsv.gz`.
   The copies attached to the `langpacks-v1` release are the fallback. The app
   verifies every file against `data/langpacks.json`. To ship new word lists,
   rebuild them, commit, tag `langpacks-v2`, and update `LANGPACK_TAG` and the
   pinned checksums; never move an existing tag, or older apps reject the files.
   Keep the `langpacks-*` release marked as a pre-release so "Check for updates"
   never mistakes it for an app version.
3. App releases are normal GitHub releases tagged `vX.Y.Z`; "Check for updates"
   compares against the latest one and opens its page.

### Installers

| Platform | File | Built by |
|----------|------|----------|
| Windows 11 (64-bit) | `SimpleDislexic-<ver>-Setup.exe` (setup wizard) | `packaging\windows\build.ps1` (needs Python + Inno Setup 6) |
| Debian 12+ / Ubuntu 24.04+ | `simpledislexic_<ver>_amd64.deb` | `packaging/linux/build-in-container.sh` |
| Fedora | `simpledislexic-<ver>-1.x86_64.rpm` | same script (one build, both packages) |

Each installer contains its own Python and Qt (PyInstaller), so nothing else
has to be installed. Pushing a tag such as `v0.1.0` runs
`.github/workflows/installers.yml`, which builds all three and attaches them to
the GitHub release.

Install with `sudo apt install ./simpledislexic_*.deb` or
`sudo dnf install ./simpledislexic-*.rpm`; on Windows run the Setup.exe
(it installs for the current user without admin rights unless you pick
"all users"). Uninstalling keeps your settings and personal words.

## Licence

MIT — see `LICENSE`. Word-list data is CC BY-SA 4.0 — see `NOTICE.md`.
