from kb.zendesk import ZendeskSource


class FakeResponse:
    def __init__(self, payload=None, status_code=200, headers=None):
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"unexpected HTTP {self.status_code}")


class FakeHTTP:
    """Returns queued responses and records requested URLs."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return self.responses.pop(0)


BASE = "https://support.example.com"


def raw(id_, title="T", draft=False, section=7):
    return {
        "id": id_,
        "title": title,
        "html_url": f"{BASE}/hc/en-us/articles/{id_}",
        "body": "<p>body</p>",
        "updated_at": "2026-12-11T18:06:45Z",
        "section_id": section,
        "draft": draft,
    }


def test_list_articles_follows_next_page():
    http = FakeHTTP([
        FakeResponse({"articles": [raw(1), raw(2, draft=True)], "next_page": f"{BASE}/p2"}),
        FakeResponse({"articles": [raw(3)], "next_page": None}),
    ])
    source = ZendeskSource(BASE, "en-us", http=http)
    articles, pages = source.list_articles()
    assert pages == 2
    assert [a.id for a in articles] == ["1", "2", "3"]
    assert articles[1].draft is True and articles[0].draft is False
    assert http.urls[0] == f"{BASE}/api/v2/help_center/en-us/articles.json?per_page=100"
    assert http.urls[1] == f"{BASE}/p2"


def test_list_articles_parses_fields():
    http = FakeHTTP([FakeResponse({"articles": [raw(42, title="  Hello  ")], "next_page": None})])
    source = ZendeskSource(BASE, "en-us", http=http)
    (article,), _ = source.list_articles()
    assert article.title == "Hello"
    assert article.id == "42"
    assert article.url == f"{BASE}/hc/en-us/articles/42"
    assert article.section_id == "7"
    assert article.body_html == "<p>body</p>"


def test_list_articles_retries_429_then_succeeds():
    http = FakeHTTP([
        FakeResponse({}, status_code=429, headers={"Retry-After": "0"}),
        FakeResponse({"articles": [raw(1)], "next_page": None}),
    ])
    source = ZendeskSource(BASE, "en-us", http=http, retries=3)
    articles, pages = source.list_articles()
    assert pages == 1 and len(articles) == 1
    assert len(http.urls) == 2


def test_list_sections_maps_id_to_name():
    http = FakeHTTP([
        FakeResponse({"sections": [{"id": 7, "name": " Billing "}], "next_page": None}),
    ])
    source = ZendeskSource(BASE, "en-us", http=http)
    assert source.list_sections() == {"7": "Billing"}


def test_list_articles_empty_page_list():
    http = FakeHTTP([FakeResponse({"articles": [], "next_page": None})])
    source = ZendeskSource(BASE, "en-us", http=http)
    articles, pages = source.list_articles()
    assert articles == [] and pages == 1
