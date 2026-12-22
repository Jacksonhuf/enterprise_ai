"""Exercise write ordering and fail-closed behavior without the running stack."""

import unittest
from unittest.mock import patch

import publish_shared_demo_app as publication


class FakeFG:
    def __init__(self, release_check_passes=True):
        self.check_passes = release_check_passes
        self.config = None
        self.release = None
        self.grants = []
        self.writes = []

    def call(self, method, path, actor, data=None):
        if method != "GET":
            self.writes.append((method, path, actor))
        if method == "PUT" and path == publication.APP_PATH and actor == publication.BUILDER:
            self.config = {k: v for k, v in data.items() if k != "expected_draft_revision"}
            return {"app_id": publication.APP_ID, "draft": self.config, "draft_revision": "saved"}
        if path == publication.APP_PATH + "/release-checks" and actor in (publication.BUILDER, publication.USER):
            return {"status": "PASS" if self.check_passes else "BLOCKED",
                    "draft_revision": "saved", "check_id": "check"}
        if path == publication.APP_PATH + "/releases" and actor in (publication.BUILDER, publication.USER):
            assert data["expected_current_release_id"] is None
            assert data["expected_draft_revision"] == "saved"
            self.release = {"app_id": publication.APP_ID, "release_id": "released",
                            "published_by": actor, "config_snapshot": self.config}
            return self.release
        if method == "POST" and path == "/governance/grants" and actor == publication.ADMIN:
            if data["action"] == "application.use":
                assert self.release and data == publication.USER_GRANT
            row = {**data, "tenant_id": publication.TENANT, "active": True,
                   "grant_id": f"grant_{len(self.grants):024x}"}
            self.grants.append(row)
            return row
        if method == "DELETE" and path.startswith("/governance/grants/") and actor == publication.ADMIN:
            [row] = [g for g in self.grants if g["grant_id"] == path.rsplit("/", 1)[-1]]
            row["active"] = False
            return {"success": True}
        if method == "GET" and path == publication.APP_PATH:
            if actor == publication.USER:
                raise publication.FGStatusError(method, path, 403)
            if actor == publication.BUILDER:
                return {"current_release_id": "released", "releases": [self.release]}
        if path.startswith("/governance/grants?") and actor == publication.ADMIN:
            return {"items": [g for g in self.grants if g["active"]], "next_cursor": None}
        raise AssertionError((method, path, actor))


class SharedPublicationTests(unittest.TestCase):
    current = {"current_release_id": None, "draft_revision": "blank", "draft": {}}
    config = {"basic": {"name": publication.NAME}}

    def test_publish_then_grant_user_access(self):
        fg = FakeFG()
        listing = [{"app_id": publication.APP_ID, "current_release_id": "released"}]
        with patch.object(publication, "find_matches", return_value=listing):
            result = publication.apply(fg, self.current, self.config)
        self.assertEqual(result["release_id"], "released")
        self.assertEqual(len(result["grant_ids"]), 6)
        self.assertEqual(fg.writes[-1], ("POST", "/governance/grants", publication.ADMIN))
        self.assertEqual(fg.grants[-1]["action"], "application.use")

    def test_blocked_check_leaves_grants_and_release_untouched(self):
        fg = FakeFG(release_check_passes=False)
        with self.assertRaisesRegex(ValueError, "release check did not pass"):
            publication.apply(fg, self.current, self.config)
        self.assertEqual(fg.grants, [])
        self.assertIsNone(fg.release)

    def test_unreviewed_user_edit_grant_is_rejected(self):
        fg = FakeFG()
        fg.grants.append({**publication.USER_GRANT, "action": "application.edit",
                          "tenant_id": publication.TENANT, "active": True})
        with self.assertRaisesRegex(ValueError, "unexpected active grant"):
            publication.exact_grants(fg)
        self.assertEqual(fg.writes, [])

    def test_temporary_publisher_revoked_even_on_failed_check(self):
        fg = FakeFG(release_check_passes=False)
        with self.assertRaisesRegex(ValueError, "release check did not pass"):
            publication.apply(fg, self.current, self.config, temporary_publisher=True)
        self.assertEqual(fg.writes[-1][0], "DELETE")
        self.assertEqual([(g["subject_id"], g["action"], g["active"]) for g in fg.grants],
                         [(publication.BUILDER, "application.edit", True),
                          (publication.USER, "application.publish", False)])
        self.assertIsNone(fg.release)


if __name__ == "__main__":
    unittest.main()
