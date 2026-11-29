# R18/R19对话凭据返回与演示错误契约（2026-11-29）

## 范围

- 验收台“直接提问”的确定性演示；
- 对话凭据面板打开、返回和搜索状态清理；
- 演示客户端到D/E的错误信封与缺失数据解释；
- 测试数据隔离。

本次不修改F/G产品路由、真实身份、A-E提供方权限或生产数据链路。

## 前置问题

本地浏览器曾显示：

```text
执行失败：INTERNAL_ERROR —
```

复核确认不是ATP计算回归。启动时演示客户端仍指向旧`8033`端口，临时数据目录也未复制
业务CSV夹具；前者使请求落到来路不明的空500响应，后者会让指标返回EMPTY。按隔离要求
设置同进程`DE_BASE_URL`、临时`DE_DATA_DIR`、显式数据夹具和`DE_FG_DOWNSTREAM=rules`
后，`SO1001`正常返回：

```text
订单 SO1001：无法按期交付；最早可承诺 2026-04-10，缺口 160 件
```

对应4次D执行和4份证据。

## 实现

- 将FastAPI `{"detail":{"error":...}}`归一为演示任务失败信封；
- 空响应、非对象响应、HTTP错误和连接失败均返回非空、稳定的业务说明；
- `DELIVERY`、库存、订单状态和文档路径在读取`data/detail/rows`前先处理
  FAILED/EMPTY/非对象数据；
- `_err_text`在提供方未给消息时使用固定、非空的复核提示；
- `test_demo.py`使用临时目录复制受版本控制的CSV夹具，并禁用本机真实LLM密钥兜底；
- 新增错误契约pytest，覆盖错误信封、畸形响应、连接失败和空消息。

## 浏览器验收

本机隔离uvicorn监听`127.0.0.1:18034`，使用Codex内嵌Chromium加载验收台：

1. 打开“直接提问”，执行“SO1001 还能不能按期交？”；
2. 页面显示4步、4条凭据和无法按期交付结论；
3. 默认打开第1份凭据，标题为“这条回答的依据”；
4. 点击“← 返回”后恢复“还没有选中证据”；
5. `evSearchOut`中的“已载入”同步清空。

## 自动验证

```text
test_demo.py: PASS 25 项 / ALL GREEN
test_demo_errors.py: 6 passed
unittest discovery: Ran 407 tests / OK (skipped=3)
ruff: target files passed
compileall: passed
```

## 边界

- 数据为仓库内版本控制的合成CSV；
- G1/C2为本地受控/Mock能力，不是生产提供方；
- 验收对象为D/E验收台，不是Figma产品页的最终像素签收；
- 真实身份、真实A/B/C、商业模型、MySQL/PITR、多实例、SLO和联合UAT仍开放；
- R12、R18、R19、R20、R21、R22不得据此关闭。
