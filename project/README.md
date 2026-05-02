# 成都路网 ALNS 路径优化

基于真实城市路网（SHP 或 SUMO），实现“卡口边需求覆盖 + 预算约束 + ALNS 求解”的端到端实验管线。

## 功能概览
- 路网输入：`SHP` / `SUMO net.xml`
- 需求生成：`synthetic` 模式使用 `SE` 卡口边抽样 + `d/w` 需求权重生成；`real` 模式使用样例过车记录和设备元数据生成任务清单
- 求解器：ALNS（destroy/repair + SA + 自适应算子权重）
- 审计能力：三阶段指标、全量路线回算校核、执行对账、`perf.json`

## 目录结构
```text
project/
  configs/                 # 实验配置
  data/                    # 路网数据
  outputs/                 # 运行输出（默认已 .gitignore）
  src/                     # 核心代码
  tools/                   # 工具脚本
  main.py                  # 入口
```

## 环境安装
建议 Python 3.10+。

```bash
python -m venv .venv
# Windows PowerShell
.\\.venv\\Scripts\\Activate.ps1
pip install pyyaml pyshp
```

说明：`geopandas` 仅作为 shp 读取兜底，不是必需。

## 快速运行
在 `project/` 目录：

```bash
python main.py --config configs/chengdu_se300.yaml
```

可复现实验（ALNS vs 随机基线）：

```bash
python tools/run_repro_compare.py --config configs/repro_compare.yaml
```

常见输出：
- `outputs/<run_id>/routes.rou.xml`
- `outputs/<run_id>/routes.json`
- `outputs/<run_id>/pre_dispatch_metrics.json`
- `outputs/<run_id>/initial_solution_metrics.json`
- `outputs/<run_id>/metrics.json`
- `outputs/<run_id>/baseline_metrics.json`
- `outputs/<run_id>/perf.json`
- `outputs/<run_id>/logs.json`
- `outputs/<run_id>/se.json`
- `outputs/<run_id>/q_state.json`
- `outputs/<run_id>/verify_report.json`

## 专利实施例流程

新增 `task_source` 配置：
- `synthetic`：保持原有 `select_SE -> generate_d_w -> ALNS` 仿真流程，用于算法测试。
- `real`：执行“过车记录清洗 -> 任务清单生成 -> ALNS -> 指标对比 -> 回算校核 -> 执行对账”，用于专利实施闭环。

示例：

```bash
python main.py --config configs/patent_case_realdata.yaml
```

`project/data/sample_pass_records.csv`、`sample_device_meta.csv`、`sample_vehicle_trace_edges.csv`、`sample_actual_captures.csv` 是样例数据/演示数据，不是实际项目数据。

详细说明见 `docs/patent_pipeline.md`。ALNS 结果表述为“历史最佳可行解”“当前最佳可行路线”或“迭代过程中记录的目标函数值最优的可行路线”，不声明全局最优。

### 三阶段指标

- `pre_dispatch_metrics.json/csv`：调度前状态，不安排自有运维车辆，`q=0`。
- `initial_solution_metrics.json/csv`：ALNS warm start 或初始可行解后的状态。
- `metrics.json/csv`：迭代过程中记录的历史最佳可行解，保持向后兼容。
- `baseline_metrics.json/csv`：旧文件名兼容，当前等价于 `pre_dispatch_metrics`，后续建议使用更明确的新名称。
- `before_after_metrics.csv`：三阶段指标对比表。

### 关键字段口径

- `a0`：规划开始时已有真实过车量。
- `social_forecast`：截止时间前预计自然补足量。
- `route_added_q`：本次自有车辆规划新增通过次数，即 `q`。
- `route_total = a0 + route_added_q`。
- `planned_total`：兼容旧字段，当前等价于 `route_total`。
- `predicted_total_at_deadline = a0 + social_forecast + route_added_q`，判断截止时间预计是否达标应使用该字段。
- `gap_before_opt = max(0, threshold - a0 - social_forecast)`。
- `gap_after_opt = max(0, threshold - a0 - social_forecast - route_added_q)`。

### 专利步骤对应

- S11：`pass_record_cleaner.py`
- S12/S13：`task_builder.py`、`priority_score.py`
- S15/S33：`param_calibration.py`、`solver.py`、`ALNSState.task_meta`
- S41/S42/S43：`route_verifier.py`
- S5：`execution_reconciler.py`

对比脚本额外输出（`outputs/repro_compare/<config_stem>/compare/`）：
- `metrics_compare.csv/.md`
- `perf_compare.csv/.md`
- `coverage_compare.csv/.md`
- `routes_before_after.png`
- `coverage_heatmap_before_after.png`
- `output_inventory.csv/.md`
- `data_quality_check.json`
- `run_report.md`

## 常用工具

1) 路网健康检查
```bash
python tools/check_network.py --shp data/chengdu_roads.shp
```

2) 路线计数一致性校验
```bash
python tools/verify_counts.py --routes outputs/run_demo/routes.rou.xml --se outputs/run_demo/se.json --q outputs/run_demo/q_state.json
```

3) 批量实验
```bash
python tools/run_experiments.py --config-glob "configs/exp_grid/*.yaml"
```

4) 一键复现实验并导出对比图表
```bash
python tools/run_repro_compare.py --config configs/repro_compare.yaml --out-root outputs/repro_compare
```

## 求解器选择
在配置中增加 `solver.name`：
- `alns`：默认 ALNS 求解
- `baseline_random`：最小随机插入基线（与 ALNS 同一 metrics 口径）

## SHP 字段要求
至少包含：
- `id`
- `START_POIN`（如 `"(104.0, 30.6)"`）
- `END_POINT`
- `is_two_way`（`1` 表示双向）

构图规则：
- 端点坐标四舍五入到 `1e-6` 后去重成节点
- 双向边自动补 `id_rev`
- 路段长度采用 `haversine`（米）

## 上传 GitHub 建议
- 已提供 `.gitignore`，默认忽略虚拟环境、缓存和 `outputs/`。
- 若不希望上传大体量路网文件，可在 `.gitignore` 中取消注释 `data/*.shp` 等规则。
