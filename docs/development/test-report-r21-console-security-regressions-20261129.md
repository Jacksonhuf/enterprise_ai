# R21 控制台LLM接入安全回归修复专项（2026-11-29）

## 问题

远端“对话演示接真 LLM”和“全站业务语言”提交在接入演示功能时移除了多项既有安全与
契约门禁。完整回归出现`16 failures + 4 errors`，包括：

- `DE_ADMIN`/`DE_DEV`默认开放，服务定义、发布、弃用、退役和证据清理可无权限调用；
- 开发原始表接口与上游表接口未正确限制`limit`；
- 启动时自动执行`bootstrap.ensure()`，与显式数据库初始化规则冲突；
- 多个原生JSON入口缺少非有限值校验；
- 上游状态回显数据库绝对路径；
- D资产和状态回读绕过共享严格JSON读取；
- 任务重放使用宽松JSON且任务ID被截短；
- `EXECUTION_TIMEOUT`映射丢失；
- LLM返回内容使用宽松`json.loads`，违反集中严格JSON读取门禁；
- `/d/v1/validate`重复注册装饰器。

## 实现

- 恢复`_validate_json_body`、布尔开关校验、`DE_ADMIN`默认拒绝和`DE_DEV`有界读取；
- 启动恢复显式初始化规则：仅在显式启动引导开启时调用`bootstrap.ensure()`，否则要求
  平台schema已初始化；
- 恢复原生Mock、D任务、服务调用、任务诊断、发布/退役等入口的有限JSON校验；
- 上游状态只返回逻辑库名，不返回绝对路径；
- D资产、任务重放改回共享严格JSON读写；重放任务ID恢复完整128位UUID；
- 保留真实LLM演示路径，但LLM响应改为严格`loads_json`，失败继续由API回退确定性演示；
- 恢复`EXECUTION_TIMEOUT=504`并移除重复路由装饰器。

## 验证

受影响安全/契约专项：

```text
Ran 35 tests
OK
```

完整discovery：

```text
Ran 392 tests in 91.891s
OK (skipped=3)
```

前端基线同时通过：

- `npm run test:cognara`：152/152；
- Cognara TypeScript检查；
- Vite生产构建3457模块。

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 真实LLM凭据、提供方流式/超时/限流、秘密轮换和商业模型质量未执行。
- 外部管理员身份、MySQL、多实例和联合UAT仍未验收。
- R21/R12保持开发中或部分交付。
