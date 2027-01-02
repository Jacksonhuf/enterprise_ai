"""Deploy the tested #479 AuthKit service on loopback only; never touch public-origin."""
import hashlib,json,os,pathlib,pwd,re,secrets,shutil,socket,stat,subprocess,time,urllib.request
P=pathlib.Path
BASE=P("/opt/cognara/p2-479")
STAGE=BASE/"native-candidate-53275117423"
COMMIT="683519fcbacf5d6a76399a16b20334e061a97187"
OLD=BASE/"native-runtime-479"
DEST=P("/opt/cognara/p2-479-authkit-runtime")
UNIT="cognara-p2-479-authkit.service"
UNITFILE=P("/etc/systemd/system")/UNIT
ACCOUNT="cognara-p2-479"
PY=P("/opt/cognara/ontologymodel-venv/bin/python")
MODEL={"domain":"supply-chain","model":"supply-chain","version":"1.3.0"}
MEMBER=BASE/"basic-run-53254348388/p2-basic/package_v2/ontology/B1_supply_chain_ontology_v1.3.0.ttl"
FINGERPRINT="104e5240327dcb2cf12731e3a4f9c8217cabcbf2830e34a607d3836c02ac6ca3"
DB="cognitive_platform_metadata"
def require(ok,code):
    if not ok: raise RuntimeError(code)
def cmd(args,timeout=20):
    c=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
    require(c.returncode==0,"COMMAND_FAILED_"+pathlib.Path(args[0]).name)
    return c.stdout.strip()
def system(*args): return cmd(["systemctl",*args])
def pid(unit):
    val=system("show","-p","MainPID","--value",unit)
    require(val.isdigit() and int(val)>0,"LIVE_SERVICE_NOT_ACTIVE")
    return val
def secure_dir(path):
    st=path.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and stat.S_IMODE(st.st_mode)==0o700,"PRIVATE_DIRECTORY_INVALID")
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def write(path,data,mode,gid=0):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"w",encoding="utf8") as f:
        os.fchown(f.fileno(),0,gid);os.fchmod(f.fileno(),mode);f.write(data)
def identity(fgpid):
    allow={"COGNARA_AUTHKIT_ENABLED","COGNARA_AUTHKIT_STORE_PATH"}
    selected={}
    for item in P("/proc/"+fgpid+"/environ").read_bytes().split(b"\0"):
        k,_,v=item.partition(b"=")
        if k.decode("utf8","ignore") in allow: selected[k.decode()]=v.decode()
    require(selected.get("COGNARA_AUTHKIT_ENABLED","").lower() in ("1","true"),"AUTHKIT_DISABLED")
    store=P(selected["COGNARA_AUTHKIT_STORE_PATH"])
    if not store.is_absolute():store=P(os.readlink("/proc/"+fgpid+"/cwd"))/store
    require(store.is_file() and store.stat().st_size<50*1024*1024,"AUTHKIT_STORE_INVALID")
    with store.open() as f: users=json.load(f)["users"]
    matches=[]
    for key,row in users.items():
        fields=[row.get(k) for k in ("tenant_id","id","email","role","scope","groups")]
        d=hashlib.sha256(json.dumps(fields,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
        if d==FINGERPRINT and row.get("active") is True and key==row.get("id"):matches.append(row)
    require(len(matches)==1,"AUTHKIT_IDENTITY_MISMATCH")
    subject=matches[0]["tenant_id"]+"/"+matches[0]["id"]
    require(re.fullmatch(r"42/usr_[A-Za-z0-9_-]{8,128}",subject),"AUTHKIT_SUBJECT_INVALID")
    return subject
def http(path,method="GET",data=None,headers=None):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req=urllib.request.Request("http://127.0.0.1:18089"+path,data=data,headers=headers or {},method=method)
    try:
        with opener.open(req,timeout=4) as r: return r.status
    except urllib.error.HTTPError as e:return e.code
def count():
    q=cmd(["mysql","--defaults-file="+str(OLD/"metadata.cnf"),"--protocol=tcp","--host=127.0.0.1","--port=3306","--user=p2_479_meta_app","--batch","--skip-column-names","-e",
       "SELECT (SELECT COUNT(*) FROM cognitive_platform_metadata.a1_asset),(SELECT COUNT(*) FROM cognitive_platform_metadata.b1_model),(SELECT COUNT(*) FROM cognitive_platform_metadata.b1_version),(SELECT COUNT(*) FROM cognitive_platform_metadata.b1_review),(SELECT COUNT(*) FROM cognitive_platform_metadata.a6_asset_lifecycle_event)"])
    require(q=="0\t0\t0\t0\t0","P2_EXPECTED_EMPTY_METADATA_CHANGED")
def main():
    require(os.geteuid()==0,"ROOT_REQUIRED")
    for d in (BASE,STAGE,OLD):secure_dir(d)
    require((STAGE/"COMMIT").read_text().strip()==COMMIT,"CANDIDATE_COMMIT_INVALID")
    recorded=(STAGE/"ARCHIVE_SHA256").read_text().strip()
    require(recorded=="e0d7bfcc7d6f60c38288a2f70753b1a20bb1613caf8d3a3e5ff6249233154e89" and sha(STAGE/"source.tar.gz")==recorded,"CANDIDATE_ARCHIVE_INVALID")
    require(sha(MEMBER)=="934c649a3daa015b22e3cfeeb30c23dc87cf4a01efdb52bb075a43e34d85ef50","P2_MEMBER_INVALID")
    require(not DEST.exists() and not DEST.is_symlink() and not UNITFILE.exists(),"P2_DEST_ALREADY_EXISTS")
    try:pwd.getpwnam(ACCOUNT);raise RuntimeError("P2_ACCOUNT_ALREADY_EXISTS")
    except KeyError:pass
    live={unit:pid(unit) for unit in ("cognara-fg-main.service","cognara-abc-trusted.service","cognara-public-origin.service")}
    # Determine whether an HTTP path router exists, without logging command lines or tokens.
    origin_argv=P("/proc/"+live["cognara-public-origin.service"]+"/cmdline").read_bytes().split(b"\0")
    print("PUBLIC_ORIGIN_IS_TCP_SOCAT="+str(any(v.endswith(b"/socat") for v in origin_argv)).lower(),flush=True)
    try:
        cloudpid=pid("cloudflared.service")
        tunnel=P("/proc/"+cloudpid+"/cmdline").read_bytes().split(b"\0")
        print("CLOUDFLARED_TOKEN_MANAGED="+str(any(v==b"--token" or v.startswith(b"--token=") or v==b"--token-file" for v in tunnel)).lower(),flush=True)
    except Exception:print("CLOUDFLARED_MODE_NOT_CONFIRMED",flush=True)
    subject=identity(live["cognara-fg-main.service"])
    print("AUTHKIT_OPERATOR_DIRECTORY_VERIFIED",flush=True)
    with socket.socket() as sock:require(sock.connect_ex(("127.0.0.1",18089))!=0,"P2_PORT_ALREADY_USED")
    count()
    oldenv=json.loads((OLD/"runtime-env.json").read_text())
    require(oldenv["MYSQL_DATABASE"]==DB and oldenv["ABC_APP_USER"]=="p2_479_meta_app"
            and oldenv["MYSQL_HOST"]=="127.0.0.1" and oldenv["MYSQL_PORT"]=="3306","P2_DB_CONFIG_INVALID")
    pw=oldenv["ABC_APP_PASSWORD"]
    require(re.fullmatch(r"Aa1![a-f0-9]{48}",pw),"P2_METADATA_PASSWORD_FORMAT_INVALID")
    created=False;unit_written=False;finished=False
    try:
        cmd(["useradd","--system","--user-group","--no-create-home","--shell","/sbin/nologin",ACCOUNT])
        created=True
        gid=pwd.getpwnam(ACCOUNT).pw_gid
        DEST.mkdir(mode=0o750);os.chown(DEST,0,gid);os.chmod(DEST,0o750)
        src=STAGE/"modules/ontologymodel"
        require(all(not p.is_symlink() for p in src.rglob("*")),"CANDIDATE_SYMLINK_DENIED")
        shutil.copytree(src,DEST/"module",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        for p in [DEST/"module",*(DEST/"module").rglob("*")]:
            os.chown(p,0,gid);os.chmod(p,0o750 if p.is_dir() else 0o640)
        cfg=DEST/"policy.json"
        write(cfg,json.dumps({"principals":{subject:{"assets":[],"models":[MODEL],"b1_candidate_imports":[MODEL],
            "b1_asset_registrations":[{"domain":MODEL["domain"],"model":MODEL["model"]}]}}})+"\n",0o640,gid)
        write(DEST/"approval.json","{}\n",0o640,gid)
        member=DEST/MEMBER.name;shutil.copyfile(MEMBER,member);os.chown(member,0,gid);os.chmod(member,0o640)
        env={"PYTHONPATH":str(DEST/"module")+":"+str(DEST/"module/backend/src"),"PYTHON_DOTENV_DISABLED":"1","PYTHONDONTWRITEBYTECODE":"1",
             "TRUSTED_HOST_ADAPTER":"cognitive_platform.weknora_preprod_host:build_bindings","TRUSTED_HOST_ENV":"preprod",
             "TRUSTED_HOST_IDENTITY_MODE":"authkit-p2","TRUSTED_HOST_ISSUER":"cognara-authkit","TRUSTED_HOST_AUDIENCE":"p2-479",
             "MYSQL_HOST":"127.0.0.1","MYSQL_PORT":"3306","MYSQL_DATABASE":DB,"ABC_APP_USER":"p2_479_meta_app","ABC_APP_PASSWORD":pw,
             "ABC_P2_CURSOR_KEY":secrets.token_hex(32),"ABC_P2_ENTERPRISE_SUBJECT":subject,"ABC_P2_SAME_REVIEWER_SUBJECT":subject,
             "ABC_PREPROD_POLICY_FILE":str(cfg),"ABC_PREPROD_APPROVAL_FILE":str(DEST/"approval.json"),"ABC_P2_MEMBER_FILE":str(member)}
        require(all(re.fullmatch(r"[A-Za-z0-9_./:!\-]+",v) for v in env.values()),"ENVIRONMENT_VALUE_INVALID")
        write(DEST/"service.env","".join(k+"="+v+"\n" for k,v in env.items()),0o600)
        del pw,oldenv,env
        # The process is unprivileged and cannot modify its code, policies or test package.
        unit=f"""[Unit]
Description=Cognara isolated P2 #479 AuthKit native operator (loopback only)
After=network.target
[Service]
Type=simple
User={ACCOUNT}
Group={ACCOUNT}
WorkingDirectory={DEST}/module
EnvironmentFile={DEST}/service.env
ExecStart={PY} -m uvicorn cognitive_platform.p2_enterprise_host:create_app --factory --host 127.0.0.1 --port 18089 --no-access-log --no-proxy-headers
Restart=no
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=
UMask=0077
[Install]
WantedBy=multi-user.target
"""
        write(UNITFILE,unit,0o644);unit_written=True
        system("daemon-reload");system("start",UNIT)
        for _ in range(20):
            try:
                if http("/p2-479/")==401:break
            except OSError:pass
            time.sleep(1)
        else:raise RuntimeError("P2_SERVICE_NOT_READY")
        require(http("/p2-479/import","POST",b"confirm=import",{"Content-Type":"application/x-www-form-urlencoded","Origin":"https://wrong.invalid"})==403,"P2_CSRF_DENIAL_FAILED")
        require(http("/p2-479/import","POST",b"confirm=import",{"Content-Type":"application/x-www-form-urlencoded","Origin":"https://app.bennusoar.com"})==401,"P2_UNAUTHENTICATED_WRITE_DENIAL_FAILED")
        require(http("/p2-479/review","POST",b"confirm=review")==404,"P2_REVIEW_ENDPOINT_EXPOSED")
        require(http("/p2-479/activate","POST",b"confirm=activate")==404,"P2_ACTIVATION_ENDPOINT_EXPOSED")
        require(http("/docs")==404,"P2_GENERIC_API_EXPOSED")
        count()
        for service,oldpid in live.items():require(pid(service)==oldpid,"EXISTING_SERVICE_PID_CHANGED")
        print("P2_LOOPBACK_SERVICE_ACTIVE",flush=True)
        print("P2_UNAUTHENTICATED_401_CSRF_403_REVIEW_ACTIVATION_404",flush=True)
        print("P2_METADATA_EMPTY_NO_WRITE",flush=True)
        print("EXISTING_SERVICE_PIDS_UNCHANGED",flush=True)
        print("PUBLIC_ORIGIN_UNCHANGED_NO_PUBLIC_ROUTE",flush=True)
        finished=True
    finally:
        if not finished:
            if unit_written:
                subprocess.run(["systemctl","stop",UNIT],capture_output=True,timeout=15)
                UNITFILE.unlink(missing_ok=True)
                subprocess.run(["systemctl","daemon-reload"],capture_output=True,timeout=15)
            if DEST.exists():shutil.rmtree(DEST)
            if created:subprocess.run(["userdel",ACCOUNT],capture_output=True,timeout=10)
            print("P2_NEW_SERVICE_ROLLED_BACK",flush=True)
if __name__=="__main__":
    try:main()
    except RuntimeError as exc:
        code=str(exc)
        print("P2_DEPLOY_STOP="+(code if re.fullmatch(r"[A-Za-z0-9_]+",code) else "RUNTIME_FAILURE"),flush=True)
        raise SystemExit(1)
    except Exception as exc:
        print("P2_DEPLOY_STOP="+type(exc).__name__,flush=True)
        raise SystemExit(1)
