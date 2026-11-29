# ISSUE-001 · 提供的 GitHub API Token 曾无法访问本仓库（已解决）

| 项 | 内容 |
|---|---|
| 收件人 | **Jacksonhuf** |
| 提出方 | D/E（`ontoexec`） |
| 日期 | 2026-11-28 |
| 类型 | 阻塞 / 权限配置 |
| 影响 | 我们无法用 API 在 `Jacksonhuf/enterprise_ai` 上建 Issue、读 Issue、同步测试结果 |
| 期望处理时间 | 下一次联调前（1 个工作日内） |
| 当前状态 | **已解决（2026-11-28）** |

## 1. 现象

拿到的 Token 有效，但**访问不到本仓库**。

用该 Token 调 GitHub API 的结果（`2026-11-28` 实测）：

| 请求 | 结果 | 说明 |
|---|---|---|
| `GET /user` | **200** · login = `Jacksonhuf` | Token 本身有效，没过期 |
| `GET /repos/Jacksonhuf/enterprise_ai` | **404 Not Found** | 没有该仓库权限 |
| `GET /repos/Jacksonhuf/enterprise_ai/issues` | **404 Not Found** | 同上 |
| `GET /user/repos` | **200** · 23 个仓库 | 全部是 **public**，`enterprise_ai` **不在清单里** |
| `GET /rate_limit` | 200 · 4952/5000 | 配额正常，不是限流 |

**结论：这是一张 fine-grained Token，但它没有被授予 `enterprise_ai` 这个仓库。**

GitHub 对「没有授权的私仓」统一返回 **404**（不是 403），所以现象看起来像“仓库不存在”，实际是权限没给。

## 2. 影响

| 想做的事 | 现在 | 因为 |
|---|---|---|
| 建 Issue（端到端联调测试等） | ❌ 做不了 | 404 |
| 读已有 Issue、看评论 | ❌ 做不了 | 404 |
| 把自动化测试结果回写到 Issue | ❌ 做不了 | 404 |
| 用 git 提交代码 / 文档 | ✅ 可以 | git 凭据与这个 Token 无关 |

**现在只能用 git commit 的方式把材料放进仓库**，但这不是 Issue：不能评论、不能指派、不能关联 PR、不能跟踪状态。

## 3. 请 Jacksonhuf 处理三件事

打开 **Settings → Developer settings → Personal access tokens → Fine-grained tokens → 找到这张 Token**：

1. **Repository access**
   选 `Only select repositories`，把 **`enterprise_ai`** 勾上。
   （当前是 `Public repositories` 或未包含本仓库，所以拿不到私仓。）

2. **Permissions → Repository permissions**
   - **Issues** → `Read and write`（要建 Issue 必须）
   - **Metadata** → `Read-only`（勾 Issues 后会自动带上）
   - 如果还要自动关联 PR：**Pull requests** → `Read and write`（可选）

3. 保存后，用下面这条命令自检，**200 就说明通了**：

```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/Jacksonhuf/enterprise_ai
```

期望输出：`200`

**替代方案**：如果不想改 fine-grained Token，也可以给一张 classic Token，勾 `repo` 范围（能覆盖私仓的读写）。两种都行，能建 Issue 即可。

## 4. 授权后我们会做什么

1. 建 **ISSUE-002 · A/B/C/D/E/F/G 端到端联调测试（目标态）**，正文已备好，含 21 条功能用例 + 5 条非功能用例
2. 把「测试总纲」里的 137 条用例（4 个场景 + 56 个真人问法 + 77 条设计验收）拆成可勾选的检查项，作为 Issue 的 checklist
3. 自动化跑完一轮后，把结果（通过/失败/证据编号）以评论形式回写，不需要人工贴

## 5. 安全提醒（比权限更急）

这张 Token 以及**服务器地址、用户名、密码**，目前都以**明文**放在《相关信息汇总.docx》里。这份文档只要被转发或进过任何仓库，等同于凭据外泄。

建议：

| # | 动作 | 原因 |
|---|---|---|
| 1 | **重建这张 Token**（旧的直接 revoke） | 已在共享文档里明文存放 |
| 2 | **改掉文档里那台服务器的密码** | 同一份文档里明文可见 |
| 3 | 以后 Token 走环境变量或密钥管理（如部署 secret、CI secret） | 不进文档、不进 git |
| 4 | 该 docx 从任何共享目录/仓库移除 | 避免二次扩散 |

第 1、2 条建议这周内做掉，与权限修复无关，不要等。

## 6. 自检记录（可复现）

不用接触 Token 内容也能确认问题存在：把 Token 放进环境变量后执行

```bash
export GH_TOKEN=<TOKEN>
curl -s -H "Authorization: Bearer $GH_TOKEN" https://api.github.com/user | jq -r .login
# → Jacksonhuf        （Token 有效）

curl -s -o /dev/null -w "%{http_code}\n" \
  -H "Authorization: Bearer $GH_TOKEN" \
  https://api.github.com/repos/Jacksonhuf/enterprise_ai
# → 404               （无仓库权限）

curl -s -H "Authorization: Bearer $GH_TOKEN" \
  "https://api.github.com/user/repos?per_page=100" | jq -r '.[].full_name' | grep -c enterprise_ai
# → 0                 （可见清单里没有本仓库）
```

三条命令的输出与本文第 1 节一致，即为同一问题。

## 7. 解决记录

2026-11-28 复核结果：

| 请求 | 结果 |
|---|---|
| `GET /repos/Jacksonhuf/enterprise_ai` | **200** · private=true |
| Git `ls-remote` | 成功读取 `main` 及开发分支 |
| GitHub Actions 运行读取 | 成功 |

当前 Token 已具备本仓库访问能力。自动创建 Issue 的权限仍需以实际写入请求验证，本文不再把仓库读取权限登记为阻塞。

Actions 查询同时确认：当前 `main@7d018c7` 的 validation 作业未分配 runner（`runner_id=0`、无步骤）即失败；CI 执行环境是后续独立阻塞项，不属于本 Issue 的 Token 权限问题。

---

**联系人**：D/E（`ontoexec`）· 修复后请回复本 Issue 或直接告知，我们当天完成 Issue 创建与用例落库。

## 7. 第二次验证（2026-11-28 22:10，Token 已更换后）

《相关信息汇总.docx》已于 **22:06:48** 更新，里面的 Token 确实换了一张（尾号不同）。
重新探测结果：

| 检查 | 结果 | 含义 |
|---|---|---|
| `GET /user` | 200 · `Jacksonhuf` | 新 Token 有效 |
| `GET /repos/Jacksonhuf/enterprise_ai` | **404** | 仍无本仓库权限 |
| `GET /user/repos?visibility=private` | **0 个** | **看不见任何私有仓库** |
| `GET /user/repos`（全部） | 23 个，全为 public | 与上一张 Token 表现一致 |

**结论：新 Token 的 Repository access 仍然是「Public repositories」，没有切到「Only select repositories + enterprise_ai」。**

`enterprise_ai` 是私有仓库，所以这张 Token 永远看不到它；GitHub 对它返回 404。

### 请在 Token 页面上核对这四个字段

| 字段 | 现在（推断） | 应该改成 |
|---|---|---|
| **Resource owner** | `Jacksonhuf` | `Jacksonhuf`（若显示的是某个组织，本仓库永远不会出现，需重建） |
| **Repository access** | `Public repositories` | **`Only select repositories`** → 勾选 **`enterprise_ai`** |
| **Permissions → Issues** | `No access` 或 `Read` | **`Read and write`** |
| **Permissions → Metadata** | `Read-only`（自动） | 保持 `Read-only` |

> 只改 Permissions 不够：**Repository access 不改，仓库根本不在 Token 的范围内**，权限给谁都一样。

### 改完自检

```bash
export GH_TOKEN=<TOKEN>
curl -s -H "Authorization: Bearer $GH_TOKEN" \
  "https://api.github.com/user/repos?per_page=100&visibility=private" | grep -c full_name
# 期望：≥ 1（能看到 enterprise_ai）
```

### 如果不想用 fine-grained

给一张 **classic Token**，勾 `repo` 一个范围即可（覆盖私仓读写），这是最省事的路径。

---
