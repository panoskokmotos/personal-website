#!/usr/bin/env python3
"""Refresh sitemap.xml <lastmod> dates from each page's real last git-commit date,
so they never go stale by hand. Preserves the URL list, changefreq, and priority.

It also publishes posts: every page with `article:published_time` that is not
`noindex` is a live post. Live posts missing from sitemap.xml are added, and
blog/feed.xml plus the list on blog/index.html (between `<!-- posts -->` and
`<!-- /posts -->`) are rebuilt from them, newest first. A draft stays out of all
three until its robots tag says index.

Usage: python scripts/gen_sitemap.py   (run after content changes; or wire into CI)
"""
import datetime
import html
import re
import subprocess
from email.utils import format_datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SITEMAP = REPO / "sitemap.xml"
BASE = "https://panoskokmotos.com/"
TODAY = datetime.date.today().isoformat()


def git_last_modified(fname: str) -> str:
    """Last commit date (YYYY-MM-DD) that touched the file; TODAY if unknown."""
    r = subprocess.run(["git", "log", "-1", "--format=%cs", "--", fname],
                       cwd=REPO, capture_output=True, text=True)
    return r.stdout.strip() or TODAY


def loc_to_file(loc: str) -> str:
    """Map a clean URL to its file: / -> index.html, /about -> about.html, /blog/ -> blog/index.html."""
    path = loc.replace(BASE, "").strip().strip("/")
    if not path:
        return "index.html"
    for cand in (path, f"{path}.html", f"{path}/index.html"):
        if (REPO / cand).is_file():
            return cand
    return path


def meta(text: str, pattern: str) -> str:
    m = re.search(pattern, text)
    return html.unescape(m.group(1)).strip() if m else ""


def live_posts() -> list[dict]:
    """Indexable pages that carry an article publish date, newest first."""
    posts = []
    for f in sorted(REPO.glob("*.html")) + sorted(REPO.glob("blog/*.html")):
        if f.name == "index.html":
            continue
        t = f.read_text()
        date = meta(t, r'article:published_time" content="([^"]+)"')
        if not date or "noindex" in meta(t, r'name="robots" content="([^"]*)"'):
            continue
        title = meta(t, r"<title>([^<]+)</title>").split(" | ")[0]
        dek = meta(t, r'class="essay-dek">([^<]+)<') or meta(t, r'name="description" content="([^"]*)"')
        url = meta(t, r'rel="canonical" href="([^"]+)"') or BASE + f.stem
        posts.append({"date": date[:10], "title": title, "dek": dek, "url": url})
    return sorted(posts, key=lambda p: p["date"], reverse=True)


def add_missing_to_sitemap(text: str, posts: list[dict]) -> str:
    known = set(re.findall(r"<loc>([^<]+)</loc>", text))
    extra = "".join(
        f"  <url>\n    <loc>{p['url']}</loc>\n    <lastmod>{p['date']}</lastmod>\n"
        f"    <changefreq>monthly</changefreq>\n    <priority>0.7</priority>\n  </url>\n"
        for p in posts if p["url"] not in known)
    return text.replace("</urlset>", extra + "</urlset>") if extra else text


def rss_date(d: str) -> str:
    return format_datetime(datetime.datetime.fromisoformat(d).replace(hour=9, tzinfo=datetime.timezone.utc))


def write_feed(posts: list[dict]) -> None:
    feed = REPO / "blog" / "feed.xml"
    e = lambda s: html.escape(s, quote=False)
    items = "".join(
        f"    <item>\n      <title>{e(p['title'])}</title>\n      <link>{p['url']}</link>\n"
        f"      <guid isPermaLink=\"true\">{p['url']}</guid>\n      <pubDate>{rss_date(p['date'])}</pubDate>\n"
        f"      <dc:creator>Panos Kokmotos</dc:creator>\n      <description>{e(p['dek'])}</description>\n    </item>\n"
        for p in posts)
    text = feed.read_text()
    head = text.split("    <item>")[0].split("  </channel>")[0]
    if posts:
        head = re.sub(r"<lastBuildDate>[^<]*", f"<lastBuildDate>{rss_date(posts[0]['date'])}", head)
    feed.write_text(head + items + "  </channel>\n</rss>\n")


def write_blog_list(posts: list[dict]) -> None:
    index = REPO / "blog" / "index.html"
    text = index.read_text()
    def li(p):
        d = datetime.date.fromisoformat(p["date"])
        path = p["url"].replace(BASE.rstrip("/"), "") or "/"
        return (f'<li><time datetime="{p["date"]}">{d:%B} {d.day}, {d.year}</time>'
                f'<h2><a href="{path}">{html.escape(p["title"])}</a></h2><p>{html.escape(p["dek"])}</p></li>')
    block = "<!-- posts -->\n" + "\n".join(li(p) for p in posts) + "\n<!-- /posts -->"
    new = re.sub(r"<!-- posts -->[\s\S]*?<!-- /posts -->", lambda m: block, text)
    if new == text and "<!-- posts -->" not in text:
        print("blog/index.html: no <!-- posts --> markers, list left as is")
    index.write_text(new)


def main():
    posts = live_posts()
    write_feed(posts)
    write_blog_list(posts)
    print(f"live posts: {len(posts)} -> feed.xml, blog list, sitemap")
    text = add_missing_to_sitemap(SITEMAP.read_text(), posts)
    changed = 0

    def repl(m: re.Match) -> str:
        nonlocal changed
        block = m.group(0)
        loc = re.search(r"<loc>([^<]+)</loc>", block)
        if not loc:
            return block
        fname = loc_to_file(loc.group(1))
        date = git_last_modified(fname) if (REPO / fname).exists() else TODAY
        new = re.sub(r"<lastmod>[^<]*</lastmod>", f"<lastmod>{date}</lastmod>", block)
        if new != block:
            changed += 1
        return new

    text = re.sub(r"<url>[\s\S]*?</url>", repl, text)
    SITEMAP.write_text(text)
    print(f"sitemap.xml: refreshed lastmod on {changed} URL(s) from git history")


if __name__ == "__main__":
    main()
