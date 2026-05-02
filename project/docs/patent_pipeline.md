# 专利工程原型流程说明

本项目保留原 `synthetic` 仿真流程，同时新增 `real` 专利实施例流程。`synthetic` 用于算法测试和回归验证；`real` 用于支撑“过车记录清洗 -> 任务生成 -> ALNS 求解 -> 指标对比 -> 回算校核 -> 执行对账”的实施闭环。

## 两种运行模式

### synthetic

`task_source: synthetic` 保留原有流程：

1. `select_SE` 抽取目标卡口边；
2. `generate_d_w` 生成需求量 `d` 与权重 `w`；
3. `solver.py` 运行 ALNS 或随机基线；
4. 输出 `routes.rou.xml`、`metrics.json/csv`、`iter_log.csv`、`q_state.json`、`perf.json` 等原有结果。

示例：

```bash
python project/main.py --config project/configs/chengdu_se300.yaml
```

### real

`task_source: real` 启用专利实施例流程：

1. S11 数据清洗：`src/data/pass_record_cleaner.py`
2. S12/S13 任务生成：`src/task/task_builder.py`、`src/task/priority_score.py`
3. S15/S33 参数校准与 ALNS 求解：`src/alns/param_calibration.py`、`src/alns/solver.py`、`ALNSState.task_meta`
4. S41/S42/S43 全量回算校核：`src/eval/route_verifier.py`
5. S5 执行对账：`src/eval/execution_reconciler.py`
6. 表图输出：`tools/plot_results.py`

示例：

```bash
python project/main.py --config project/configs/patent_case_realdata.yaml
```

`project/data/sample_pass_records.csv`、`sample_device_meta.csv`、`sample_vehicle_trace_edges.csv`、`sample_actual_captures.csv` 均为样例数据/演示数据，不代表真实项目数据。

## 关键字段口径

- `threshold`：卡口在周期内需要达到的样本阈值。
- `a0`：规划开始时已累计真实过车量。
- `social_forecast`：截止时间前预计由社会浮动车自然补足的样本量。
- `route_added_q`：本轮自有运维车辆规划路线带来的新增通过次数，即 `q`。
- `route_total = a0 + route_added_q`：只统计规划开始前真实累计量与本次路线新增量。
- `planned_total`：兼容旧字段，当前等价于 `route_total`。
- `predicted_total_at_deadline = a0 + social_forecast + route_added_q`：判断截止时间预计是否达标应使用该字段。
- `gap_before_opt = max(0, threshold - a0 - social_forecast)`。
- `gap_after_opt = max(0, threshold - a0 - social_forecast - route_added_q)`。

不要把 `route_total` 或 `planned_total` 当作截止时间预计累计量。是否达标应看 `predicted_total_at_deadline` 与 `threshold` 的关系。

## 三类指标输出

- `pre_dispatch_metrics.json/csv`：调度前状态，不安排自有运维车辆，`q=0`，`route_total=a0`，`predicted_total_at_deadline=a0+social_forecast`，缺口为 `gap_before_opt`。
- `initial_solution_metrics.json/csv`：ALNS warm start 或初始可行解后的状态。
- `metrics.json/csv`：ALNS 迭代过程中记录的历史最佳可行解，保持向后兼容。
- `baseline_metrics.json/csv`：兼容旧文件名，当前等价于 `pre_dispatch_metrics`，已标注为 deprecated alias。
- `before_after_metrics.csv`：按 `pre_dispatch`、`initial_solution`、`best_solution` 三阶段汇总对比。

文档和论文中统一使用“历史最佳可行解”“当前最佳可行路线”“迭代过程中记录的目标函数值最优的可行路线”，不要写“全局最优”。

## real 模式主要输出

- `cleaning_report.json/csv`
- `clean_pass_records.csv`
- `task_summary.json/csv`
- `pre_dispatch_metrics.json/csv`
- `initial_solution_metrics.json/csv`
- `baseline_metrics.json/csv`
- `metrics.json/csv`
- `before_after_metrics.csv`
- `routes.rou.xml`
- `routes.json`
- `q_state.json`
- `iter_log.csv`
- `perf.json`
- `verify_report.json/csv`
- `verify_diff_edges.csv`
- `verify_diff_vehicles.csv`
- `routes.geojson`
- 启用 `enable_execution_reconcile` 时输出 `execution_reconcile.json/csv`

## 回算校核内容

`route_verifier.py` 对最终路线逐车逐边遍历，校核：

- 边编号是否合法；
- 相邻边是否连通；
- 每辆车成本 `cost_k_full`；
- 总成本 `total_cost_full`；
- 单车预算 `H` 与总预算 `B`；
- 每条目标边的 `q_full`；
- 每条目标边的 `route_total`；
- 每条目标边的 `predicted_total_at_deadline`；
- 每条目标边的 `gap_after_opt_full`；
- `obj_full`；
- 与 ALNSState 增量维护的 `q/slack/obj/cost` 对照。

`verify_report.json` 给出是否通过、非法边数量、断裂数量、预算违反数量、q/gap mismatch、目标值和成本差异；`verify_diff_edges.csv` 和 `verify_diff_vehicles.csv` 给出差异明细。

## 执行对账

`execution_reconciler.py` 对比三类记录：

- 计划路线；
- 实际车辆边轨迹；
- 实际设备抓拍记录。

它区分以下异常：

- 车辆计划经过，轨迹也经过，但设备无记录：可能漏拍；
- 车辆计划经过，但轨迹未经过：执行偏差；
- 设备有记录，但轨迹无对应经过：可能误识别或匹配异常；
- 捕获率低于阈值：触发二次核验。

配置项：

- `enable_execution_reconcile`
- `vehicle_trace_edges_path`
- `actual_captures_path`
- `capture_rate_threshold`
