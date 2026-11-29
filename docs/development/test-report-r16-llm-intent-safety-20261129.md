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
