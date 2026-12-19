"""Offline tests for fail-closed qualification and the publication write order."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import publish_cross_business as publisher


APP = "app_" + "1" * 24


class PublicationTests(unittest.TestCase):
    def validation(self, checks, *, app=APP):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "validation.json"
            path.write_text(json.dumps(dict(app_id=app, tenant_id="42", user_id="demo-user",
                                            scope="east", checks=checks)), encoding="utf-8")
            return publisher.load_validation(path, APP)

    def test_validation_must_match_app_and_exact_asset(self):
        good = dict(target=publisher.ORDER, status="PASS", evidence_ref="probe-1")
        self.assertEqual(self.validation({"context": good}), {"context"})
        for checks, app in [({"context": good}, "app_" + "2" * 24),
                            ({"context": dict(good, target=publisher.GRAPH)}, APP),
                            ({"relational": good}, APP), ({"service": good}, APP)]:
            with self.assertRaises(ValueError):
                self.validation(checks, app=app)

    def test_context_only_does_not_select_graph_or_execution(self):
        cfg = publisher.config({"context"}, "local-model")["capability_refs"]
        self.assertEqual(cfg["asset_refs"], [{"asset_id": publisher.ORDER}])
        self.assertEqual(cfg["tool_names"], ["cognitive_discover_assets", "cognitive_get_asset_context"])
        self.assertEqual(cfg["service_refs"], [])

    def run_release(self, status):
        fg = Mock()
        steps = []

        def call(method, path, actor, body=None):
            if method == "GET":
                return dict(app_id=APP, tenant_id="42", owner_id="demo-engineer", draft_revision="r1",
                            draft=dict(basic=dict(name=publisher.NAME), capability_refs=publisher.EMPTY_REFS))
            steps.append((method, path, actor, body))
            if path == "/governance/grants":
                return {**body, "grant_id": f"grant_{len(steps)}"}
            if method == "PUT":
                return {"draft_revision": "r2"}
            if path.endswith("/release-checks"):
                return dict(status=status, draft_revision="r2", check_id="check_1")
            if path.endswith("/releases"):
                return {"release_id": "release_1"}
            self.fail(f"Unexpected operation: {method} {path}")

        fg.call.side_effect = call
        if status == "PASS":
            result = publisher.publish(fg, APP, {"graph"}, "local-model")
            self.assertEqual(result["release_id"], "release_1")
        else:
            with self.assertRaises(ValueError):
                publisher.publish(fg, APP, {"graph"}, "local-model")
        return steps

    def test_failed_check_does_not_grant_runtime_access_or_publish(self):
        steps = self.run_release("BLOCKED")
        self.assertEqual([row[3].get("action") for row in steps],
                         ["application.edit", "application.publish", None, None])
        self.assertTrue(steps[-1][1].endswith("/release-checks"))

    def test_usage_grant_follows_release(self):
        steps = self.run_release("PASS")
        self.assertTrue(steps[-2][1].endswith("/releases"))
        self.assertEqual(steps[-1][3], dict(subject_type="USER", subject_id="demo-user",
                                          resource_type="APPLICATION", resource_id=APP,
                                          action="application.use", scope="east"))

    def test_remote_host_and_redirect_cannot_receive_demo_credentials(self):
        for url in ("http://192.0.2.5:8080", "http://localhost:8080", "http://127.0.0.1:8080/api"):
            with self.assertRaises(ValueError):
                publisher.FG(url)
        self.assertIsNone(publisher.RefuseRedirect().redirect_request(None, None, None, None, None, None))


if __name__ == "__main__":
    unittest.main()
