# Cognara 前端

按独立 UI 基线 V0.28.8 重建的 Vue 3 前端。旧界面快照保留在重建前提交中，可用 `python3 scripts/restore-archived-frontend.py` 还原到 `archive/frontend-pre-v0.28.8/`。

```bash
npm ci
npm run dev
npm run type-check
npm test
npm run build
```

开发服务器把 `/api` 代理到 `127.0.0.1:8080`。登录沿用现有 `/api/v1/cognitive/auth-mode` 与会话接口。企业单点登录后回到 `/auth/oidc/complete`，由该页校验会话并进入原目标页面。资产目录读取 `GET /api/v1/cognitive/selectors/assets`。工作台编制请求发往 `/api/v1/cognitive/workbench/v1`；该网关返回 404 时，读取和登记回退到现有 `/api/v1/cognitive/authoring/*` 兼容接口。任一接口失败都展示服务端错误，不使用原型示例数据。
