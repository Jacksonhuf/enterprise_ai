# R20 MySQL 连接池配置与性能复测（2026-11-30）

## 变更

`OpenMySQL` 原先把连接池固定为：

```text
MaxOpenConns=4
MaxIdleConns=2
```

现增加可选运行配置：

```text
COGNARA_MYSQL_MAX_OPEN_CONNS   default 4, range 1-256
COGNARA_MYSQL_MAX_IDLE_CONNS   default 2, range 0-256
```

约束：

- 非整数、越界或 idle > open 时 `OpenMySQL` 明确失败；
- 默认值保持原行为，不擅自改变生产连接预算；
- 连接生命周期仍为 30 分钟；
- 超时仍为 connect/read/write 各 5 秒。

新增纯配置单元测试覆盖默认值、16/8 覆盖及六类非法配置。

## 真实 MySQL 复测

环境与 R20 MySQL 8.4 矩阵一致。

### 16/8

```text
32 workers → 14.752972247s  PASS (<15s)
64 workers → 29.525952779s  PASS (<30s)
96 workers → 47.523733876s  FAIL (>45s)
```

### 64/32

```text
32 workers → 17.778164876s  FAIL (>15s)
```

更高连接数没有单调改善，说明 Docker Desktop/WSL/宿主端口链路、连接建立和本地环境抖动
仍是显著因素；连接池不是唯一瓶颈。

对消息读取路径复核后确认：

- 产品消息表已有 `(tenant_id,session_id,ordinal)` 唯一索引；
- 单次请求先做租户内 Session 归属校验，再按 `ordinal` 读取有限消息；
- 消息产物使用一次批量查询，不存在逐消息 N+1；
- 未发现需要为本轮门禁修改的明显全表扫描或无界查询。

因此没有为了通过墙钟门禁而改写正确查询或改变返回语义。

使用 16/8 重跑默认 R20 MySQL 烟雾：

```text
TestR20Schema8RunbookDefaultSmoke → PASS 35.858s
```

## 结论

- 连接池现在可按部署环境配置并严格校验；
- 默认生产值未改变；
- 16/8 在当前隔离环境改善 32/64-worker 档，但 96-worker 仍超门禁；
- 64/32 结果反而波动变差，不能据此给出生产连接池推荐；
- 正式连接池容量和 SLO 仍需团队在目标环境定标；
- R20 保持开发中。
