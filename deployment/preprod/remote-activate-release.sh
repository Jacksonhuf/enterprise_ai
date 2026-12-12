#!/usr/bin/env bash
# Activate an unpacked Cognara A–G release on the pre-production host.
# Order: A/B/C → D/E → F/G. Keycloak / Ontop stay in place unless explicitly requested.
set -euo pipefail

RELEASE_NAME="${1:-}"
if [[ -z "$RELEASE_NAME" ]]; then
  echo "usage: $0 <release-name> [--dry-run]" >&2
  exit 2
fi
DRY_RUN=0
if [[ "${2:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

HOST_BASE="${COGNARA_HOST_BASE:-/opt/cognara}"
RELEASE_DIR="${HOST_BASE}/releases/${RELEASE_NAME}"
DATA_DIR="${COGNARA_DATA_DIR:-/var/lib/cognara}"
UNIT_PATH=/etc/systemd/system/cognara-fg-main.service
UNIT_BAK=/etc/systemd/system/cognara-fg-main.service.pre-cd.bak
KEEP_RELEASES="${KEEP_RELEASES:-2}"
HEALTH_FG="${HEALTH_FG_URL:-http://127.0.0.1:18080/health}"
HEALTH_ABC="${HEALTH_ABC_URL:-http://127.0.0.1:8000/health}"
HEALTH_TRUSTED="${HEALTH_TRUSTED_URL:-http://127.0.0.1:18082/health}"
HEALTH_DE="${HEALTH_DE_URL:-http://127.0.0.1:8033/healthz}"
LISTEN_ADDR="${COGNARA_LISTEN_ADDR:-127.0.0.1:18080}"
RESTART_ONTOP="${RESTART_ONTOP:-0}"

bin="${RELEASE_DIR}/runtime/bin/cognara-server"
dist="${RELEASE_DIR}/frontend/dist/index.html"
abc_src="${RELEASE_DIR}/modules/ontologymodel/backend/src/cognitive_platform"
de_app="${RELEASE_DIR}/ontoexec/app"
platform_src="${RELEASE_DIR}/backend/platform"
[[ -f "$dist" ]] || { echo "missing frontend $dist" >&2; exit 1; }
[[ -d "$abc_src" ]] || { echo "missing A/B/C tree $abc_src" >&2; exit 1; }
[[ -d "$de_app" ]] || { echo "missing D/E tree $de_app" >&2; exit 1; }

mkdir -p "$DATA_DIR" "${RELEASE_DIR}/runtime/accept" "${RELEASE_DIR}/backend/platform" "${RELEASE_DIR}/runtime/bin"

build_cognara_on_host() {
  local marker="${RELEASE_DIR}/runtime/bin/BUILD_ON_HOST"
  local need=0
  if [[ -f "$marker" ]]; then
    need=1
  elif [[ ! -x "$bin" ]]; then
    need=1
  elif ! "$bin" -h >/dev/null 2>&1 && ! ldd "$bin" >/dev/null 2>&1; then
    need=1
  fi
  if [[ "$need" != "1" ]]; then
    return 0
  fi
  [[ -d "$platform_src/cmd/cognara-server" ]] || {
    echo "missing platform sources for host build: $platform_src" >&2
    exit 1
  }
  command -v go >/dev/null || { echo "go toolchain required on host for cognara-server build" >&2; exit 1; }
  # Free RAM on 2GiB hosts before compiling (Keycloak/gateway restarted before F/G).
  for unit in cognara-fg-main weknora-server cognara-ui neo4j keycloak keycloak-admin-gateway ontoexec; do
    if systemctl is-active --quiet "$unit" 2>/dev/null; then
      echo "stopping $unit for host go build"
      systemctl stop "$unit" || true
    fi
  done
  sync || true
  echo "building cognara-server on host (glibc-compatible)..."
  (
    cd "$platform_src"
    export GOMAXPROCS="${GOMAXPROCS:-1}"
    export GOTOOLCHAIN=local
    export GOMEMLIMIT="${GOMEMLIMIT:-700MiB}"
    # Alibaba Cloud hosts often stall on proxy.golang.org; prefer CN mirror.
    export GOPROXY="${GOPROXY:-https://goproxy.cn,direct}"
    export GOSUMDB="${GOSUMDB:-off}"
    modflag=(-mod=mod)
    [[ -d vendor ]] && modflag=(-mod=vendor)
    CGO_ENABLED=1 go build "${modflag[@]}" -tags=nomsgpack -trimpath \
      -ldflags="-s -w" -o "$bin" ./cmd/cognara-server
  )
  chmod +x "$bin"
  # gojieba resolves dict paths relative to WorkingDirectory (backend/platform).
  modcache="$(go env GOMODCACHE 2>/dev/null || true)"
  jieba_src="${modcache}/github.com/yanyiwu/gojieba@v1.4.7/deps/cppjieba/dict"
  jieba_dst="${platform_src}/github.com/yanyiwu/gojieba@v1.4.7/deps/cppjieba/dict"
  if [[ -d "$jieba_src" ]]; then
    mkdir -p "$(dirname "$jieba_dst")"
    rm -rf "$jieba_dst"
    cp -a "$jieba_src" "$jieba_dst"
    echo "installed jieba dicts under $jieba_dst"
  fi
  rm -f "${RELEASE_DIR}/runtime/bin/BUILD_ON_HOST"
  echo "host build ok: $bin"
}

if [[ "$DRY_RUN" == "1" ]]; then
  echo "DRY_RUN: would ensure cognara-server binary at $bin"
else
  build_cognara_on_host
  [[ -x "$bin" ]] || { echo "missing binary $bin" >&2; exit 1; }
fi

wait_http() {
  local url="$1" label="$2" n="${3:-30}"
  local i
  for i in $(seq 1 "$n"); do
    if curl -fsS -m 2 "$url" >/tmp/cognara-health.body 2>/dev/null; then
      if grep -Eqi '"status"[[:space:]]*:[[:space:]]*"(UP|ok|OK)"|OK|healthy' /tmp/cognara-health.body \
        || [[ "$(wc -c </tmp/cognara-health.body)" -gt 2 ]]; then
        echo "health ok: $label <- $url"
        return 0
      fi
    fi
    sleep 2
  done
  echo "health failed: $label <- $url" >&2
  cat /tmp/cognara-health.body >&2 || true
  return 1
}

sync_python_tree() {
  local src="$1" dst="$2"
  mkdir -p "$dst"
  rsync -a --delete \
    --exclude '.pytest_cache' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    "$src/" "$dst/"
}

maybe_pip_sync() {
  local req="$1" sha_file="$2" venv_bin="$3" stamp="$4"
  local want have
  want="$(cat "$sha_file")"
  have=""
  [[ -f "$stamp" ]] && have="$(cat "$stamp")"
  if [[ "$want" == "$have" ]]; then
    echo "requirements unchanged for $req"
    return 0
  fi
  echo "pip sync $req into $venv_bin"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    return 0
  fi
  "$venv_bin" -m pip install -q -r "$req"
  printf '%s\n' "$want" >"$stamp"
}

# Persist F/G state outside the release tree so cutovers keep sessions/apps.
if [[ ! -f "${DATA_DIR}/state.json" ]]; then
  for candidate in \
    "${HOST_BASE}/releases/"*/runtime/accept/state.json \
    "${HOST_BASE}/enterprise_ai/backend/platform/.devdata/state.json"; do
    if [[ -f "$candidate" ]]; then
      cp -a "$candidate" "${DATA_DIR}/state.json"
      echo "seeded state.json from $candidate"
      break
    fi
  done
fi
touch "${DATA_DIR}/authkit.json" 2>/dev/null || true

MODELS_SRC="${RELEASE_DIR}/runtime/models.json"
if [[ ! -f "$MODELS_SRC" && -f "${HOST_BASE}/models.json" ]]; then
  cp -a "${HOST_BASE}/models.json" "$MODELS_SRC"
fi
if [[ ! -f "$MODELS_SRC" ]]; then
  echo "models.json missing; copy ${HOST_BASE}/models.json or ship runtime/models.json" >&2
  exit 1
fi
cp -a "$MODELS_SRC" "${HOST_BASE}/models.json"

OVERRIDE="${RELEASE_DIR}/runtime/accept/override.env"
cat >"$OVERRIDE" <<EOF
# Generated by remote-activate-release.sh — do not put secrets here.
COGNARA_FORMAL_ENABLED=true
COGNARA_LISTEN_ADDR=${LISTEN_ADDR}
COGNARA_WEB_DIR=${RELEASE_DIR}/frontend/dist
COGNARA_STORE_DRIVER=json
COGNARA_STORE_PATH=${DATA_DIR}/state.json
COGNARA_AUTHKIT_STORE_PATH=${DATA_DIR}/authkit.json
COGNARA_MODEL_CONFIG=${RELEASE_DIR}/runtime/models.json
COGNARA_INTERNAL_LISTEN_ADDR=127.0.0.1:18081
COGNARA_OUTBOX_DELIVERY=false
COGNARA_COGNITIVE_URL=http://127.0.0.1:8033
ABC_BASE_URL=http://127.0.0.1:18082
FG_CATALOG_MODE=abc
EOF

TEMPLATE="${RELEASE_DIR}/runtime/cognara-fg-main.service.template"
[[ -f "$TEMPLATE" ]] || TEMPLATE="${HOST_BASE}/enterprise_ai/deployment/preprod/cognara-fg-main.service.template"
UNIT_BODY=$(sed -e "s|{{RELEASE_DIR}}|${RELEASE_DIR}|g" "$TEMPLATE")

# systemd drop-ins so A/B/C and D/E follow the release tree without rewriting secrets.
ABC_DROP_DIR=/etc/systemd/system/ontologymodel.service.d
TRUSTED_DROP_DIR=/etc/systemd/system/cognara-abc-trusted.service.d
DE_DROP_DIR=/etc/systemd/system/ontoexec.service.d
ABC_CODE="${RELEASE_DIR}/modules/ontologymodel"
DE_CODE="${RELEASE_DIR}/ontoexec"

echo "=== planned F/G unit ==="
echo "$UNIT_BODY"
echo "=== F/G override ==="
cat "$OVERRIDE"
echo "=== A/B/C paths ==="
echo "public=$ABC_CODE trusted_runtime=${HOST_BASE}/abc-runtime-372/ontologymodel"
echo "=== D/E path ==="
echo "$DE_CODE"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "dry-run: not writing systemd, syncing code, or restarting"
  exit 0
fi

# --- Stage A/B/C -----------------------------------------------------------
sync_python_tree "$ABC_CODE" "${HOST_BASE}/enterprise_ai/modules/ontologymodel"
sync_python_tree "$ABC_CODE" "${HOST_BASE}/abc-runtime-372/ontologymodel"
maybe_pip_sync \
  "${ABC_CODE}/requirements.txt" \
  "${ABC_CODE}/requirements.sha256" \
  "${HOST_BASE}/ontologymodel-venv/bin/python" \
  "${DATA_DIR}/ontologymodel.requirements.sha256"

mkdir -p "$ABC_DROP_DIR" "$TRUSTED_DROP_DIR"
cat >"${ABC_DROP_DIR}/release-path.conf" <<EOF
[Service]
WorkingDirectory=${HOST_BASE}/enterprise_ai/modules/ontologymodel
Environment=PYTHONPATH=${HOST_BASE}/enterprise_ai/modules/ontologymodel/backend/src
EOF
cat >"${TRUSTED_DROP_DIR}/release-path.conf" <<EOF
[Service]
WorkingDirectory=${HOST_BASE}/abc-runtime-372/ontologymodel
Environment=PYTHONPATH=${HOST_BASE}/abc-runtime-372/ontologymodel/backend/src
EOF

# --- Stage D/E -------------------------------------------------------------
# Preserve host SQLite fixtures (platform.db etc.); never --delete them away.
mkdir -p "${HOST_BASE}/enterprise_ai/ontoexec"
rsync -a --delete \
  --exclude 'data/*.db' \
  --exclude 'data/**/*.db' \
  --exclude '.pytest_cache' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude 'tests' \
  --exclude 'demo' \
  "$DE_CODE/" "${HOST_BASE}/enterprise_ai/ontoexec/"
maybe_pip_sync \
  "${DE_CODE}/requirements.txt" \
  "${DE_CODE}/requirements.sha256" \
  "${HOST_BASE}/ontoexec-venv/bin/python" \
  "${DATA_DIR}/ontoexec.requirements.sha256"

mkdir -p "$DE_DROP_DIR"
cat >"${DE_DROP_DIR}/release-path.conf" <<EOF
[Service]
WorkingDirectory=${HOST_BASE}/enterprise_ai/ontoexec
EOF

# --- Stage F/G unit --------------------------------------------------------
PREV_EXEC=""
if [[ -f "$UNIT_PATH" ]]; then
  cp -a "$UNIT_PATH" "$UNIT_BAK"
  PREV_EXEC=$(grep '^ExecStart=' "$UNIT_PATH" || true)
fi
printf '%s\n' "$UNIT_BODY" >"$UNIT_PATH"

systemctl daemon-reload

# Legacy vite preview on :5173; Cloudflare tunnel still points there.
# Replace with a durable loopback proxy to cognara-server (:18080).
if systemctl list-unit-files cognara-ui.service >/dev/null 2>&1; then
  systemctl disable --now cognara-ui.service 2>/dev/null || true
fi
ORIGIN_UNIT=/etc/systemd/system/cognara-public-origin.service
ORIGIN_TEMPLATE="${RELEASE_DIR}/runtime/cognara-public-origin.service.template"
if [[ ! -f "$ORIGIN_TEMPLATE" ]]; then
  ORIGIN_TEMPLATE="${HOST_BASE}/enterprise_ai/deployment/preprod/cognara-public-origin.service.template"
fi
if [[ -f "$ORIGIN_TEMPLATE" ]] && command -v socat >/dev/null 2>&1; then
  cp -a "$ORIGIN_TEMPLATE" "$ORIGIN_UNIT"
  systemctl daemon-reload
  systemctl enable cognara-public-origin.service >/dev/null 2>&1 || true
fi

echo "restarting A/B/C public host"
systemctl restart ontologymodel.service
wait_http "$HEALTH_ABC" "ontologymodel" 30

echo "restarting A/B/C trusted host"
systemctl restart cognara-abc-trusted.service
wait_http "$HEALTH_TRUSTED" "cognara-abc-trusted" 30 || \
  wait_http "http://127.0.0.1:18082/api/a4/assets" "cognara-abc-trusted-a4" 15 || true

if [[ "$RESTART_ONTOP" == "1" ]]; then
  echo "restarting Ontop (optional)"
  systemctl restart cognara-abc-ontop.service || true
fi

echo "restarting D/E"
systemctl restart ontoexec.service
wait_http "$HEALTH_DE" "ontoexec" 30

# AuthKit needs Keycloak + public gateway before cognara-server starts.
if systemctl list-unit-files keycloak.service >/dev/null 2>&1; then
  echo "ensuring Keycloak is up before F/G"
  systemctl start keycloak.service || true
  wait_http "${KEYCLOAK_HEALTH_URL:-http://127.0.0.1:9000/health/ready}" "keycloak" 60 || true
fi
if systemctl list-unit-files keycloak-admin-gateway.service >/dev/null 2>&1; then
  echo "ensuring Keycloak public gateway is up before F/G"
  systemctl start keycloak-admin-gateway.service || true
  sleep 2
fi
if systemctl list-unit-files neo4j.service >/dev/null 2>&1; then
  systemctl start neo4j.service || true
fi

echo "restarting F/G cognara-server"
systemctl restart cognara-fg-main.service
if ! wait_http "$HEALTH_FG" "cognara-fg-main" 40; then
  echo "F/G health check failed" >&2
  systemctl status cognara-fg-main.service --no-pager -l | head -60 >&2 || true
  journalctl -u cognara-fg-main.service -n 80 --no-pager >&2 || true
  if [[ -f "$UNIT_BAK" ]]; then
    echo "rolling back F/G unit to $UNIT_BAK (prev: $PREV_EXEC)" >&2
    cp -a "$UNIT_BAK" "$UNIT_PATH"
    systemctl daemon-reload
    systemctl restart cognara-fg-main.service || true
  fi
  exit 1
fi

if systemctl list-unit-files cognara-public-origin.service >/dev/null 2>&1; then
  echo "restarting public origin proxy (:5173 -> :18080)"
  systemctl restart cognara-public-origin.service || true
  wait_http "${HEALTH_PUBLIC_ORIGIN_URL:-http://127.0.0.1:5173/health}" "cognara-public-origin" 20 || true
fi

ln -sfn "$RELEASE_DIR" "${HOST_BASE}/current"

count=0
while IFS= read -r path; do
  [[ -n "$path" ]] || continue
  count=$((count + 1))
  base=$(basename "$path")
  if [[ "$base" == "$RELEASE_NAME" ]]; then
    continue
  fi
  if [[ "$count" -le "$KEEP_RELEASES" ]]; then
    continue
  fi
  echo "pruning old release $path"
  rm -rf "$path"
done < <(ls -1dt "${HOST_BASE}/releases"/main-* 2>/dev/null || true)

echo "activated A-G release $RELEASE_NAME"
systemctl is-active ontologymodel cognara-abc-trusted ontoexec cognara-fg-main
curl -fsS -m 5 "$HEALTH_FG"; echo
