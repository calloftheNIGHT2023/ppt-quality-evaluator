# PPT 质量评分标准依据

本文件说明当前 100 分 PPT 评分标准参考了哪些现实标准，以及这些标准如何映射到我们的六个评分维度。目标是避免“凭感觉打分”，让评分可以解释、复核和迁移到不同 agent 工作流。

## 参考来源总表

| 来源 | 现实标准重点 | 映射到本评分体系 |
|---|---|---|
| [AAC&U Oral Communication VALUE Rubric](https://assessment.unc.edu/wp-content/uploads/sites/1284/2022/08/AACU_OC_ValueRubric.pdf) | 中心信息、组织结构、支撑材料、语言表达 | 内容忠实与证据；论证结构与叙事 |
| [American Evaluation Association Presentation Assessment Rubric](https://www.eval.org/Portals/0/Docs/Presentation%20Assessment%20Rubric.pdf) | structure、encapsulation、support、text size、content amount、color、graphics | 论证结构与叙事；页面视觉设计；可读性 |
| [WebAIM Word and PowerPoint Accessibility Evaluation Guide](https://webaim.org/resources/evaloffice/) | Office 文档和 PowerPoint 可访问性检查 | 可读性与可访问性 |
| [Canadian Museum for Human Rights PowerPoint Accessibility Checklist](https://id.humanrights.ca/document-accessibility/presentation-documents/) | 标题、字号、颜色、列表、表格和图片检查 | 可读性与可访问性 |
| [Harvard Catalyst Slides](https://catalyst.harvard.edu/writing-communication-center/visualize-science/slides/) | 科学演示中的强标题、视觉证据、少 bullet 和一致性 | 论证结构与叙事；页面视觉设计 |
| [PPTAgent / PPTEval](https://arxiv.org/html/2501.03936v1) | 自动生成 PPT 的 Content、Design、Coherence 三维评测 | 内容、设计、连贯性三类底层框架 |
| [SlideAudit](https://zhuohaozhang.com/assets/pdf/slideaudit.pdf) | slide design flaw taxonomy，强调 taxonomy-guided 检查 | 页面视觉设计；可读性；视觉 QA |

## 为什么不是只评最终 PPTX

普通人工评审通常只看最终展示效果，但 agent 生成 PPT 时还要评估过程可靠性。原因是：

- 只有 PPTX 文件，无法判断内容是否忠实输入材料。
- 没有 `defense_plan.json`，无法知道页面取舍、证据来源和删改理由。
- 高复杂度任务如果没有 Plan Review，可能把错误主线做得很漂亮。
- 没有渲染预览，PPTX 文件能打开也不能证明投影可读。
- 没有 batch 和 QA 记录，无法区分“一次性蒙中”和“可复现流程”。

因此本体系增加了 20 分“生成过程与可复现性”。这不是传统演讲评分表里的项目，而是 agent 工作流质量评测必须补上的维度。

## 六维评分解释

### 1. 内容忠实与证据，20 分

现实依据来自 AAC&U 对 central message 和 supporting material 的要求，以及 AEA 对 support、relevancy 的要求。agent 场景下，重点转化为：

- 强论断必须绑定来源。
- 低置信材料必须降级表达。
- 不允许占位符、假数字、假日期进入可见页面。
- 不允许把计划成果写成已完成成果。

### 2. 论证结构与叙事，15 分

现实依据来自演讲评分中的 organization、structure、encapsulation 和 take-home points。agent 场景下，重点转化为：

- 是否有中心主张。
- 是否有 SCR 或等价叙事闭环。
- 是否比较过多条故事线。
- 是否使用论点型标题，而不是“背景、方案、总结”这类栏目标题。

### 3. 页面视觉设计，15 分

现实依据来自 AEA 对 graphics、content amount、color 的要求，以及 SlideAudit 对布局、排版、颜色、图像等设计缺陷的 taxonomy。agent 场景下，重点转化为：

- 复杂页是否有主容器。
- 元素是否归属清楚。
- 图表是否承载论证，而不是装饰。
- 背景是否压过正文。
- 页面是否过空或素材散乱。

### 4. 可读性与可访问性，15 分

现实依据来自 WebAIM 和 CMHR 对 PowerPoint 可访问性的检查。agent 场景下，重点转化为：

- 字号是否适合投影阅读。
- 颜色对比是否足够。
- 每页标题是否唯一且可导航。
- 表格、图表和图片是否有可解释结构。
- 预览图是否缺页、空白或裁切。

### 5. 模板一致性与可编辑性，15 分

这部分来自真实 PPT 交付经验和模板使用约束。普通演讲 rubric 不一定覆盖“模板残留”和“可编辑性”，但 agent 生成 PPT 时这是高频失败点。重点转化为：

- 是否遵守模板安全区、品牌、页脚和页码。
- 用户给完整模板时，是否按槽位填充。
- 是否残留旧目录、旧机构、示例图片或旧数据。
- 中文流程图、甘特图和表格是否保留可编辑。

### 6. 生成过程与可复现性，20 分

现实依据来自 agent/harness 评测思路和自动生成 PPT 研究对可评估中间过程的要求。重点转化为：

- 是否有 `defense_plan.json`。
- 是否有复杂度评估和 Plan Review。
- 是否有分段生成记录。
- 是否有渲染 QA。
- 是否能在同一 prompt、同一输入、同一模板条件下复现对比。

## Blocker 与扣分的区别

以下问题不应只扣分，而应直接标记为 blocker：

- 可见页面出现占位符、假日期、假姓名、假数字。
- 强事实无来源。
- 高复杂度任务跳过 Plan Review。
- 完整模板模式缺少槽位映射。
- PPTX 损坏、预览缺页或明显空白。
- 视觉检查已有 blocker。

原因是这些问题会破坏交付可信度，不适合用“总分还可以”掩盖。

## 评分脚本的边界

`scripts/evaluate_ppt_quality.py` 是结构化评测脚本，不是最终审美裁判。它适合：

- 比较多个 skill 或 prompt 的结果。
- 检查中间产物覆盖率。
- 发现可解释的 blocker 和 warning。
- 给人工复审提供统一起点。

它不适合：

- 代替专家审稿。
- 判断所有视觉审美细节。
- 在缺少输入材料时确认事实真假。
- 为缺失的中间产物补造证据。
