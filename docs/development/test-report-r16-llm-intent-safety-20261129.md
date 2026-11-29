# R16 真实LLM演示失败关闭专项（2026-11-29）

## 问题

新接入的真实LLM演示把模型响应直接当作对象使用：

- 数组或畸形JSON会在`.get`处产生500，而不是回退确定性演示；
- SERVICE/TASK缺少关键字段时可能继续执行或抛出未控制异常；
- 提供方连接异常被反复捕获后拼入最终错误，可能回显内部主机或异常文本；
- 没有限制模型响应大小。

## 实现

- 没有密钥时在调用提供方前直接抛出受控`LLMConfigError`；
- 提供方连接、状态码、JSON和字段异常最多尝试3次，最终只返回固定通用错误；
- 模型响应超过1MiB拒绝；
- 模型意图必须为JSON对象，且`kind`只允许SERVICE/TASK；
- SERVICE要求非空service_id、可选非空version、对象input/payload；
- TASK要求五项冻结能力之一、非空asset_id和对象payload；
- 模型JSON继续使用共享严格解析，拒绝重复键、NaN/Infinity和过深结构；
- API仍只捕获`LLMConfigError`并回退确定性演示，不输出提供方原始响应或密钥。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning -m unittest `
  tests.test_fg_llm_chat_safety tests.test_fg_admin_endpoint_guard
```

结果：11项通过。新增5项覆盖空密钥零网络调用、提供方异常三轮后固定错误、数组/缺字段/
未知能力/未知kind失败关闭、NaN拒绝及API回退不泄露模型错误。

完整discovery首次运行397项时，`context receipt`并发健康测试出现1次瞬时失败；该测试
连续单跑5轮均通过，第二次完整discovery再通过：

```text
Ran 397 tests in 91.746s
OK (skipped=3)
```

相关读写仍使用进程内RLock和原子替换；后续共享JSON写入已增加Windows瞬时
`PermissionError`有界重试，见
[R21 JSON原子替换瞬时占用重试](test-report-r21-json-replace-retry-20261129.md)。
这不能据一次全绿声称跨进程竞态已彻底排除。

`compileall`、`pip check`和`git diff --check`通过。

## 边界

- 使用Mock提供方测试，不代表真实DeepSeek鉴权、流式、限流或模型质量。
- 未实现跨进程密钥轮换、秘密管理或生产用量计费。
- R12/R16保持开发中或待外部联调。

## 2026-11-29 续修：自然对话提交覆盖安全门禁

后续自然对话/证据侧栏提交再次直接使用宽松`json.loads`并移除了意图结构校验。完整回归
重新出现数组意图500、缺字段KeyError、未知kind进入执行、NaN写入失败和提供方异常文本
泄露。本轮在保留自然`reply/brief`响应的前提下恢复：

- 1MiB模型响应上限与固定提供方错误；
- 严格共享JSON解析；
- SERVICE/TASK形状和能力枚举校验；
- 空密钥零网络调用；
- API确定性回退。

LLM安全与快照专项10项通过，完整discovery恢复为`401`项`OK (skipped=3)`。

## 本机真实TCP协议补充

新增loopback TCP提供方夹具，完整执行两阶段协议：

1. 意图解析请求；
2. 基于D/E结果的自然回答请求。

验证每个请求都使用当前`Authorization`、`response_format={"type":"json_object"}`、
`/chat/completions`路径，且不发送用户委托头。返回自然`reply`、侧栏`brief`、业务结果
和E路径均正确。该验证使用本机真实socket，不是商业模型或外部提供方验收。

LLM协议与安全专项现在为6项，完整discovery为`403`项`OK (skipped=3)`。

## `.env`密钥读取收紧

LLM环境文件不再搜索文件内任意`sk-`模式，而是只解析明确的`DEEPSEEK_API_KEY=`
赋值（允许`export`和成对引号）。新增：

- 1MiB文件上限；
- 密钥长度和空白/控制字符校验；
- 重复冲突密钥拒绝；
- 注释、其他设置和无关`sk-`字符串不得被误认成密钥；
- 错误不返回文件内容或密钥值。

LLM协议/安全专项8项、完整discovery`406`项`OK (skipped=3)`通过。
