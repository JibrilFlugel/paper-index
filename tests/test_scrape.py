from pathlib import Path

from kb.config import Settings
from kb.html_md import render_article
from kb.scrape import collect, sha256_text, write_docs
from kb.zendesk import Article, ZendeskSource


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        api_key="test", store_display_name="store", embedding_model="models/gemini-embedding-001",
        model="gemini-helium", chunk_tokens=512, chunk_overlap=64,
        zendesk_base="https://support.example.com", zendesk_locale="en-us",
        docs_dir=tmp_path / "docs", state_path=tmp_path / "state/index.json",
        reports_dir=tmp_path / "reports",
    )


def raw(id_, title, draft=False):
    return {"id": id_, "title": title, "html_url": f"https://support.example.com/hc/en-us/articles/{id_}",
            "body": f"<p>Body of {title} " + ("x" * 200) + "</p>", "updated_at": "2026-12-11T18:06:45Z",
            "section_id": 7, "draft": draft}


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.headers = {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


class FakeHTTP:
    def __init__(self, responses):
        self.responses = list(responses)

    def get(self, url, **kwargs):
        return self.responses.pop(0)


def make_source(http):
    return ZendeskSource("https://support.example.com", "en-us", http=http)


def test_collect_sorts_skips_drafts_and_hashes(tmp_path):
    http = FakeHTTP([
        FakeResponse({"articles": [raw(2, "Second"), raw(1, "First"), raw(3, "Draft", draft=True)], "next_page": None}),
        FakeResponse({"sections": [{"id": 7, "name": "Section Seven"}], "next_page": None}),
    ])
    result = collect(make_source(http), make_settings(tmp_path))
    assert [i.article.id for i in result.items] == ["1", "2"]
    assert result.drafts_skipped == 1 and result.total_seen == 3 and result.pages == 1
    item = result.items[0]
    assert item.filename == "first-1.md"
    assert item.sha256 == sha256_text(item.markdown)
    assert "Section: Section Seven" in item.markdown


def test_collect_limit_keeps_first_n_by_id(tmp_path):
    http = FakeHTTP([
        FakeResponse({"articles": [raw(3, "C"), raw(1, "A"), raw(2, "B")], "next_page": None}),
        FakeResponse({"sections": [], "next_page": None}),
    ])
    result = collect(make_source(http), make_settings(tmp_path), limit=2)
    assert [i.article.id for i in result.items] == ["1", "2"]


def test_sha256_is_stable_and_content_sensitive():
    assert sha256_text("a") == sha256_text("a")
    assert sha256_text("a") != sha256_text("a ")


def test_write_docs_creates_files(tmp_path):
    settings = make_settings(tmp_path)
    http = FakeHTTP([
        FakeResponse({"articles": [raw(1, "First")], "next_page": None}),
        FakeResponse({"sections": [], "next_page": None}),
    ])
    result = collect(make_source(http), settings)
    written = write_docs(result.items, settings.docs_dir)
    assert written == ["first-1.md"]
    on_disk = (settings.docs_dir / "first-1.md").read_text(encoding="utf-8")
    assert on_disk == result.items[0].markdown
    assert on_disk.startswith("# First\n")
    assert render_article(result.items[0].article, None, settings.zendesk_base)[0] == result.items[0].markdown


def test_thin_flag_for_near_empty_body(tmp_path):
    http = FakeHTTP([
        FakeResponse({"articles": [{**raw(1, "Tiny"), "body": ""}], "next_page": None}),
        FakeResponse({"sections": [], "next_page": None}),
    ])
    result = collect(make_source(http), make_settings(tmp_path))
    assert result.items[0].thin is True
