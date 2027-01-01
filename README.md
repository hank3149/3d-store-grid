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
| `scripts/test_update_order.py` | Unit tests for seed keeping, change detection and sort order (`python3 scripts/test_update_order.py -v`) |
| `.github/workflows/update-order.yml` | Hourly GitHub Actions run (also manual dispatch); commits only when `order.json` changes |
| `store-grid/` | Mirror folder for the six-card 3D store block; its `index.html` loads `../style.css` and reads `../order.json`, so the root stays canonical (see `store-grid/README.md`) |
| `passionznews-card/` | Separate 3D liquid-glass `PassionzNews` card page (obsidian glass, unified ice-blue 3D glass `PASSIONZ NEWS` logo cutout `passionz-news-logo.png` (separate NEWS badge removed), auto floating tilt, pointer 3D tilt, Z parallax, specular sweep); `creatorlink-embed.md` holds the iframe embed code |

## How the order is computed

| Store | Signal |
| --- | --- |
| itch.io | newest `Updated` (fallback `Published`) timestamp across the public item pages |
| 3DExport | first item of the profile sorted "Latest" → its item page `Date` (day precision) |
| GitHub | newest entry of the public Atom timeline feed |
| Gumroad | no public timestamps → listing-change detection, with a `verified-seed` timestamp |
| Ko-fi Shop | no public timestamps → listing-change detection |
| Unity Asset Store | publisher page lists no public assets → listing-change detection |

A list-change store can carry a verified seed in `order.json` (`signal: "verified-seed"`):
its `latest_at` is kept while the public listing fingerprint stays the same, and is replaced
by the detection time once the listing changes. The Gumroad seed is
`2026-12-29T11:33:00Z` (Korean Gimbap Variations Pack v2.0.0 published 20:33 KST).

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
