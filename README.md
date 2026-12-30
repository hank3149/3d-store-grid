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
| `.github/workflows/update-order.yml` | Hourly GitHub Actions run (also manual dispatch); commits only when `order.json` changes |

## How the order is computed

| Store | Signal |
| --- | --- |
| itch.io | newest `Updated` (fallback `Published`) timestamp across the public item pages |
| 3DExport | first item of the profile sorted "Latest" → its item page `Date` (day precision) |
| GitHub | newest entry of the public Atom timeline feed |
| Gumroad | no public timestamps → listing-change detection |
| Ko-fi Shop | no public timestamps → listing-change detection |
| Unity Asset Store | publisher page lists no public assets → listing-change detection |

Stores without a timestamp keep their previous relative order after the timed stores. A store
whose check fails keeps its previous timestamp and gets `status: "error"`.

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
