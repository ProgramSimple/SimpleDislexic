"""Language-pack download and update check, with a fake HTTP session."""
import hashlib
import io

import pytest

from simpledislexic import config, langpacks, updates


class FakeResp:
    def __init__(self, status=200, body=b"", json_data=None):
        self.status_code, self._body, self._json = status, body, json_data

    def iter_content(self, n):
        stream = io.BytesIO(self._body)
        while chunk := stream.read(n):
            yield chunk

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSession:
    def __init__(self, responses):
        self.responses, self.urls = responses, []

    def get(self, url, **kw):
        self.urls.append(url)
        return self.responses[url.rsplit("/", 1)[-1]] if isinstance(self.responses, dict) else self.responses


@pytest.fixture
def repo(monkeypatch):
    monkeypatch.setattr(config, "UPDATE_REPO", "someone/SimpleDislexic")


def _pack(monkeypatch, body: bytes):
    digest = hashlib.sha256(body).hexdigest()
    monkeypatch.setattr(langpacks, "manifest",
                        lambda: {"xx": [langpacks.PackFile("xx.tsv.gz", digest, len(body))]})


def test_langpack_download_ok(home, repo, monkeypatch):
    body = b"pretend gzip"
    _pack(monkeypatch, body)
    seen = []
    langpacks.download("xx", seen.append, session=FakeSession(FakeResp(body=body)))
    assert (langpacks.install_dir() / "xx.tsv.gz").read_bytes() == body
    assert seen[-1] == 1.0
    assert not list(langpacks.install_dir().glob("*.part"))


def test_langpack_checksum_mismatch(home, repo, monkeypatch):
    _pack(monkeypatch, b"expected")
    with pytest.raises(langpacks.LangPackError, match="checksum"):
        langpacks.download("xx", session=FakeSession(FakeResp(body=b"tampered")))
    assert not (langpacks.install_dir() / "xx.tsv.gz").exists()
    assert not list(langpacks.install_dir().glob("*.part"))


def test_langpack_http_error(home, repo, monkeypatch):
    _pack(monkeypatch, b"x")
    with pytest.raises(langpacks.LangPackError, match="404"):
        langpacks.download("xx", session=FakeSession(FakeResp(status=404)))


def test_langpack_urls_point_at_repo_tag_then_release(repo):
    first, second = langpacks.asset_urls("fr.tsv.gz")
    assert first == ("https://raw.githubusercontent.com/someone/SimpleDislexic/"
                     f"{config.LANGPACK_TAG}/dist/lang/fr.tsv.gz")
    assert second == ("https://github.com/someone/SimpleDislexic/releases/download/"
                      f"{config.LANGPACK_TAG}/fr.tsv.gz")


def test_langpack_falls_back_to_release(home, repo, monkeypatch):
    body = b"pretend gzip"
    _pack(monkeypatch, body)

    class RepoMissing(FakeSession):
        def get(self, url, **kw):
            self.urls.append(url)
            return FakeResp(status=404) if "raw.githubusercontent" in url else FakeResp(body=body)

    session = RepoMissing(None)
    langpacks.download("xx", session=session)
    assert (langpacks.install_dir() / "xx.tsv.gz").read_bytes() == body
    assert [("raw." in u) for u in session.urls] == [True, False]


def test_repo_copies_match_pinned_checksums():
    """dist/lang/ (what the langpacks tag serves) must match what the app expects."""
    lang_dir = config.PACKAGE_DIR.parent / "dist" / "lang"
    for files in langpacks.manifest().values():
        for f in files:
            assert langpacks.sha256_file(lang_dir / f.name) == f.sha256, f.name


def test_langpack_unconfigured_repo(home, monkeypatch):
    monkeypatch.setattr(config, "UPDATE_REPO", "OWNER/SimpleDislexic")
    with pytest.raises(langpacks.LangPackError, match="not configured"):
        langpacks.download("fr")


def test_pinned_manifest_matches_built_packs():
    m = langpacks.manifest()
    assert set(m) == {"fr", "es"}
    for lang, files in m.items():
        names = [f.name for f in files]
        assert f"{lang}.tsv.gz" in names
        for f in files:
            assert len(f.sha256) == 64 and f.size > 0
            if f.name == f"{lang}.tsv.gz":
                assert f.size > 100_000
    # English is bundled and loadable
    assert langpacks.lexicon_paths("en") is not None


@pytest.mark.parametrize("latest,current,newer", [
    ("v0.2.0", "0.1.0", True), ("0.1.0", "0.1.0", False), ("v0.1", "0.1.0", False),
    ("1.0.0-beta", "0.9.9", True), ("0.1.0", "0.2.0", False), ("v0.10.0", "0.9.0", True),
])
def test_version_compare(latest, current, newer):
    assert updates.is_newer(latest, current) is newer


def test_update_check(repo):
    s = FakeSession(FakeResp(json_data={"tag_name": "v9.0.0", "html_url": "https://x/rel"}))
    info = updates.check("0.1.0", session=s)
    assert info.available and info.latest == "9.0.0" and info.url == "https://x/rel"
    assert s.urls[0].endswith("/repos/someone/SimpleDislexic/releases/latest")


def test_update_check_errors(repo):
    with pytest.raises(updates.UpdateError, match="No releases"):
        updates.check("0.1.0", session=FakeSession(FakeResp(status=404)))
    with pytest.raises(updates.UpdateError, match="unexpected"):
        updates.check("0.1.0", session=FakeSession(FakeResp(json_data={"oops": 1})))
