#!/usr/bin/env bash
# Build a slim Cognara pre-production release tarball in CI / a builder host.
# Never run a full go build of weknora-server on the 1.8GiB ECS.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${RELEASE_OUT:-$REPO/dist/preprod-release}"
SHA="${GITHUB_SHA:-$(git -C "$REPO" rev-parse HEAD)}"
SHORT="${SHA:0:8}"
NAME="main-${SHORT}"

echo "building release artifacts name=$NAME out=$OUT"
rm -rf "$OUT"
mkdir -p "$OUT/runtime/bin" "$OUT/runtime/accept" "$OUT/frontend" "$OUT/backend/platform"

# Hydrate pinned upstream so platform module builds (same as F-G validation).
python3 "$REPO/scripts/import-source.py"

go_version="$(go env GOVERSION || true)"
echo "go=$go_version"

(
  cd "$REPO/backend/platform"
  CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -tags=nomsgpack -trimpath \
    -ldflags="-s -w" -o "$OUT/runtime/bin/cognara-server" ./cmd/cognara-server
)

(
  cd "$REPO/frontend"
  if [[ ! -d node_modules ]]; then
    npm ci
  fi
  npm run build
  cp -a dist "$OUT/frontend/dist"
)

if [[ -f /opt/cognara/models.json ]]; then
  cp -a /opt/cognara/models.json "$OUT/runtime/models.json"
elif [[ -f "$REPO/deployment/preprod/models.json.example" ]]; then
  cp -a "$REPO/deployment/preprod/models.json.example" "$OUT/runtime/models.json"
fi

# Placeholder WorkingDirectory so systemd template stays valid; no full platform tree.
printf '%s\n' "$SHA" >"$OUT/GIT_SHA"
printf '%s\n' "$NAME" >"$OUT/RELEASE_NAME"
cp -a "$REPO/deployment/preprod/cognara-fg-main.service.template" "$OUT/runtime/"
cp -a "$REPO/deployment/preprod/remote-activate-release.sh" "$OUT/runtime/"
chmod +x "$OUT/runtime/bin/cognara-server" "$OUT/runtime/remote-activate-release.sh"

ARCHIVE="${ARCHIVE_PATH:-$REPO/dist/${NAME}.tar.gz}"
mkdir -p "$(dirname "$ARCHIVE")"
tar -C "$OUT" -czf "$ARCHIVE" .
ls -lh "$OUT/runtime/bin/cognara-server" "$ARCHIVE"
echo "ARTIFACT_ARCHIVE=$ARCHIVE"
echo "RELEASE_NAME=$NAME"
echo "GIT_SHA=$SHA"
