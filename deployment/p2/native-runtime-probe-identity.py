"""Read-only exact identity lookup in Cognara enterprise AuthKit; no credential reads."""
import json,os,pathlib,re,stat,subprocess,sys,urllib.request,hashlib,socket,shutil
P=pathlib.Path
DEST=P("/opt/cognara/p2-479/native-runtime-479")
EXPECTED_IDENTITY_SHA256="104e5240327dcb2cf12731e3a4f9c8217cabcbf2830e34a607d3836c02ac6ca3"
def stop(msg):print(msg,flush=True);raise SystemExit(1)
def require(ok,msg):
    if not ok:stop(msg)
def main():
    require(os.geteuid()==0,"ROOT_REQUIRED")
    st=DEST.lstat();require(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and stat.S_IMODE(st.st_mode)==0o700,"PRIVATE_RUNTIME_UNSAFE")
    pid=subprocess.check_output(["systemctl","show","-p","MainPID","--value","cognara-fg-main.service"],text=True,timeout=5).strip()
    require(pid.isdigit() and int(pid)>0,"FG_NOT_RUNNING")
    # Read selected nonsecret runtime configuration fields only.
    selected={}
    names={"COGNARA_AUTHKIT_ENABLED","COGNARA_AUTHKIT_STORE_PATH"}
    for item in P("/proc/"+pid+"/environ").read_bytes().split(b"\0"):
        k,_,v=item.partition(b"=");k=k.decode("utf-8","ignore")
        if k in names:selected[k]=v.decode("utf-8")
    enabled=selected.get("COGNARA_AUTHKIT_ENABLED","").lower() in ("1","true")
    print("AUTHKIT_RUNTIME_ENABLED="+str(enabled).lower(),flush=True)
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open("http://127.0.0.1:18080/api/v1/authkit/config",timeout=5) as response:
            data=json.loads(response.read(65536))
            print("AUTHKIT_CONFIG_HTTP="+str(response.status),flush=True)
            if isinstance(data,dict) and isinstance(data.get("enabled"),bool):
                print("AUTHKIT_PUBLIC_ENABLED="+str(data["enabled"]).lower(),flush=True)
    except Exception as ex: print("AUTHKIT_CONFIG_HTTP_UNAVAILABLE="+type(ex).__name__,flush=True)
    if not enabled: return
    raw=selected.get("COGNARA_AUTHKIT_STORE_PATH")
    require(bool(raw),"AUTHKIT_DIRECTORY_PATH_MISSING")
    store=P(raw)
    if not store.is_absolute():store=P(os.readlink("/proc/"+pid+"/cwd"))/store
    store=store.resolve()
    require(store.is_file() and store.stat().st_size<=50*1024*1024,"AUTHKIT_DIRECTORY_UNAVAILABLE")
    with store.open(encoding="utf8") as f:
        data=json.load(f)
    # Access only users; never enumerate or expose sessions, tokens or secret values.
    users=data.get("users")
    require(type(users) is dict,"AUTHKIT_USER_DIRECTORY_FORMAT_INVALID")
    matches=[]
    for key,row in users.items():
        if not isinstance(row,dict):continue
        fields=[row.get(k) for k in ("tenant_id","id","email","role","scope","groups")]
        digest=hashlib.sha256(json.dumps(fields,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
        if digest==EXPECTED_IDENTITY_SHA256 and key==row.get("id"):
            matches.append(row)
    print("AUTHKIT_EXACT_USER_MATCHES="+str(len(matches)),flush=True)
    if len(matches)!=1:
        print("AUTHKIT_SESSION_IDENTITY_DIRECTORY_MISMATCH",flush=True)
        return
    user=matches[0]
    if user.get("active") is not True or user.get("role") not in ("admin","engineer"):
        print("AUTHKIT_USER_INACTIVE_OR_ROLE_DENIED",flush=True);return
    uid=user.get("id");tenant=user.get("tenant_id")
    require(isinstance(uid,str) and isinstance(tenant,str) and re.fullmatch(r"[^/\s*]+/[^/\s*]+",tenant+"/"+uid),"AUTHKIT_SUBJECT_INVALID")
    print("AUTHKIT_EXACT_ACTIVE_AUTHOR=verified",flush=True)
    print("AUTHKIT_ROLE="+user["role"],flush=True)
    # Identity identifier only; not token, password or authorization.
    print("AUTHKIT_SUBJECT_MATCH=verified",flush=True)
    print("NO_POLICY_OR_SERVICE_CHANGES",flush=True)
    print("NGINX_AVAILABLE="+str(bool(shutil.which("nginx"))).lower(),flush=True)
    if shutil.which("nginx"):
        q=subprocess.run(["nginx","-T"],capture_output=True,text=True,timeout=10)
        print("NGINX_CONFIG_OK="+str(q.returncode==0).lower(),flush=True)
        current=""
        for line in q.stdout.splitlines():
            m=re.fullmatch(r"# configuration file (.+):",line)
            if m: current=m.group(1)
            if re.search(r"^\s*server_name\s+[^;]*\bapp\.bennusoar\.com\b",line):
                if re.fullmatch(r"/etc/nginx/[A-Za-z0-9./_-]+",current):
                    print("NGINX_VHOST_FILE="+current,flush=True)
            if re.search(r"^\s*location\s+[^;{]*p2-479",line):
                print("NGINX_P2_ROUTE_EXISTS",flush=True)
    with socket.socket() as sock:
        print("P2_PORT_FREE="+str(sock.connect_ex(("127.0.0.1",18089))!=0).lower(),flush=True)
    print("SYSTEMD_VERSION="+subprocess.check_output(["systemctl","--version"],text=True,timeout=5).splitlines()[0].split()[1],flush=True)
if __name__=="__main__":
    try:main()
    except SystemExit:raise
    except Exception as e:stop("AUTHKIT_PROBE_FAILED="+type(e).__name__)
