#!/usr/bin/env python3
"""Unit tests for scripts/update_order.py (standard library only).

Run:  python3 scripts/test_update_order.py -v
"""

import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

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


GITHUB_ENV_KEYS = ("ASSET_REPO_TOKEN", "ASSET_PUSH_AT", "ASSET_PUSH_TITLE", "ASSET_PUSH_SHA")
ABSENT_RECORD = Path(tempfile.gettempdir()) / "3d-store-grid-no-asset-push.json"


@contextmanager
def github_env(record_path=None, **values):
    """Clear the GitHub env keys, point ASSET_PUSH_RECORD at an absent file by default."""
    env = {k: "" for k in GITHUB_ENV_KEYS}
    env.update(values)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.dict(os.environ, env))
        stack.enter_context(mock.patch.object(uo, "ASSET_PUSH_RECORD", record_path or ABSENT_RECORD))
        yield


def write_record(tmp_dir: str, **fields) -> Path:
    record = {
        "repo": "hank3149/3d-asset",
        "sha": "71a1e9b28fd502d431fbf3bc6c6c5cfa365f0312",
        "committed_at": "2027-01-02T12:42:10+09:00",
        "title": "Add Pack 64",
    }
    record.update(fields)
    path = Path(tmp_dir) / "asset-push.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


class GitHubSignalTest(unittest.TestCase):
    """check_github(): only hank3149/3d-asset commits (private repo -> needs a source)."""

    def test_record_file_sets_timestamp_without_any_token(self):
        def fail_get(*args, **kwargs):
            raise AssertionError("http_get must not be called when asset-push.json exists")

        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp)
            with github_env(record_path=path), mock.patch.object(uo, "http_get", fail_get):
                fresh = uo.check_github({})
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Add Pack 64")
        self.assertEqual(fresh["signal"], "repo-push-record")
        self.assertEqual(fresh["status"], "ok")
        self.assertIn("71a1e9b", fresh["note"])

    def test_record_file_shadowing_another_repo_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp, repo="hank3149/other")
            with github_env(record_path=path), mock.patch.object(uo, "http_get", lambda *a, **k: ""):
                with self.assertRaises(RuntimeError):
                    uo.check_github({})

    def test_late_older_record_keeps_newer_record(self):
        prev = {
            "latest_at": "2027-01-02T05:00:00Z", "precision": "second", "latest_title": "Newer",
            "status": "ok", "signal": "repo-push-record", "note": "n", "fingerprint": "fp",
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp, committed_at="2027-01-02T03:42:10Z", title="Older")
            with github_env(record_path=path), mock.patch.object(
                uo, "http_get", side_effect=AssertionError("no http")
            ):
                fresh = uo.check_github(prev)
        self.assertEqual(fresh["latest_at"], "2027-01-02T05:00:00Z")
        self.assertEqual(fresh["latest_title"], "Newer")

    def test_repo_pushed_at_is_read_first_when_token_is_set(self):
        calls = []

        def fake_get(url, headers=None):
            calls.append((url, headers or {}))
            return json.dumps({
                "full_name": "hank3149/3d-asset",
                "private": True,
                "pushed_at": "2027-01-02T03:42:12Z",
            })

        with github_env(ASSET_REPO_TOKEN="tok"), mock.patch.object(uo, "http_get", fake_get):
            fresh = uo.check_github({})
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "https://api.github.com/repos/hank3149/3d-asset")
        self.assertEqual(calls[0][1]["Authorization"], "Bearer tok")
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:12Z")
        self.assertEqual(fresh["signal"], "repo-pushed-at")
        self.assertEqual(fresh["status"], "ok")
        self.assertEqual(fresh["precision"], "second")

    def test_repo_pushed_at_reuses_record_title_for_the_same_push(self):
        def fake_get(url, headers=None):
            return json.dumps({"pushed_at": "2027-01-02T03:42:12Z"})

        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp)  # committed_at 03:42:10Z, two seconds before the push
            with github_env(record_path=path, ASSET_REPO_TOKEN="tok"), mock.patch.object(
                uo, "http_get", fake_get
            ):
                fresh = uo.check_github({})
        self.assertEqual(fresh["signal"], "repo-pushed-at")
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:12Z")
        self.assertEqual(fresh["latest_title"], "Add Pack 64")
        self.assertIn("71a1e9b", fresh["note"])

    def test_repo_api_401_falls_back_to_record_file(self):
        calls = []

        def unauthorized(url, headers=None):
            calls.append(url)
            raise RuntimeError("GET failed: HTTP Error 401: Unauthorized")

        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp)
            with github_env(record_path=path, ASSET_REPO_TOKEN="bad"), mock.patch.object(
                uo, "http_get", unauthorized
            ):
                fresh = uo.check_github({})
        self.assertEqual(calls, ["https://api.github.com/repos/hank3149/3d-asset"])
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Add Pack 64")
        self.assertEqual(fresh["signal"], "repo-push-record")
        self.assertEqual(fresh["status"], "ok")

    def test_repo_api_403_without_record_keeps_previous_record(self):
        prev = {
            "latest_at": "2027-01-02T03:42:12Z", "precision": "second", "latest_title": "Recorded",
            "status": "ok", "signal": "repo-pushed-at", "note": "n", "fingerprint": "fp",
        }

        def forbidden(url, headers=None):
            raise RuntimeError("GET failed: HTTP Error 403: Forbidden")

        with github_env(ASSET_REPO_TOKEN="tok"), mock.patch.object(uo, "http_get", forbidden):
            fresh = uo.check_github(prev)
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:12Z")
        self.assertEqual(fresh["latest_title"], "Recorded")
        self.assertEqual(fresh["signal"], "repo-pushed-at")
        self.assertEqual(fresh["status"], "ok")

    def test_repo_api_payload_without_pushed_at_falls_back(self):
        def fake_get(url, headers=None):
            return json.dumps({"full_name": "hank3149/3d-asset", "pushed_at": None})

        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(tmp)
            with github_env(record_path=path, ASSET_REPO_TOKEN="tok"), mock.patch.object(
                uo, "http_get", fake_get
            ):
                fresh = uo.check_github({})
        self.assertEqual(fresh["signal"], "repo-push-record")
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")

    def test_repo_api_failure_falls_back_to_commits_api(self):
        calls = []

        def fake_get(url, headers=None):
            calls.append(url)
            if url == "https://api.github.com/repos/hank3149/3d-asset":
                raise RuntimeError("GET failed: HTTP Error 500: Internal Server Error")
            return json.dumps([
                {
                    "sha": "71a1e9b28fd502d431fbf3bc6c6c5cfa365f0312",
                    "commit": {
                        "committer": {"date": "2027-01-02T03:42:10Z"},
                        "author": {"date": "2027-01-02T03:40:00Z"},
                        "message": "Mark listings LIVE\n\nsecond line",
                    },
                }
            ])

        with github_env(ASSET_REPO_TOKEN="tok"), mock.patch.object(uo, "http_get", fake_get):
            fresh = uo.check_github({})
        self.assertEqual(
            calls,
            [
                "https://api.github.com/repos/hank3149/3d-asset",
                "https://api.github.com/repos/hank3149/3d-asset/commits?per_page=1",
            ],
        )
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Mark listings LIVE")
        self.assertEqual(fresh["signal"], "repo-commits-api")
        self.assertEqual(fresh["status"], "ok")
        self.assertIn("71a1e9b", fresh["note"])

    def test_push_announcement_sets_timestamp_without_any_token(self):
        def fail_get(*args, **kwargs):
            raise AssertionError("http_get must not be called for a push announcement")

        with github_env(
            ASSET_PUSH_AT="2027-01-02T12:42:10+09:00",
            ASSET_PUSH_TITLE="Add Pack 64",
            ASSET_PUSH_SHA="abcdef1234567890",
        ), mock.patch.object(uo, "http_get", fail_get):
            fresh = uo.check_github({})
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Add Pack 64")
        self.assertEqual(fresh["signal"], "repo-push-dispatch")
        self.assertEqual(fresh["status"], "ok")
        self.assertIn("abcdef1", fresh["note"])

    def test_late_older_announcement_keeps_newer_record(self):
        prev = {
            "latest_at": "2027-01-02T05:00:00Z", "precision": "second", "latest_title": "Newer",
            "status": "ok", "signal": "repo-push-dispatch", "note": "n", "fingerprint": "fp",
        }
        with github_env(ASSET_PUSH_AT="2027-01-02T03:42:10Z", ASSET_PUSH_TITLE="Older"), mock.patch.object(
            uo, "http_get", side_effect=AssertionError("no http")
        ):
            fresh = uo.check_github(prev)
        self.assertEqual(fresh["latest_at"], "2027-01-02T05:00:00Z")
        self.assertEqual(fresh["latest_title"], "Newer")

    def test_public_atom_feed_fallback(self):
        atom = (
            '<?xml version="1.0"?><feed><entry><id>tag:github.com,2008:Grit::Commit/71a1e9b</id>'
            "<updated>2027-01-02T03:42:10Z</updated><title>Add Pack 64</title></entry></feed>"
        )
        with github_env(), mock.patch.object(uo, "http_get", return_value=atom) as m:
            fresh = uo.check_github({})
        self.assertEqual(m.call_args[0][0], "https://github.com/hank3149/3d-asset/commits.atom")
        self.assertEqual(fresh["signal"], "repo-commits-atom")
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Add Pack 64")

    def test_private_repo_keeps_last_recorded_commit_when_unreachable(self):
        prev = {
            "latest_at": "2027-01-02T03:42:10Z", "precision": "second", "latest_title": "Recorded",
            "status": "ok", "signal": "repo-commits-api", "note": "n · 71a1e9b", "fingerprint": "fp",
        }

        def not_found(url, headers=None):
            raise RuntimeError("GET failed: HTTP Error 404: Not Found")

        with github_env(), mock.patch.object(uo, "http_get", not_found):
            fresh = uo.check_github(prev)
        self.assertEqual(fresh["latest_at"], "2027-01-02T03:42:10Z")
        self.assertEqual(fresh["latest_title"], "Recorded")
        self.assertEqual(fresh["signal"], "repo-commits-api")
        self.assertEqual(fresh["status"], "ok")

    def test_old_profile_timeline_signal_is_not_kept(self):
        prev = {
            "latest_at": "2027-01-01T10:28:49Z", "precision": "second",
            "latest_title": "hank3149 pushed 3d-store-grid", "status": "ok",
            "signal": "atom-feed", "note": "newest of 30 public timeline entries", "fingerprint": "fp",
        }

        def not_found(url, headers=None):
            raise RuntimeError("GET failed: HTTP Error 404: Not Found")

        with github_env(), mock.patch.object(uo, "http_get", not_found):
            with self.assertRaises(RuntimeError):
                uo.check_github(prev)


if __name__ == "__main__":
    unittest.main(verbosity=2)
