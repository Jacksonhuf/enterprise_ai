#!/usr/bin/env bash
# Build a slim A–G pre-production release tarball in CI / a builder host.
# Never run a full go build of weknora-server on the 1.8GiB ECS.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${RELEASE_OUT:-$REPO/dist/preprod-release}"
SHA="${GITHUB_SHA:-$(git -C "$REPO" rev-parse HEAD)}"
SHORT="${SHA:0:8}"
NAME="main-${SHORT}"

echo "building A-G release artifacts name=$NAME out=$OUT"
rm -rf "$OUT"
mkdir -p \
  "$OUT/runtime/bin" \
  "$OUT/runtime/accept" \
  "$OUT/frontend" \
  "$OUT/backend/platform" \
  "$OUT/modules" \
  "$OUT/ontoexec"

# Hydrate pinned upstream so platform module builds (same as F-G validation).
python3 "$REPO/scripts/import-source.py"

echo "go=$(go env GOVERSION || true)"

# GitHub ubuntu-latest glibc is newer than Alibaba Cloud Linux 2.32.
# Default: ship sources and compile cognara-server on the target host
# (see remote-activate-release.sh). Set BUILD_LINUX_BINARY=1 to also
# attempt a CI-local binary for same-glibc targets.
if [[ "${BUILD_LINUX_BINARY:-0}" == "1" ]]; then
  (
    cd "$REPO/backend/platform"
    CGO_ENABLED=1 GOOS=linux GOARCH=amd64 go build -tags=nomsgpack -trimpath \
      -ldflags="-s -w" -o "$OUT/runtime/bin/cognara-server" ./cmd/cognara-server
  )
else
  echo "skipping CI cognara-server binary (will build on target host)"
  printf '%s\n' "build-on-host" >"$OUT/runtime/bin/BUILD_ON_HOST"
fi
# Vendor Go modules so the target host can build offline / without GOPROXY.
(
  cd "$REPO/backend/platform"
  go mod vendor
)
# Ship platform sources needed for on-host go build.
mkdir -p "$OUT/backend"
rsync -a --delete \
  --exclude '**/node_modules' \
  --exclude '**/.git' \
  --exclude 'website-docs/public/videos' \
  --exclude 'docs/poc' \
  --exclude '.devdata' \
  "$REPO/backend/platform/" "$OUT/backend/platform/"

(
  cd "$REPO/frontend"
  if [[ ! -d node_modules ]]; then
    npm ci
  fi
  npm run build
  cp -a dist "$OUT/frontend/dist"
)

# A/B/C + D/E source trees (venvs stay on the host; only code/requirements ship).
rsync -a --delete \
  --exclude '.pytest_cache' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude 'docs/archive' \
  --exclude 'backend/tests' \
  "$REPO/modules/ontologymodel/" "$OUT/modules/ontologymodel/"

rsync -a --delete \
  --exclude '.pytest_cache' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude 'tests' \
  --exclude 'demo' \
  --exclude 'data/upstream.db' \
  --exclude 'data/platform.db' \
  --exclude 'data/scenario.db' \
  "$REPO/ontoexec/" "$OUT/ontoexec/"

printf '%s\n' "$(sha256sum "$REPO/modules/ontologymodel/requirements.txt" | awk '{print $1}')" \
  >"$OUT/modules/ontologymodel/requirements.sha256"
printf '%s\n' "$(sha256sum "$REPO/ontoexec/requirements.txt" | awk '{print $1}')" \
  >"$OUT/ontoexec/requirements.sha256"

if [[ -f /opt/cognara/models.json ]]; then
  cp -a /opt/cognara/models.json "$OUT/runtime/models.json"
elif [[ -f "$REPO/deployment/preprod/models.json.example" ]]; then
  cp -a "$REPO/deployment/preprod/models.json.example" "$OUT/runtime/models.json"
fi

printf '%s\n' "$SHA" >"$OUT/GIT_SHA"
printf '%s\n' "$NAME" >"$OUT/RELEASE_NAME"
cp -a "$REPO/deployment/preprod/cognara-fg-main.service.template" "$OUT/runtime/"
cp -a "$REPO/deployment/preprod/cognara-public-origin.service.template" "$OUT/runtime/"
cp -a "$REPO/deployment/preprod/remote-activate-release.sh" "$OUT/runtime/"
chmod +x "$OUT/runtime/remote-activate-release.sh"
if [[ -f "$OUT/runtime/bin/cognara-server" ]]; then
  chmod +x "$OUT/runtime/bin/cognara-server"
  ls -lh "$OUT/runtime/bin/cognara-server"
else
  ls -lh "$OUT/runtime/bin/BUILD_ON_HOST"
fi

ARCHIVE="${ARCHIVE_PATH:-$REPO/dist/${NAME}.tar.gz}"
mkdir -p "$(dirname "$ARCHIVE")"
tar -C "$OUT" -czf "$ARCHIVE" .
ls -lh "$ARCHIVE"
echo "ARTIFACT_ARCHIVE=$ARCHIVE"
echo "RELEASE_NAME=$NAME"
echo "GIT_SHA=$SHA"
