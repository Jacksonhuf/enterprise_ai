# Cognara 预生产 CD（F/G）

目标：`main` 合入后可在 GitHub Actions 中**构建瘦身产物并 SSH 切流**到阿里云，不再在 1.8GiB ECS 上现场 `go build`。

## 现状与行为

| 项 | 说明 |
|----|------|
| CI | `F-G validation`（验证 only） |
| CD | `F-G preprod deploy`（本目录脚本 + `.github/workflows/fg-preprod-deploy.yml`） |
| 生产进程 | **`cognara-server`**（禁止再对 Formal 混挂 `weknora-server`） |
| 默认触发 | **手动** `workflow_dispatch` |
| 自动触发 | 仅当仓库变量 `COGNARA_PREPROD_AUTO_DEPLOY=true`，且 main 上 validation **成功** |

## 一次性配置

1. GitHub → Settings → Environments → 创建 **`preprod`**（建议打开 Required reviewers）。
2. 在 Environment `preprod`（或 Repository secrets）配置：
   - `ALIYUN_SSH_HOST`
   - `ALIYUN_SSH_USER`
   - `ALIYUN_SSH_PORT`（默认 22 可省略）
   - `ALIYUN_SSH_KEY`（OpenSSH 私钥；可含字面 `\n`）
3. 主机准备：
   - `/opt/cognara/weknora.env` 继续持有 AuthKit / D/E 等**密钥**（不进 Git）。
   - 将现网 `models.json` 放到 `/opt/cognara/models.json`（或随 release 附带）。
   - 确保 SSH 用户能 `systemctl restart cognara-fg-main`。
4. （可选）Repository variable：`COGNARA_PREPROD_AUTO_DEPLOY=true` 开启 main CI 绿后自动部署。

## 产物内容（瘦身）

- `runtime/bin/cognara-server`（CI linux/amd64）
- `frontend/dist`（无 `node_modules`）
- `runtime/models.json`（模板或主机稳定副本）
- `runtime/remote-activate-release.sh` + unit template

不包含：全量 git worktree、Go module cache、jieba、`weknora-server`。

## 切流时数据路径

| 配置 | 稳定路径 |
|------|----------|
| Store | `/var/lib/cognara/state.json` |
| AuthKit | `/var/lib/cognara/authkit.json` |
| Models | release 内 `runtime/models.json`，并同步到 `/opt/cognara/models.json` |
| Listen | `127.0.0.1:18080`（与现网 Cloudflare Tunnel 一致） |
| Web | `COGNARA_WEB_DIR=<release>/frontend/dist`（同端口 SPA） |

首次切流会从旧 release / `.devdata` **种子复制** `state.json`（若稳定路径尚不存在）。

## 操作

### 手动部署

Actions → **F-G preprod deploy** → Run workflow：

- `ref`: `main` 或某 SHA
- `dry_run`: 只构建上传逻辑检查（仍会上传；不改 systemd）时勾选

### 主机本地激活（已有 tarball）

```bash
tar -C /opt/cognara/releases/main-<sha> -xzf main-<sha>.tar.gz
/opt/cognara/releases/main-<sha>/runtime/remote-activate-release.sh main-<sha>
```

### 回滚

激活失败时脚本会自动恢复 `cognara-fg-main.service.pre-cd.bak`。  
手动回滚：把 unit 指回上一 `releases/main-*` 后 `systemctl daemon-reload && systemctl restart cognara-fg-main`。

## 健康检查

```bash
curl -fsS http://127.0.0.1:18080/health
systemctl is-active cognara-fg-main
```

成功切流后可 `systemctl disable --now cognara-ui`（脚本会尝试停掉 vite preview）。

## 明确不做

- 不在 ECS 上编译 Go / 安装完整 frontend `node_modules`
- 不把密钥写入 release override
- 不自动部署未通过 `F-G validation` 的 main（除非 `skip_ci_gate` 手动覆盖；自动路径仍要求 validation success）
- 不部署 ABC/D/E/Keycloak/Ontop（仍由既有 unit 管理）
