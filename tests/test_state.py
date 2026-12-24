from kb.state import Entry, State


def entry(sha="abc", filename="f.md"):
    return Entry(sha256=sha, filename=filename, doc_name="fileSearchStores/s/documents/d",
                 url="https://support.example.com/1", title="T", updated_at="2026-12-11T18:06:45Z")


def test_load_missing_file_returns_empty_state(tmp_path):
    state = State.load(tmp_path / "nope.json")
    assert state.articles == {} and state.store_name == ""


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "state/index.json"
    state = State(store_name="fileSearchStores/s")
    state.put("1", entry())
    state.save(path)
    loaded = State.load(path)
    assert loaded.store_name == "fileSearchStores/s"
    assert loaded.articles["1"].sha256 == "abc"
    assert loaded.articles["1"].filename == "f.md"


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path):
    path = tmp_path / "state/index.json"
    state = State()
    state.put("1", entry())
    state.save(path)
    files = sorted(p.name for p in path.parent.iterdir())
    assert files == ["index.json"]


def test_put_and_drop(tmp_path):
    state = State()
    state.put("1", entry())
    state.put("2", entry())
    state.drop("1")
    state.drop("missing")
    assert set(state.articles) == {"2"}


def test_save_sorts_article_keys(tmp_path):
    path = tmp_path / "index.json"
    state = State()
    for key in ("b", "a"):
        state.put(key, entry())
    state.save(path)
    text = path.read_text(encoding="utf-8")
    assert text.index('"a":') < text.index('"b":')
