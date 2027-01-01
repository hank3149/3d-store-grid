# store-grid/ — 6-card 3D store block (mirror folder)

This folder keeps the six-button 3D store block in its own place inside the repository.

- Live URL: <https://hank3149.github.io/3d-store-grid/store-grid/>
- Same grid as the root page: <https://hank3149.github.io/3d-store-grid/>

## What is canonical

The **repository root stays the single source of truth** because the live page
`https://thepassionz.com/3D-ART` embeds the root URL in an iframe:

```html
<iframe class="store-grid-frame" src="https://hank3149.github.io/3d-store-grid/" title="3D Asset Stores" loading="lazy"></iframe>
```

| Path | Role |
| --- | --- |
| `../index.html` | canonical markup (root) |
| `../style.css` | canonical stylesheet (root) |
| `../order.json` | canonical order file, refreshed hourly by `../.github/workflows/update-order.yml` |
| `../scripts/` | hourly sorter + tests (root) |
| `index.html` | mirror markup: identical card grid; loads `../style.css` and reads `../order.json`, so it always follows the root without a second copy to maintain |

Do not change the root paths or `.github/workflows/update-order.yml`; the hourly
workflow commits only `order.json` at the repository root.
