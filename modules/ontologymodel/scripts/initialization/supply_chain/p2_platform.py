"""Explicit disposable P2 host. Uses a fresh Docker database, never an operator's existing store."""
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

from app import b2_execution
from mysql.connector.pooling import MySQLConnectionPool
from cognitive_platform.domains.a_assets.a123_model import Responsibility
from cognitive_platform.domains.a_assets.a6_service import ReviewerAuthorization, ReviewDecision

from . import local_v2_mappings, p2_isolated, p2_portable, v2
from .local_02_dev import DevelopmentAuthority
from .local_02_accounts import account, METADATA
from .local_v2_assets import WorkbenchHost, VERSION, KEY, DIGEST, ac, abc, DOMAIN, MySQLTermReviews, B2Approval
from .local_v2_metrics import Metrics
from .local_v2_runtime import Release, TARGETS, ot
from .validation.checks import require


class Connections:
    """Generate limited domain roles on the private instance. No privileged DB connection in Python."""
    def __init__(self, port, sql, plan, manifest):
        self.port = port
        self.instance = sql("SELECT @@server_uuid;")
        require(1024 <= port <= 65535 and port != 3306, "Unexpected listener")
        tables = {}
        for migration in plan["changes"]:
            for table in migration["creates"]:
                prefix = table.split("_")[0]
                role = {"a1":"a123","a2":"a123","a3":"a123","b32":"b3"}.get(prefix,prefix)
                for owner in (("b2","b3") if role=="b" else (role,)):
                    if owner in ("a123","a6","b1","b2","b3","a5","c1","c2"):
                        tables.setdefault(owner,[]).append(table)
        self.databases = dict.fromkeys(tables,METADATA)
        for name, key in (("p2_facts_ro","facts"),("p2_erp_ro","source")):
            self.databases[name] = manifest["schemas"][key]
            tables[name] = manifest["facts"]
        self.config = {"passwords":{}}
        self.pools = {}
        statements = []
        for role,names in tables.items():
            user = "'" + account(role) + "'@'%'"
            password = secrets.token_hex(32)
            self.config["passwords"][role] = dict(password=password)
            statements.append(f"CREATE USER {user} IDENTIFIED BY '{password}';")
            permissions = "SELECT" if role.endswith("_ro") else "SELECT,INSERT,UPDATE"
            for name in names:
                statements.append(f"GRANT {permissions} ON `{self.databases[role]}`.`{name}` TO {user};")
        sql("\n".join(statements))

    def __call__(self, role):
        if role not in self.pools:
            self.pools[role] = MySQLConnectionPool(pool_name=role, pool_size=4, host="127.0.0.1",
                port=self.port, database=self.databases[role], user=account(role), connection_timeout=5,
                read_timeout=30, write_timeout=30, **self.config["passwords"][role])
        conn = self.pools[role].get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT @@server_uuid")
            require(cursor.fetchall()==[(self.instance,)],"Wrong instance")
        conn.rollback()
        return conn

    def reader(self, source, database):
        role = source.credential_ref.removeprefix("T04R1.").lower()
        require(role in ("p2_facts_ro","p2_erp_ro") and database==self.databases[role]
                and (source.host,source.port)==("127.0.0.1",self.port),"Wrong reader")
        return self(role)


class Target(Metrics):
    def __init__(self, db, folder):
        DevelopmentAuthority.__init__(self,uuid4().hex,ac.now()+timedelta(minutes=30),lambda: False)
        self.binding = dict(operator=ac.fingerprint(self.user.subject),application=ac.fingerprint(self.app.subject))
        self.connect = db
        self.writing = True
        self.trace, self.ids = [], set()
        self.receipt_dir = folder
        self.review = None
        self.windows = {}

    def grant_for(self, evidence, ref, purpose=None, scope=None):
        if ref.kind=="METRIC":
            return super().grant_for(evidence,ref,purpose,scope)
        return WorkbenchHost.grant_for(self,evidence,ref,purpose,scope)

    def authorized(self, evidence, grant, decision=None):
        if decision is None and grant.grant.reference.kind=="METRIC":
            return super().authorized(evidence,grant)
        return WorkbenchHost.authorized(self,evidence,grant,decision)

    def catalog(self):
        def b2():
            return self.connect("b2")

        terms = MySQLTermReviews(b2, authorized=self.authorized, approval=B2Approval,
                                 identity_provider=self, policy_provider=self)
        empty = SimpleNamespace(read=lambda *_: None, read_approval=lambda *_: None)
        return dict(b2=abc.B2Dependencies(b2, terms),
                    b3=abc.B3Dependencies(lambda: self.connect("b3"), empty, empty),
                    term_workbench=abc.TermWorkbenchDependencies(
                        b2, lambda _: DOMAIN, lambda *_: "供应链演示负责人", self.trace.append,
                        grant_for=self.grant_for),
                    knowledge_workbench=True, method_workbench=True,
                    rule_workbench=True, rule_authority=self, rule_support=b2_execution)

    def verify(self, claim):
        if (self.review and self.authenticate(self.evidence) and claim.key==KEY and claim.digest==DIGEST
                and self.review["outcome"]=="APPROVED" and claim.revision==self.review["revision"]
                and claim.reviewed_at==datetime.fromisoformat(self.review["reviewed_at"])):
            return ReviewerAuthorization(claim,ReviewDecision.ALLOW,"p2.test."+DIGEST[:16])
        return ReviewerAuthorization(claim,ReviewDecision.UNKNOWN)

    def install_model(self, member):
        e = self.evidence
        auth = dict(identity_provider=self,policy_provider=self)
        b1 = self.b1 = ac.B1Service(ac.b1_mysql.MySQLRepository(lambda:self.connect("b1")),**auth)
        assets = ac.AssetService(ac.a123_mysql.MySQLRepository(lambda:self.connect("a123")),
            ac.ProfessionalSources(b1=b1,c1=None,a5=None),directory=self,**auth)
        self.reviews = ac.B1LifecycleAdapter(b1, reviewer_verifier=self)
        self.lifecycle = ac.LifecycleService(ac.a6_mysql.MySQLRepository(lambda:self.connect("a6")),
                                             assets,self.reviews,**auth)
        for action in ("read","register","list_versions"):
            self.allow("b1."+action,"b1.model",VERSION.model.scope())
        for action in ("read","import","review"):
            self.allow("b1."+action,"b1.version",VERSION.scope())
        self.allow("a1.read","a1.binding",ac.REF.scope())
        self.allow("a1.register","a1.binding",ac.REF.scope())
        self.allow("a3.assign","a1.binding",ac.REF.scope(),self.owner.scope())
        b1.register(e,VERSION.model,"供应链业务语义本体")
        result = b1.import_package(e,VERSION,(member,))
        require(result["digest"]==DIGEST and b1.read_package(e,VERSION)["digest"]==DIGEST,"TTL drift")
        self.model_asset = assets.register_asset(e,ac.REF,responsibility=Responsibility(self.owner))
        self.ids.add(self.model_asset)
        scope = "a1/asset/"+self.model_asset
        self.allow("a123.read","a123.asset",scope)
        for action in ("read","history"):
            self.allow("a6."+action,"a6.lifecycle",scope)
        self.allow("a6.activate","a6.lifecycle",scope,VERSION.scope())
        self.review = b1.record_review(e,VERSION,"APPROVED",expected_revision=0,expected_digest=DIGEST)
        self.lifecycle.activate(e,self.model_asset,KEY,expected_revision=0,expected_digest=DIGEST,
                                reason="P2 isolated test only",request_id=uuid4().hex)
        self.effective = ac.EffectiveVersions(assets,self.lifecycle,self.reviews)
        active = self.effective.resolve(e,ac.REF)
        require(active.key==KEY and active.digest==DIGEST,"B1 not effective")
        print("B1 EFFECTIVE",VERSION.version,flush=True)


def activate(host, bound):
    # Use this process's private store and the target JDBC port for each isolated endpoint.
    previous = ot.STORE,ot.SESSION,ot.PROOF,ot.STOP,ot.PORT,ot.SETTINGS
    try:
        ot.SETTINGS = ot.SETTINGS.replace(f":{ot.PORT}/",f":{host.connect.port}/")
        ot.PORT = host.connect.port
        release = Release(host,bound=bound)
        definitions = {}
        for group in TARGETS:
            release.run("prepare",group)
            cfg = release.configs[group]
            stop = Event()
            lease = SimpleNamespace(authority=SimpleNamespace(expiry=host.expiry, revoked=stop.is_set))
            with ThreadPoolExecutor(max_workers=1) as workers:
                future = workers.submit(ot.serve,cfg,lease,connections=host.connect)
                try:
                    end = monotonic()+150
                    while not ot.artifact(ot.SESSION,cfg).exists():
                        if future.done():
                            future.result()
                            raise RuntimeError("Ontop stopped")
                        require(monotonic()<end,"Ontop readiness timeout")
                        sleep(.25)
                    release.run("activate",group)
                    host.setup(group,release=release,catalog=host.catalog())
                    for code,form in host.forms.items():
                        host.install(code,form,"publish")
                    definitions.update(host.specs)
                finally:
                    stop.set()
                    future.result(timeout=90)
        # Discovery needs all reviewed definitions. Never reuse a prior group's execution window.
        host.specs = definitions
        host.verify_catalog(host.p)
        require(len(host.ids)==32,"Expected 32 base assets")
    finally:
        ot.STORE,ot.SESSION,ot.PROOF,ot.STOP,ot.PORT,ot.SETTINGS = previous


def run(root):
    manifest = p2_portable.verify(root)
    require(json.loads((root/"plan.json").read_bytes())["mode"] == "basic",
            "This disposable platform check only publishes basic assets")
    package = root/"package_v2"
    plan = json.loads((package/"metadata/empty-schema-plan.json").read_bytes())
    name = manifest["model"]["member"]
    files,_,_,graph,mappings,_ = v2.compile_package()
    require(all((package/k).read_bytes()==v for k,v in files.items()),"Source package differs")

    def validate(port, sql):
        with TemporaryDirectory(prefix="p2-target-") as folder:
            db = Connections(port,sql,plan,manifest)
            host = Target(db,Path(folder).resolve())
            host.install_model(ac.Member(name,files["ontology/"+name]))
            local_v2_mappings.bind(host,True,graph,manifest,mappings,db.reader,db,fresh_port=port)
            bound = local_v2_mappings.bind(host,False,graph,manifest,mappings,db.reader,db,runtime_host=host)
            host.publish()
            host.publish_rules()
            activate(host,bound)
    p2_isolated.mysql(root,manifest,platform_check=validate)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(strict=True))
