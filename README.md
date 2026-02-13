# SUMO / 成都路网 ALNS 项目

本仓库主代码位于 `project/` 目录。

## 快速开始

```bash
cd project
python -m venv .venv
# Windows PowerShell
.\\.venv\\Scripts\\Activate.ps1
pip install pyyaml pyshp
python main.py --config configs/chengdu_se300.yaml
```

## 说明
- 入口：`project/main.py`
- 核心实现：`project/src/`
- 配置：`project/configs/`
- 工具脚本：`project/tools/`
- 输出：`project/outputs/`（已忽略）
