from kb.html_md import HEADER_MIN_CHARS, absolutize, clean_markdown, convert_body, render_article
from kb.zendesk import Article

BASE = "https://support.optisigns.com"


def md(html):
    return convert_body(html, BASE)


def article(body_html, title="Sample Title", url="https://support.optisigns.com/hc/en-us/articles/1-Sample"):
    return Article(id="1", title=title, url=url, body_html=body_html,
                   updated_at="2026-12-11T18:06:45Z", section_id="7", draft=False)


def test_absolutize_handles_protocol_and_root_relative():
    assert absolutize("//cdn.example.com/x.png", BASE) == "https://cdn.example.com/x.png"
    assert absolutize("/hc/en-us/articles/2", BASE) == "https://support.optisigns.com/hc/en-us/articles/2"
    assert absolutize("https://other.example.com/a", BASE) == "https://other.example.com/a"
    assert absolutize("#anchor", BASE) == "#anchor"


def test_headings_become_atx_and_body_h1_is_demoted():
    out = md("<h1>One</h1><h2>Two</h2><h3>Three</h3><p>x</p>")
    assert "## One" in out and "## Two" in out and "### Three" in out
    assert "# One" not in out.replace("## One", "")


def test_table_becomes_gfm_pipe_table():
    html = "<table><thead><tr><th>Plan</th><th>Price</th></tr></thead><tbody><tr><td>Free</td><td>$0</td></tr></tbody></table>"
    out = md(html)
    assert "| Plan | Price |" in out
    assert "| Free | $0 |" in out


def test_fenced_code_block_keeps_language():
    out = md('<pre><code class="language-bash">echo hi &amp;&amp; ls\n</code></pre>')
    assert "```bash" in out
    assert "echo hi && ls" in out


def test_inline_code_is_backticked():
    assert "`code`" in md("<p>Inline <code>code</code> here.</p>")


def test_youtube_iframe_becomes_watch_link():
    out = md('<p><iframe src="https://www.youtube.com/embed/dQw4w9WgXcQ"></iframe></p>')
    assert "[YouTube video: https://www.youtube.com/watch?v=dQw4w9WgXcQ](https://www.youtube.com/watch?v=dQw4w9WgXcQ)" in out


def test_other_iframe_becomes_plain_link():
    out = md('<iframe src="https://player.vimeo.com/video/123"></iframe>')
    assert "[Embedded content: https://player.vimeo.com/video/123](https://player.vimeo.com/video/123)" in out


def test_protocol_relative_image_is_resolved():
    out = md('<p><img src="//support.optisigns.com/img.png" alt="Screenshot"></p>')
    assert "![Screenshot](https://support.optisigns.com/img.png)" in out


def test_root_relative_link_is_made_absolute_and_anchor_kept():
    out = md('<p><a href="/hc/en-us/articles/2-Foo">guide</a> and <a href="#jump">jump</a></p>')
    assert "[guide](https://support.optisigns.com/hc/en-us/articles/2-Foo)" in out
    assert "[jump](#jump)" in out


def test_empty_anchor_and_javascript_links_are_removed_or_unwrapped():
    out = md('<p><a href="#top"></a><a href="javascript:void(0)">word</a></p>')
    assert "#top" not in out
    assert "word" in out and "javascript" not in out


def test_script_style_and_presentational_markup_removed():
    out = md('<style>.x{color:red}</style><script>alert(1)</script><p><span style="color:#333">Hello</span> <font face="Arial">world</font></p>')
    assert "alert" not in out and "color" not in out and "font" not in out
    assert "Hello world" in out


def test_entities_are_decoded_and_zero_width_removed():
    out = md("<p>Tom &amp; Jerry\u200b &#8203;</p>")
    assert "Tom & Jerry" in out and "\u200b" not in out


def test_clean_markdown_collapses_blank_lines():
    assert clean_markdown("a\n\n\n\nb\r\n\r\nc") == "a\n\nb\n\nc\n"


def test_render_article_header_block():
    text, body = render_article(article("<p>Hello body</p>"), section_name="Screens Management")
    assert text.startswith("# Sample Title\n")
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/1-Sample" in text
    assert "Article ID: 1" in text
    assert "Last updated: 2026-12-11T18:06:45Z" in text
    assert "Section: Screens Management" in text
    assert "\n---\n" in text
    assert "Hello body" in body


def test_render_article_without_section_omits_line():
    text, _ = render_article(article("<p>x</p>"), section_name=None)
    assert "Section:" not in text


def test_header_min_chars_is_a_positive_warning_threshold():
    assert HEADER_MIN_CHARS > 0
    text, _ = render_article(article(""), section_name=None)
    assert len(text) < HEADER_MIN_CHARS
