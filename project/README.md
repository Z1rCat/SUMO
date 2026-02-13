# 成都路网 ALNS 路径优化

基于真实城市路网（SHP 或 SUMO），实现“卡口边需求覆盖 + 预算约束 + ALNS 求解”的端到端实验管线。

## 功能概览
- 路网输入：`SHP` / `SUMO net.xml`
- 需求生成：`SE` 卡口边抽样 + `d/w` 需求权重生成
- 求解器：ALNS（destroy/repair + SA + 自适应算子权重）
- 审计能力：增量目标校验、`perf.json`、`verify_counts.py`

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

常见输出：
- `outputs/<run_id>/routes.rou.xml`
- `outputs/<run_id>/metrics.json`
- `outputs/<run_id>/perf.json`
- `outputs/<run_id>/logs.json`
- `outputs/<run_id>/se.json`
- `outputs/<run_id>/q_state.json`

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
