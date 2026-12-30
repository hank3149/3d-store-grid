#!/usr/bin/env python3
"""Refresh order.json for the 3D Store Grid.

Reads the six public store pages (plain HTTP + RSS/Atom; no accounts, no API
keys, no model calls) and records the newest upload/update time found for each
store. The store with the newest time is placed first (top-left of the grid).

Per-store signals
-----------------
itch.io   game pages: "Updated <abbr title='... UTC'>" (falls back to "Published")
3DExport  profile (sorted "Latest") -> first item page: "Date: YYYY-MM-DD"
GitHub    public Atom timeline feed: newest <entry> timestamp
Gumroad   no public timestamps -> list-change detection (fingerprint)
Ko-fi     no public timestamps -> list-change detection (fingerprint)
Unity     publisher page: no public assets -> list-change detection (fingerprint)

List-change stores can carry a verified seed (signal="verified-seed") in
order.json: its latest_at is kept while the public listing fingerprint stays
the same, and is replaced by the detection time once the listing changes.

A store whose check fails keeps its previous timestamp/order and gets
status="error". A store without a timestamp keeps its previous relative
position after the timed stores.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
ORDER_PATH = ROOT / "order.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
TIMEOUT = 30
RETRIES = 2

# Display order used when nothing is known yet (same as the original block).
STORES = [
    {"id": "itch", "name": "itch.io", "url": "https://hank3149.itch.io"},
    {"id": "gumroad", "name": "Gumroad", "url": "https://hankthrive3.gumroad.com"},
    {"id": "kofi", "name": "Ko-fi Shop", "url": "https://ko-fi.com/hankilchoi/shop"},
    {"id": "3dexport", "name": "3DExport", "url": "https://3dexport.com/hank3149"},
    {"id": "unity", "name": "Unity Asset Store", "url": "https://assetstore.unity.com/publishers/170614"},
    {"id": "github", "name": "GitHub", "url": "https://github.com/hank3149"},
]

PRECISION = {"second": 0, "minute": 1, "check-time": 2, "date": 3}


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #
def http_get(url: str, headers: dict | None = None) -> str:
    hdrs = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if headers:
        hdrs.update(headers)
    last_err: Exception | None = None
    for attempt in range(RETRIES):
        try:
            req = Request(url, headers=hdrs)
            with urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except (HTTPError, URLError, TimeoutError, OSError) as err:  # noqa: PERF203
            last_err = err
            if attempt + 1 < RETRIES:
                time.sleep(1.5)
    raise RuntimeError(f"GET {url} failed: {last_err}")


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fingerprint(obj) -> str:
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def clean_title(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:200]


# --------------------------------------------------------------------------- #
# Per-store checks. Each returns a partial store dict; the caller merges it
# with the previous entry.
# --------------------------------------------------------------------------- #
ITCH_MONTHS = "%d %B %Y @ %H:%M UTC"


def _itch_game_time(args: tuple[str, str]) -> tuple[str, datetime | None, str]:
    slug_url, game_url = args
    try:
        page = http_get(game_url)
    except Exception as err:  # noqa: BLE001
        return game_url, None, f"error: {err}"
    upd = re.search(r'update_timestamp">Updated\s*<abbr title="([^"]+)"', page)
    if not upd:
        upd = re.search(r"Updated\s*<abbr title=\"([^\"]+)\"", page)
    pub = re.search(r"<td>Published</td>\s*<td>\s*<abbr title=\"([^\"]+)\"", page)
    title_m = re.search(r"<title>(.*?)\s+by\s+", page, re.S)
    title = clean_title(title_m.group(1)) if title_m else ""
    best: datetime | None = None
    for m in (upd, pub):
        if not m:
            continue
        try:
            dt = datetime.strptime(m.group(1).strip(), ITCH_MONTHS).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if best is None or dt > best:
            best = dt
    return title or game_url, best, ""


def check_itch(prev: dict) -> dict:
    base = "https://hank3149.itch.io"
    page = http_get(base)
    urls: list[str] = []
    for m in re.finditer(r'<a href="(https://[^"]+)"[^>]*class="thumb_link game_link"', page):
        u = m.group(1)
        if u not in urls and u.startswith(base + "/"):
            urls.append(u)
    if not urls:
        for m in re.finditer(r'href="(https://hank3149\.itch\.io/[^"?#]+)"', page):
            u = m.group(1).rstrip("/")
            if u != base and u not in urls:
                urls.append(u)
    if not urls:
        raise RuntimeError("no game links found on itch profile page")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_itch_game_time, [(base, u) for u in urls]))
    best_dt: datetime | None = None
    best_title = ""
    failures = 0
    for title, dt, err in results:
        if err:
            failures += 1
            continue
        if dt and (best_dt is None or dt > best_dt):
            best_dt, best_title = dt, title
    if best_dt is None:
        raise RuntimeError(f"could not parse any itch timestamps ({failures} page errors)")
    note = f"{len(urls)} public items scanned"
    if failures:
        note += f", {failures} page(s) failed"
    return {
        "latest_at": iso(best_dt),
        "precision": "minute",
        "latest_title": best_title,
        "status": "ok",
        "signal": "item-timestamp",
        "note": note,
        "fingerprint": fingerprint([[t, iso(d) if d else None] for t, d, err in results if not err][:60]),
    }


def _change_detection(prev: dict, fp: str, now: datetime, latest_title: str, note: str) -> dict:
    """Time is unknown for this store: detect a change of its public listing.

    - listing changed (fingerprint differs): record the check time of the change
    - listing unchanged with a stored latest_at (verified seed or earlier
      detection time): keep that timestamp, precision, signal and note
    - otherwise: no known time (restricted)
    """
    prev_fp = prev.get("fingerprint")
    prev_signal = prev.get("signal") or "list-change"
    seeded = prev_signal == "verified-seed"
    if prev_fp and prev_fp != fp:
        return {
            "latest_at": iso(now),
            "precision": "check-time",
            "latest_title": latest_title,
            "status": "changed",
            "signal": "list-change",
            "note": note,
            "fingerprint": fp,
        }
    if prev_fp == fp and prev.get("latest_at"):
        # listing unchanged: keep the verified seed / the change-detection time
        return {
            "latest_at": prev["latest_at"],
            "precision": prev.get("precision") or "check-time",
            "latest_title": prev.get("latest_title") or latest_title,
            "status": prev.get("status") or "changed",
            "signal": prev_signal,
            "note": prev.get("note") if seeded and prev.get("note") else note,
            "fingerprint": fp,
        }
    return {
        "latest_at": None,
        "precision": None,
        "latest_title": latest_title,
        "status": "restricted",
        "signal": "list-change",
        "note": note,
        "fingerprint": fp,
    }


def check_gumroad(prev: dict, now: datetime) -> dict:
    page = http_get("https://hankthrive3.gumroad.com")
    m = re.search(r'data-page="([^"]+)"', page)
    if not m:
        raise RuntimeError("gumroad profile page has no data-page payload")
    data = json.loads(html.unescape(m.group(1)))
    sections = data.get("props", {}).get("sections", [])
    products: list[dict] = []
    total = 0
    for sec in sections:
        sr = sec.get("search_results") or {}
        total = total or sr.get("total") or 0
        products.extend(sr.get("products") or [])
    if not products:
        raise RuntimeError("gumroad profile listed no products")
    fp = fingerprint({"total": total, "items": [[p.get("permalink"), p.get("name")] for p in products]})
    title = clean_title(products[0].get("name", ""))
    note = f"public profile exposes no timestamps; tracking {len(products)} listed of {total} products"
    return _change_detection(prev, fp, now, title, note)


def check_kofi(prev: dict, now: datetime) -> dict:
    shop = http_get("https://ko-fi.com/hankilchoi/shop")
    pm = re.search(r"pageId:\s*'([A-Z0-9]+)'", shop)
    page_id = pm.group(1) if pm else "C1T62D3H40"
    url = f"https://ko-fi.com/shop/{page_id}/items/0/50?productType=0"
    raw = http_get(url, headers={"Accept": "application/json", "Referer": "https://ko-fi.com/hankilchoi/shop"})
    items = json.loads(raw)
    if not isinstance(items, list) or not items:
        raise RuntimeError("ko-fi shop items response was empty")
    fp = fingerprint({"items": sorted([str(i.get("ID")), str(i.get("Alias")), i.get("Name")] for i in items)})
    title = clean_title(items[0].get("Name", ""))
    note = f"public shop API exposes no timestamps; tracking {len(items)} items"
    return _change_detection(prev, fp, now, title, note)


def check_3dexport(prev: dict) -> dict:
    page = http_get("https://3dexport.com/hank3149")
    m = re.search(r'data-id="(\d+)"\s+data-name="([^"]+)"', page)
    if not m:
        raise RuntimeError("no items found on 3dexport profile page")
    item_id = m.group(1)
    item_name = clean_title(m.group(2))
    link_m = re.search(r'href="(https://3dexport\.com/3d-model-[^"]+)"', page)
    if not link_m:
        raise RuntimeError("first 3dexport item has no page link")
    item_page = http_get(link_m.group(1))
    d_m = re.search(r"<strong>Date:</strong>\s*<span[^>]*>\s*(\d{4}-\d{2}-\d{2})", item_page)
    if not d_m:
        raise RuntimeError("3dexport item page has no Date field")
    day = datetime.strptime(d_m.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc, hour=12)
    return {
        "latest_at": iso(day),
        "precision": "date",
        "latest_title": item_name,
        "status": "ok",
        "signal": "item-timestamp",
        "note": f"date only (item {item_id}); profile sorted Latest, noon UTC used for ordering",
        "fingerprint": fingerprint([item_id, item_name]),
    }


def check_unity(prev: dict, now: datetime) -> dict:
    page = http_get("https://assetstore.unity.com/publishers/170614")
    if "No Assets Available" in page or "has not uploaded any assets" in page:
        return _change_detection(
            prev,
            "no-public-assets",
            now,
            "",
            "publisher page currently lists no public assets",
        )
    links = sorted(set(re.findall(r'href="(/packages/[^"]+)"', page)))
    fp = fingerprint({"packages": links})
    return _change_detection(prev, fp, now, "", f"publisher listing tracked ({len(links)} package links on page)")


def check_github(prev: dict) -> dict:
    feed = http_get("https://github.com/hank3149.atom")
    entries = re.findall(r"<entry>(.*?)</entry>", feed, re.S)
    best: datetime | None = None
    best_title = ""
    for chunk in entries:
        t_m = re.search(r"<updated>([^<]+)</updated>", chunk) or re.search(r"<published>([^<]+)</published>", chunk)
        if not t_m:
            continue
        raw = t_m.group(1).strip()
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%dT%H:%M:%SZ"):
            try:
                dt = datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
                break
            except ValueError:
                continue
        if dt is None:
            continue
        if best is None or dt > best:
            best = dt
            t_m2 = re.search(r"<title[^>]*>(.*?)</title>", chunk, re.S)
            best_title = clean_title(t_m2.group(1)) if t_m2 else ""
    if best is None:
        fm = re.search(r"<updated>([^<]+)</updated>", feed)
        if fm:
            best = datetime.strptime(fm.group(1).strip(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if best is None:
        raise RuntimeError("github atom feed had no usable timestamps")
    return {
        "latest_at": iso(best),
        "precision": "second",
        "latest_title": best_title,
        "status": "ok",
        "signal": "atom-feed",
        "note": f"newest of {len(entries)} public timeline entries",
        "fingerprint": fingerprint([best_title, iso(best)]),
    }


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def load_previous() -> dict:
    try:
        return json.loads(ORDER_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def build_store(meta: dict, prev: dict, now: datetime) -> dict:
    sid = meta["id"]
    base = {
        "id": sid,
        "name": meta["name"],
        "url": meta["url"],
        "latest_at": prev.get("latest_at"),
        "precision": prev.get("precision"),
        "latest_title": prev.get("latest_title") or "",
        "status": "error",
        "signal": prev.get("signal") or "",
        "note": "",
        "fingerprint": prev.get("fingerprint") or "",
    }
    try:
        if sid == "itch":
            fresh = check_itch(prev)
        elif sid == "gumroad":
            fresh = check_gumroad(prev, now)
        elif sid == "kofi":
            fresh = check_kofi(prev, now)
        elif sid == "3dexport":
            fresh = check_3dexport(prev)
        elif sid == "unity":
            fresh = check_unity(prev, now)
        elif sid == "github":
            fresh = check_github(prev)
        else:  # pragma: no cover
            raise RuntimeError(f"unknown store id {sid}")
        base.update(fresh)
    except Exception as err:  # noqa: BLE001
        base["status"] = "error"
        base["note"] = str(err)[:300]
        # keep previous latest_at / title / fingerprint / signal unchanged
    return base


def sort_stores(stores: list[dict], prev_order: list[str]) -> list[dict]:
    """Newest latest_at first (timed stores), then untimed stores in previous order."""
    rank = {sid: i for i, sid in enumerate(prev_order)}
    for i, s in enumerate(stores):
        rank.setdefault(s["id"], len(prev_order) + i)

    def sort_key(s: dict):
        dt = parse_iso(s.get("latest_at") or "")
        if dt is not None:
            return (0, -dt.timestamp(), rank[s["id"]])
        return (1, 0, rank[s["id"]])

    return sorted(stores, key=sort_key)


def main() -> int:
    now = datetime.now(timezone.utc)
    prev_doc = load_previous()
    prev_stores = {s.get("id"): s for s in prev_doc.get("stores", []) if isinstance(s, dict)}

    stores = []
    for meta in STORES:
        prev = prev_stores.get(meta["id"], {})
        store = build_store(meta, prev, now)
        # drop empty fingerprint for readability
        if not store.get("fingerprint"):
            store.pop("fingerprint", None)
        stores.append(store)

    prev_order = prev_doc.get("order") or [s["id"] for s in STORES]
    stores = sort_stores(stores, prev_order)
    order = [s["id"] for s in stores]

    payload = {
        "schema": 1,
        "sort": "latest_desc",
        "order": order,
        "stores": stores,
    }
    # Only rewrite (and thereby trigger a commit) when meaningful data changed.
    prev_payload = {k: prev_doc.get(k) for k in ("schema", "sort", "order", "stores")} if prev_doc else None
    if prev_payload == payload:
        print("order.json unchanged")
        print("order:", " > ".join(order))
        return 0

    doc = {"schema": 1, "sort": "latest_desc", "generated_at": iso(now)}
    doc.update(payload)
    ORDER_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("order.json updated")
    print("order:", " > ".join(order))
    for s in stores:
        print(f"  - {s['id']:9s} {s['status']:10s} {s.get('latest_at') or '-':22s} {s.get('latest_title','')[:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
