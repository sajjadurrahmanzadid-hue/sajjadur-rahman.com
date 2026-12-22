#!/usr/bin/env python3
"""Refresh the Bengali blog's view and post counts on the website.

Runs daily from .github/workflows/blog-counts.yml. It changes only the
numbers inside elements marked data-blog-views or data-blog-posts in
index.html and blog.html. If Blogger gives an odd answer, it stops and
changes nothing. Google often turns away GitHub's shared machines
with "too many requests"; then it waits, retries, and leaves it to the
next day's run.
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request

BLOG = "https://bangla.sajjadur-rahman.com"
WAITS = (60, 180)  # seconds between tries


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (sajjadur-rahman.com count update)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def fetch_counts():
    page = get(BLOG + "/")
    m = re.search(r"/b/stats\?style[^'\"\s]+", page)
    if not m:
        sys.exit("The blog's view counter was not found. Is the Stats gadget still in the Blogger layout?")
    path = html.unescape(m.group(0)).replace("\\x3d", "=").replace("\\x26", "&")
    views = json.loads(get(BLOG + path))["total"]
    feed = json.loads(get(BLOG + "/feeds/posts/summary?alt=json&max-results=0"))
    posts = int(feed["feed"]["openSearch$totalResults"]["$t"])
    return int(views), posts


def main():
    for wait in (*WAITS, None):
        try:
            views, posts = fetch_counts()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            if wait is None:
                print("::notice::Blogger is busy. The numbers stay as they are until the next run.")
                return
            print(f"Blogger is busy, trying again in {wait} seconds")
            time.sleep(wait)
    print(f"Blogger reports {views} views and {posts} posts")

    with open("index.html", encoding="utf-8", newline="") as f:
        home = f.read()
    with open("blog.html", encoding="utf-8", newline="") as f:
        blog = f.read()

    shown = int(re.search(r'data-blog-views data-target="(\d+)"', home).group(1))
    if views > shown * 3 or not 60 <= posts <= 2000:
        sys.exit("These numbers look wrong, so nothing was changed.")
    views = max(views // 100 * 100, shown)  # round down, never go backwards

    edits = [
        (r'(data-blog-views data-target=")\d+(")', str(views), "home", 1),
        (r"(<strong data-blog-views>)[^<]*(</strong>)", f"{views // 1000}K+", "blog", 1),
        (r"(data-blog-posts>)[^<]*(<)", str(posts), "blog", 3),
    ]
    pages = {"home": home, "blog": blog}
    for pattern, value, page, expected in edits:
        pages[page], n = re.subn(pattern, lambda m: m.group(1) + value + m.group(2), pages[page])
        if n != expected:
            sys.exit(f"Expected {expected} marked spot(s) for {pattern}, found {n}. Nothing was changed.")

    for name, old, new in (("index.html", home, pages["home"]), ("blog.html", blog, pages["blog"])):
        if new != old:
            with open(name, "w", encoding="utf-8", newline="") as f:
                f.write(new)
            print("Updated", name)


if __name__ == "__main__":
    main()
