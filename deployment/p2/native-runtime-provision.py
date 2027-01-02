"""Explicit standalone #479 native runtime setup; no service start or asset writes."""
import hashlib, json, os, pathlib, re, secrets, shutil, sqlite3, stat, subprocess, sys, tempfile

P=pathlib.Path
BASE=P("/opt/cognara/p2-479")
STAGE=BASE/"native-candidate-53272754301"
COMMIT="6b1c423982d197fc97244f873e04ac3d681fee78"
ARCHIVE="0972f4b6db1a36de1f7f9814c7952d83d3446825d0981232e866de0bad85b158"
DEST=BASE/"native-runtime-479"
DB="cognitive_platform_metadata"
USER="p2_479_meta_app"
LOGIN="tenant42-admin"
MODEL={"domain":"supply-chain","model":"supply-chain","version":"1.3.0"}
PY=P("/opt/cognara/ontologymodel-venv/bin/python")
MODULE=STAGE/"modules/ontologymodel"
MEMBER=BASE/"basic-run-53254348388/p2-basic/package_v2/ontology/B1_supply_chain_ontology_v1.3.0.ttl"

def stop(s): print(s,flush=True); raise SystemExit(1)
def require(ok,s):
    if not ok: stop(s)
def private_dir(p):
    s=p.lstat(); require(stat.S_ISDIR(s.st_mode) and s.st_uid==0 and stat.S_IMODE(s.st_mode)==0o700,"UNSAFE_PRIVATE_DIR")
def write(p,raw,mode=0o600):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"w",encoding="utf-8") as f: f.write(raw)
def dump(p,o): write(p,json.dumps(o,ensure_ascii=False,indent=2)+"\n")
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def root_password():
    fd=os.open("/root/.mysql_root_password",os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno()); require(stat.S_ISREG(s.st_mode) and s.st_uid==0 and 0<s.st_size<4096,"MYSQL_SECRET_FILE_UNSAFE")
        require(not s.st_mode&0o077 or not P("/root").stat().st_mode&0o077,"MYSQL_SECRET_PERMISSIONS_UNSAFE")
        raw=f.read(4096).removesuffix(b"\n").removesuffix(b"\r")
    require(raw and not any(x<32 or x==127 for x in raw),"MYSQL_SECRET_INVALID")
    return raw.decode("utf-8")
def cnf(p,pw): write(p,'[client]\npassword="'+pw.replace("\\","\\\\").replace('"','\\"')+'"\n')
def mysql(config,user,sql,tcp=False,deny=False):
    argv=["mysql","--defaults-file="+str(config),"--user="+user,"--connect-timeout=5","--batch","--skip-column-names","--default-character-set=utf8mb4"]
    argv+=["--protocol=tcp","--host=127.0.0.1","--port=3306"] if tcp else ["--protocol=socket"]
    q=subprocess.run(argv,input=sql+"\n",stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=30,
                     env={"PATH":"/usr/bin:/bin","HOME":str(config.parent),"LANG":"C.UTF-8"})
    if deny:
        require(q.returncode and re.search(r"ERROR (1142|1044)\b",q.stderr),"EXPECTED_SCOPE_DENIAL_MISSING"); return ""
    if q.returncode:
        m=re.search(r"ERROR (\d+)",q.stderr);stop("MYSQL_ERROR="+(m.group(1) if m else "unknown"))
    return q.stdout.strip()
def procenv(unit):
    pid=subprocess.check_output(["systemctl","show","-p","MainPID","--value",unit],text=True,timeout=5).strip()
    require(pid.isdigit() and int(pid)>0,"LIVE_SERVICE_NOT_ACTIVE")
    # Only copy declared nonsecret configuration selectors, never token values.
    permitted={"MYSQL_DATABASE","TRUSTED_HOST_ADAPTER","TRUSTED_HOST_ENV","TRUSTED_HOST_IDENTITY_MODE",
               "TRUSTED_HOST_ISSUER","TRUSTED_HOST_AUDIENCE","WEKNORA_DB_PATH","WEKNORA_ENV_FILE"}
    out={}
    for raw in P("/proc/"+pid+"/environ").read_bytes().split(b"\x00"):
        key,sep,value=raw.partition(b"=")
        key=key.decode("utf8","ignore")
        if sep and key in permitted: out[key]=value.decode("utf8")
    return out
def locate(db):
    # Never select password, password hash, token or email values.
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=3) as conn:
        conn.execute("PRAGMA query_only=ON")
        cols={r[1] for r in conn.execute("PRAGMA table_info(users)")}
        if not {"id","tenant_id"}<=cols: return None,"USER_DIRECTORY_SCHEMA_UNAVAILABLE"
        fields=[c for c in ("id","username","email","name","login") if c in cols]
        if not fields:return None,"USER_DIRECTORY_SCHEMA_UNAVAILABLE"
        active=[c for c in ("is_active","active","deleted_at","disabled","is_disabled") if c in cols]
        query="SELECT id,tenant_id"+ "".join(","+c for c in active)+" FROM users WHERE "+" OR ".join(c+"=?" for c in fields)
        rows=conn.execute(query,[LOGIN]*len(fields)).fetchall()
        if len(rows)!=1: return None,"USER_EXACT_MATCH_COUNT="+str(len(rows))
        row=rows[0]
        if any((r is not None if c=="deleted_at" else r not in (0,False) if c in ("disabled","is_disabled") else r not in (1,True))
               for c,r in zip(active,row[2:])):return None,"USER_NOT_ACTIVE"
        subject=f"{row[1]}/{row[0]}"
        if not re.fullmatch(r"[^/\s*]+/[^/\s*]+",subject) or row[0] is None or row[1] is None:return None,"USER_SUBJECT_INVALID"
        return subject,"USER_DIRECTORY_EXACT_MATCH"
def main():
    require(os.geteuid()==0,"ROOT_REQUIRED")
    private_dir(BASE);private_dir(STAGE)
    require((STAGE/"COMMIT").read_text().strip()==COMMIT and digest(STAGE/"source.tar.gz")==ARCHIVE,"STAGED_SOURCE_MISMATCH")
    require(digest(MEMBER)=="934c649a3daa015b22e3cfeeb30c23dc87cf4a01efdb52bb075a43e34d85ef50","P2_MEMBER_MISMATCH")
    require(PY.is_file() and os.access(PY,os.X_OK),"NATIVE_VENV_MISSING")
    require(not DEST.exists() and not DEST.is_symlink(),"RUNTIME_DEST_EXISTS_STOP")
    live=procenv("cognara-abc-trusted.service")
    require(live.get("MYSQL_DATABASE")=="abc_issue_fix_meta","LIVE_BINDING_CHANGED_STOP")
    require(live.get("TRUSTED_HOST_ADAPTER")=="cognitive_platform.weknora_preprod_host:build_bindings" and live.get("TRUSTED_HOST_IDENTITY_MODE")=="weknora-local","LIVE_AUTH_ADAPTER_CHANGED_STOP")
    require(live.get("TRUSTED_HOST_ISSUER") and live.get("TRUSTED_HOST_AUDIENCE"),"LIVE_AUTH_CONFIG_UNAVAILABLE")
    db=P(live.get("WEKNORA_DB_PATH","/opt/cognara/weknora.db"))
    envfile=P(live.get("WEKNORA_ENV_FILE","/opt/cognara/weknora.env"))
    require(db.is_absolute() and db.is_file() and envfile.is_absolute() and envfile.is_file(),"HOST_AUTH_FILES_MISSING")
    try: subject,identity_status=locate(db)
    except sqlite3.Error: subject,identity_status=None,"USER_DIRECTORY_QUERY_UNAVAILABLE"
    print(identity_status,flush=True)
    with tempfile.TemporaryDirectory(dir="/run",prefix="p2-meta-") as t:
        rc=P(t)/"root.cnf";cnf(rc,root_password())
        def admin(sql):return mysql(rc,"root",sql)
        require(admin("SELECT CURRENT_USER(),VERSION()").split("\t")[0].startswith("root@"),"MYSQL_ROOT_IDENTITY_MISMATCH")
        tables=admin("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA='"+DB+"' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME").splitlines()
        require(len(tables)==35 and all(re.fullmatch(r"[a-z0-9_]+",t) for t in tables),"SCHEMA_TABLE_COUNT_MISMATCH")
        for table in ("a1_asset","b1_model","b1_version","b1_review","a6_asset_lifecycle_event"):
            require(admin("SELECT COUNT(*) FROM `"+DB+"`.`"+table+"`")=="0","P2_METADATA_NOT_EMPTY_STOP")
        require(admin("SELECT COUNT(*) FROM mysql.user WHERE User='"+USER+"'")=="0","META_ACCOUNT_EXISTS_STOP")
        DEST.mkdir(mode=0o700);created=False;finished=False
        account="'"+USER+"'@'127.0.0.1'"
        try:
            pw="Aa1!"+secrets.token_hex(24)
            admin("CREATE USER "+account+" IDENTIFIED BY '"+pw+"' WITH MAX_USER_CONNECTIONS 6;")
            created=True
            for table in tables:
                admin("GRANT SELECT, INSERT, UPDATE, DELETE ON `"+DB+"`.`"+table+"` TO "+account+";")
            cfg=DEST/"metadata.cnf";cnf(cfg,pw)
            grants=admin("SHOW GRANTS FOR "+account).splitlines()
            observed=set()
            for grant in grants:
                if grant.startswith("GRANT USAGE ON *.* TO "):continue
                match=re.match(r"^GRANT SELECT, INSERT, UPDATE, DELETE ON `([a-z0-9_]+)`\.`([a-z0-9_]+)` TO ",grant)
                require(match is not None and "WITH GRANT OPTION" not in grant,"META_GRANT_SCOPE_MISMATCH")
                observed.add(match.groups())
            require(len(grants)==len(tables)+1 and observed=={(DB,t) for t in tables},"META_GRANT_SCOPE_MISMATCH")
            require(mysql(cfg,USER,"SELECT CURRENT_USER(),CURRENT_ROLE()",True).split("\t")==[USER+"@127.0.0.1","NONE"],"META_ACCOUNT_IDENTITY_MISMATCH")
            require(mysql(cfg,USER,"SELECT COUNT(*) FROM `"+DB+"`.a1_asset",True)=="0","META_ACCOUNT_READ_MISMATCH")
            mysql(cfg,USER,"START TRANSACTION; UPDATE `"+DB+"`.a1_asset SET asset_id=asset_id WHERE 1=0; DELETE FROM `"+DB+"`.a1_asset WHERE 1=0; ROLLBACK;",True)
            for schema,table in (("abc_issue_fix_meta","a1_asset"),("Ontology_Demo_Database","customer_orders"),("ontology_demo_database","customer_orders"),("cognitive_platform_data","customer_orders")):
                # Use existing tables only, so denial is meaningful.
                if admin("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='"+schema+"' AND TABLE_NAME='"+table+"'")=="1":
                    mysql(cfg,USER,"SELECT COUNT(*) FROM `"+schema+"`.`"+table+"`;",True,True)
            print("METADATA_ACCOUNT=verified_scoped_dml_and_cross_schema_denied",flush=True)
            policy={"principals":{}}
            if subject:
                policy["principals"][subject]={"assets":[],"models":[MODEL],"b1_candidate_imports":[MODEL],
                    "b1_asset_registrations":[{"domain":MODEL["domain"],"model":MODEL["model"]}]}
            dump(DEST/"policy.json",policy);dump(DEST/"approval.json",{}) # no review authorization or record yet
            env={"PATH":"/usr/bin:/bin","HOME":str(DEST),"LANG":"C.UTF-8","PYTHON_DOTENV_DISABLED":"1",
                 "PYTHONPATH":str(MODULE)+":"+str(MODULE/"backend/src"),
                 "TRUSTED_HOST_ADAPTER":live["TRUSTED_HOST_ADAPTER"],"TRUSTED_HOST_ENV":"preprod",
                 "TRUSTED_HOST_IDENTITY_MODE":"weknora-local","TRUSTED_HOST_ISSUER":live["TRUSTED_HOST_ISSUER"],
                 "TRUSTED_HOST_AUDIENCE":live["TRUSTED_HOST_AUDIENCE"],"MYSQL_HOST":"127.0.0.1","MYSQL_PORT":"3306",
                 "MYSQL_DATABASE":DB,"ABC_APP_USER":USER,"ABC_APP_PASSWORD":pw,
                 "WEKNORA_DB_PATH":str(db),"WEKNORA_ENV_FILE":str(envfile),
                 "ABC_PREPROD_POLICY_FILE":str(DEST/"policy.json"),"ABC_PREPROD_APPROVAL_FILE":str(DEST/"approval.json")}
            if subject:env["ABC_P2_SAME_REVIEWER_SUBJECT"]=subject
            dump(DEST/"runtime-env.json",env);del pw
            # Compose real providers and verify database readiness, without starting a process or creating assets.
            code="from cognitive_platform.trusted_host import TrustedHostSettings; from cognitive_platform.weknora_preprod_host import WeKnoraPreprodConfig, _connect, _readiness, build_bindings; s=TrustedHostSettings.from_env(); c=WeKnoraPreprodConfig.from_environment(s); _readiness(c,lambda:_connect(c),require_assets=False); b=build_bindings(s); assert callable(b.providers.activate_version); print('NATIVE_COMPOSITION_AND_MYSQL_READY')"
            result=subprocess.run([str(PY),"-B","-c",code],cwd=MODULE,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=30)
            if result.returncode:
                # No credential-bearing diagnostics in CI.
                last=re.findall(r"^([A-Za-z_][A-Za-z0-9_.]*Error):",result.stderr,re.M)
                print("COMPOSITION_FAILED="+(last[-1] if last else "unknown"),flush=True)
                stop("NATIVE_COMPOSITION_NOT_READY")
            require("NATIVE_COMPOSITION_AND_MYSQL_READY" in result.stdout,"COMPOSITION_RECEIPT_MISSING")
            print("NATIVE_COMPOSITION_AND_MYSQL_READY",flush=True)
            dump(DEST/"runtime-status.json",{"commit":COMMIT,"identity_status":identity_status,"identity_bound":subject is not None,"login":LOGIN,"model":MODEL,"package_sha256":"0de51b2b82e1882ee44ef6cf4954d559ce7facea4f7f96803529f3006c99624d","approval":"NOT_GRANTED","assets":"EMPTY"})
            finished=True
            print("P2_RUNTIME_CONFIG="+str(DEST),flush=True)
            print("P2_IDENTITY_POLICY="+("EXACT_SUBJECT_IMPORT_REGISTER_ONLY" if subject else "EMPTY_DENY_ALL"),flush=True)
            print("P2_REVIEW_AND_ACTIVATION=NOT_GRANTED",flush=True)
            print("NO_SERVICE_ACTIVATION_OR_ASSET_WRITE",flush=True)
        finally:
            if not finished:
                if created:admin("DROP USER "+account+";")
                shutil.rmtree(DEST)
                print("P2_NEW_RUNTIME_ROLLED_BACK",flush=True)

if __name__=="__main__":
    try:main()
    except SystemExit:raise
    except Exception as ex:stop("P2_RUNTIME_SETUP_FAILED="+type(ex).__name__)
