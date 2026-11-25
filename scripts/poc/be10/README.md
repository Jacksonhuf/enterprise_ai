# POC-ONTOP-01 固定数据组件路径

本目录为 BE-10 隔离环境材料。现阶段可执行离线产物生成。真实 DB、凭据、启动和连接分别走 BE-10 专项批准。

## 离线生成

在项目根用现有 Python。输出目录为尚未创建的隔离工作子目录。

```powershell
$env:PYTHONPATH = (Resolve-Path ./backend/src).Path
$env:PYTHON_DOTENV_DISABLED = '1'
.\.venv\Scripts\python.exe -B -m scripts.poc.be10.run prepare <workspace-output-directory>
```

生成 `mapping.obda`、确定性派生 `ontology.ttl`、摘要清单和五条固定查询。夹具为合成 A5 结构、确切 B1 成员和 C1 数据源引用。现场官方候选分发为 Ontop 5.5.0 CLI，已有 Connector/J 26.10.0，须在批准运行后记录退出码和版本。Windows CLI 的配置参数使用同卷相对 POSIX 路径。官方端点支持 `application/sparql-query`。 [Ontop CLI](https://ontop-vkg.org/guide/cli) · [5.5.0 请求实现](https://raw.githubusercontent.com/ontop/ontop/ontop-5.5.0/client/endpoint/src/main/java/it/unibz/inf/ontop/endpoint/controllers/SparqlQueryController.java)

## 批准后执行

专项批准的本机交互执行器为 `python -B -m scripts.poc.be10.isolated_run <workspace-output-directory> --approved-isolated-run`。它验证目标和 SQL 摘要，经本机遮蔽输入建立隔离对象，运行真实测试，并在终态停止本次 Ontop 进程、锁定新账号、写出脱敏回执。按当前专项条件选择新的输出目录与空闲目标。

1. 按专项申请核对实例 UUID、隔离 schema 未被使用、账号权限和运行版本。仅在 `ecp_be10_facts` 执行 `fixture.sql`，独立核对四行固定数据和 SELECT 权限。
2. 通过批准的启动器把只读账号、凭据和 `ontop.properties.example` 的非敏感配置交给 Ontop。工件以清单摘要核对。先运行 `validate`，再在隔离进程启动 `endpoint`，关闭 portal，固定 `127.0.0.1:18710`，验证实际进程监听和网络隔离。工作目录限本次产物。失败即停止并记录脱敏分类。
3. 在仓库根执行以下命令，替换参数为实际获准的工作目录、摘要、版本、实例引用。该命令会调用真实 Endpoint，且须位于同一获准隔离范围。

   ```powershell
   .\.venv\Scripts\python.exe -B -m scripts.poc.be10.run probe <workspace-output-directory> --loaded-bundle-digest <digest> --ontop-version <version> --instance-ref <instance> --approved-isolated-run
   ```
4. 核对独立预期。类型端点 A 可见 1、2，B 可见 3、4。A 布尔值为 true / false。A 许可边只有 1→2，2→3 被范围挡住。B 计数为 2。记录每条查询生成 SQL 的行约束和独立数据库对照，覆盖关系源及目标、聚合和保留一条未授权行的负测。仅看返回结果不足以证明 SQL 下推。隔离验证实例的 SQL 诊断需单独确认，保留脱敏查询结构和判定。
5. 使用经批准的第二个不可变部署做坏配置测试，复核原有效实例。同依赖的失败切换应保留原引用。再验证新上游修订或撤销后旧引用失效。带 G1、D2、G2 和 A4/BE-08 的联合试验需要正式提供方，并另行记录 D3/G2 与 C2 引用的对账结果。

`probe` 只核对合成数据组件结果。范围证明、正式 G1 接入与正式 C1/A5/A6 链需另有证据。所有数值属于本夹具预算。上线阈值、JDBC 取消、分页和结果大小由组件 PoC 实测确定。
