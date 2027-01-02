# 3D Store Grid

Responsive liquid-glass link grid for Hankil Choi's 3D asset stores. The card for the store
with the newest upload/update is placed first (top-left).

Live page: <https://hank3149.github.io/3d-store-grid/>

## Files

| Path | Purpose |
| --- | --- |
| `index.html` | 3×2 / 2×3 / 1×6 card grid; reads `order.json` and reorders the cards |
| `style.css` | Liquid glass styling (self-contained, transparent page background for iframe use) |
| `order.json` | Computed order plus per-store status, newest timestamp and item title |
| `scripts/update_order.py` | Standard-library Python script that reads the public store pages and rewrites `order.json` |
| `scripts/record_asset_push.py` | Writes `asset-push.json` from the newest commit of a `hank3149/3d-asset` clone (`python3 scripts/record_asset_push.py /path/to/3d-asset`) |
| `asset-push.json` | Newest recorded commit of `hank3149/3d-asset` — fallback timestamp source for the `github` card (the `ASSET_REPO_TOKEN` repo API is read first) |
| `scripts/test_update_order.py` | Unit tests for seed keeping, change detection and sort order (`python3 scripts/test_update_order.py -v`) |
| `.github/workflows/update-order.yml` | Hourly GitHub Actions run (also manual dispatch); commits only when `order.json` changes |
| `store-grid/` | Mirror folder for the six-card 3D store block; its `index.html` loads `../style.css` and reads `../order.json`, so the root stays canonical (see `store-grid/README.md`) |
| `passionznews-card/` | Separate 3D liquid-glass `PassionzNews` card page (obsidian glass, unified ice-blue 3D glass `PASSIONZ NEWS` logo cutout `passionz-news-logo.png` (separate NEWS badge removed), auto floating tilt, pointer 3D tilt, Z parallax, specular sweep); `creatorlink-embed.md` holds the iframe embed code |

## How the order is computed

| Store | Signal |
| --- | --- |
| itch.io | newest `Updated` (fallback `Published`) timestamp across the public item pages |
| 3DExport | first item of the profile sorted "Latest" → its item page `Date` (day precision) |
| GitHub | newest commit of `hank3149/3d-asset` only (private repository — see below) |
| Gumroad | no public timestamps → listing-change detection, with a `verified-seed` timestamp |
| Ko-fi Shop | no public timestamps → listing-change detection |
| Unity Asset Store | publisher page lists no public assets → listing-change detection |

A list-change store can carry a verified seed in `order.json` (`signal: "verified-seed"`):
its `latest_at` is kept while the public listing fingerprint stays the same, and is replaced
by the detection time once the listing changes. The Gumroad seed is
`2026-12-29T11:33:00Z` (Korean Gimbap Variations Pack v2.0.0 published 20:33 KST).

### GitHub signal: `hank3149/3d-asset` commits only

The `github` card used to follow the public timeline feed (`https://github.com/hank3149.atom`),
which also picked up pushes to this grid repository. It now tracks only commits of
`hank3149/3d-asset` (private repository) and uses the first source that answers:

| Order | Source | When it is used |
| --- | --- | --- |
| 1 | `GET https://api.github.com/repos/hank3149/3d-asset` → `pushed_at` with `ASSET_REPO_TOKEN` | repository secret `ASSET_REPO_TOKEN` is set (fine-grained token, Metadata: Read-only, `hank3149/3d-asset` only) and the Refresh step receives it via `env: ASSET_REPO_TOKEN: ${{ secrets.ASSET_REPO_TOKEN }}` — any push from anywhere moves it, no record file needed; the token is a no-op until the secret exists |
| 2 | `ASSET_PUSH_AT` / `ASSET_PUSH_TITLE` / `ASSET_PUSH_SHA` env values | only if the workflow is ever changed to pass a dispatch payload to the script |
| 3 | `asset-push.json` at the repository root (written by the pusher from the newest `3d-asset` commit) | fallback when the repo API fails or the secret is unset |
| 4 | `https://api.github.com/repos/hank3149/3d-asset/commits?per_page=1` with the same `ASSET_REPO_TOKEN` | repo API answered without a usable `pushed_at` (needs Contents: Read-only, so Metadata-only tokens get 403 and are skipped) |
| 5 | `https://github.com/hank3149/3d-asset/commits.atom` | serves public repositories only (returns 404 while the repo is private) |
| 6 | the last recorded `3d-asset` push in `order.json` | nothing newer is available; the entry stays `status: "ok"` |

A source that fails (401/403/5xx/network) is skipped and the next one is tried. When `pushed_at` is used,
the title and sha of `asset-push.json` are reused if that record was written for the same push
(committed within 15 minutes before `pushed_at`).

Signals: `repo-pushed-at`, `repo-push-record`, `repo-push-dispatch`, `repo-commits-api`, `repo-commits-atom`.

After `git push` to `3d-asset`, write the record from the clone and push this repository
(the next hourly run picks it up):

```bash
python3 scripts/record_asset_push.py /path/to/3d-asset
# asset-push.json = {"repo": "hank3149/3d-asset", "sha", "committed_at" (ISO 8601, e.g. 2027-01-02T12:42:10+09:00), "title"}
git add asset-push.json && git commit -m "asset push: <pack>" && git push
```

A recorded commit older than the one already in `order.json` never moves the timestamp backwards.
If the record file names another repository or has no usable `committed_at`, the card keeps its
previous values and gets `status: "error"` like any other failed check.

Stores without a timestamp keep their previous relative order after the timed stores. A store
whose check fails keeps its previous timestamp and gets `status: "error"`.

## Project folders

- `store-grid/` — the same six-button store grid kept in its own folder. It points at the canonical root `style.css` and `order.json`; the root and the hourly workflow are unchanged because `https://thepassionz.com/3D-ART` embeds the root URL.
- `passionznews-card/` — live at <https://hank3149.github.io/3d-store-grid/passionznews-card/>; links to <https://news.thepassionz.com>. Embed snippets for CreatorLink (`/ARTICLES` and `/BUSINESS`) are in `passionznews-card/creatorlink-embed.md`.

## Embedding

The page posts its height to the parent frame after loading and on resize:

```js
window.addEventListener('message', (e) => {
  if (e.data && e.data.type === 'store-grid:height') {
    frame.style.height = e.data.height + 'px';
  }
});
```

Send `{ type: 'store-grid:request-height' }` to the iframe to ask for the height again.
