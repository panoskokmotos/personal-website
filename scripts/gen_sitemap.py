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
        dek = re.sub(r"<[^>]+>", "", meta(t, r'class="essay-dek">([\s\S]*?)</p>'))
        dek = " ".join(dek.split()) or meta(t, r'name="description" content="([^"]*)"')
        rel = f.relative_to(REPO).with_suffix("").as_posix()
        url = meta(t, r'rel="canonical" href="([^"]+)"') or BASE + rel
        posts.append({"date": date[:10], "title": title, "dek": dek, "url": url})
    return sorted(posts, key=lambda p: p["date"], reverse=True)


def noindex_urls() -> set[str]:
    out = set()
    for f in sorted(REPO.glob("*.html")) + sorted(REPO.glob("blog/*.html")):
        t = f.read_text()
        if "noindex" in meta(t, r'name="robots" content="([^"]*)"'):
            out.add(meta(t, r'rel="canonical" href="([^"]+)"') or BASE + f.relative_to(REPO).with_suffix("").as_posix())
    return out


def add_missing_to_sitemap(text: str, posts: list[dict]) -> str:
    hidden = noindex_urls()
    text = re.sub(r"  <url>\s*<loc>([^<]+)</loc>[\s\S]*?</url>\n",
                  lambda m: "" if m.group(1) in hidden else m.group(0), text)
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
    import sys
    if "--check" in sys.argv:
        sys.exit(check())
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


def check() -> int:
    """Exit 1 if the feed, blog list or sitemap URL list is out of step with the live posts."""
    paths = [REPO / "blog" / "feed.xml", REPO / "blog" / "index.html", SITEMAP]
    before = [x.read_text() for x in paths]
    try:
        posts = live_posts()
        write_feed(posts)
        write_blog_list(posts)
        SITEMAP.write_text(add_missing_to_sitemap(SITEMAP.read_text(), posts))
        after = [x.read_text() for x in paths]
    finally:
        for x, b in zip(paths, before):
            x.write_text(b)
    urls = lambda t: re.findall(r"<loc>([^<]+)</loc>", t)
    stale = [paths[0].name] * (before[0] != after[0]) + [paths[1].name] * (before[1] != after[1]) \
        + ["sitemap.xml"] * (urls(before[2]) != urls(after[2]))
    if stale:
        print("out of date: " + ", ".join(stale) + " (run python scripts/gen_sitemap.py)")
        return 1
    print(f"posts in sync ({len(posts)} live)")
    return 0


if __name__ == "__main__":
    main()
