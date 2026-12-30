#!/usr/bin/env python3
"""Unit tests for scripts/update_order.py (standard library only).

Run:  python3 scripts/test_update_order.py -v
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_order as uo  # noqa: E402

NOW = datetime(2026, 12, 30, 4, 20, 0, tzinfo=timezone.utc)
SEED_TIME = "2026-12-29T11:33:00Z"
SEED_NOTE = (
    "verified publish time of Korean Gimbap Variations Pack v2.0.0 "
    "(2026-12-29 20:33 KST); public profile exposes no timestamps; "
    "tracking 9 listed of 54 products"
)


def seeded_gumroad_prev() -> dict:
    return {
        "id": "gumroad",
        "name": "Gumroad",
        "url": "https://hankthrive3.gumroad.com",
        "latest_at": SEED_TIME,
        "precision": "minute",
        "latest_title": "Korean Gimbap Variations Pack v2.0.0",
        "status": "ok",
        "signal": "verified-seed",
        "note": SEED_NOTE,
        "fingerprint": "fp-same",
    }


def current_stores() -> list[dict]:
    """Store list matching order.json after the Gumroad seed was added."""
    return [
        {"id": "itch", "latest_at": "2026-12-27T10:13:00Z"},
        {"id": "github", "latest_at": "2026-12-27T05:22:32Z"},
        {"id": "3dexport", "latest_at": "2026-12-23T12:00:00Z"},
        {"id": "gumroad", "latest_at": SEED_TIME},
        {"id": "kofi", "latest_at": None},
        {"id": "unity", "latest_at": None},
    ]


PREV_ORDER = ["itch", "github", "3dexport", "gumroad", "kofi", "unity"]
CURRENT_ORDER = ["gumroad", "itch", "github", "3dexport", "kofi", "unity"]


class ChangeDetectionTest(unittest.TestCase):
    def test_verified_seed_is_kept_when_listing_unchanged(self):
        fresh = uo._change_detection(
            seeded_gumroad_prev(), "fp-same", NOW, "Fresh title from page", "generic note"
        )
        self.assertEqual(fresh["latest_at"], SEED_TIME)
        self.assertEqual(fresh["precision"], "minute")
        self.assertEqual(fresh["signal"], "verified-seed")
        self.assertEqual(fresh["status"], "ok")
        self.assertEqual(fresh["note"], SEED_NOTE)
        self.assertEqual(fresh["latest_title"], "Korean Gimbap Variations Pack v2.0.0")
        self.assertEqual(fresh["fingerprint"], "fp-same")

    def test_seed_is_replaced_by_detection_time_when_listing_changes(self):
        fresh = uo._change_detection(
            seeded_gumroad_prev(), "fp-new", NOW, "New Gumroad product", "generic note"
        )
        self.assertEqual(fresh["latest_at"], "2026-12-30T04:20:00Z")
        self.assertEqual(fresh["precision"], "check-time")
        self.assertEqual(fresh["signal"], "list-change")
        self.assertEqual(fresh["status"], "changed")
        self.assertEqual(fresh["latest_title"], "New Gumroad product")
        self.assertEqual(fresh["fingerprint"], "fp-new")

    def test_detected_change_time_is_kept_when_listing_unchanged(self):
        prev = {
            "latest_at": "2026-12-30T01:00:00Z",
            "precision": "check-time",
            "latest_title": "X",
            "status": "changed",
            "signal": "list-change",
            "note": "old note",
            "fingerprint": "fp-same",
        }
        fresh = uo._change_detection(prev, "fp-same", NOW, "X", "new note")
        self.assertEqual(fresh["latest_at"], "2026-12-30T01:00:00Z")
        self.assertEqual(fresh["signal"], "list-change")
        self.assertEqual(fresh["note"], "new note")

    def test_no_previous_timestamp_stays_restricted(self):
        fresh = uo._change_detection({}, "fp-1", NOW, "Title", "note")
        self.assertIsNone(fresh["latest_at"])
        self.assertEqual(fresh["status"], "restricted")
        self.assertEqual(fresh["signal"], "list-change")


class SortOrderTest(unittest.TestCase):
    def test_gumroad_seed_is_first_with_current_data(self):
        order = [s["id"] for s in uo.sort_stores(current_stores(), PREV_ORDER)]
        self.assertEqual(order, CURRENT_ORDER)

    def test_any_store_newer_than_gumroad_moves_to_first(self):
        # Each of the other five stores, if it gets an update newer than the
        # Gumroad seed, must take slot 1 and push the rest down in order.
        expected_rest = {sid: [x for x in CURRENT_ORDER if x != sid] for sid in CURRENT_ORDER}
        newer = "2026-12-30T09:00:00Z"
        for sid in ["itch", "github", "3dexport", "kofi", "unity"]:
            with self.subTest(store=sid):
                stores = current_stores()
                for s in stores:
                    if s["id"] == sid:
                        s["latest_at"] = newer
                order = [s["id"] for s in uo.sort_stores(stores, CURRENT_ORDER)]
                self.assertEqual(order[0], sid)
                self.assertEqual(order, [sid] + expected_rest[sid])

    def test_untimed_stores_keep_previous_relative_order(self):
        stores = current_stores()
        stores[4]["latest_at"] = None  # kofi
        stores[5]["latest_at"] = None  # unity
        order = [s["id"] for s in uo.sort_stores(stores, ["unity", "kofi", "gumroad", "itch", "github", "3dexport"])]
        self.assertEqual(order, ["gumroad", "itch", "github", "3dexport", "unity", "kofi"])

    def test_tied_timestamps_follow_previous_order(self):
        stores = [
            {"id": "itch", "latest_at": "2026-12-30T09:00:00Z"},
            {"id": "github", "latest_at": "2026-12-30T09:00:00Z"},
            {"id": "gumroad", "latest_at": "2026-12-29T11:33:00Z"},
        ]
        order = [s["id"] for s in uo.sort_stores(stores, ["github", "itch", "gumroad"])]
        self.assertEqual(order, ["github", "itch", "gumroad"])


class PipelineTest(unittest.TestCase):
    """main() end-to-end with the network checks replaced by fixtures."""

    def _run_main(self, fixtures: dict, prev_doc: dict, now: datetime) -> dict:
        original = {
            "ORDER_PATH": uo.ORDER_PATH,
            "check_itch": uo.check_itch,
            "check_gumroad": uo.check_gumroad,
            "check_kofi": uo.check_kofi,
            "check_3dexport": uo.check_3dexport,
            "check_unity": uo.check_unity,
            "check_github": uo.check_github,
            "datetime": uo.datetime,
        }

        class FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return now

        def fake(sid):
            def _check(prev, *args, **kwargs):
                return dict(fixtures[sid])
            return _check

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "order.json"
            path.write_text(json.dumps(prev_doc), encoding="utf-8")
            try:
                uo.ORDER_PATH = path
                uo.datetime = FrozenDatetime
                uo.check_itch = fake("itch")
                uo.check_gumroad = lambda prev, now_: uo._change_detection(
                    prev, fixtures["gumroad"]["fingerprint"], now_,
                    fixtures["gumroad"]["latest_title"], fixtures["gumroad"]["note"],
                )
                uo.check_kofi = lambda prev, now_: uo._change_detection(
                    prev, fixtures["kofi"]["fingerprint"], now_,
                    fixtures["kofi"]["latest_title"], fixtures["kofi"]["note"],
                )
                uo.check_3dexport = fake("3dexport")
                uo.check_unity = fake("unity")
                uo.check_github = fake("github")
                uo.main()
                return json.loads(path.read_text(encoding="utf-8"))
            finally:
                for k, v in original.items():
                    setattr(uo, k, v)

    def _prev_doc(self, order: list[str]) -> dict:
        stores = []
        for s in current_stores():
            sid = s["id"]
            entry = {
                "id": sid,
                "name": sid,
                "url": "",
                "latest_at": s["latest_at"],
                "precision": "minute" if s["latest_at"] else None,
                "latest_title": "",
                "status": "ok" if s["latest_at"] else "restricted",
                "signal": "verified-seed" if sid == "gumroad" else "list-change",
                "note": SEED_NOTE if sid == "gumroad" else "note",
                "fingerprint": f"fp-{sid}",
            }
            stores.append(entry)
        return {"schema": 1, "sort": "latest_desc", "order": order, "stores": stores}

    def _base_fixtures(self) -> dict:
        return {
            "itch": {"latest_at": "2026-12-27T10:13:00Z", "precision": "minute",
                     "latest_title": "itch newest", "status": "ok",
                     "signal": "item-timestamp", "note": "20 public items scanned",
                     "fingerprint": "fp-itch"},
            "github": {"latest_at": "2026-12-27T05:22:32Z", "precision": "second",
                       "latest_title": "gh push", "status": "ok",
                       "signal": "atom-feed", "note": "newest of 30 public timeline entries",
                       "fingerprint": "fp-github"},
            "3dexport": {"latest_at": "2026-12-23T12:00:00Z", "precision": "date",
                         "latest_title": "3dexport item", "status": "ok",
                         "signal": "item-timestamp", "note": "date only",
                         "fingerprint": "fp-3dexport"},
            "gumroad": {"fingerprint": "fp-gumroad", "latest_title": "Korean Gimbap Variations Pack v2.0.0",
                        "note": "public profile exposes no timestamps; tracking 9 listed of 54 products"},
            "kofi": {"fingerprint": "fp-kofi", "latest_title": "TWIN LAB 01",
                     "note": "public shop API exposes no timestamps; tracking 6 items"},
            "unity": {"latest_at": None, "precision": None, "latest_title": "",
                      "status": "restricted", "signal": "list-change",
                      "fingerprint": "fp-unity",
                      "note": "publisher page currently lists no public assets"},
        }

    def test_rerun_keeps_gumroad_seed_first(self):
        doc = self._run_main(self._base_fixtures(), self._prev_doc(CURRENT_ORDER), NOW)
        self.assertEqual(doc["order"], CURRENT_ORDER)
        gumroad = next(s for s in doc["stores"] if s["id"] == "gumroad")
        self.assertEqual(gumroad["latest_at"], SEED_TIME)
        self.assertEqual(gumroad["signal"], "verified-seed")
        self.assertEqual(gumroad["note"], SEED_NOTE)

    def test_itch_update_moves_itch_to_first_and_shifts_rest(self):
        fixtures = self._base_fixtures()
        fixtures["itch"]["latest_at"] = "2026-12-30T03:50:00Z"
        fixtures["itch"]["latest_title"] = "New itch pack"
        doc = self._run_main(fixtures, self._prev_doc(CURRENT_ORDER), NOW)
        self.assertEqual(doc["order"], ["itch", "gumroad", "github", "3dexport", "kofi", "unity"])

    def test_kofi_listing_change_moves_kofi_to_first(self):
        fixtures = self._base_fixtures()
        fixtures["kofi"]["fingerprint"] = "fp-kofi-changed"
        fixtures["kofi"]["latest_title"] = "New Ko-fi item"
        doc = self._run_main(fixtures, self._prev_doc(CURRENT_ORDER), NOW)
        self.assertEqual(doc["order"], ["kofi", "gumroad", "itch", "github", "3dexport", "unity"])
        kofi = next(s for s in doc["stores"] if s["id"] == "kofi")
        self.assertEqual(kofi["latest_at"], "2026-12-30T04:20:00Z")
        self.assertEqual(kofi["signal"], "list-change")

    def test_gumroad_listing_change_moves_gumroad_detection_time(self):
        fixtures = self._base_fixtures()
        fixtures["gumroad"]["fingerprint"] = "fp-gumroad-changed"
        fixtures["gumroad"]["latest_title"] = "New Gumroad product"
        doc = self._run_main(fixtures, self._prev_doc(CURRENT_ORDER), NOW)
        # detection time (04:20Z) is newer than every other store -> still first
        self.assertEqual(doc["order"][0], "gumroad")
        gumroad = next(s for s in doc["stores"] if s["id"] == "gumroad")
        self.assertEqual(gumroad["latest_at"], "2026-12-30T04:20:00Z")
        self.assertEqual(gumroad["signal"], "list-change")
        self.assertEqual(gumroad["status"], "changed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
