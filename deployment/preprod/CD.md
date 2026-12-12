# Cognara 预生产 CI/CD（A–G）

目标：合入 `main` 后，用 GitHub Actions **验证 A–G**，并可将瘦身产物 **SSH 分阶段切流**到阿里云。

**glibc 说明**：GitHub `ubuntu-latest` 的 glibc 新于阿里云主机（常见 2.32），CI 编出的 `cognara-server` 可能无法在预生产直接运行。默认产物只带 `backend/platform` 源码（含 `docs`/`website-docs` 嵌入所需文件，可带 `vendor`），由 `remote-activate-release.sh` 在目标机上用本机 Go **低并发**编译（`GOMAXPROCS=1`，`GOPROXY=https://goproxy.cn,direct`，编译前临时停 FG/Neo4j/Keycloak 等以腾内存；切 F/G 前会重新拉起 Keycloak 与 `keycloak-admin-gateway`，并安装 gojieba 词典到 WorkingDirectory）。前端仍在 CI/`npm run build` 产物中，**不要**在 ECS 上重装完整 `node_modules`。

## 流水线一览

| 流水线 | Workflow 名 | 作用 |
|--------|-------------|------|
| F/G CI | `F-G validation` | 既有 F/G Go/前端/契约/浏览器门禁 |
| A–G CI | `A-G platform CI` | A/B/C contract+unit、MySQL smoke、D/E 测试、F/G 入口编译 |
| A–G CD | `A-G preprod deploy` | 构建产物 → 上传 → 分阶段重启 A/B/C → D/E → F/G |

默认 CD 为 **手动** `workflow_dispatch`。自动部署仅当：

1. 仓库变量 `COGNARA_PREPROD_AUTO_DEPLOY=true`
2. 同一 SHA 上 **`F-G validation` 与 `A-G platform CI` 均 success**

## 一次性配置

1. GitHub → Environments → **`preprod`**（建议 Required reviewers）。
2. Secrets：`ALIYUN_SSH_HOST` / `ALIYUN_SSH_USER` / `ALIYUN_SSH_PORT` / `ALIYUN_SSH_KEY`
3. 主机：
   - `/opt/cognara/weknora.env`、`ontologymodel.env`、`cognara.env`、`abc-trusted-host.env` 继续持有密钥（不进 Git）
   - `/opt/cognara/models.json`
   - SSH 用户可 `systemctl restart`：`ontologymodel`、`cognara-abc-trusted`、`ontoexec`、`cognara-fg-main`
4. （可选）`COGNARA_PREPROD_AUTO_DEPLOY=true`

## 产物（瘦身）

- `frontend/dist`（CI 预构建）
- `backend/platform/`（含 `vendor/`，供目标机编译 `cognara-server`）
- `runtime/bin/BUILD_ON_HOST` 标记（或当 `BUILD_LINUX_BINARY=1` 时直接带二进制）
- `modules/ontologymodel/`（源码 + requirements；**不含**宿主 venv）
- `ontoexec/`（源码 + requirements；**不含**本地 `*.db` 夹具）
- 激活脚本与 F/G unit 模板

不包含：完整 git worktree、jieba、`weknora-server`、Keycloak/Ontop 安装包。

## 切流顺序与健康检查

1. **A/B/C**：同步到 `enterprise_ai/modules/ontologymodel` 与 `abc-runtime-372/ontologymodel`；必要时 `pip install -r`；重启 `ontologymodel`、`cognara-abc-trusted`  
   - `http://127.0.0.1:8000/health`  
   - `http://127.0.0.1:18082/health`（或 A4 探活）
2. **D/E**：同步 `ontoexec`；必要时 pip；重启 `ontoexec` → `http://127.0.0.1:8033/healthz`
3. **F/G**：切换 `cognara-fg-main` 到 `cognara-server` + SPA → `http://127.0.0.1:18080/health`  
   - 另启 `cognara-public-origin`：`127.0.0.1:5173` → `:18080`（Cloudflare tunnel 当前仍指向 5173；旧 `cognara-ui` vite preview 停用）

可选：`restart_ontop=true` 时重启 `cognara-abc-ontop`。  
**默认不重启 Keycloak / MySQL / Neo4j**（身份与数据面基础设施）。

## F/G 数据路径

| 配置 | 稳定路径 |
|------|----------|
| Store | `/var/lib/cognara/state.json` |
| AuthKit | `/var/lib/cognara/authkit.json` |
| Models | release `runtime/models.json` + `/opt/cognara/models.json` |
| Listen | `127.0.0.1:18080` |
| Web | `COGNARA_WEB_DIR=<release>/frontend/dist` |
| A4 catalog | `ABC_BASE_URL=http://127.0.0.1:18082` + `FG_CATALOG_MODE=abc`（由 `remote-activate-release.sh` 写入 override） |

## 操作

Actions → **A-G preprod deploy** → Run workflow（建议先 `dry_run`）。

主机已有 tarball 时：

```bash
tar -C /opt/cognara/releases/main-<sha> -xzf main-<sha>.tar.gz
/opt/cognara/releases/main-<sha>/runtime/remote-activate-release.sh main-<sha>
```

## 回滚

- F/G：失败时恢复 `cognara-fg-main.service.pre-cd.bak`
- A/B/C、D/E：代码在 release 目录与同步目标；可切回上一 `releases/main-*` 再跑激活脚本，或手动 `rsync` 回退

## 明确边界

- 默认不在 ECS 上安装完整 frontend `node_modules`；`cognara-server` 因 glibc 兼容在目标机低并发编译
- 不把密钥写入 release override
- 不自动执行破坏性数据库迁移（迁移仍须显式运维步骤）
- A/B/C 全量 MySQL integration（带 seed）在 CI 中为 progressive（`continue-on-error`）；connection smoke 为硬门禁
- A/B/C 离线硬门禁排除尚需 fixture/TTL 再对齐的 ABC-VAL / B1 seed / authoring 套件；D/E unittest 前需 `python -m app.init_db`
