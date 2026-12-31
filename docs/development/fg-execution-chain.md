# F → A4 → D 正式执行链（#494）

本文记录 F/G 一侧的接入方式。真实 A4、D 和模型上的首轮 8 组与 T01–T12 验收状态为 `NOT_RUN`。

## 执行就绪判定

F 只在 A4 单资产 `EXECUTION_CONTEXT` 给出可执行状态时派发任务。v2 Bundle 的 `execution_readiness` 固定为 `UNKNOWN`，`input_status=DESCRIBED` 也只说明输入可描述，两者都不作为放行依据。

A4 目前只对 B1 给出 `COMPATIBLE`，因此真实环境中的 B2 指标和规则仍停在“暂不可执行”。就绪信号和精确版本锁定方式待 #489 与 D 共同确定，状态为 `OPEN`。F 继续只传 `target.asset_id`，由 D 锁定生效版本。

## v2 契约开关

两项默认关闭，设为 `2` 后启用。只在对端已支持相应契约时开启。

| 变量 | 作用 |
| --- | --- |
| `COGNARA_A4_CONTEXT_VERSION` | 使用 `a4.context-bundle.consumer.v2`，并按声明的输入执行正式指标和规则 |
| `COGNARA_SEMANTIC_QUERY_VERSION` | 使用 `c2.semantic-query.v2` 集合查询 |

上下文与正式执行：

- v2 读取失败时不回退 v1。工具新增 `include_optional`，以及成对出现的 `resource_revision`、`activation_revision`。
- `cognitive_execute` 接受 `{asset_id, parameters, dimensions, filters}`。`cognitive_execute_task` 的指标载荷为 `{parameters, dimensions, filters}`，规则载荷为 `{inputs}`。
- 派发前 F 重新读取 v2 输入说明，核对资产类型、参数名与类型、统计窗口、分组组合和筛选条件。D 仍独立校验。
- `DEFINITION_ONLY`、`FIXED` 窗口或带 `fixed_parameters` 的资产不派发。
- 旧的 `order_id`、`target_quantity` 指标调用和非 A4 标识的任务保持原路径。

集合查询：

- `cognitive_execute_relational` 接受条件树、投影、展开、排序和每页条数，单页上限 100。
- 续页只传 `asset_id` 和 `continue_from`。游标保存在服务端，仅在同一轮内有效。配置变化后须从第一页重查。
- 交给模型和消息记录的结果不含游标、配置、读取回执和摘要。中断恢复时同样处理。
- 缺少完整覆盖证明的否定查询结果不被接受。带 `field_item` 或 `offset` 的调用保持 v1 路径。
- D 返回 429 `RESOURCE_LIMIT_EXCEEDED` 时沿用现有规则，按结果未确认处理。

## 新资产进入应用范围

执行范围保持为“发布中的 `asset_refs`”与“G1 逐项授权”的交集，不按类型或业务域自动纳入。`scripts/fg-app-scope.py` 通过现有接口完成这一过程，提示词和工具不变。

```bash
export COGNARA_OPERATOR_TOKEN=<应用负责人凭据>
export COGNARA_ADMIN_TOKEN=<治理管理员凭据>   # 负责人即管理员时可省略
python scripts/fg-app-scope.py create --name 供应链联调 --model <模型ID> --asset <资产ID> --read-asset <资产ID> --user <用户ID>
python scripts/fg-app-scope.py create ... --apply
python scripts/fg-app-scope.py add --app <应用ID> --asset <新资产ID> --apply --note "纳入新指标"
python scripts/fg-app-scope.py show --app <应用ID>
python scripts/fg-app-scope.py remove --app <应用ID> --asset <资产ID> --apply
```

- 不加 `--apply` 只预览。`--asset` 授予读取和执行，`--read-asset` 只授予读取。
- 新增时先保存草稿并通过发布检查，再授权和发布。检查失败会还原草稿。中途中断后用相同参数重跑。
- 移除时先撤权再发布。用过该资产的历史回答随之不可见。
- 草稿有其他未发布修改时拒绝执行。
- 规则依赖的指标也要加入范围并授予执行，因为 D 会逐项核验依赖。
- 尚未就绪的资产可以纳入，脚本给出警告。

`/dev/apps` 仍是占位页，界面入口待 #476 确定。

## 联调应用与受限身份

`create` 拒绝 `validation-only` 和未配置凭据的模型，使用不含具体资产的通用提示词和五个受控工具。

```bash
export COGNARA_RUNNER_TOKEN=<应用使用者凭据>
python scripts/fg-app-scope.py run --app <应用ID> --cases cases.json --out records.json
```

`cases.json` 为 `[{"id": "T01", "question": "..."}]`。每题使用独立会话，记录回答、工具结果、执行号和证据。脚本不判定对错，记录含业务数据，应按数据要求保管。

仅北厂身份尚未建立。G1 的资产授权只接受 `east` 范围，按厂限定的数据范围依赖 #488。范围可用后，为该用户单独授予 `application.use`，并用其凭据执行 `run`。

## 执行结果与证据展示

回答消息新增可选字段 `tool_outcomes: [{kind, status, execution_id?, asset_id?}]`。`kind` 为 `DISCOVERY`、`CONTEXT`、`EXECUTION` 或 `SERVICE`。有执行结果时 `status` 沿用 D 的取值，否则为：

| 状态 | 含义 |
| --- | --- |
| `NO_MATCH` | 可见范围内没有匹配资产 |
| `DENIED` | 无权访问 |
| `UNAVAILABLE` | 不存在或不可访问 |
| `NOT_READY` | 不具备执行条件 |
| `CONFLICT` | 版本、分页依据或覆盖证明冲突 |
| `REJECTED` | 请求被执行方拒绝 |
| `FAILURE` | 读取 A4 时发生故障 |

模型参数错误只交回模型修正。消息因撤权被隐藏时，该字段一并移除。

对话页在回答下方列出每次执行的状态和执行号，并可展开证据。规则的“无法判定”、指标的“结果未知”和“查无结果”分别显示。只覆盖授权范围的空结果不会显示为全局查无。证据只展示业务字段，执行号不一致时不展示。同一轮中较早的执行按各自的资产核验证据权限。

## 本地检查

```bash
go build -C backend/platform -tags=nomsgpack -o /tmp/cognara-dev ./cmd/cognara-dev
python scripts/smoke-fg-execution.py --binary /tmp/cognara-dev
```

该检查中的 A4、D 和模型都是夹具，只验证 F/G 接线。加 `--serve --port 8080` 可在浏览器中手工查看，用 `demo-user` 打开“执行链联调”。
