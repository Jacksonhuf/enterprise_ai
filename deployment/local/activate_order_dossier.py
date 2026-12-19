"""Operator-only activation for the reviewed WSL abc-470 dossier. Run as local root."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from dataclasses import replace
from urllib.request import urlopen


ROOT = Path('/var/lib/abc-470')
WORK = ROOT / 'order-dossier-r3'
PYTHON = '/opt/abc/venv/bin/python'
ASSET = '7877fb757aed4d6dadbe9abf149e5329'
MAPPING = 'abc-val-replenishment'
REVIEWED = 'eccee031d9d5cc144edce0142a6b769f25815d0766ad9400474f367e80e515d1'
BASE = 'a5dd16765c65a9f262c3143666186e95af0f63fd42565449dcadef7cdc266f54'
ORDER = 'urn:abc-val:customer-order/SO1002'
CUSTOMER = 'urn:abc-val:customer/CUST_KEY_01'
ENDPOINT = 'http://127.0.0.1:18732/sparql'
READY = 'http://127.0.0.1:18082/readyz'
FILES = ('manifest.json', 'policy.json', 'state.json')
EXTRA = (
    dict(object_item='customer-order', field_item='customer-order.created_at', operation='LIST', subjects=[ORDER]),
    dict(object_item='customer-order', field_item='customer_ref', operation='LIST', subjects=[ORDER], objects=[CUSTOMER]),
    dict(object_item='customer', field_item='customer.customer_name', operation='LIST', subjects=[CUSTOMER]),
)


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def proc(pid):
    p = Path('/proc') / str(pid)
    argv = p.joinpath('cmdline').read_bytes().rstrip(b'\0').split(b'\0')
    env = dict(part.split(b'=', 1) for part in p.joinpath('environ').read_bytes().split(b'\0') if b'=' in part)
    return argv, env, p.joinpath('cwd').resolve()


def read(path):
    return json.loads(path.read_bytes())


def put(path, data):
    temp = path.with_name(f'.{path.name}.{os.getpid()}')
    temp.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    temp.chmod(0o600)
    temp.replace(path)


def wait_http(url, process=None):
    for _ in range(100):
        if process is not None:
            need(process.poll() is None, f'process exited before readiness: {url}')
        try:
            with urlopen(url, timeout=1) as reply:
                if reply.status == 200:
                    return
        except OSError:
            time.sleep(.25)
    raise RuntimeError(f'readiness timed out: {url}')


def launch(argv, env, cwd, log):
    with log.open('ab') as stream:
        return subprocess.Popen(argv, env=env, cwd=cwd, start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)


def stop(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    for _ in range(100):
        try:
            if Path(f'/proc/{pid}/stat').read_text().split(') ', 1)[1].startswith('Z '):
                return
        except FileNotFoundError:
            return
        time.sleep(.1)
    raise RuntimeError(f'local process {pid} did not stop')


def ontop_start():
    import httpx
    pidfile = WORK / 'ontop.pid'
    if pidfile.exists():
        pid = int(pidfile.read_text())
        argv, _, _ = proc(pid)
        need(os.fsencode(WORK / 'mapping.obda') in argv and b'18732' in argv, 'unexpected preview Ontop PID')
        return pid
    argv, env, cwd = proc(784)
    need(b'18731' in argv and os.fsencode(ROOT / 'bundle' / 'mapping.obda') in argv, 'old Ontop process changed')
    replacements = {os.fsencode(ROOT / 'bundle' / n): os.fsencode(WORK / n)
                    for n in ('mapping.obda', 'ontology.ttl', 'ontop.properties')}
    replacements[b'18731'] = b'18732'
    child = launch([replacements.get(arg, arg) for arg in argv], env, cwd, WORK / 'ontop.log')
    try:
        for _ in range(100):
            need(child.poll() is None, 'preview Ontop exited; inspect preview log')
            try:
                response = httpx.post(ENDPOINT, content=b'ASK { ?s a ?o }', headers={
                    'Content-Type': 'application/sparql-query', 'Accept': 'application/sparql-results+json',
                }, timeout=1, trust_env=False)
                if response.status_code == 200 and response.json().get('boolean') is True:
                    pidfile.write_text(f'{child.pid}\n')
                    return child.pid
            except httpx.TransportError:
                pass
            time.sleep(.25)
        raise RuntimeError('preview Ontop did not start')
    except Exception:
        stop(child.pid)
        raise


def main(mode):
    from cognitive_platform.domains.a_assets.a5_model import FormalRevision, candidate_digest
    from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
    from cognitive_platform.domains.c_resources.c2_model import PublicationGuard, digest
    from cognitive_platform.preprod_c2 import PreprodC2Manifest
    from scripts.poc.abc_val.order_dossier_mapping import extend_order_dossier
    from scripts.seeds import c2_minimum as m

    need(m.env('MYSQL_HOST') == '127.0.0.1' and m.env('MYSQL_PORT') == '3306', 'local MySQL required')
    live = read(ROOT / 'manifest.json')
    prior_ref = m.ConfigRef.model_validate(live['config'])
    need((live['asset_id'], live['mapping_id'], prior_ref.revision, prior_ref.digest, live['endpoint']) == (
        ASSET, MAPPING, 6, 'a1788ac9b7ac6dfc4789d71f660c43bec8635f700955022ae910c95d24a4c91a',
        'http://127.0.0.1:18731/sparql'), 'unexpected current manifest')
    scope = live['scope']
    need((scope['tenant_id'], scope['users'], set(scope['applications']), scope['subject_iris'], len(scope['queries'])) == (
        '42', ['42/demo-user'], {'42/channel-replenishment-449', '42/app_fc02ffb7323afb8284a6d236',
                               '42/app_58321ea49e04ecc0129902e3'}, [ORDER], 24), 'scope changed')
    state = read(ROOT / 'state.json')
    need(state['config'] == live['config'] and state['business_database'] == 'Ontology_Demo_Database', 'state mismatch')
    business = state['business_database']
    version = m.Version(m.REPLENISHMENT_MODEL, state['model_version'])

    class DossierOperator(m.SeedSecurity):
        # The A5 publication verifier now resolves the already-approved A1 asset.
        ACTIONS = m.SeedSecurity.ACTIONS | {'a1.read'}

    security = DossierOperator(ASSET, business, replenishment=True, model_version=version)
    e = security.operator
    c1 = m.C1Service(m.c1_mysql.MySQLRepository(m.connect), identity_provider=security, policy_provider=security)
    resources = m.register_resources(c1, e, business)
    inv, bom = m.register_replenishment_resources(c1, e, source_id=m.SOURCE_ID, database=business)
    resources.update(inventory=inv, bom_lines=bom)
    proofs = m.StructureProofs(security, resources, business)
    approvals = m.B1LifecycleAdapter(
        m.B1Service(m.b1_mysql.MySQLRepository(m.connect), identity_provider=security, policy_provider=security),
        reviewer_verifier=m.Reviewer(state['review_ref']),
    )
    deploy = m.Deployments(ENDPOINT, None)
    b1, _, _, assets, lifecycle, c2 = m.build_services(security, proofs, approvals, deploy, m.Audit(Path(live['audit_file'])))
    effective = EffectiveVersions(assets, lifecycle, approvals)
    effective_version = lifecycle.get_lifecycle(e, ASSET).version
    security.scopes.add(effective_version.key.ref.scope())
    need(effective.resolve(e, effective_version.key.ref) == effective_version,
         'approved A1/A6 publication asset could not be resolved')
    a5 = m.A5Service(m.a5_mysql.MySQLRepository(m.connect), b1=b1, c1=c1, structure=proofs,
                     identity_provider=security, policy_provider=security, publication_version=effective.resolve)
    key = prior_ref.key
    observed = c2._observe(e, key)
    old = m.compile_config(observed, prior_ref.revision)
    pointer = c2.get_runtime_pointer(e, key)
    release = a5.get_formal_revision(e, MAPPING)
    base = observed.derivation.snapshot
    need((pointer.current, pointer.last_revision, release.revision, release.generation, old.ref,
          candidate_digest(base.candidate)) == (prior_ref, 6, 2, 2, prior_ref, BASE), 'A5/C2 baseline changed')
    candidate = extend_order_dossier(base.candidate)
    need(candidate_digest(candidate) == REVIEWED, 'candidate does not match approval')
    draft = a5.get(e, MAPPING)
    if draft.revision == 2:
        draft = a5.revise(e, MAPPING, candidate, expected_revision=2)
    need(draft.revision == 3 and draft.candidate == candidate, 'candidate revision changed')
    derivation = a5.derivation_input(e, MAPPING, revision=3)
    projected_release = FormalRevision(mapping_id=MAPPING, revision=3, generation=3, status='PUBLISHED')
    projected_deps = observed.dependencies.model_copy(update={
        'mapping_revision': 3, 'mapping_digest': digest(candidate.model_dump(mode='json')),
        'mapping_approval_ref': projected_release.approval_ref, 'structure_digest': draft.structure_digest,
    })
    preview = m.compile_config(replace(observed, dependencies=projected_deps, derivation=derivation), 7)
    WORK.mkdir(mode=0o700, exist_ok=True)
    for n, data in (('mapping.obda', preview.obda.encode()), ('ontology.ttl', preview.ontology),
                    ('ontop.properties', (ROOT / 'bundle' / 'ontop.properties').read_bytes())):
        path = WORK / n
        if path.exists():
            need(path.read_bytes() == data, f'preview immutable bundle changed: {n}')
        else:
            path.write_bytes(data)
    ontop_pid = ontop_start()
    original = [m.QueryScope.load(q) for q in scope['queries']]
    profiles = original + [m.QueryScope.load(q) for q in EXTRA]
    security.query_scopes = {p.key: p for p in profiles}

    def query(config, profile, index, subject=None):
        return m.QueryRequest(config=config, call_id=f'dossier-{index}', query=m.Query(
            object_item=profile.object_item, field_item=profile.field_item, operation=profile.operation, subject=subject,
        ))

    expected = (
        ('literal', '2026-04-01T09:10:00', 'http://www.w3.org/2001/XMLSchema#dateTime'),
        ('uri', CUSTOMER, None),
        ('literal', '华南渠道客户', None),
    )
    evidence = []

    def prove_new_row(rows, index):
        need(len(rows) == 1 and set(rows[0]) == {'subject', 'value'}, 'unexpected dossier result shape')
        value = rows[0]['value']
        need(rows[0]['subject'].value == EXTRA[index]['subjects'][0]
             and (value.type, value.value, value.datatype) == expected[index], 'unexpected dossier fact')
        return {'selector': EXTRA[index]['field_item'], 'value_type': value.type, 'datatype': value.datatype}

    for index, profile in enumerate(profiles):
        req = query(preview.ref, profile, index)
        row = m.probe_ontop_scope(preview, security.resolve(e, security.context, req), ENDPOINT)
        need(bool(row), f'preview returned no rows for {profile.key}')
        if index < len(original):
            previous = query(prior_ref, profile, index)
            baseline = m.probe_ontop_scope(old, security.resolve(e, security.context, previous), live['endpoint'])
            row_set = lambda values: sorted(json.dumps({k: v.model_dump(mode='json') for k, v in r.items()}, sort_keys=True)
                                            for r in values)
            need(row_set(row) == row_set(baseline), f'legacy query differs: {profile.key}')
        else:
            evidence.append(prove_new_row(row, index - len(original)))
    print(json.dumps({'a5_revision': draft.revision, 'candidate_digest': REVIEWED, 'preview': preview.ref.model_dump(mode='json'),
                      'legacy_scope_parity': len(original), 'ontop_pid': ontop_pid, 'new_results': evidence},
                     ensure_ascii=False), flush=True)
    if mode == 'preview':
        return

    active_pid = int((ROOT / 'a4-e2e.pid').read_text())
    host_argv, host_env, host_cwd = proc(active_pid)
    need(host_argv[0] == os.fsencode(PYTHON) and b'port=18082' in host_argv[2]
         and host_env[b'ABC_C2_MANIFEST_FILE'] == os.fsencode(ROOT / 'manifest.json'), 'unexpected ABC process')
    for filename in FILES:
        backup = WORK / f'before-{filename}'
        contents = (ROOT / filename).read_bytes()
        if backup.exists():
            need(backup.read_bytes() == contents, f'live baseline differs from backup: {filename}')
        else:
            backup.write_bytes(contents)
            backup.chmod(0o600)

    def status_for(ref, endpoint, instance):
        deploy.endpoint = endpoint
        deploy.binding = m.Binding(config=ref, validation_ref='preprod-ontop-validation', instance_ref=instance,
                                  ontop_version='5.5.0', readonly_identity_ref=observed.connection.credential_ref,
                                  scope_proof_ref='preprod-c2-scope-v1')
        deploy.bind(ref, observed.connection)
        return c2.validate_runtime_config(e, ref)

    def install(active, next_scope, endpoint):
        count = m.Query(object_item='customer-order', operation='COUNT')
        fixed = m.FixedQuery(live['query_id'], digest(count.model_dump(mode='json')), (1,))

        class Provider:
            def get_runtime_status(self, evidence, key):
                return c2.get_runtime_status(evidence, key)

        projection = m.C2CountQueries(Provider(), key, fixed, count).describe_context_snapshot(
            e, lifecycle.get_lifecycle(e, ASSET).version,
        )
        need(projection is not None, 'C2 dependency projection failed')
        ref = active.ref.model_dump(mode='json')
        dependency = projection.dependency().revision
        updated = live | dict(config=ref, binding=active.binding.model_dump(mode='json'), endpoint=endpoint,
                              dependency_revision=dependency, scope=scope | {'queries': next_scope})
        policy = read(WORK / 'before-policy.json')
        policy['c2']['dependency_revision'] = dependency
        temp = WORK / 'validate-manifest.json'
        put(temp, updated)
        PreprodC2Manifest.load(temp)
        put(ROOT / 'manifest.json', updated)
        put(ROOT / 'policy.json', policy)
        put(ROOT / 'state.json', state | dict(config=ref, ontop_endpoint=endpoint))
        host = launch(host_argv, host_env, host_cwd, ROOT / 'a4-e2e-restart.log')
        try:
            wait_http(READY, host)
        except Exception:
            stop(host.pid)
            raise
        (ROOT / 'a4-e2e.pid').write_text(f'{host.pid}\n')
        return dependency, host.pid

    # Cutover is bounded by the reviewed local C2 publication pointer. If provisioning
    # fails after A5 publication, republish revision 2 and activate a fresh C2 revision
    # for the original Ontop bundle. Restoring the stale rev 6 manifest is not sufficient.
    published = False
    new_host = None
    stop(active_pid)
    try:
        result = a5.publish(e, MAPPING, 3, expected_generation=2,
                            expected_candidate_digest=REVIEWED, expected_asset_id=ASSET)
        published = True
        need(result == projected_release, 'formal release differs from reviewed release')
        guard = PublicationGuard.model_validate(dict(operation_id='47000000000000000000000000000003',
            before=pointer, mapping_revision=3, mapping_digest=projected_deps.mapping_digest,
            approval_ref=projected_release.approval_ref))
        prepared = c2.prepare_runtime_config(e, key, publication=guard)
        compiled = c2.export_candidate(e, prepared.ref)
        need(compiled == preview, 'exported C2 bundle differs from the proven preview')
        checked = status_for(prepared.ref, ENDPOINT, 'ontop-18732')
        m_confirmation = m.Confirmation()

        class ExactConfirmation:
            def verify(self, evidence, ref, expected_current, token):
                answer = m_confirmation.verify(evidence, ref, expected_current, token)
                if answer is not None and ref == preview.ref and expected_current is None:
                    return answer.model_copy(update={'operation_id': guard.operation_id})
                return None

        c2._confirmations = ExactConfirmation()
        active = c2.activate_runtime_config(e, checked.ref, expected_current=None, confirmation='preprod-c2-activate')
        c2._confirmations = m_confirmation
        positives = []
        for index, profile in enumerate(profiles):
            out = c2.execute_semantic_query(e, query(active.ref, profile, f'active-{index}'))
            need(bool(out.rows), f'active C2 query yielded no rows: {profile.key}')
            if index >= len(original):
                prove_new_row(out.rows, index - len(original))
                positives.append(dict(selector=profile.field_item, call_id=out.call_id, scope=out.scope_ref,
                                      sparql_digest=out.submitted_sparql_digest))
        negatives = []
        for index, (profile, subject) in enumerate(zip(profiles[-3:], (
            'urn:abc-val:customer-order/SO1001', 'urn:abc-val:customer-order/SO1001', 'urn:abc-val:customer/CUST_KEY_02',
        ), strict=True)):
            request = query(active.ref, profile, f'denied-{index}', subject=subject)
            try:
                c2.execute_semantic_query(e, request)
            except m.C2Error as exc:
                need(exc.code == 'QUERY_DENIED', f'unexpected negative code: {exc.code}')
                negatives.append(dict(selector=profile.field_item, call_id=request.call_id, code=exc.code))
            else:
                raise RuntimeError(f'out-of-scope query permitted: {profile.field_item}')
        dependency, new_host = install(active, scope['queries'] + list(EXTRA), ENDPOINT)
        print(json.dumps(dict(active=active.ref.model_dump(mode='json'), activation_receipt=active.activation_event_ref,
                              dependency_revision=dependency, abc_pid=new_host, positive=positives, negative=negatives)), flush=True)
    except Exception:
        if new_host is not None:
            stop(new_host)
        if published:
            a5.publish(e, MAPPING, 2, expected_generation=3, expected_candidate_digest=BASE, expected_asset_id=ASSET)
            c2._confirmations = m.Confirmation()
            restored = c2.prepare_runtime_config(e, key)
            package = c2.export_candidate(e, restored.ref)
            need(package.obda == old.obda and package.ontology == old.ontology, 'rollback would serve different bytes')
            checked = status_for(restored.ref, live['endpoint'], live['binding']['instance_ref'])
            active = c2.activate_runtime_config(e, checked.ref, expected_current=None, confirmation='preprod-c2-activate')
            print('Restored previous semantic bundle:', install(active, scope['queries'], live['endpoint']), flush=True)
        else:
            host = launch(host_argv, host_env, host_cwd, ROOT / 'a4-e2e-restart.log')
            wait_http(READY, host)
            (ROOT / 'a4-e2e.pid').write_text(f'{host.pid}\n')
        raise


if __name__ == '__main__':
    need(len(sys.argv) == 2 and sys.argv[1] in ('preview', 'apply'), 'use preview or apply')
    need(os.geteuid() == 0, 'run only as local WSL operator')
    if os.environ.get('ABC_DOSSIER_OPERATOR') != '1':
        _, env, cwd = proc(int((ROOT / 'a4-e2e.pid').read_text()))
        env[b'MYSQL_USER'], env[b'MYSQL_PASSWORD'] = env[b'ABC_APP_USER'], env[b'ABC_APP_PASSWORD']
        env[b'ABC_DOSSIER_OPERATOR'] = b'1'
        script = str(Path(__file__).resolve())
        os.chdir(cwd)
        os.execve(PYTHON, [PYTHON, script, sys.argv[1]], env)
    os.umask(0o077)
    main(sys.argv[1])
