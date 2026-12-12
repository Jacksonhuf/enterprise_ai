"""Supply-chain source schema and the column definitions shared by both MySQL artifacts."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    comment: str
    nullable: bool = False


@dataclass(frozen=True)
class Table:
    comment: str
    columns: tuple[Column, ...]
    foreign_keys: tuple[tuple[str, str, str], ...]
    unique: tuple[tuple[str, ...], ...] = ()

    @property
    def key(self):
        return self.columns[0].name


def table(comment, fields, refs=(), unique=()):
    types = {"key": "VARCHAR(50)", "text": "VARCHAR(200)", "code": "VARCHAR(30)",
             "qty": "DECIMAL(18,4)", "hours": "DECIMAL(10,2)", "int": "INT",
             "flag": "TINYINT(1)", "date": "DATE", "at": "DATETIME", "time": "TIME", "json": "JSON"}
    columns = []
    for field in fields.splitlines():
        name, kind, description = field.split(maxsplit=2)
        columns.append(Column(name, types[kind.rstrip("?")], description, kind.endswith("?")))
    return Table(comment, tuple(columns), refs, unique)


# Foreign keys here are the logical source contract. In both SQL artifacts shared
# tables emit only physical constraints whose target is also in the shared whitelist.
TABLES = {
    "plants": table("工厂", """plant_id key 工厂编号
plant_name text 工厂名称"""),
    "storage_locations": table("工厂库位", """storage_location key 库位编号
plant_id key 所属工厂
location_name text 库位名称""", (("plant_id", "plants", "plant_id"),)),
    "items": table("统一物料身份与角色", """item_id key 全局物料号
item_description text 物料名称
item_category code 物料分类
base_unit code 基础计量单位
is_finished flag 成品角色
is_component flag 组件角色
procurement_mode code 自制或外购"""),
    "customers": table("客户主数据", """customer_id key 客户编号
customer_name text 客户名称
priority_level code 客户履约等级"""),
    "suppliers": table("供应商主数据", """supplier_id key 供应商编号
supplier_name text 供应商名称"""),
    "finished_items": table("成品角色专用属性", """item_id key 统一物料号
item_description text 成品名称
item_category code 成品分类
safety_stock qty 安全库存数量
min_order_quantity qty 最小订单量""", (("item_id", "items", "item_id"),)),
    "component_items": table("组件角色专用属性", """item_id key 统一物料号
item_description text 组件名称
unit code 组件计量单位
safety_stock qty 安全库存数量""", (("item_id", "items", "item_id"),)),
    "customer_contracts": table("客户合同及适用产品版本", """contract_version_id key 合同版本记录号
contract_id key 合同业务号
version int 合同版本
customer_id key 客户编号
item_id key 合同适用产品
plant_id key 适用工厂
valid_from date 生效日起含
valid_to date 失效日起不含
status code 审核适用状态
allows_substitution flag 明确的替代许可""",
        (("customer_id", "customers", "customer_id"), ("item_id", "items", "item_id"),
         ("plant_id", "plants", "plant_id")), (("contract_id", "version"),)),
    "item_suppliers": table("物料供货资格", """qualification_id key 供货资格记录编号
item_id key 供货物料
supplier_id key 供应商编号
plant_id key 供货工厂
valid_from date 生效日起含
valid_to date 失效日起不含
status code 供货资格状态""", (("item_id", "items", "item_id"), ("supplier_id", "suppliers", "supplier_id"),
         ("plant_id", "plants", "plant_id"))),
    "quality_certifications": table("独立质量认证记录", """cert_id key 认证编号
qualification_id key 对应供货资格
valid_from date 生效日起含
valid_to date 失效日起不含
status code 质量认证状态
purpose code 质量认证适用范围""", (("qualification_id", "item_suppliers", "qualification_id"),)),
    "customer_orders": table("客户销售订单", """order_id key 销售订单编号
customer_id key 客户编号
item_id key 订购物料
quantity qty 订单数量
unit code 订单单位
requested_date date 订单需求日
committed_date date 订单登记承诺日，有效实际承诺使用 ATP
status code 订单状态
created_at at 建单时间 UTC
plant_id key 订单工厂
customer_grade code 由源客户生成的最小客户统计维度""", (("customer_id", "customers", "customer_id"),
         ("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id"))),
    "atp_commitments": table("订单有效承诺及实际交付", """commitment_id key 承诺记录编号
order_id key 销售订单编号
commitment_version int 同订单承诺版本号
committed_date date 该版本承诺日
actual_delivery_date date? 该版本对应实际交付日
committed_qty qty 该版本承诺数量
quantity_unit code 承诺数量单位
created_at at 生成时间 UTC""", (("order_id", "customer_orders", "order_id"),)),
    "inventory": table("物料库存余额快照", """inventory_id key 库存记录号
item_id key 统一物料号
plant_id key 工厂编号
storage_location key 库位编号
on_hand_qty qty 现有库存
in_transit_qty qty 该库位汇总快照在途，用于对账
reserved_qty qty 已预留数量
available_qty qty 当前余额现货减预留
reorder_point qty 补货阈值
last_updated at 快照观察时间 UTC
data_source code 来源系统标识
unit code 库存数量单位
reservation_scope code 预留包含的需求范围""", (("item_id", "items", "item_id"),
         ("plant_id", "plants", "plant_id"), ("storage_location", "storage_locations", "storage_location")),
        (("item_id", "plant_id", "storage_location", "last_updated"),)),
    "purchase_orders": table("采购订单首期单行", """po_id key 采购订单行编号
supplier_id key 供应商编号
item_id key 采购物料
ordered_quantity qty 订单数量
expected_arrival_date date 预计到达日
status code 采购状态
plant_id key 目的工厂
storage_location key 目的库位
unit code 采购数量单位
received_quantity qty 截至观察点已到货量
observed_at at 采购观察时间 UTC""", (("supplier_id", "suppliers", "supplier_id"),
         ("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id"),
         ("storage_location", "storage_locations", "storage_location"))),
    "inventory_inbound": table("独立在途余额", """inbound_id key 在途明细主键
item_id key 统一物料号
source_type code 来源单据类型
source_id key 对应采购行
expected_arrival_date date 当前预计到货日期
quantity qty 观察点未到货数量
status code 在途状态
plant_id key 目的工厂
storage_location key 目的库位
unit code 余额单位
observed_at at 在途观察点 UTC""", (("source_id", "purchase_orders", "po_id"), ("item_id", "items", "item_id"),
         ("plant_id", "plants", "plant_id"), ("storage_location", "storage_locations", "storage_location"))),
    "bom_headers": table("按工厂及生效期管理的 BOM 版本头", """bom_id key BOM 版本头记录键
item_id key 父项物料
bom_version code BOM 版本
plant_id key 适用工厂
effective_from date 生效日起含
effective_to date 失效日起不含
status code BOM 版本状态""", (("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id")),
        (("item_id", "plant_id", "bom_version"),)),
    "bom_items": table("独立 BOM 行", """bom_line_id key BOM 独立明细键
bom_id key BOM 版本头键
component_item_id key 子项物料键
quantity_per qty 每父项消耗量
unit code 子件用量单位
scrap_rate qty 用量放大比例，不是良率分母
line_no int 头内行号""", (("bom_id", "bom_headers", "bom_id"), ("component_item_id", "items", "item_id")),
        (("bom_id", "line_no"),)),
    "bom_alternatives": table("附着具体 BOM 行的替代资格", """alternative_id key 替代记录键
bom_line_id key 适用 BOM 行键
alternate_item_id key 替代物料
plant_id key 适用工厂
effective_from date 生效日起含
effective_to date 失效日起不含
status code 批准状态
substitution_ratio qty 每一替代单位可覆盖的原料单位
unit code 替代库存计量单位""", (("bom_line_id", "bom_items", "bom_line_id"),
         ("alternate_item_id", "items", "item_id"), ("plant_id", "plants", "plant_id"))),
    "work_centers": table("工厂工作中心", """wc_id key 工作中心编号
wc_name text 工作中心名称
plant_id key 工厂编号
wc_type code 资源类型
standard_capacity_per_day hours 日标准工时""", (("plant_id", "plants", "plant_id"),)),
    "work_center_calendar": table("工作中心日期容量", """calendar_id key 资源日历键
wc_id key 工作中心编号
work_date date 容量业务日期
available_hours hours 当天基础工时
maintenance_hours hours 经校验维护占用工时
overtime_hours hours 审核的加班额度""", (("wc_id", "work_centers", "wc_id"),), (("wc_id", "work_date"),)),
    "work_center_shifts": table("工作中心班次", """shift_id key 班次编号
wc_id key 工作中心编号
shift_name code 班次名称
start_time time 起始时刻
end_time time 结束时刻
available_days json ISO 工作日序号""", (("wc_id", "work_centers", "wc_id"),)),
    "work_center_maintenance_schedule": table("工作中心维护窗口", """maintenance_id key 维护记录编号
wc_id key 工作中心编号
maintenance_type code 维护类别
start_datetime at 维护开始 UTC
end_datetime at 维护结束 UTC
status code 维护状态
description text 维护描述""", (("wc_id", "work_centers", "wc_id"),)),
    "work_center_setup_matrix": table("工作中心有向换型耗时", """setup_id key 换型记录键
wc_id key 工作中心编号
from_item_id key 原物料
to_item_id key 新物料
setup_hours hours 换型占用工时""", (("wc_id", "work_centers", "wc_id"),
         ("from_item_id", "items", "item_id"), ("to_item_id", "items", "item_id"))),
    "routings": table("版本化工艺路线", """routing_id key 工艺路线版本键
item_id key 加工物料
routing_version code 工艺版本
plant_id key 适用工厂
effective_from date 生效日起含
effective_to date 失效日起不含
status code 路线状态""", (("item_id", "items", "item_id"), ("plant_id", "plants", "plant_id"))),
    "routing_operations": table("路线工序模板", """routing_operation_id key 工序模板键
routing_id key 路线版本键
wc_id key 默认工作中心
operation_sequence int 计划工序顺序
operation_name text 工序模板名称
standard_hours hours 模板标准工时""", (("routing_id", "routings", "routing_id"),
         ("wc_id", "work_centers", "wc_id")), (("routing_id", "operation_sequence"),)),
    "routing_alternatives": table("独立的替代工艺关系", """routing_alternative_id key 替代工艺记录键
routing_id key 主路线
alternative_routing_id key 替代路线
status code 替代工艺状态""", (("routing_id", "routings", "routing_id"),
         ("alternative_routing_id", "routings", "routing_id"))),
    "routing_operation_dependencies": table("工序模板依赖", """dependency_id key 模板依赖记录键
routing_id key 工艺路线版本
predecessor_id key 前置工序模板
successor_id key 后续工序模板""", (("routing_id", "routings", "routing_id"),
         ("predecessor_id", "routing_operations", "routing_operation_id"),
         ("successor_id", "routing_operations", "routing_operation_id"))),
    "production_orders": table("带 BOM 和工艺版本快照的生产工单", """prod_order_id key 工单号
order_id key 关联客户订单
item_id key 生产物料
quantity qty 工单数量
unit code 工单数量单位
plant_id key 工厂编号
bom_id key 采用 BOM 头版本
routing_id key 采用路线版本
planned_start at 计划开工 UTC
planned_end at 计划完工 UTC
status code 工单状态""", (("order_id", "customer_orders", "order_id"), ("item_id", "items", "item_id"),
         ("plant_id", "plants", "plant_id"), ("bom_id", "bom_headers", "bom_id"),
         ("routing_id", "routings", "routing_id"))),
    "operations": table("实际工单工序", """operation_id key 工单工序号
prod_order_id key 工单编号
routing_operation_id key 实际采用工序模板
wc_id key 实际工作中心
planned_hours hours 工时计划
actual_hours hours? 实际有效工时
status code 工序状态""", (("prod_order_id", "production_orders", "prod_order_id"),
         ("routing_operation_id", "routing_operations", "routing_operation_id"),
         ("wc_id", "work_centers", "wc_id"))),
    "operation_dependencies": table("实际工序依赖", """dependency_id key 实际工序依赖键
prod_order_id key 工单编号
predecessor_id key 前置实际工序
successor_id key 后续实际工序""", (("prod_order_id", "production_orders", "prod_order_id"),
         ("predecessor_id", "operations", "operation_id"), ("successor_id", "operations", "operation_id"))),
    "metric_results": table("OTD 固定切片的结果直读样板", """result_id key 结果样板键
metric_revision code 候选指标口径版本
plant_id key 固定工厂范围
customer_grade code 客户等级
period_start date 承诺日范围起始含
period_end date 承诺日范围结束不含
value qty 比例结果
unit code 指标单位
eligible_count int 有效已交付订单数
qualified_count int 准时有效订单数
observed_at at 来源观察点 UTC
observation_batch key 同源批次
time_role code 日期角色
grain code 结果粒度
contributor_scope text 来源切片标识，真实授权和审计另核验""", (("plant_id", "plants", "plant_id"),)),
}
