# ottoapp.dev

Homepage for Otto apps (`https://ottoapp.dev/`).

Run `python3 build.py` to refresh `index.html` from `apps.json` (checks the App Store and Google Play so only live store links are shown). `python3 -m unittest test_build` tests the holds below with the stores stubbed (no network).

The review watcher (`Projects/scripts/app-review-watch.py`, every 15 minutes) runs it when an app goes on sale or a new version does, until the committed page links the app (up to 3 days), and commits and pushes `index.html`.

To keep an app's store links off, in its `apps.json` entry:

- `"hold": "<why>"`: no App Store or Google Play link, whatever the stores say, until someone removes the line.
- `"hold_below": "1.0.1"`: no links while the US App Store's version is below 1.0.1 (or missing, or not plain numbers and dots; compared part by part, so 1.0.10 is above 1.0.9). The first build after it's 1.0.1 or later shows them, nobody has to edit anything. Prefetch has this one: 1.0.0 can blank a downloaded thread, so it stays under Coming soon until 1.0.1 is out (#104).
