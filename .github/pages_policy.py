"""Apply CSP to final Pages HTML after bundling and before upload."""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path


class Assets(HTMLParser):
    """Read actual script elements, excluding comments and JSON data."""

    def __init__(self):
        super().__init__()
        self.sources = set()
        self.inline = False
        self.base = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "base":
            self.base = True
        if tag != "script":
            return
        if "src" in attributes:
            self.sources.add("'self'")
        elif attributes.get("type", "").lower() in ("", "module", "application/javascript", "text/javascript"):
            self.inline = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.inline = False

    def handle_data(self, data):
        if self.inline and data.strip():
            raise ValueError("Unexpected inline script in Pages build")


def protect(page):
    html = page.read_text(encoding="utf-8")
    header = re.split(r"</head\s*>|<body\b", html, maxsplit=1, flags=re.I)[0]
    if not html.strip() or re.search(r'''<meta\s+http-equiv=["']?content-security-policy\b''', header, re.I):
        return
    head = re.search(r"<head(?:\s[^>]*)?>\s*(?:<meta\s+charset=[^>]+>)?", html, re.I)
    if not head:
        raise ValueError(f"No head in {page}")
    assets = Assets()
    assets.feed(html)
    assets.close()
    scripts = " ".join(sorted(assets.sources)) or "'none'"
    base = "'self'" if assets.base else "'none'"
    policy = (
        f"default-src 'none'; base-uri {base}; form-action 'none'; script-src {scripts}; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'self' https:; worker-src 'self' blob:"
    )
    tags = f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    if not re.search(r'''<meta\s+name=["']?referrer\b''', html, re.I):
        tags += '\n<meta name="referrer" content="no-referrer">'
    page.write_text(html[:head.end()] + "\n" + tags + "\n" + html[head.end():], encoding="utf-8", newline="\n")


if __name__ == "__main__":
    pages = list(Path(sys.argv[1]).rglob("*.html"))
    if not pages:
        raise SystemExit("No HTML in Pages artifact")
    for page in pages:
        protect(page)
