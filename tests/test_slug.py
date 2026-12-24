from kb.slug import filename_for, slugify


def test_slugify_basic():
    assert slugify("How to Use Trash to Restore Deleted Content") == "how-to-use-trash-to-restore-deleted-content"


def test_slugify_strips_diacritics():
    assert slugify("Hướng dẫn sử dụng OptiSigns") == "huong-dan-su-dung-optisigns"


def test_slugify_caps_length_without_trailing_dash():
    slug = slugify("a" * 50 + " " + "b" * 30)
    assert len(slug) <= 60
    assert not slug.endswith("-")


def test_slugify_never_empty():
    assert slugify("!!! ???") == "article"
    assert slugify("") == "article"


def test_slugify_keeps_digits_and_hyphens():
    assert slugify("YouTube - 360p & 4K") == "youtube-360p-4k"


def test_filename_for_is_unique_and_stable():
    assert filename_for("123", "Hello World") == "hello-world-123.md"
    assert filename_for("124", "Hello World") == "hello-world-124.md"
