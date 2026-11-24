# R14模型工具逐条执行查询测试记录

日期：2026-11-24（北京时间）；基线main@e938f5e（PR191）。

新增只读接口POST /api/v1/sessions/{session_id}/tool-executions/lookup，请求{}。
接口及状态定义见fg-ae-contracts.md同日补充。R14整项仍开发中。

## 验证范围

- 既有模型协议夹具真实调用服务并丢失响应，Mock/真实D/E与JSON/SQLite四组合重开存储。
  新接口重复查询COMPLETED与UNKNOWN，原检查点不改写、不解锁，不追加消息或再次执行业务。
- SQLite重开后的服务/直接执行两个原凭据逐条查询，Mock使用BASIC_METRIC，真实D/E的rules夹具使用BASIC_RULE，验证原操作和摘要，
  两项COMPLETED；该组合由测试夹具种入两个检查点，用于独立验证lookup，不声称引擎会在
  已知不确定调用后继续执行直接工具。
- 同租户非所有者、外租户404；调用方伪造键400；服务查询前及查询中撤权403；指标上下文撤权403。
- 后续调用凭据无授权时整批在查询前拒绝；重复键、错误摘要/操作/Turn、缺发布/凭据409。
- 查询途中Turn改变409；提供方操作不符/非法状态502；损坏JSON沿既有连接器503。
- 返回不含原幂等键、摘要或工具结果；不触发模型请求，不生成最终结论。

## 运行结果

完整平台Go竞态回归通过：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -tags=nomsgpack -p 2 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

runtime 3.530s、API 56.208s、applications 1.606s，其余有测试包均通过；包含真实D/E、
既有SIGKILL矩阵及新增查询场景。模型查询四存储/提供方组合与直接执行组合均通过。
本批新增4项顶层查询测试，并扩展既有模型重开矩阵；不以测试数换算完成率。
D/E独立门禁通过：40 + 92 + 9 = 141项顶层测试，另9个subtests；R02矩阵通过。
首轮发现坏JSON用例错误预期502，连接器实际503；已按连接器现有契约修正测试预期，
没有改变连接器错误行为。

## 验收边界

模型为本地OpenAI协议夹具；未验证真实商业模型效果。查询完成不等于业务成功或模型轮次恢复。
本批真实D/E的rules模式不支持BASIC_METRIC（503），未用Mock指标成功冒充真实指标集成；
指标需后续接入integrated/C2提供方并核对输入契约。真实MySQL/PostgreSQL、生产多实例恢复和模型硬退出未在本批关项。PR192代码提交80b44c2的远端validation检查为queued（run45416962916）；
最终head仍须另核实。未将本地回归描述为远端CI通过。
