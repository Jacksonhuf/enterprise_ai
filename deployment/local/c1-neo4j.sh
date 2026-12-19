#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
module="$here/../../modules/ontologymodel"
state=${C1_LOCAL_NEO4J_STATE:-"$HOME/.local/state/cognara-c1-neo4j"}
export PYTHONPATH="$here:$module:$module/backend/src"
export C1_LOCAL_NEO4J_PASSWORD_FILE=${C1_LOCAL_NEO4J_PASSWORD_FILE:-"$state/reader-password"}
python=${C1_LOCAL_PYTHON:-/opt/abc/venv/bin/python}
case ${1:-} in
  provision)
    if [[ ! -f $state/.fixture-5.26.32 ]]; then
      C1_LOCAL_NEO4J_READ_ONLY=false bash "$here/neo4j_host.sh" start
      if [[ ! -f $C1_LOCAL_NEO4J_PASSWORD_FILE ]]; then
        "$python" -c 'import secrets; print(secrets.token_urlsafe(30))' > "$C1_LOCAL_NEO4J_PASSWORD_FILE"
      fi
      if ! C1_LOCAL_NEO4J_ADMIN_PASSWORD_FILE="$state/password" "$python" -m local_c1_neo4j seed; then
        bash "$here/neo4j_host.sh" stop
        exit 1
      fi
      bash "$here/neo4j_host.sh" stop
      touch "$state/.fixture-5.26.32"
    fi
    C1_LOCAL_NEO4J_READ_ONLY=true bash "$here/neo4j_host.sh" start
    "$python" -m local_c1_neo4j verify
    ;;
  describe|verify) "$python" -m local_c1_neo4j "$1" ;;
  *) echo "Usage: $0 {provision|describe|verify}" >&2; exit 2 ;;
esac
