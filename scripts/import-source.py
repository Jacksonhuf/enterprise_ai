#!/usr/bin/env python3
"""Hydrate pinned upstream source without overwriting product files.

Tracked patches under patches/weknora/ are applied idempotently after hydration.

No Python runtime is needed by the application. This is a developer source-import utility.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[1]
SOURCE = 'https://github.com/Jacksonhuf/WeKnora.git'
REVISION = 'cbdcebabf48c5ee2d6868b370326aa8341703f62'
STAMP = REPO_DIR / '.source-revision'
PATCHES = REPO_DIR / 'patches' / 'weknora'
PATCH_POSTCONDITIONS = {
    'cbdcebab-r15-route-count.patch': (
        ('backend/platform/cmd/server/main.go', 'runtime.LogGinRouteCount(context.Background(), router)'),
        ('backend/platform/internal/runtime/startup.go', 'func LogGinRouteCount(ctx context.Context, engine *gin.Engine)'),
        ('backend/platform/internal/runtime/startup.go', 'return len(engine.Routes())'),
        ('backend/platform/internal/runtime/startup_test.go', 'TestGinRouteCountUsesCompletedRouterInReleaseMode'),
    ),
    'cbdcebab-r15-session-routing.patch': (
        ('backend/platform/internal/router/rbac.go', 'applicationSessions *host.ApplicationSessions'),
        ('backend/platform/internal/router/router.go', 'rbacGuards.applicationSessions = params.ApplicationSessions'),
        ('backend/platform/internal/router/routes_chat.go', 'host.RequireNativeSession'),
        ('backend/platform/internal/router/routes_chat.go', 'host.RequireNativeSessionParam("id")'),
        # Issue #432: WeKnora routes stay native-only; Cognara owns /api/v1/cognitive/* via cognara-server.
        ('backend/platform/internal/router/routes_chat.go', 'agentChat.POST("/:session_id", host.RequireNativeSession, handler.AgentQA)'),
    ),
    'cbdcebab-r15-z-formal-platform-wiring.patch': (
        ('backend/platform/cmd/server/main.go', 'RefuseWeKnoraHostFormalMixing()'),
        ('backend/platform/internal/router/routes_chat.go', 'host.RequireNativeSessionParam("id")'),
    ),
    'cbdcebab-weknora-public-auth-mode.patch': (
        ('backend/platform/internal/router/router.go', 'Login screens need the F/G authentication mode'),
    ),
    'cbdcebab-z-authkit-public-routes.patch': (
        ('backend/platform/internal/router/router.go', 'params.ApplicationSessions.AuthKitEnabled'),
        ('backend/platform/internal/router/router.go', 'authKitEnabled bool'),
        ('backend/platform/internal/router/authkit_public_routes_test.go', 'func TestApplicationSessionRequests(t *testing.T)'),
    ),
    # Superseded by authkit public-route middleware; keep marker so bootstrap does
    # not require the older auth-mode-only hunk to reverse-apply.
    'cbdcebab-weknora-public-auth-mode.patch': (
        ('backend/platform/internal/router/router.go', 'Login screens need the F/G authentication mode before a session exists.'),
        ('backend/platform/internal/router/router.go', '/api/v1/cognitive/auth-mode'),
    ),
}
PATCH_LEGACY_BACKOUTS = {
    'cbdcebab-z-authkit-public-routes.patch':
        'cbdcebab-z-authkit-public-routes-v1.patch',
}
REQUIRED_SOURCE_FILES = (
    'frontend/src/components/EmptyState.vue',
    'frontend/src/upstream-main.ts',
    'backend/platform/internal/agent/act.go',
    'backend/platform/third_party/anydoc-go/go.mod',
)
REQUIRED_SOURCE_DIRS = (
    'backend/platform/website-docs',
    'backend/platform/docs',
    'backend/platform/cmd/server',
    'backend/platform/docreader/client',
    'backend/platform/docreader/proto',
    'backend/platform/internal/mcp',
    'backend/platform/internal/models',
    'backend/platform/internal/errors',
    'backend/platform/internal/logger',
    'backend/platform/internal/types/interfaces',
    'backend/platform/internal/agent/tools',
    'backend/platform/internal/agent/operations',
    'backend/platform/internal/handler/session',
    'backend/platform/internal/productdocs',
)


def missing_sources(workspace: Path) -> list[str]:
    """Return every required hydrated path absent from one checkout."""
    missing = [
        relative for relative in REQUIRED_SOURCE_FILES
        if not (workspace / relative).is_file()
    ]
    missing.extend(
        relative for relative in REQUIRED_SOURCE_DIRS
        if not (workspace / relative).is_dir()
    )
    return missing


def source_complete(workspace: Path) -> bool:
    return not missing_sources(workspace)

def copy_missing(source: Path, target: Path):
    if source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            if child.name not in {'.git', 'node_modules', 'dist'}:
                copy_missing(child, target / child.name)
    elif not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

def patch_postconditions_hold(name: str, workspace: Path = REPO_DIR) -> bool:
    markers = PATCH_POSTCONDITIONS.get(name)
    if not markers:
        return False
    for relative, marker in markers:
        path = workspace / relative
        if not path.is_file() or marker not in path.read_text(encoding='utf-8'):
            return False
    return True

def backout_legacy_patch(name: str, workspace: Path = REPO_DIR) -> bool:
    """Remove a known prior patch revision before applying its replacement."""
    legacy_name = PATCH_LEGACY_BACKOUTS.get(name)
    if not legacy_name:
        return False
    legacy = workspace / 'patches' / 'weknora' / 'legacy' / legacy_name
    if not legacy.is_file():
        return False
    check = subprocess.run(
        ['git', 'apply', '--recount', '--ignore-whitespace', '--reverse', '--check', str(legacy)],
        cwd=workspace,
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        return False
    subprocess.run(
        ['git', 'apply', '--recount', '--ignore-whitespace', '--reverse', str(legacy)],
        cwd=workspace,
        check=True,
    )
    print(f'Backed out legacy upstream patch: {legacy.name}')
    return True

def apply_patches(workspace: Path = REPO_DIR):
    patches = workspace / 'patches' / 'weknora'
    if not patches.is_dir():
        return
    for patch in sorted(patches.glob('*.patch')):
        backout_legacy_patch(patch.name, workspace)
        check = subprocess.run(
            ['git', 'apply', '--recount', '--ignore-whitespace', '--check', str(patch)],
            cwd=workspace,
            capture_output=True,
            text=True,
        )
        if check.returncode == 0:
            subprocess.run(
                ['git', 'apply', '--recount', '--ignore-whitespace', str(patch)],
                cwd=workspace,
                check=True,
            )
            print(f'Applied upstream patch: {patch.name}')
            continue
        reverse = subprocess.run(
            ['git', 'apply', '--recount', '--ignore-whitespace', '--reverse', '--check', str(patch)],
            cwd=workspace,
            capture_output=True,
            text=True,
        )
        if reverse.returncode == 0:
            print(f'Pinned upstream patch already applied: {patch.name}')
            continue
        if patch_postconditions_hold(patch.name, workspace):
            print(f'Pinned upstream patch postconditions hold: {patch.name}')
            continue
        raise SystemExit(
            f'Upstream patch does not apply cleanly: {patch.name}\n{check.stderr}'
        )

def main():
    if STAMP.exists():
        if STAMP.read_text().strip() != REVISION:
            raise SystemExit('Source revision mismatch. Review migration before importing another revision.')
        if source_complete(REPO_DIR):
            apply_patches()
            print('Pinned upstream source is already available.')
            return
    with tempfile.TemporaryDirectory(prefix='cognara-source-') as temp:
        checkout = Path(temp) / 'source'
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        subprocess.run(['git', '-C', str(checkout), 'remote', 'add', 'origin', SOURCE], check=True)
        subprocess.run(['git', '-C', str(checkout), 'fetch', '--depth=1', 'origin', REVISION], check=True)
        subprocess.run(['git', '-C', str(checkout), 'checkout', '--detach', '-q', 'FETCH_HEAD'], check=True)
        actual = subprocess.check_output(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != REVISION:
            raise SystemExit('Upstream source revision verification failed')
        copy_missing(checkout/'frontend', REPO_DIR/'frontend')
        copy_missing(checkout/'frontend/src/main.ts', REPO_DIR/'frontend/src/upstream-main.ts')
        backend=REPO_DIR/'backend/platform'
        for name in ['docs','website-docs','cmd','internal','config','migrations','third_party','licenses','testdata','client','go.mod','go.sum','LICENSE','THIRD_PARTY_NOTICES.md','VERSION']:
            copy_missing(checkout/name, backend/name)
        for name in ['client','proto']:
            copy_missing(checkout/'docreader'/name, backend/'docreader'/name)
    missing = missing_sources(REPO_DIR)
    if missing:
        raise SystemExit(
            'Pinned source hydration is incomplete after import: '
            + ', '.join(missing)
        )
    apply_patches()
    STAMP.write_text(REVISION+'\n')
    print('Source imported into frontend/ and backend/platform/. Product files were preserved.')

if __name__ == '__main__':
    main()
