# T04-05M ABC 综合知识依赖与真实业务事实供给闭环执行报告

2026-12-13 · Asia/Shanghai · 窗口 2 · DEV_ONLY

[本轮任务](../05-codex-tasks/T04-05M_ABC综合知识依赖与真实业务事实供给闭环实施任务.md) · [统一清单第 6 节](../05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md) · [复验与撤销](../../../scripts/initialization/supply_chain/README.md) · [持久状态](../../../scripts/initialization/supply_chain/CURRENT_STATE.md)

## 1. 结论与集中审批记录

第一阶段的正式知识与局部消费、第二阶段的限定事实供给已在本机获证。SC-02 预计可用 160 EA，样板缺口 20 EA。SC-03 四证真实读回，独立核算 24 EA，未证两场景同一需求。SC-05 必要边已覆盖，条件仍 PENDING。三者均未执行真实 D。未启动第三阶段、收口或团队发布。

开工核对根及模块指令、模块 Index 与现行平台基线、A §2.4–2.7、B §3–6/8、T04-03 差异及 IF、04C 与 05G/H/I/K/L 记录、LOCAL_HANDOFF、manifest、coverage、种子及独立 oracle。采用原 Windows USER 和 APPLICATION 双身份，原期限至北京时间 2027-01-11 15:53:44.696，撤销或先决条件失效提前关闭。初次沙箱进程视图不能证明 Java 离线，在原会话查明两个已有宿主。串行锁冲突后等原操作释放才继续。未重启旧槽。

| 组 | 本机决策与实施 | 限制及替代处理 |
|---|---|---|
| M-AP1 | 本人为本机专业负责人。先查历史，候选写入、METRIC、RULE、B3 分组专业确认、A1 绑定与 A3 责任、A6 生效、A4 读取分别获证。下表 12 项均为审核修订 1，生命周期事件 0 → 1，独立读回。 | 未批对象留草案。正式撤销另批，历史只追加。B2、B3 复用各自专业服务及审核接口，证明为可撤销的本机 DPAPI。 |
| M-AP2 | 两个只读身份、四项 C1 资源、独立库存 Mapping 及运行槽依次审批。补充审批另一份图清单，仅增加精确 ID，原清单不变。 | 无对应 B1 属性的合同版本、许可、用途等仅作有类型的原生 RuleFact。不改 TTL。未采用越权扩读 05F 清单的方式。 |
| M-AP3 | 本人为来源责任人。固定批次、单日窗口、日期、单位及双主体贡献范围独立确认。库存来源、运行读权与图来源分开。 | 仅固定本机样本。其他批次及切片需重新证明。订单与库存不推定同源。 |
| M-AP4 | 同意内域 JSON 可选扩展，新修订保留历史。 | 未改库表与公共契约。回退旧程序前隔离扩展修订。新共享环境、数据修订及正式回退另批。 |

本机确认分阶段核对具体对象与摘要。写入窗口最多 30 分钟，有效读回另受原授权控制。无明文凭据、身份标识或审批原件。未批准其他业务动作。

## 2. 专业闭包与真实 A4 读回

复用 B1 supply-chain/supply-chain@1.2.0，A1 ce642777c51940fba9c8327f066ab6e2，摘要 00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b。05I otd@1 及 05L 经验、行动建议保持有效。新建 7 个 ID、追加 3 项修订、直接复用 2 项候选。精确引用经 owning service、专业证明和 EffectiveVersions 核验。

| 精确专业版本 | 定义 SHA-256 | 业务依据 |
|---|---|---|
| projected-availability@2 | ac9513bbe1d8ece9841a462988922344383684f069630c0b6e4b0399dbe98e90 | 现货、预留、在途三集合 |
| alt-equivalent@2 | b462da4ee60920f6dc1a3d087996b5e2cd4eb7bf159d045d6a913fd0c9c2f070 | 净量乘以倍率 |
| bom-demand@1 | 29c8861e58b3f1fa7bb68d59645255242829dd6b6e549d2c7108bd1fa600100c | 路径用量及损耗 |
| shortfall@1 | 4a480f6786030d67c588755c2a6f68bf60275e9ad38927921eac0e2db3dbd932 | 非负差值 |
| bom-validity@1 | a7eb90a114ad0b483a5f78948cc0eb40e75a4746e3c1892cdb47790fd92cc3a7 | 唯一有效生产 BOM |
| stock-sufficient@1 | b95b9054fa75cbf4038c7c143368fa3f4c1d1f71ffa775373feee2cbc361f176 | 预计可用量与需求比较 |
| cert-validity@1 | 921c472c31ba9485e5bb0b9339679ba794de89ede894b4da9fa5a2b01b028e8e | 沿用原修订，资格与认证 |
| contract-allows@1 | ae36ac9b49074f83dc06622beedea253bca0957f2d99adccb0a3697f76f7e6d3 | 沿用原修订，唯一适用且许可 |
| cr03@2 | a0a35bb714405a7ff234265b6635654e444dac7cec4717df5c677d0fbf91abea | 绑定 alt-equivalent@2 及两项规则 |
| root-cause@1 | 63f2a252d2d312c3186193c271d18072539e86b12ad92de3f792d8e7edc4a303 | 判断，引用预计可用 |
| select-alternative@1 | 1c6d5bb8035ae99787d4c5aca6a4afc527b7db238dc4398efe6fbdd98e229eba | 决策，资产级必要 cr03@2 |
| readiness-method@1 | 62a1fb5b15f9b5186eeeb41f98729c7e46a45757c866485f63066e868f29673a | 方法，保留原 S01–06 位置 |

| 对象 | A1 | 审核证明引用 |
|---|---|---|
| projected-availability | 08fa89d1d57c4634ad01eea8bbb71ee9 | dev.review.4503f01c4beeb3e249fb046c255c267e52000eb1d40c95fd |
| alt-equivalent | 540eb1150e3448c8807bb865ddedf4ad | dev.review.5bc2c3c62cf53243157659a82251b061e5edf42cc1946381 |
| bom-demand | 5d2cbfe00b144c1987fdfc93ca678fa5 | dev.review.a948e2f7ce28a99aa8666300bc5103c75cb7c582e2544f8e |
| shortfall | be7b8db45cb74889a767f281dcefe160 | dev.review.13e466e17a8b30c8357e6bc396272a553726b2a91c6e66ef |
| bom-validity | 6a3d6b2c2f1f4946be18e8e57f8329bd | dev.review.e2e8b39bbb86e7730d15da6a11e1a391bf072a02f3aac608 |
| stock-sufficient | 49bb2b04dbdc4ce19448a2cf441d56d4 | dev.review.2e90a3542ef4c1f528e86958d9a5e6d4f1d038449ca0259b |
| cert-validity | 5859ac03a33647b5858043436d5ed15a | dev.review.71b25fe3e92c70a9e9f96b4dfa3c52378824075d4f88444f |
| contract-allows | db56d61c700e4ae6aedd76915a2ca59e | dev.review.cddc101bf4fb4b4f04dc24cd68f804454f26a552fe916524 |
| cr03 | e311e917002c40b9b7629c4b8c80581d | dev.review.5f542d35da68b89c9df7154cbac99bf2914b1523ecc3aba9 |
| root-cause | 3f09a934cebc47e29a652f36290d04ee | dev.b3.3cbe3efab2507324f7fe67e3043afb3d15bc1dde6a53247d511e555a2d4eea8a |
| select-alternative | 4ce8844b122e430ea6dd41892383cafa | dev.b3.b5c0f1168e3fcaa2d5eccf1f3590668463143e226a1e144c790b0c3f72b26603 |
| readiness-method | 01f35fe8773846a6b24fb160a02f1b34 | dev.b3.292d21de68d7e7f3ed1a63ac29c946eba9a82a37f1027ee1d8e281c45373dda5 |

保留的 @1 摘要如下。旧库存及等效量缺结构化计算，旧 cr03 精确引用旧等效量。没有替换历史正文或推定旧版已生效。

- projected-availability 086e0d5bfc678dce6f6f805b3b7521c04f70c9cbccc54657856b4983c16e5c30
- alt-equivalent 3f948829eed8e48bb111bff709c582e603bda07a8706fd0b7caab4e34f2e5563
- cr03 aee3d57263c507b9bca7de013ceca3e4cdda196764d7416eb11e4513389cb9a9

B2 的 QuantityCalculation v2 约束有序、有限、不同名的操作数，当前四个定义均为 decimal 4 位，缺失 UNKNOWN。声明分别对应独立求和后加减、净量换算、路径乘积求和、非负差值。校验规则引用尺度及获批 FACTS 集合名、粒度、时间角色和单位。未附带公式执行器。未声明字段的旧版不写入新键。consumer.v1 无法保真时明确拒绝。HARD、Strong Kleene 为本次正式口径，REQUIRE_COMPLETE 仅显式选用。BOM 唯一性、路径运算和条件判定缺真实执行证明，不能从正式登记推断已经可执行。

A4 通过 Discover → read_context → get_context_bundle，按精确资产、修订、摘要和生命周期定位，跨根按引用去重。首次全目录发现超出 2 秒限制，改按 B32_METHOD 真实发现 1 项，未调高预算。范围摘要 8373282664be7efb2285d24dbebc86500d206fa168014df1cf14a86ce7a23bef。

| 选择 | 内容 / 关系 | 声明覆盖 | 观察 |
|---|---|---|---|
| readiness-method S04 | 9 / 13 | PENDING | 前置 S01–03 和 supply 视角齐全。method 层 B1 BOMHeader 及五项必要 B2 均包含。S04 的 cr03 条件未判定。 |
| root-cause | 3 / 3 | COVERED | 正式判断可读。 |
| select-alternative | 9 / 18 | INCOMPLETE | 原深度 2 保持，单根触限。 |
| 决策及 cr03@2 两根 | 16 / 18 | COVERED | 显式补根，保留必要依赖。 |
| S05 及 supply-risk | 11 / 15 | PENDING | 选择经验可选边，决策条件仍待判定。 |
| S06 及 follow-up | 13 / 16 | COVERED | 选用行动建议，无行动权限。 |

S04 内容及关系摘要 6420db8e1c548e82876f97ae86af22e25e60451fa7eb43b6898905d23b883528。决策双根 d0a45fed899d1f6c6b29909461b22945b9b3ffa79a91a20aa03591105c7a9dfb。仅 AUTHORIZED_ONLY，执行 UNKNOWN。分别去除任一主体至 bom-demand 的必要边均拒绝。条件未经受信判定不提升为必要，RELATED 仍归 A5，未把步骤引用移动到方法公共层。五类知识均有正式读取，未引入 E 节点。

### 41 项分层

按 knowledge/seeds.json 的原 ID 和 order.json 对账。41 项均保留源版本 1.0.0、PENDING。以下按本机已获证的最高阶段归类，种子版本、专业修订与 A6 事件修订分开计。

| 类别 | 本机阶段 | 去重 ID |
|---|---|---|
| B2.1 | 草案，未获登记证据 | otd-term、atp-term、bom-term、readiness-term、customer-grade、on-hand-term、reservation-term、inbound-term、available-term、safety-stock、bottleneck |
| B2.2 | 已登记、已审核、已生效 | otd、projected-availability、alt-equivalent、shortfall、bom-demand |
| B2.2 | 草案 | delivery-deviation、on-hand、reserved、effective-inbound、current-availability、net-hours |
| B2.3 | 已登记、已审核、已生效 | cr03、cert-validity、contract-allows、stock-sufficient、bom-validity |
| B2.3 | 草案 | delivery-exception |
| B2.4 | DEFERRED | order-process、purchase-process、substitution-process、readiness-process |
| B2.5 | DEFERRED | delivery-policy、stock-policy、quality-policy、substitution-policy |
| B3.1 / B3.5 | 已登记、已审核、已生效 | supply-risk、follow-up |
| B3.2 / B3.3 / B3.4 | 已登记、已审核、已生效 | readiness-method、root-cause、select-alternative |

已登记有证 15 项，均有本机生效版本，0 项仅候选。另有延期 8 项、草案 18 项。projected-availability、alt-equivalent、cr03 取 @2，历史 @1 保留且不重复计数。B1 另计。计数用于核对清单，查重范围限获权目录及目标键，未对库中其他主体资产作不存在断言。

## 3. SC-02 真实多集合供给

开发宿主将 MetricSourceReader 与 B2Service.plan_metric_acquisition 接至 FactPortProviders.bind，沿 C2Service.execute_verified_facts 的 resolve、read、record 复核。复用 abc_provider 可选接缝，未改共享入口默认行为。业务键和样本固定在本机配置及验收代码。C2 通用投影按正式 A5 和配置语义项匹配唯一资源根，不拼接其他根。

### 资源与运行证据

两个专用回环身份分别限制为各自两张表 SELECT。ERP 原始 REFERENCED 与平台 HELD 对应，来源和资源均为修订 1。C1 原生结构与 readiness 已核。

| 来源与资源 | 业务键 | 原生 SHA-256 |
|---|---|---|
| t04-erp-stock-source / t04-erp-inventory | inventory_id | 7e622de28370e0ac39af2d14b35c8a2b7ef6db169eb6e6f469550ab3fbe602b7 |
| t04-facts-stock-source / t04-facts-inventory | inventory_id | 7e622de28370e0ac39af2d14b35c8a2b7ef6db169eb6e6f469550ab3fbe602b7 |
| t04-erp-stock-source / t04-erp-inventory-inbound | inbound_id | b584c13f1aa4cba49f108d4c3f6a152cc5086a7c4d4e31bf3feb62036f298d5b |
| t04-facts-stock-source / t04-facts-inventory-inbound | inbound_id | 91d4a8e58d16f6668fa667d64042c51887389192118c0e95d6833959794f2999 |

在途原生注释有差异，分别核验两侧，未强制改成相同指纹。库存和在途沿原有 Inventory、InTransitItem 与 example.invalid 模板。无重载。

| 对象 | 实际结果及摘要 |
|---|---|
| A5 t04-stock-facts | 候选修订 1，正式代 0 → 1。a5.release.t04-stock-facts.1。a1730b3c0c29f3fbae8c1cfd19bb789ae8f28d6b95cafe790aa2fcd37f8bf115 |
| A5 持有结构 | 848d76854d42389d96bce28118b9a8349b61efbe3abec816b33e188717ae4f6d |
| C2 同名独立槽 | 空 → 1，PREPARED → VALIDATED → ACTIVE，末修订 1。41aed23f540f5722f64e96e3512f934fcb03397a5f20b84eb5766733e09269d9 |
| Ontop 5.5.0 OBDA | 580847816963f070c4fb3edc3765c922e09d11f0da7233b3de041ea83c603a25 |
| 部署绑定 | 9fbfed1abd1dad23ac0585b1bddec98499e6f91f16040893e70c6ee6f993062d |
| 激活证据 | local.audit.0f9d3f2a0f31937992e92a758780264a8b8212193377a1c74bd8118ed172a63f |
| 批次 t04-sc-20260601-v1 固定来源 | 1146ef6ad9fe6d25d40f6b81627606f767a9654d35576e17a1b02e99769e9528 |
| stock-M002 计划 1 | ec9bfef891dba9573dfa39b0a1f99776f676e8a2b7dffb5ed563922a3b1eae02 |
| stock-M005 计划 1 | 4c6c7f471256579151e31212363a81701d1f390c88c00946270988f6d34a5871 |

仅 P-N、EA、ITEM_PLANT / OBSERVATION，UTC 2026-06-01 零时至次日零时左闭右开，需求日 06-10。分别用只读一致快照枚举原始和持有表，经比对封存，不从语义返回页生成覆盖。键、有序内容摘要、单位、观察、版本、授权贡献和每页链由 C2 复核。独立审计有直读明细，业务结果只取自经部署核验的 Ontop。每次一键一页，核一行、工厂、LIMIT 2 和实际改写，不跨集合 JOIN 或按数量去重。M005 在途为空，由独立签发覆盖及空终页证明，无虚构在途查询。共同批次不保证多个连接或多个系统原子一致。

| 调用 | 集合及真实探针 | 整包回执 |
|---|---|---|
| dbcc6be858624c96aee61f7738248db1 | M002 2/2/3，7 次 | facts.0f4db59a7937f1c03ae78cf2833e3c30d24d4bc42c2fae59f17c82e4786bc876 |
| c49545eecdcf4a2284f4231800bf3e41 | M005 1/1/0，2 次 | facts.3a8b15752812aa9234b89828f5658579f8d0a7c901b2bdf2e7ab683c1377118e |

M002 的 INV-01/02 现货 120，原键独立核 OTHER_DEMANDS 预留 30。IN-01/02/03 仅 SHIPPED 或 CONFIRMED 且 ETA 不晚于需求日，合计 70。独立客户端算得当前 90、预计 160。以样板输入 180 得缺口 20。错误联接反例 3 × 90 + 2 × 70 = 410。未将 180 当作已供给需求量。每个计划均实测任一主体缺首项贡献、错计划版本拒绝，拒绝时读取次数 0。整包一次持久化，READ_VERIFIED 仅代表已核实的读取，最终复核失败仍不披露，已落盘记录保留。独立进程核两份回执。未签发通用任意切片或 RESULT 回退。

## 4. SC-03 独立订单样本

Neo4j Community 5.26.32，manufacturing-neo4j。17 项原始来源、137 行和图投影核验。复用 t04-supply-chain-graph@1 以及 05F 正向关系。原清单未覆盖资格与合同，另用 A5 t04-substitution-evidence 修订 1，代 0 → 1。经现行专业门禁批准，仍为图清单。以下六条扩展和原关系均有精确方向、节点、关系和字段约束。未在 C1 另建 Mapping。

- catalog.json 75e5113143eb2acadc231d056161adb09172398c00e9a5443c7c0e1ade1fb3fc
- 图投影 9f23b5ce7a402abd381de31f0b930af51aac341ed826f9cb7ac05b3b543cac65
- A5 候选 2fc892c9665fbd695f52bf4a22fbfd5c5561e3c998364054ece84678f4f58bf2
- 原生字段范围 83e6e52a9f7b41ce75ae7b5e727cf8f9f6d1afede19b54dc5064988eaa818867

| 关系 | 授权图读取证明 |
|---|---|
| has_line_alternative | 541a2db209398ed9416a7455d6f1b0eb59c915f1a4056cd418d9d2199a1e1f5a |
| alt_item_ref | 07b17a3530a820b80dc14961063b50acd727efc1260fed214271562f26ffccd2 |
| certification_for | 4bffd333c63fa6b4b9ce22a24e1bfda31cc3ee888b7e633870ddf1b5543e43b9 |
| qualification_item | 87033ae6cbfbce6fea014230b6447eda789607f358ca467062ca2433faeb65ae |
| qualification_supplier | 849353a531d8aba9c7dca867524b103bf2b7b896c387b5938db54503a4cb0901 |
| contract_customer | 4572a53feadb7046795731f4c123003f29c90026aa420b9cd2bfaad6bb0b5ec3 |
| contract_item | c7429168690bfba1af073ddb5a4ee8681009464ef1793b02f047b505af296b84 |

首次 issue 已完成本人核准和真实读取，M005 调用 2c00f1ed7a3e4b51980aa9550eb0dc99，facts.d63ee8a8d221dbd539dfd3774f09e1c2f5ee4b5299a824585295750ee00139a7。四证记录 four-0d6b6085a64a566e4b496b23b7cd718356132bdcd8730cb986127ff5049667c3。旧进程在记录后从 properties 取 alternative_id 引发 KeyError，退出 1，不能计为验收通过。修正为读取 C1 返回的独立节点键，未重签或改值。

新进程 verify 沿既有签发复验，调用 0edaee8e052848db865506d4e8611918，facts.c8c11550f5e4dc87caff3225e21f63164d97c5910392f8cebfa1351864729b98，four-7d19bf2fa55ae31aede225c2caaa3974f2ac4c7f5e7e10c0c6dfba6eeeb9c264。退出 0。独立核对 SO-001、C01、P001、P-N 订单及同批 ERP 覆盖，图查方向、属性、版本及来源，四证如下。

| 判断 | 获证输入 | 独立对账 |
|---|---|---|
| 替代适用 | BL-02 → ALT-01 → M005，P-N，APPROVED。2026-06-10 在 [2026-01-01, 2027-01-01) 内 | 真 |
| 等效量 | INV-07 48 EA，预留 0，有效在途 0，图倍率 0.5000 | 24.0000 EA ≥ 样本阈值 20，真 |
| cert-validity | QUAL-01，M005 / S01 / P-N，CERT-01 关联该资格，SUBSTITUTION，均批准且当日有效 | 真 |
| contract-allows | C01 / P001 / P-N 唯一有效 CT-01 / CV-01 v1，EFFECTIVE，许可为 1 | 真 |

真实组件供给和独立验收分别通过。独立客户端得到四真、SATISFIED。ABC 未计算业务判定或触发采购。组合依据限获批业务日和固定批次，不承诺跨 C1/C2 原子观察。未获 SO-001 与 SC-02 样板需求 180 的同链证明，不据此冲销缺口。

独立新进程 evidence receipts 退出 0。回读四个 FACTS 调用及两份四证记录，验证配置、观察、主体、请求、每集合计数、键和内容摘要、整包和集合引用、图关系集合及对应 M005 回执。两次四证关联同一来源和七项证明。该记录证明数据读取，业务验收以第二次独立核算为准。

## 5. 权限恢复与异常处置

1. B2 写入前仅 USAGE、b2_object 与 b2_version SELECT。写入时临时增加两表 INSERT 和 b2_object 的 UPDATE(domain_key)、UPDATE(current_revision)，实际锁定不再需要额外 object_id 更新权。逐项授权后用新连接核准列集合，finally 逆序四项独立回收，异常列表为空。新连接 SHOW GRANTS 与起始相同，角色 NONE，随后旧 OTD 复核也只见两表 SELECT 与 USAGE。05H 本次写权验证已履行。
2. B3 使用 b3_version，未改旧表。B3、A6 事件和两份 A5 的候选及发布写入按阶段临时 INSERT，回收核对起始授权。A1/A3、C1 走既有域连接和短时操作范围，未新增常驻写权。C2 保留原正常状态更新权限，两项新只读账号按运行需要保留。
3. 首次 C2 prepare 退出 1，清理校验报 Unexpected C2 permissions，发现槽表 UPDATE(last_revision) 残留。定向回收命令也返回 1，未据退出码推定恢复。后续实查授权和独立 status_check 确认常态，末修订 0、当前空，才在原窗口恢复派生，PREPARED 1 后复核回收。原因未获证。激活首次因与 A6 同名确认冲突而停止，独立 stock-activate 确认后成功。库存常驻宿主在改名之前启动，不能假定该进程已监控新文件名。应用访问校验新证明，宿主撤销须核其配置级控制和实际监听。未人为停机。
4. 检查阶段曾遇本机装配缺少 consent、空集合类型不匹配和宽目录超时。分别补用已有本机确认、空覆盖的不可变集合和精确类型发现后复验。没有放宽失败关闭、授权或预算。未向共享环境开放，未重置任何已有资产。

## 6. 场景矩阵和后续边界

| 场景 | 真实证据 | 其余验收及状态 |
|---|---|---|
| SC-01 | 原 otd@1、t04-otd-result 代 1、C2 当前及末修订 1/1、四笔贡献绑定复核 | 沿用 05I 单 RESULT 75.00%，一次读取和回执，零业务明细、零重算。本次未新增 OTD 结果调用。SC-03 对订单的核对独立。 |
| SC-02 | 固定 FACTS 三集合和整包回执获证 | 需求假设、独立核算见 §3。实际 D 未验。 |
| SC-03 | 七项关系、三集合及正式规则依赖已获证 | 四真及反例分别是独立验收和隔离测试。无执行许可。 |
| SC-04 | 具备方法及 BOM 定义，部分库存与图切片 | oracle 的 P001 × 60、06-10，叶 M002/003/004 为 180/120/120，缺 20/0/0。仅隔离验证。后续需正式唯一有效 BOM、用量损耗路径、其余物料的获权库存及有界展开，保留歧义、循环和预算拒绝。 |
| SC-05 | 五类 B3、正式方法局部和跨根联合已过 | 受信条件判断与正式消费者未验。 |
| SC-06 | 本机双身份和独立来源验证仅限批准样本 | 异构业务键、单位、字段、其他模型限 CONTRACT_PASS。 |
| SC-07 | t04-work-center-shift-name 代 1、C2 当前及末修订 2/2，监听 BOUND | RT-01 顺序 OP-01、OP-02，净 7 小时为隔离预期。待路由、工序、班次时段与维护区间真实供给并核重叠扣减。 |
| SC-08 | 真实缺贡献、错计划版本、A4 必要边、原图范围拒绝 | 超时、故障、撤权、错页、部分回执、最终失效等用隔离测试，未注入实库故障。 |

旧入口复核时，05F 原图清单 t04-bom-line-alternatives 代 1，调用 0af809acb038459db5d8275e97739b15。三节点两边、正反向、双主体拒绝、范围、版本、预算及撤销测试授权均符合预期。05K 首次复验单根与双根 9 内容及 8 关系均通过，但末尾仍断言 cr03 在 A1 无对象绑定，退出 1。改为有绑定时在另行获权的 05M 宿主核验相同 A1、精确 @2、审核和生效修订，再验证原 @1 仍 NOT_READY。未提升原 05K 读取范围或更改公共接口。复验通过。05L 经验及行动建议分别指向 ItemSupplier 和 PurchaseOrder，联合 4 内容 / 3 关系，双主体拒绝通过。

05N 建议按已确认安排，场景 A 为六月 P-N / STRATEGIC OTD，场景 B 将 SC-02 与 SC-03 拆成明确的子输入，沿 SC-05 读取知识，另保留专项矩阵。分别记录真实请求、假设、来源、输出和错误。独立真实 ABC 客户端及扮演 F/D 的测试不算对端联调。E 按需。IF-003/005/008/009 的 Go 多根、decimal/v2、条件判断、D 运算及 rule_identities、G2/D3 仍待签认。共享审核来源、真实消费者 BLOCKED，真实 D/E/F/G、E2E、GATE2 为 NOT_RUN。

保留统一清单七项关闭条件。T04-RISK-01 的 DPAPI、ACL、迁移及恢复，T04-RISK-02 的最终复核窗口与跨域并发控制均 OPEN。显式图 items 延期，Neo4j 账号级只读仍阻塞共享，05F 恢复及权限问题仍 OBSERVATION，实际系统重启或满期恢复未验，C1 文档及更广图语义延期。保留 O-B03–12 未决和 T04-G-01～04。05J、CAP-013/014、文档知识库联合消费专题延期。05O 正式基线、清理与统一提交推送另批。

## 7. 复现和测试

在模块根目录执行。主回归沿 05L 54 个文件及 4 个选择器，增加一个文件和一个专项选择器。最终收集 1226，1222 通过、0 失败、4 跳过、1 警告，退出 0。四项要求 BE-11 隔离 runner。新增文件单跑 17 通过，退出 0。BE-13/13-1 另 25 项全部跳过，退出 0，未启用专用隔离或升级环境。两组警告均为 Starlette TestClient 的 httpx 弃用提示，未装改依赖。

```powershell
$env:PYTHONPATH=(Resolve-Path backend/src).Path
$tests = rg --files backend/tests | rg 'test_(b1_contract|be07_a6_service|be07_a6_contract|a5_contract|a5_mapping|d01b_publish_enable|t04_c1_a5_structure|t04_a5_publish_gate|be10_c2_contract|be10_c2_runtime|int02_abc_provider|weknora_preprod_host|preprod_c2|trusted_host|opt03_trusted_a4_fixture|abc_val_(a4_context|scenario|workbench)|be08_integration_contract|t04_b1_local_activation|t04_metadata_foundation|be06_a123_contract|be06_a123_service|be09_a4_contract|t04_local_mapping|t04_local_runtime|t04_cr03_contract|t04_result_local|t04_metric_contract|t04_b2_metric_source|t04_b2_rule_readiness|be11_contract|be11_mysql|be12_discovery_contract|t04_local_daily|t04_c1_graph_access|c1_contract|c1_metadata|b1_semantics|be09_a4_service|a5_ontop_poc|t04_c2_fact_evidence|t04_c2_verified_facts|t04_c2_result_evidence|t04_c2_fact_ports|opt04_a5_read_connection|opt04_a4_provider|a4_consumer_bundle|t04_a4_shared_read|be13_context_contract|be131_b3_contract|b32_definition|a1_minimum_seed_a4|t04_b3_local_context|t04_integrated_supply)\.py$'
if (Test-Path Env:BE11_DB_RUN) {throw 'Disposable runner unexpectedly enabled'}
$tests.Count
./.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider $tests scripts/initialization/supply_chain/validation/test_initialization.py::test_otd_scope_before_output_and_no_eligible scripts/initialization/supply_chain/validation/test_initialization.py::test_stock_collections_and_bad_join scripts/initialization/supply_chain/validation/test_initialization.py::test_cr03_four_way_evidence_and_policies scripts/initialization/supply_chain/validation/test_initialization.py::test_professional_shapes_and_local_context scripts/initialization/supply_chain/validation/test_initialization.py::test_material_readiness_and_capacity_negative_cases
if ($LASTEXITCODE -ne 0) { throw 'Main regression failed' }
if ((Test-Path Env:BE13_DB_RUN) -or (Test-Path Env:BE131_MODE)) {throw 'Unexpected runner'}
./.venv/Scripts/python.exe -B -m pytest -q -rs -p no:cacheprovider backend/tests/integration/test_be13_mysql.py backend/tests/integration/test_be131_mysql.py
```

收集使用同一主命令增加 --collect-only。重点隔离场景含四证逐项假或缺、两种政策、未知适用、不适用、错误关联、供应商、单位与日期、重复合同、错摘要及 v1 拒绝、双主体隐藏目标、预算、局部选择与循环。技术失败不计为业务假。没有变更预期使测试通过。

真实脚本使用同一虚拟环境的 python -B -u -m scripts.initialization.supply_chain.local_02_〈模块〉 〈模式〉 --confirm-local-development，原 Windows 会话串行执行。下列是审计记录，写操作不得日常重放。

| 模块 | 执行与退出 |
|---|---|
| supply | enroll、validate、register、promote 均最终成功。authorize 已完成范围确认后宽发现触限，verify 精确发现退出 0。独立 effective 退出 0。 |
| stock | prepare_reads 含登记、publish 通过，prepare 异常及处理见 §5。独立 serve 常驻，validate 和 activate 最终退出 0，后续新进程验证 ACTIVE。 |
| collections | issue 最终退出 0，receipts 退出 0。 |
| evidence | publish 退出 0。issue 退出 1，原因见 §4。verify 及 receipts 均退出 0。 |
| 旧入口 | runtime inspect、result source、graph verify 均退出 0。context verify 首次退出 1，精确版本修正后退出 0。knowledge verify 退出 0。 |

## 8. Git 与文件范围

工作树 C:/enterprise-cognitive-platform，模块 modules/ontologymodel，分支 codex/t04-abc，共同目录 C:/team-project/.git。HEAD 864aaa7da24b1bcc665bca649336354cd75dcd06。起始 26 M、185 未跟踪，跟踪差异 +1739/−178。结束 26 M、191 未跟踪，跟踪差异 +1778/−178，含所有前序工作。完整起止状态保存在模块本地 .venv/t04-05m-start.txt 和 t04-05m-end.txt。未跟踪增量为 4 个本机脚本、1 个测试和本报告。git diff --check、变更 Python 语法、报告链接与摘要格式检查见交付复核。无提交、推送、清理、换树，无 D/E/F/G、前端、TTL、初始化包、oracle 或公共 Schema 变更。

本次文件范围如下。任务书为原件归档核对，摘要 d9adadff675911f1a56901ead0492dd50c6a48f715e6dce0fd7ce6254d764bdd。部分既有未跟踪文件继续增量开发。

- `docs/07-optimization/06-execution-records/T04-05M_ABC综合知识依赖与真实业务事实供给闭环执行报告.md`
- `docs/00_current_project_baseline_index.md`
- `docs/07-optimization/05-codex-tasks/T04-04_ABC增量开发任务与场景验收清单_候选.md`
- `scripts/initialization/supply_chain/CURRENT_STATE.md`
- `scripts/initialization/supply_chain/README.md`
- `docs/07-optimization/02-impact-analysis/T04-03_接口变更与跨模块协作台账.md`
- `docs/07-optimization/05-codex-tasks/T04-05M_ABC综合知识依赖与真实业务事实供给闭环实施任务.md`
- `backend/src/cognitive_platform/domains/b_cognition/b2_model.py`
- `backend/src/cognitive_platform/domains/b_cognition/b2_rules.py`
- `backend/src/cognitive_platform/domains/b_cognition/b2_service.py`
- `backend/src/cognitive_platform/domains/a_assets/a4_consumer.py`
- `backend/src/cognitive_platform/domains/c_resources/c2_reviewed.py`
- `scripts/initialization/supply_chain/local_02_knowledge.py`
- `scripts/initialization/supply_chain/local_02_mapping.py`
- `scripts/initialization/supply_chain/local_02_graph.py`
- `scripts/initialization/supply_chain/local_02_ontop.py`
- `scripts/initialization/supply_chain/local_02_result.py`
- `scripts/initialization/supply_chain/local_02_supply.py`
- `scripts/initialization/supply_chain/local_02_stock.py`
- `scripts/initialization/supply_chain/local_02_collections.py`
- `scripts/initialization/supply_chain/local_02_evidence.py`
- `backend/tests/contract/test_t04_integrated_supply.py`
- `scripts/initialization/supply_chain/local_02_context.py`
