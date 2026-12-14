# LOCAL-01 仓库结构差异

比较 PRE-01 使用的原始建表定义、BE-04 七表定义和已审核的 1.0.0 SQL 工件。只比较结构。线上库的实际列、约束、外部消费者与精度仍由认证预检确认。

## 原始业务库

仓库定义由 25 张增至 31 张。新增 `customer_contracts`、`items`、`metric_results`、`plants`、`quality_certifications`、`storage_locations`。

| 同名表 | 候选新增列 | 候选移出列 | 同名列类型变化 |
| --- | --- | --- | --- |
| `atp_commitments` | `committed_qty`、`quantity_unit` | `capacity_snapshot`、`commitment_type`、`competing_orders`、`confidence_score`、`cost_impact`、`created_by`、`deviation_days`、`inventory_snapshot`、`reason_chain_json`、`risk_level` | — |
| `bom_alternatives` | `alternate_item_id`、`alternative_id`、`bom_line_id`、`effective_from`、`effective_to`、`plant_id`、`status`、`unit` | `alt_id`、`alt_item_id`、`approval_status`、`bom_item_id`、`usage_priority` | `substitution_ratio decimal(12,6) → decimal(18,4)` |
| `bom_headers` | `item_id`、`plant_id`、`status` | `parent_item_id` | — |
| `bom_items` | `bom_line_id`、`component_item_id`、`line_no`、`scrap_rate`、`unit` | `bom_item_id`、`child_item_id`、`level`、`phantom_flag`、`purchase_or_make`、`scrap_factor` | `quantity_per decimal(18,6) → decimal(18,4)` |
| `component_items` | `safety_stock`、`unit` | `base_unit`、`item_category`、`purchase_or_make` | — |
| `customer_orders` | `customer_grade`、`plant_id` | `order_priority`、`order_type`、`special_requirements` | `unit varchar(20) → varchar(30)` |
| `customers` | — | `account_manager`、`complaint_sensitivity`、`credit_limit`、`delivery_reliability`、`force_majeure_clause`、`max_penalty_cap`、`penalty_rate`、`penalty_threshold_days` | `priority_level varchar(20) → varchar(30)` |
| `finished_items` | — | `abc_classification`、`lot_size_rule`、`shelf_life_days` | `item_category varchar(20) → varchar(30)` |
| `inventory` | `reservation_scope`、`unit` | — | — |
| `inventory_inbound` | `observed_at`、`plant_id`、`storage_location`、`unit` | — | `source_type varchar(20) → varchar(30)` |
| `item_suppliers` | `plant_id`、`qualification_id`、`status`、`valid_from`、`valid_to` | `id`、`is_primary` | — |
| `operation_dependencies` | `dependency_id`、`predecessor_id`、`prod_order_id`、`successor_id` | `id`、`op_id`、`overlap_percentage`、`predecessor_op_id` | — |
| `operations` | `actual_hours`、`operation_id`、`planned_hours`、`prod_order_id`、`routing_operation_id` | `actual_processing_time`、`actual_setup_time`、`completion_percentage`、`move_time_hours`、`op_description`、`op_id`、`op_sequence`、`parallel_flag`、`process_time_per_unit_hours`、`quality_hold_flag`、`queue_time_hours`、`setup_time_hours`、`total_lead_time_hours`、`wo_id` | — |
| `production_orders` | `bom_id`、`plant_id`、`prod_order_id`、`quantity`、`routing_id`、`unit` | `actual_end`、`actual_start`、`bom_snapshot`、`confirmed_quantity`、`delay_risk_score`、`forecast_end`、`planned_quantity`、`priority`、`scrap_quantity`、`wo_id` | — |
| `purchase_orders` | `observed_at`、`plant_id`、`received_quantity`、`storage_location`、`unit` | — | — |
| `routing_alternatives` | `routing_alternative_id`、`status` | `applicability_condition`、`id` | — |
| `routing_operation_dependencies` | `predecessor_id`、`routing_id`、`successor_id` | `overlap_percentage`、`predecessor_routing_op_id`、`routing_op_id` | — |
| `routing_operations` | `operation_name`、`operation_sequence`、`routing_operation_id`、`standard_hours` | `op_sequence`、`routing_op_id`、`standard_process_hours`、`standard_setup_hours` | — |
| `routings` | `effective_from`、`effective_to`、`plant_id`、`status` | `bottleneck_wc_id`、`critical_path_ops`、`max_batch_size`、`min_batch_size`、`routing_type`、`total_lead_time_days` | — |
| `suppliers` | — | `average_delay_days`、`capacity_limit`、`geo_risk_level`、`lt_variability`、`moq`、`on_time_rate`、`quality_pass_rate`、`rush_lt_days`、`single_source_flag`、`standard_lt_days`、`supplier_tier` | — |
| `work_center_calendar` | — | — | — |
| `work_center_maintenance_schedule` | — | — | `description varchar(500) → varchar(200)`、`maintenance_type varchar(50) → varchar(30)` |
| `work_center_setup_matrix` | `setup_hours` | `setup_time_hours` | — |
| `work_center_shifts` | — | — | `shift_name varchar(50) → varchar(30)` |
| `work_centers` | — | `bottleneck_flag`、`efficiency_factor`、`overtime_capacity_per_day`、`overtime_cost_rate`、`utilization_target` | `standard_capacity_per_day decimal(18,4) → decimal(10,2)`、`wc_type varchar(20) → varchar(30)` |

## 平台事实库

仓库定义由 7 张增至 11 张。新增 `customer_orders`、`metric_results`、`operations`、`production_orders`。

| 同名表 | 候选新增列 | 候选移出列 | 同名列类型变化 |
| --- | --- | --- | --- |
| `atp_commitments` | `committed_qty`、`quantity_unit` | `capacity_snapshot`、`commitment_type`、`competing_orders`、`confidence_score`、`cost_impact`、`created_by`、`deviation_days`、`inventory_snapshot`、`reason_chain_json`、`risk_level` | — |
| `inventory` | `reservation_scope`、`unit` | — | — |
| `inventory_inbound` | `observed_at`、`plant_id`、`storage_location`、`unit` | — | `source_type varchar(20) → varchar(30)` |
| `purchase_orders` | `observed_at`、`plant_id`、`received_quantity`、`storage_location`、`unit` | — | — |
| `work_center_calendar` | — | — | — |
| `work_center_maintenance_schedule` | — | — | `description varchar(500) → varchar(200)`、`maintenance_type varchar(50) → varchar(30)` |
| `work_center_shifts` | — | — | `shift_name varchar(50) → varchar(30)` |
