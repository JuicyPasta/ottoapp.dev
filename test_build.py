"""Tests for build.py's holds: python3 -m unittest test_build (from this folder).

The store lookups are stubbed (build.get): nothing here touches the network.
- "hold_below": "1.0.1" keeps an app's store links off while the US App Store lookup's version is below it (or
  missing, or not dotted numbers), and shows them once it is at or above it. Prefetch has it (#104).
- "hold": "<why>" keeps them off whatever the store says, as before.
"""
import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build

HERE = Path(__file__).resolve().parent
PREFETCH = "6838157855"
CT = "web-ottoapp"
NO_VERSION = object()   # on sale, but the lookup gives no version field
NOT_ON_SALE = object()  # the lookup has no result


def stub(versions, default="9.9", play=()):
    """A stand-in for build.get. The iTunes lookup answers each App Store id from versions (default for the rest),
    Play answers 200 for the packages in play and 404 for the others; any other URL fails the test."""
    def get(url):
        m = re.match(r"https://itunes\.apple\.com/lookup\?id=(\d+)&country=us$", url)
        if m:
            v = versions.get(m.group(1), default)
            if v is NOT_ON_SALE:
                return 200, json.dumps({"resultCount": 0, "results": []}).encode()
            hit = {"trackId": int(m.group(1))}
            if v is not NO_VERSION:
                hit["version"] = v
            return 200, json.dumps({"resultCount": 1, "results": [hit]}).encode()
        m = re.match(r"https://play\.google\.com/store/apps/details\?id=([\w.]+)&hl=en_US$", url)
        if m:
            return (200 if m.group(1) in play else 404), b""
        raise AssertionError("unexpected URL: " + url)
    return get


def run_build(get, root=None):
    """build.build() with the stubbed lookups (and another folder for apps.json and template.html): the page, and what
    `python3 build.py` would print (the held lines, then the summary)."""
    out = io.StringIO()
    with mock.patch.object(build, "get", get), mock.patch.object(build, "ROOT", root or build.ROOT), \
            contextlib.redirect_stdout(out):
        page, summary = build.build()
    return page, out.getvalue() + "\n".join(summary)


def card(page, name):
    """The app's <li class="app"> card in the page."""
    cards = [c for c in page.split('<li class="app">')[1:] if re.search(r"<h2>(<a class=\"app-name\" href=\"[^\"]*\">)?%s\b" % re.escape(name), c)]
    assert len(cards) == 1, "%d cards for %s" % (len(cards), name)
    return cards[0].split("</li>")[0]


class AtLeast(unittest.TestCase):
    def test_dotted_versions_part_by_part_as_numbers(self):
        for v, minimum in [("1.0.1", "1.0.1"), ("1.0.2", "1.0.1"), ("1.0.10", "1.0.9"), ("1.1", "1.0.1"),
                           ("1.0", "1.0.0"), ("1.0.0", "1.0"), ("2", "1.9.9"), (" 1.0.1 ", "1.0.1")]:
            self.assertTrue(build.at_least(v, minimum), "%s >= %s" % (v, minimum))
        for v, minimum in [("1.0.0", "1.0.1"), ("1.0.9", "1.0.10"), ("1.0.1", "1.1"), (None, "1.0.1"),
                           ("", "1.0.1"), ("1.0.1b", "1.0.1"), ("v1.0.1", "1.0.1"), ("1..1", "1.0.1"),
                           (101, "1.0.1"), ("1.0.1", "one")]:
            self.assertFalse(build.at_least(v, minimum), "%r vs %r" % (v, minimum))


class HoldBelow(unittest.TestCase):
    def test_prefetch_entry(self):
        apps = {a["name"]: a for a in json.loads((HERE / "apps.json").read_text())}
        self.assertEqual(apps["Prefetch"].get("hold_below"), "1.0.1")
        self.assertNotIn("hold", apps["Prefetch"])
        self.assertTrue(build.version_parts(apps["Prefetch"]["hold_below"]))

    def test_below_held(self):
        """Below 1.0.1, no version, an unreadable one or not on sale: no store link, not even Play's; Coming soon."""
        for v in ["1.0.0", "0.9", NO_VERSION, "", "1.0.1b", NOT_ON_SALE]:
            page, out = run_build(stub({PREFETCH: v}, play=("com.jacksondarrow.prefetch",)))
            c = card(page, "Prefetch")
            self.assertNotIn("apps.apple.com", c, repr(v))
            self.assertNotIn("play.google.com", c, repr(v))
            self.assertIn('<span class="soon">Coming soon</span>', c, repr(v))
            self.assertRegex(out, r"Prefetch: held \(.*below hold_below 1\.0\.1\)", repr(v))
            self.assertIn("Prefetch: ios=no android=no", out)
            self.assertNotIn(PREFETCH, page.split('id="soon-heading"')[0], "not in the live group")

    def test_at_or_above_linked(self):
        for v in ["1.0.1", "1.0.2", "1.0.10", "1.1", "2.0"]:
            page, out = run_build(stub({PREFETCH: v}))
            c = card(page, "Prefetch")
            self.assertIn('<a class="btn" href="https://apps.apple.com/app/id%s?pt=126820905&amp;ct=%s&amp;mt=8">'
                          % (PREFETCH, CT), c, v)
            self.assertIn("ct=%s-review" % CT, c, v)
            self.assertNotIn("Coming soon", c, v)
            self.assertNotIn("Prefetch: held", out, v)
            self.assertIn("Prefetch: ios=live android=no", out, v)
            self.assertIn(PREFETCH, page.split('id="soon-heading"')[0], "in the live group")
        # Play's link shows too once it is live there
        page, _ = run_build(stub({PREFETCH: "1.0.1"}, play=("com.jacksondarrow.prefetch",)))
        self.assertIn("https://play.google.com/store/apps/details?id=com.jacksondarrow.prefetch", card(page, "Prefetch"))

    def test_held_card_is_the_one_on_the_page_today(self):
        """While 1.0.0 is on sale the Prefetch card comes out byte for byte as committed in index.html."""
        page, _ = run_build(stub({PREFETCH: "1.0.0"}))
        self.assertEqual(card(page, "Prefetch"), card((HERE / "index.html").read_text(), "Prefetch"))


class Hold(unittest.TestCase):
    def test_plain_hold_still_holds_whatever_the_store_says(self):
        tmp = Path(tempfile.mkdtemp(prefix="ottoapp-build-"))
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copy(HERE / "template.html", tmp / "template.html")
        (tmp / "apps.json").write_text(json.dumps([
            {"name": "Heldapp", "blurb": "b", "icon": "i.png", "ios": "111", "android": "com.x.held",
             "hold": "until the fix ships"},
            {"name": "Freeapp", "blurb": "b", "icon": "i.png", "ios": "222"},
        ]))
        page, out = run_build(stub({"111": "5.0", "222": "1.0"}, play=("com.x.held",)), root=tmp)
        self.assertIn("Heldapp: held (until the fix ships)", out)
        self.assertNotIn("apps.apple.com", card(page, "Heldapp"))
        self.assertNotIn("play.google.com", card(page, "Heldapp"))
        self.assertIn("apps.apple.com/app/id222?", card(page, "Freeapp"))


if __name__ == "__main__":
    unittest.main()
