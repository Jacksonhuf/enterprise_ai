"""Offline tests for the local C1 fixture's exact demo identities."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import local_c1_neo4j as fixture
from cognitive_platform.shared.security_context import SecurityContext


PRIMARY = "app_" + "1" * 24
PILOT = "app_" + "2" * 24
SHARED = "app_" + "3" * 24
UNLISTED = "app_" + "4" * 24


def app(app_id, tenant="42"):
    return fixture.Principal(fixture.PrincipalKind.APPLICATION, f"{tenant}/{app_id}")


class LocalC1SharedAppTests(unittest.TestCase):
    def test_shared_app_adds_to_existing_apps_and_can_be_unset(self):
        self.assertEqual(fixture.published_apps("preprod"), frozenset())
        self.assertEqual(fixture.published_apps("test", PRIMARY), {app(PRIMARY)})
        self.assertEqual(fixture.published_apps("test", PRIMARY, PILOT), {app(PRIMARY), app(PILOT)})
        self.assertEqual(fixture.published_apps("test", PRIMARY, shared=SHARED),
                         {app(PRIMARY), app(SHARED)})
        self.assertEqual(fixture.published_apps("test", PRIMARY, PILOT, shared=SHARED),
                         {app(PRIMARY), app(PILOT), app(SHARED)})

    def test_invalid_or_non_test_configuration_is_rejected(self):
        for environment, primary, pilot, shared in (
            ("preprod", PRIMARY, PILOT, SHARED),
            ("test", None, None, SHARED),
            ("test", None, PILOT, None),
            ("test", PRIMARY, PRIMARY, SHARED),
            ("test", PRIMARY, PILOT, PRIMARY),
            ("test", PRIMARY, PILOT, PILOT),
            ("test", PRIMARY, PILOT, ""),
            ("test", PRIMARY, PILOT, "*"),
            ("test", PRIMARY, PILOT, f"{SHARED},{UNLISTED}"),
            ("test", PRIMARY, PILOT, "app_" + "A" * 24),
        ):
            with self.subTest(environment=environment, primary=primary, pilot=pilot, shared=shared):
                with self.assertRaises(ValueError):
                    fixture.published_apps(environment, primary, pilot, shared=shared)

    def test_bindings_pass_all_three_exact_environment_values(self):
        env = {"C1_LOCAL_PUBLISHED_APP_ID": PRIMARY, "C1_LOCAL_PILOT_APP_ID": PILOT,
               "C1_LOCAL_SHARED_APP_ID": SHARED}
        with patch.dict(fixture.os.environ, env), patch.object(
            fixture, "published_apps", side_effect=ValueError
        ) as configured, self.assertRaises(ValueError):
            fixture.build_bindings(SimpleNamespace(environment="test"))
        configured.assert_called_once_with("test", PRIMARY, PILOT, shared=SHARED)

    def test_policy_requires_the_exact_demo_user_and_configured_app(self):
        key = SimpleNamespace(source_id="source", resource_id="resource", source_revision=1,
                              revision=1, mapping_id="mapping", mapping_revision=1, generation=1)
        grant = SimpleNamespace(key=key)
        identity = Mock()
        policy = fixture.ExactPolicy(
            grant, identity, fixture.published_apps("test", PRIMARY, PILOT, shared=SHARED)
        )
        other_user = fixture.Principal(fixture.PrincipalKind.USER, "42/other-user")
        foreign_user = fixture.Principal(fixture.PrincipalKind.USER, "43/demo-user")
        delegated = fixture.CallMode.DELEGATED

        for client in (app(PRIMARY), app(PILOT), app(SHARED)):
            identity.authenticate.return_value = SecurityContext(delegated, fixture.USER, client, "test")
            self.assertIs(policy.resolve("evidence", key), grant)
            self.assertIsNotNone(policy.grant(client, fixture.ASSET_SCOPE))

        for context in (
            SecurityContext(delegated, other_user, app(SHARED), "test"),
            SecurityContext(delegated, foreign_user, app(SHARED), "test"),
            SecurityContext(delegated, fixture.USER, app(UNLISTED), "test"),
            SecurityContext(delegated, fixture.USER, app(SHARED, tenant="43"), "test"),
            SecurityContext(fixture.CallMode.DIRECT, fixture.USER, source="test"),
            None,
        ):
            identity.authenticate.return_value = context
            with self.assertRaises(fixture.AuthorizationDenied):
                policy.resolve("evidence", key)
        self.assertIsNone(policy.grant(other_user, fixture.ASSET_SCOPE))
        self.assertIsNone(policy.grant(app(UNLISTED), fixture.ASSET_SCOPE))

        identity.authenticate.return_value = SecurityContext(delegated, fixture.USER, app(SHARED), "test")
        with self.assertRaises(fixture.AuthorizationDenied):
            policy.resolve("evidence", object())


if __name__ == "__main__":
    unittest.main()
