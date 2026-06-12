from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx


class VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.title = ""
        self._in_title = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in {"p", "div", "li", "br", "section", "article", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in {"p", "li", "section", "article", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        clean = " ".join(data.split())
        if not clean or self._skip_depth:
            return
        if self._in_title:
            self.title = f"{self.title} {clean}".strip()
        self.parts.append(clean)

    def text(self) -> str:
        lines = []
        for line in " ".join(self.parts).split("\n"):
            clean = " ".join(line.split())
            if clean:
                lines.append(clean)
        return "\n".join(lines)


def fetch_visible_text(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("JD link must start with http:// or https://")

    headers = {
        "User-Agent": "ShadowTwin/0.1 local interview copilot",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
    }
    with httpx.Client(timeout=20, follow_redirects=True, headers=headers) as client:
        response = client.get(url)
        response.raise_for_status()

    content_type = response.headers.get("content-type", "")
    if "text/plain" in content_type:
        return _name_from_url(url), response.text

    parser = VisibleTextParser()
    parser.feed(response.text)
    title = parser.title or _name_from_url(str(response.url))
    return title, parser.text()


def _name_from_url(url: str) -> str:
    parsed = urlparse(url)
    path_name = parsed.path.rstrip("/").split("/")[-1]
    return path_name or parsed.netloc or "job-description"

