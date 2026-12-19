#!/usr/bin/env bash
# Dedicated, unprivileged Neo4j 5.26.32 host for the local C1 integration.
set -euo pipefail
umask 077

state=${C1_LOCAL_NEO4J_STATE:-"$HOME/.local/state/cognara-c1-neo4j"}
packages=${C1_LOCAL_NEO4J_PACKAGES:-/var/tmp/cognara-neo4j-packages}
port=${C1_LOCAL_NEO4J_PORT:-17687}
[[ $state = /* && $state != *[[:space:]]* && $port =~ ^[1-9][0-9]{3,4}$ ]] && ((port <= 65535)) || {
  echo 'Absolute whitespace-free state path and valid Bolt port required' >&2; exit 1;
}
mkdir -p -- "$state"
[[ ! -L $state && -O $state && $(stat -c %a -- "$state") == 700 ]] || {
  echo 'Neo4j state must be a private (0700), owned directory' >&2; exit 1;
}
exec 9>"$state/host.lock"
flock 9

export NEO4J_HOME="$state/install/usr/share/neo4j" NEO4J_CONF="$state/conf"
shell="$state/install/usr/share/cypher-shell/bin/cypher-shell"
uri="bolt://127.0.0.1:$port"
unit=cognara-c1-neo4j.service

query() {
  NEO4J_USERNAME=neo4j NEO4J_PASSWORD=$(<"$state/password") \
    "$shell" -a "$uri" -d neo4j --access-mode read --history in-memory --format plain "$@"
}

install_local() {
  local package line
  for line in \
    '2eec99c6a4987f90adb5bad1908d8e56d76194fa110c6e16c3dfe4e2980c1a4f neo4j' \
    '303949f217ab71967361603a4c4b1c3f63dc09fa064d49fa3f9884861f5c6267 cypher-shell'; do
    package="$packages/${line#* }_5.26.32_all.deb"
    printf '%s  %s\n' "${line%% *}" "$package" | sha256sum --check --status || {
      echo 'Unexpected/missing Neo4j package; refusing to unpack' >&2; exit 1;
    }
  done
  for package in neo4j cypher-shell; do
    dpkg-deb -x "$packages/${package}_5.26.32_all.deb" "$state/install"
  done
  touch "$state/install/.verified-5.26.32"
}

case ${1:-} in
  start)
    [[ -f $state/install/.verified-5.26.32 ]] || install_local
    readonly_db=${C1_LOCAL_NEO4J_READ_ONLY:-true}
    [[ $readonly_db = true || $readonly_db = false ]] || exit 1
    if systemctl --user is-active --quiet "$unit"; then
      [[ $(<"$state/running-config") == "$uri $readonly_db" ]] || {
        echo 'Neo4j has a different running configuration; stop it first' >&2; exit 1;
      }
      exit 0
    fi
    mkdir -p -- "$NEO4J_CONF" "$state/db" "$state/logs" "$state/run" "$state/import"
    cat > "$NEO4J_CONF/neo4j.conf" <<EOF
server.default_listen_address=127.0.0.1
server.default_advertised_address=127.0.0.1
server.bolt.enabled=true
server.bolt.listen_address=127.0.0.1:$port
server.bolt.advertised_address=127.0.0.1:$port
server.http.enabled=false
server.https.enabled=false
server.directories.data=$state/db
server.directories.logs=$state/logs
server.directories.run=$state/run
server.directories.import=$state/import
server.memory.heap.initial_size=256m
server.memory.heap.max_size=384m
server.memory.pagecache.size=128m
dbms.security.auth_enabled=true
dbms.usage_report.enabled=false
server.databases.default_to_read_only=$readonly_db
EOF
    if [[ ! -f $state/password ]]; then
      python3 -c 'import secrets; print(secrets.token_urlsafe(30))' > "$state/password.new"
      if ! "$NEO4J_HOME/bin/neo4j-admin" dbms set-initial-password "$(<"$state/password.new")" \
          >"$state/logs/init.log" 2>&1; then
        echo 'Neo4j password initialization failed; inspect private init.log' >&2; exit 1
      fi
      mv -- "$state/password.new" "$state/password"
    fi
    systemd-run --user --quiet --unit="$unit" --collect --setenv="NEO4J_HOME=$NEO4J_HOME" \
      --setenv="NEO4J_CONF=$NEO4J_CONF" --working-directory="$state" "$NEO4J_HOME/bin/neo4j" console
    for ((i=0; i<25; i++)); do
      if "${C1_LOCAL_PYTHON:-/opt/abc/venv/bin/python}" -c '
from neo4j import GraphDatabase
from pathlib import Path
import sys
with GraphDatabase.driver(sys.argv[1], auth=("neo4j", Path(sys.argv[2]).read_text().strip()),
                          connection_timeout=2) as driver:
    driver.verify_connectivity()
' "$uri" "$state/password" >/dev/null 2>&1; then
        printf '%s %s\n' "$uri" "$readonly_db" > "$state/running-config"
        echo "Neo4j 5.26.32 ready at $uri (default read-only: $readonly_db)"
        exit 0
      fi
      sleep 1
    done
    echo 'Neo4j not ready; inspect private runtime logs' >&2
    exit 1
    ;;
  stop) systemctl --user stop "$unit" ;;
  status) query 'CALL dbms.components() YIELD versions, edition RETURN versions[0] AS version, edition;' ;;
  *) echo "Usage: $0 {start|stop|status}" >&2; exit 2 ;;
esac
