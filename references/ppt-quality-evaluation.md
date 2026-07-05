# PPT 质量与 Skill 效果评测框架

本文档只用于评测 PPT 结果好坏和 PPT skill 好坏，不接入默认制作流程，也不替代 `qa-rubric.md` 中的交付前硬质检。

它通常在 harness 对比、版本回归或提交前复盘时使用，目标是给结果和 skill 稳定性打分。

本仓库是该评分体系的公开主仓库；如果它被某个 PPT skill 同步引用，应以本仓库的 rubric、依据说明和脚本为准。

评测目标有两类：

- **结果质量评测**：一份 PPT 是否内容可信、结构清楚、视觉可读、模板一致、可编辑、可交付。
- **Skill 质量评测**：一个 skill 是否稳定地产出可审查中间产物、能否保留证据链、能否按复杂度进入 review、能否避免一次性失控生成。

## 参考来源

本框架吸收了以下公开材料的共性要求：

- [AAC&U Oral Communication VALUE Rubric](https://assessment.unc.edu/wp-content/uploads/sites/1284/2022/08/AACU_OC_ValueRubric.pdf)：中心信息、组织结构、支撑材料、语言与表达。
- [American Evaluation Association Presentation Assessment Rubric](https://www.eval.org/Portals/0/Docs/Presentation%20Assessment%20Rubric.pdf)：message、design、delivery，以及颜色、图形质量、排布组织。
- [WebAIM Word and PowerPoint Accessibility Evaluation Guide](https://webaim.org/resources/evaloffice/)：幻灯片标题、阅读顺序、图片、颜色对比、表格和人工检查。
- [Canadian Museum for Human Rights PowerPoint Accessibility Checklist](https://id.humanrights.ca/document-accessibility/presentation-documents/)：正文、标题、脚注字号建议，颜色、列表、唯一标题、表格和图片检查。
- [Harvard Catalyst Slides](https://catalyst.harvard.edu/writing-communication-center/visualize-science/slides/)：assertion-evidence slide、强标题、视觉证据、少 bullet、远距离可读和一致性。
- [PPTAgent / PPTEval](https://arxiv.org/html/2501.03936v1)：Content、Design、Coherence 三维评估生成 PPT。
- [SlideAudit](https://zhuohaozhang.com/assets/pdf/slideaudit.pdf)：用细粒度 slide design flaw taxonomy 辅助自动评估；同时提示单靠 AI 判断设计缺陷不稳定，最好使用 taxonomy-guided 检查。

## 评分维度

总分 100 分，推荐用于 harness 横向比较时保留分项分，不只看总分。

| 维度 | 权重 | 主要问题 |
|---|---:|---|
| 内容忠实与证据 | 20 | 是否忠实输入材料；强论断是否绑定来源；是否避免占位符、假数据和幻觉。 |
| 论证结构与叙事 | 15 | 是否有清晰中心主张、SCR、故事线比较、页序逻辑和论点型标题。 |
| 页面视觉设计 | 15 | 是否有明确主视觉、主容器、阅读路径、图表/图示承载，而不是素材散乱或空卡片。 |
| 可读性与可访问性 | 15 | 字号、对比、唯一标题、阅读顺序、图片说明、表格结构和投影可读性是否合格。 |
| 模板一致性与可编辑性 | 15 | 是否正确使用模板、保留品牌和页脚安全区、避免模板残留；核心图表是否可编辑。 |
| 生成过程与可复现性 | 20 | 是否有 plan、复杂度评估、plan review 记录、分段生成、渲染自审和 harness 记录。 |

## Blocker

以下问题不建议只用扣分处理，应在评测报告中列为 blocker：

- 可见页面含未解决占位符、假日期、假姓名、假数字。
- `visual_integrity_check.json` 已有 blocker。
- 强事实或强结论没有来源依据。
- 高复杂度任务缺少复杂度评估或应 review 未 review。
- 正式输出缺少 `defense_plan.json`，只能证明“有 PPTX”，不能证明 skill 过程可靠。
- PPTX 解析发现负宽/负高形状、明显损坏或渲染预览缺页。
- 自定义模板残留目录页、旧封面页、旧机构信息或示例图页语义结构。
- 完整模板模式下缺少逐页槽位映射，或把模板当作静态背景自由重排页面。

## 评分解释

- `90-100`：优秀，可作为正样例进入 benchmark。
- `80-89`：可交付，有少量可解释 warning。
- `70-79`：可演示，但需要修复后再正式交付。
- `60-69`：质量不稳定，适合做失败案例分析。
- `<60`：不建议交付；若用于 skill 对比，应记录为主要失败样本。

## Harness 用法

同一 prompt、同一输入材料、同一模板条件下，要求每个 skill 尽量产出以下文件：

- `defense_plan.json`
- `plan_review_assessment.json`
- `production_batches.json`
- `visual_integrity_check.json`
- `chart_opportunities.json`
- PPTX、PDF/PNG 预览和运行日志

然后运行：

```bash
python scripts/evaluate_ppt_quality.py \
  --plan "<运行目录>/defense_plan.json" \
  --assessment "<运行目录>/plan_review_assessment.json" \
  --batches "<运行目录>/production_batches.json" \
  --visual-check "<运行目录>/visual_integrity_check.json" \
  --preview-dir "<运行目录>/preview-pages" \
  --out "<运行目录>/ppt_quality_eval.json"
```

如果某个 skill 不能产出中间文件，不要手工补造；在 `artifact_coverage` 和“生成过程与可复现性”维度扣分。这能真实反映 skill 是否可审、可复现、可调试。

## 与 `qa-rubric.md` 的关系

- `qa-rubric.md` 是制作阶段的交付前质检，目标是“不要交坏文件”。
- 本文档是评测阶段的横向评分，目标是“判断哪个结果更好、哪个 skill 更稳”。
- 评测报告可以指出失败原因，但不应在评测阶段替被评测 skill 修补中间产物。
