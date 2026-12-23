"""Build compact language lexicons from the `wordfreq` dataset.

Output format: gzip-compressed UTF-8 TSV, one ``word<TAB>score[<TAB>s]`` per
line where score is the Zipf frequency * 100 (integer, 0-800) and a trailing
``s`` marks a sensitive word (see tools/sensitive/README.md). Sorted by word.

wordfreq's lists contain common misspellings ("becuase", "definately") which a
dyslexia tool must never suggest, so every word is validated with Hunspell.
Words Hunspell only accepts capitalised (names, places) keep their capital.

Usage (Hunspell dictionary bases, i.e. path without .aff/.dic):
    python tools/build_lexicon.py en --hunspell en=/usr/share/hunspell/en_US \
        --out simpledislexic/data/lang
    python tools/build_lexicon.py fr es --hunspell fr=/path/fr es=/path/es --out dist/lang

Optional ``--fixes en=FILE`` builds ``en.fixes.tsv.gz`` (misspelling<TAB>correction)
from Wikipedia's "Lists of common misspellings/For machines" page (CC BY-SA 4.0),
fetched with ``...?title=Wikipedia:Lists_of_common_misspellings/For_machines&action=raw``.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import unicodedata
from pathlib import Path

from wordfreq import top_n_list, zipf_frequency

SIZE = 80_000
# Letters (any script), optionally joined by apostrophes / hyphens inside the word.
WORD_RE = re.compile(r"^[^\W\d_]+(?:['’-][^\W\d_]+)*$")


TOOLS_DIR = Path(__file__).resolve().parent


def hunspell_good(words: list[str], dict_base: str) -> set[str]:
    """Return the subset of *words* that Hunspell accepts."""
    proc = subprocess.run(["hunspell", "-d", dict_base, "-i", "utf-8", "-G"],
                          input="\n".join(words) + "\n", capture_output=True,
                          text=True, encoding="utf-8", check=True)
    return set(proc.stdout.split("\n")) - {""}


def build(lang: str, out_dir: Path, hunspell: str, size: int = SIZE) -> Path:
    words: dict[str, int] = {}
    for w in top_n_list(lang, size, wordlist="large"):
        w = unicodedata.normalize("NFC", w).replace("’", "'")
        if not WORD_RE.match(w):
            continue
        if len(w) == 1 and w not in {"a", "i", "y", "o", "à", "é"}:
            continue
        score = int(round(zipf_frequency(w, lang, wordlist="large") * 100))
        if score > words.get(w, -1):
            words[w] = score
    # Validate spelling: prefer the lowercase form, else the Capitalised one.
    caps = {w: w[:1].upper() + w[1:] for w in words}
    good = hunspell_good(list(words) + list(caps.values()), hunspell)
    checked: dict[str, int] = {}
    for w, score in words.items():
        if w in good:
            form = w
        elif caps[w] in good:
            form = caps[w]
        else:
            continue
        checked[form] = max(score, checked.get(form, -1))
    dropped = len(words) - len(checked)
    sens_file = TOOLS_DIR / "sensitive" / f"{lang}.txt"
    sensitive = set(sens_file.read_text(encoding="utf-8").split()) if sens_file.exists() else set()
    words = checked
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{lang}.tsv.gz"
    roots = tuple(x[:-1] for x in sensitive if x.endswith("*"))
    exact = {x for x in sensitive if not x.endswith("*")}

    def is_sensitive(word: str) -> bool:
        low = word.lower()
        base = re.split(r"['-]", low)[0]
        return low in exact or base in exact or (bool(roots) and low.startswith(roots))

    data = "".join(f"{w}\t{s}\ts\n" if is_sensitive(w) else f"{w}\t{s}\n"
                   for w, s in sorted(words.items())).encode("utf-8")
    # mtime=0 -> reproducible output (stable checksum)
    with gzip.GzipFile(filename="", mode="wb", fileobj=path.open("wb"), mtime=0) as fh:
        fh.write(data)
    print(f"{lang}: {len(words)} words ({dropped} rejected by Hunspell) -> {path} ({path.stat().st_size // 1024} KiB)")
    return path


def build_fixes(lang: str, src: Path | None, out_dir: Path, lexicon_path: Path) -> Path | None:
    """Parse "wrong->right[, right2]" lines; keep pairs whose correction is a known word.

    Sources: the optional *src* file plus tools/extra_fixes/<lang>.txt (which wins).
    """
    with gzip.open(lexicon_path, "rt", encoding="utf-8") as fh:
        known = {line.split("\t", 1)[0].lower() for line in fh}
    lines: list[str] = []
    if src is not None:
        lines += src.read_text(encoding="utf-8").splitlines()
    extra = TOOLS_DIR / "extra_fixes" / f"{lang}.txt"
    if extra.exists():
        lines += [ln for ln in extra.read_text(encoding="utf-8").splitlines()
                  if not ln.startswith("#")]
    if not lines:
        return None
    pairs: dict[str, str] = {}
    for line in lines:
        wrong, sep, right = line.strip().partition("->")
        if not sep:
            continue
        wrong = wrong.strip().lower()
        right = right.split(",")[0].strip()
        if not WORD_RE.match(wrong) or not WORD_RE.match(right):
            continue
        if right.lower() in known and wrong not in known and wrong != right.lower():
            pairs[wrong] = right
    path = out_dir / f"{lang}.fixes.tsv.gz"
    data = "".join(f"{w}\t{r}\n" for w, r in sorted(pairs.items())).encode("utf-8")
    with gzip.GzipFile(filename="", mode="wb", fileobj=path.open("wb"), mtime=0) as fh:
        fh.write(data)
    print(f"{lang}: {len(pairs)} misspelling fixes -> {path}")
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("langs", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--size", type=int, default=SIZE)
    ap.add_argument("--hunspell", nargs="+", required=True, metavar="LANG=DICT_BASE")
    ap.add_argument("--fixes", nargs="+", metavar="LANG=FILE")
    args = ap.parse_args()
    dicts = dict(item.split("=", 1) for item in args.hunspell)
    fixes = dict(item.split("=", 1) for item in (args.fixes or []))
    manifest = {}
    for lang in args.langs:
        p = build(lang, args.out, dicts[lang], args.size)
        files = [p]
        fx = build_fixes(lang, Path(fixes[lang]) if lang in fixes else None, args.out, p)
        if fx is not None:
            files.append(fx)
        manifest[lang] = [{"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                           "size": f.stat().st_size} for f in files]
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
