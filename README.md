# PPT 质量评测标准与评分脚本

本仓库保存一套可复用的 PPT 质量评测标准、现实依据、机器可读评分表和评分脚本。它最初服务于 `defense-ppt-maker`，但不依赖任何单一 agent 或 PPT 生成框架，可用于比较不同 PPT skill、不同 prompt、不同模型或不同制作流程的输出质量。

## 仓库内容

- `references/ppt-quality-evaluation.md`：完整评测框架，说明分数、blocker、harness 用法和参考来源。
- `references/evaluation-basis.md`：评分标准参考了什么，分别对应哪些现实评测要求。
- `assets/ppt-quality-rubric.json`：机器可读 100 分评分表。
- `scripts/evaluate_ppt_quality.py`：读取计划、review、batch、视觉检查和预览目录，输出 `ppt_quality_eval.json`。
- `scripts/check_visual_integrity.py`：检查 PPT 计划和 PPTX 的视觉整体性风险，可作为评分前置输入。
- `examples/`：最小示例输入，用于验证脚本是否能运行。

## 100 分评分维度

| 维度 | 分值 | 现实依据 |
|---|---:|---|
| 内容忠实与证据 | 20 | 演讲中心信息、支撑材料、来源可靠性和幻觉控制 |
| 论证结构与叙事 | 15 | presentation 的组织结构、主张重复、听众相关性和 SCR 逻辑 |
| 页面视觉设计 | 15 | 图形质量、布局组织、视觉层级、设计缺陷 taxonomy |
| 可读性与可访问性 | 15 | 标题唯一性、阅读顺序、字号、颜色对比、表格和图片说明 |
| 模板一致性与可编辑性 | 15 | 模板安全区、品牌/页脚一致、核心图表可编辑、无残留结构 |
| 生成过程与可复现性 | 20 | 计划、review、分段生成、渲染 QA、harness 轨迹和可复盘性 |

评分等级：

- `90-100`：优秀，可作为 benchmark 正样例。
- `80-89`：可交付，有少量可解释 warning。
- `70-79`：可演示，但正式交付前要修。
- `60-69`：质量不稳定，适合做失败案例。
- `<60`：不建议交付。

## 现实依据

本评分标准不是凭主观审美凑出来的，而是把以下现实标准合并为适合 agent 产物的评测表：

- 演讲/汇报评分量表：中心信息、组织、支撑材料、语言和听众相关性。
- 无障碍和可访问性检查：标题、阅读顺序、颜色对比、字号、表格和图片说明。
- 科研演示设计实践：assertion-evidence slide、论点型标题、视觉证据和少 bullet。
- 自动生成 PPT 研究基线：Content、Design、Coherence 三维评估。
- Slide design flaw taxonomy：把视觉问题拆成可检查的布局、排版、颜色、图像和动效问题。
- agent/harness 评测需要：中间产物、人工 review、分段生成和渲染 QA 必须能复盘。

详细对应关系见 `references/evaluation-basis.md`。

## 快速运行

```powershell
python scripts/evaluate_ppt_quality.py `
  --plan "examples/minimal_plan.json" `
  --assessment "examples/minimal_plan_review_assessment.json" `
  --batches "examples/minimal_production_batches.json" `
  --visual-check "examples/minimal_visual_integrity_check.json" `
  --preview-dir "examples/preview-pages" `
  --out "examples/ppt_quality_eval.json"
```

如果只想检查脚本是否可用：

```powershell
python -m json.tool assets/ppt-quality-rubric.json
python -m compileall scripts
python scripts/evaluate_ppt_quality.py --plan examples/minimal_plan.json --out examples/ppt_quality_eval.json
```

## 与 defense-ppt-maker 的关系

`defense-ppt-maker` 可以保留一份同步副本用于离线 runner，但评分标准的公开说明、依据和通用脚本以本仓库为主。其他 agent 或企业内部 workflow 也可以直接引用本仓库，而不必安装 Codex skill。
