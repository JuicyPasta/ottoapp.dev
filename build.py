#!/usr/bin/env python3
"""Build index.html from apps.json, showing only store links that are live right now.

    python3 build.py          # writes index.html, prints what changed
    python3 build.py --check  # exit 1 if index.html would change

A store that can't be reached aborts the build (exit 2) instead of hiding links.
"""
import html
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0 (ottoapp-builder)"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def ios_live(app_id):
    status, body = get(f"https://itunes.apple.com/lookup?id={app_id}&country=us")
    if status != 200:
        raise RuntimeError(f"App Store lookup {app_id}: HTTP {status}")
    return json.loads(body)["resultCount"] > 0


def android_live(package):
    status, _ = get(f"https://play.google.com/store/apps/details?id={package}&hl=en_US")
    if status == 200:
        return True
    if status == 404:
        return False
    raise RuntimeError(f"Play {package}: HTTP {status}")


def card(app, ios, android):
    e = html.escape
    links = []
    if ios:
        links.append(
            f'<a class="btn" href="https://apps.apple.com/app/id{app["ios"]}?pt=126820905&amp;ct=web-ottoapp&amp;mt=8">App Store</a>'
        )
    if android:
        links.append(
            f'<a class="btn" href="https://play.google.com/store/apps/details?id={app["android"]}">Google Play</a>'
        )
    if app.get("web"):
        links.append(f'<a class="btn ghost" href="{e(app["web"])}">Website</a>')
    rate = ""
    if ios or android:
        parts = []
        if ios:
            parts.append(
                f'<a href="https://apps.apple.com/app/id{app["ios"]}?pt=126820905&amp;ct=web-ottoapp-review&amp;mt=8&amp;action=write-review">Rate on iPhone</a>'
            )
        if android:
            parts.append(
                f'<a href="https://play.google.com/store/apps/details?id={app["android"]}&amp;showAllReviews=true">Rate on Android</a>'
            )
        rate = f'\n        <p class="rate">{" · ".join(parts)}</p>'
    soon = "" if (ios or android) else ' <span class="soon">Coming soon</span>'
    name_html = (
        f'<a class="app-name" href="{e(app["web"])}">{e(app["name"])}</a>'
        if app.get("web")
        else e(app["name"])
    )
    icon_html = f'<img src="{e(app["icon"])}" alt="" width="64" height="64" loading="lazy">'
    if app.get("web"):
        icon_html = f'<a class="app-icon-link" href="{e(app["web"])}" aria-label="{e(app["name"])}">{icon_html}</a>'
    return f"""    <li class="app">
      {icon_html}
      <div class="app-body">
        <h2>{name_html}{soon}</h2>
        <p class="blurb">{e(app['blurb'])}</p>
        <p class="links">{' '.join(links)}</p>{rate}
      </div>
    </li>"""


def build():
    apps = json.loads((ROOT / "apps.json").read_text())
    rows = []
    for app in apps:
        ios = bool(app.get("ios")) and ios_live(app["ios"])
        android = bool(app.get("android")) and android_live(app["android"])
        if app.get("hold"):
            print(f"{app['name']}: held ({app['hold']})")
            ios = android = False
        rows.append((not (ios or android), app, ios, android))
    rows.sort(key=lambda r: r[0])  # live apps first, apps.json order within each group
    live = [card(a, i, d) for is_soon, a, i, d in rows if not is_soon]
    soon = [card(a, i, d) for is_soon, a, i, d in rows if is_soon]
    sections = []
    if live:
        sections.append(
            '  <section class="group-block" aria-labelledby="live-heading">\n'
            '    <p class="group-label" id="live-heading">On the stores</p>\n'
            '    <ul class="apps">\n' + "\n".join(live) + "\n    </ul>\n"
            "  </section>"
        )
    if soon:
        sections.append(
            '  <section class="group-block upcoming" aria-labelledby="soon-heading">\n'
            '    <p class="group-label" id="soon-heading">Coming soon</p>\n'
            '    <ul class="apps">\n' + "\n".join(soon) + "\n    </ul>\n"
            "  </section>"
        )
    template = (ROOT / "template.html").read_text()
    return template.replace("<!--APPS-->", "\n\n".join(sections)), [
        f"{a['name']}: ios={'live' if i else 'no'} android={'live' if d else 'no'}"
        for _, a, i, d in rows
    ]


def main():
    try:
        page, summary = build()
    except Exception as exc:
        print(f"build failed, index.html left alone: {exc}", file=sys.stderr)
        sys.exit(2)
    out = ROOT / "index.html"
    old = out.read_text() if out.exists() else ""
    print("\n".join(summary))
    if page == old:
        print("index.html unchanged")
        return
    if "--check" in sys.argv:
        print("index.html out of date")
        sys.exit(1)
    out.write_text(page)
    print("index.html updated")


if __name__ == "__main__":
    main()
