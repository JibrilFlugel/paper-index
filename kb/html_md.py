"""Article HTML -> clean Markdown. Pure functions: no network, no disk."""

from __future__ import annotations

import re

import markdownify
from bs4 import BeautifulSoup, NavigableString, Tag

from .zendesk import Article

_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_MULTI_BLANK = re.compile(r"\n{3,}")
_YOUTUBE = re.compile(
    r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|shorts/)|youtu\.be/)([\w-]{6,})"
)

HEADER_MIN_CHARS = 300  # header block alone is ~200 chars; below this the body is near-empty


def absolutize(url: str, site_base: str) -> str:
    """Resolve protocol-relative and root-relative URLs; leave absolute/in-page ones alone."""
    url = (url or "").strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return site_base.rstrip("/") + url
    return url


def youtube_watch_url(src: str) -> str | None:
    match = _YOUTUBE.search(src or "")
    return f"https://www.youtube.com/watch?v={match.group(1)}" if match else None


def _prepare_soup(html: str, site_base: str) -> BeautifulSoup:
    soup = BeautifulSoup(html or "", "html.parser")

    for tag in soup(["script", "style", "noscript", "meta", "link"]):
        tag.decompose()

    # Embeds: keep the destination as a plain Markdown link.
    for frame in soup.find_all("iframe"):
        src = (frame.get("src") or frame.get("data-src") or "").strip()
        if not src:
            frame.decompose()
            continue
        src = absolutize(src, site_base)
        watch = youtube_watch_url(src)
        label, target = ("YouTube video", watch) if watch else ("Embedded content", src)
        frame.replace_with(NavigableString(f"\n\n[{label}: {target}]({target})\n\n"))

    for anchor in soup.find_all("a"):
        href = (anchor.get("href") or "").strip()
        if not href or href.lower().startswith("javascript:"):
            anchor.unwrap()
            continue
        if not anchor.get_text(strip=True) and anchor.find("img") is None:
            anchor.decompose()
            continue
        if not href.startswith("#"):
            href = absolutize(href, site_base)
        anchor.attrs = {"href": href} | ({"title": anchor["title"]} if anchor.get("title") else {})

    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-original") or img.get("data-lazy-src")
        if not src:
            img.decompose()
            continue
        img.attrs = {"src": absolutize(src, site_base), "alt": (img.get("alt") or "").strip()}

    # The file already carries the title as H1; body headings start at H2.
    for heading in soup.find_all("h1"):
        heading.name = "h2"

    for wrapper in soup.find_all(["span", "font"]):
        wrapper.unwrap()

    return soup


def _code_language(pre: Tag) -> str:
    node = pre.find("code") or pre
    for candidate in (node, pre):
        for css_class in candidate.get("class") or []:
            for prefix in ("language-", "lang-"):
                if css_class.startswith(prefix) and len(css_class) > len(prefix):
                    return css_class[len(prefix):]
    return (node.get("data-lang") or pre.get("data-lang") or "").strip()


def clean_markdown(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    text = _ZERO_WIDTH.sub("", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = _MULTI_BLANK.sub("\n\n", text)
    return text.strip() + "\n"


def convert_body(html: str, site_base: str) -> str:
    soup = _prepare_soup(html, site_base)
    markdown = markdownify.markdownify(
        str(soup),
        heading_style="ATX",
        bullets="-",
        code_language_callback=_code_language,
    )
    return clean_markdown(markdown)


def render_article(article: Article, section_name: str | None = None,
                   site_base: str = "https://support.optisigns.com") -> tuple[str, str]:
    """Return (full_file_text, clean_body_markdown)."""
    body = convert_body(article.body_html, site_base)
    header = [f"# {article.title}", "", f"Article URL: {article.url}", f"Article ID: {article.id}",
              f"Last updated: {article.updated_at}"]
    if section_name:
        header.append(f"Section: {section_name}")
    header += ["", "---", ""]
    return "\n".join(header) + body, body
