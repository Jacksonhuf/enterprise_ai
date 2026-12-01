# 资产目录的 A1 和 B1 编制接口

开发者和管理员从 `/assets` 打开资产登记或本体模型表单。草稿下载仍可使用。

| 操作 | F/G 同源入口 | A/B 入口 |
| --- | --- | --- |
| A1 登记专业对象 | `POST /api/v1/cognitive/authoring/assets` | `POST /api/a1/assets` |
| B1 登记模型并导入指定版本 | `POST /api/v1/cognitive/authoring/model-imports` | `POST /api/b1/model-imports` |

A1 接收 `professional_ref`（`kind`、`object_id`、B1 的 `domain`）和 `owner`（`kind`、`subject`）。A1 核对专业对象及责任主体，返回 `asset_id`。重复登记同一专业对象返回已有绑定。

B1 接收 `domain`、`model`、`name`、`version` 和 `members`（每项含 `name`、`content_base64`）。原始字节交给 B1 计算摘要、校验并存储。返回包摘要、逐层校验和 `CANDIDATE` 状态。模型登记和版本导入是独立事务。TTL 校验失败后，模型登记可能已完成。使用相同模型标识和名称可继续导入，重用已有模型要求调用者具有该模型的读取权限。同版本、同字节返回既有记录。相同版本、不同内容返回冲突。

部署时，F/G 的 `ABC_BASE_URL` 指向可信 A/B 服务。网关校验角色，通过受保护的连接转发原始 Bearer 凭据。A/B 宿主使用 `bind_authoring(app, assets=providers.assets, models=providers.models, verify_bearer=...)` 安装正式凭据验证器，验证器须返回领域身份提供方认可的请求证据，并为 `build_abc_providers` 提供真实的 `responsibility_directory`。宿主装配缺失时，HTTP 入口返回 503。当前独立默认启动配置没有生产身份和责任目录装配。

边界依据 [A1 内部契约](../../modules/ontologymodel/contracts/BE-06_a123_asset_management_contract.md) 和 [B1 内部契约](../../modules/ontologymodel/contracts/BE-03_b1_business_semantic_contract.md)。
