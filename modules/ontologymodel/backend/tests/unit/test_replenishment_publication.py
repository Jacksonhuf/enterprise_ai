from types import SimpleNamespace

from backend.tests.fixtures.replenishment_publication import publish
from cognitive_platform.domains.a_assets.a123_model import SubjectRef
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.replenishment_chain_fixture import observation


def test_mapping_can_publish_through_real_services():
    evidence = object()
    context = SecurityContext(CallMode.DELEGATED, Principal(PrincipalKind.USER, "fixture"),
                              Principal(PrincipalKind.APPLICATION, "fixture"), "fixture")
    result = publish(observation(19306, "ecp_be10_ontop_ro"), evidence, SubjectRef("USER", "fixture"),
                     SimpleNamespace(authenticate=lambda proof: context if proof is evidence else None),
                     SimpleNamespace(grant=lambda p, r: Grant(p, r.action, r.resource, r.scope)))
    compiled = compile_config(result.observation, 1)
    assert compiled.ref.key.asset_id == result.event.version.asset_id
    assert compiled.dependencies.mapping_approval_ref == result.release.approval_ref
    assert result.dependencies.observe(evidence, compiled.ref.key) == result.observation
