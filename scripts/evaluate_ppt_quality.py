#!/usr/bin/env python
"""评测 harness：独立评测 PPT 结果质量和 PPT skill 运行质量。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(r"(\{\{.*?\}\}|\[待.*?\]|待填写|待补充|TBD|XX|假日期|假姓名|假数字)", re.I)
GENERIC_TITLE_RE = re.compile(r"^(目录|背景|方案|技术路线|风险|总结|谢谢|项目介绍|研究内容)$")
COMPLEX_PAGE_TYPES = {
    "closed-loop-system",
    "strategy-matrix",
    "technical-route",
    "risk-dashboard",
    "roadmap-gate",
}


def default_rubric_path() -> Path:
    return Path(__file__).resolve().parents[1] / "assets" / "ppt-quality-rubric.json"


def load_json(path: str | None) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def walk_text(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        texts: list[str] = []
        for item in value:
            texts.extend(walk_text(item))
        return texts
    if isinstance(value, dict):
        texts: list[str] = []
        for item in value.values():
            texts.extend(walk_text(item))
        return texts
    return []


def text_blob(value: Any) -> str:
    return " ".join(walk_text(value))


def visible_char_count(value: Any) -> int:
    return len(re.sub(r"\s+", "", text_blob(value)))


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def plan_slides(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [slide for slide in as_list(plan.get("slides")) if isinstance(slide, dict)]


def add_deduction(
    dimension: dict[str, Any],
    points: float,
    reason: str,
    severity: str = "warning",
) -> None:
    dimension["deductions"].append({"points": points, "severity": severity, "reason": reason})
    if severity == "blocker":
        dimension["blockers"].append(reason)
    elif severity == "warning":
        dimension["warnings"].append(reason)


def has_source(slide: dict[str, Any]) -> bool:
    source_basis = slide.get("source_basis")
    evidence_ids = slide.get("evidence_ids")
    return bool(source_basis) or bool(evidence_ids)


def init_dimension(rubric: dict[str, Any], key: str) -> dict[str, Any]:
    spec = next((item for item in rubric.get("dimensions", []) if item.get("key") == key), {})
    weight = float(spec.get("weight", 0))
    return {
        "key": key,
        "name": spec.get("name", key),
        "weight": weight,
        "score": weight,
        "deductions": [],
        "blockers": [],
        "warnings": [],
    }


def finalize_dimension(dimension: dict[str, Any]) -> None:
    total_deduction = sum(float(item["points"]) for item in dimension["deductions"])
    dimension["score"] = round(max(0.0, float(dimension["weight"]) - total_deduction), 2)


def evaluate_content(plan: dict[str, Any] | None, visual: dict[str, Any] | None, rubric: dict[str, Any]) -> dict[str, Any]:
    dim = init_dimension(rubric, "content_fidelity")
    if not plan:
        add_deduction(dim, 14, "缺少 defense_plan.json，无法核验内容来源和取舍。", "blocker")
        finalize_dimension(dim)
        return dim

    slides = plan_slides(plan)
    if not slides:
        add_deduction(dim, 12, "defense_plan.json 中没有 slides。", "blocker")
    if not plan.get("evidence_table"):
        add_deduction(dim, 4, "缺少 evidence_table，强论断缺少统一证据表。")
    if not plan.get("caveat_register"):
        add_deduction(dim, 2, "缺少 caveat_register，低置信或冲突信息未集中标记。")

    no_source = [slide.get("page_key") or str(i + 1) for i, slide in enumerate(slides) if not has_source(slide)]
    if no_source:
        add_deduction(dim, min(8, 1.5 * len(no_source)), f"{len(no_source)} 页缺少 source_basis 或 evidence_ids：{', '.join(map(str, no_source[:6]))}。")

    placeholder_pages = []
    for i, slide in enumerate(slides, 1):
        if PLACEHOLDER_RE.search(text_blob(slide.get("final_on_slide"))):
            placeholder_pages.append(str(slide.get("page_key") or i))
    if placeholder_pages:
        add_deduction(dim, 10, f"final_on_slide 含未解决占位符：{', '.join(placeholder_pages[:8])}。", "blocker")

    visual_blockers = as_list(as_dict(visual).get("blockers")) if visual else []
    placeholder_visual = [item for item in visual_blockers if PLACEHOLDER_RE.search(str(item))]
    if placeholder_visual:
        add_deduction(dim, 4, "视觉检查中发现占位符或假信息 blocker。", "blocker")

    finalize_dimension(dim)
    return dim


def evaluate_argument(plan: dict[str, Any] | None, rubric: dict[str, Any]) -> dict[str, Any]:
    dim = init_dimension(rubric, "argument_structure")
    if not plan:
        add_deduction(dim, 10, "缺少 defense_plan.json，无法判断中心主张和页序逻辑。", "blocker")
        finalize_dimension(dim)
        return dim

    slides = plan_slides(plan)
    if not plan.get("storyline"):
        add_deduction(dim, 4, "缺少 storyline。")
    if not plan.get("selected_scr"):
        add_deduction(dim, 4, "缺少 selected_scr，论证未收敛。")
    options = as_list(plan.get("storyline_options"))
    if len(options) < 2:
        add_deduction(dim, 2.5, "storyline_options 少于 2 条，未体现故事线比较。")
    if len(slides) < 6:
        add_deduction(dim, 2, "主 PPT 页数少于 6 页，可能不足以支撑正式答辩。")
    if len(slides) > 24:
        add_deduction(dim, 2, "主 PPT 页数超过 24 页，建议拆主 PPT 与附录。")

    generic_titles = []
    duplicate_titles: set[str] = set()
    seen_titles: set[str] = set()
    for i, slide in enumerate(slides, 1):
        title = str(slide.get("action_title") or "").strip()
        if not title:
            add_deduction(dim, 0.8, f"第 {i} 页缺少 action_title。")
            continue
        if title in seen_titles:
            duplicate_titles.add(title)
        seen_titles.add(title)
        if GENERIC_TITLE_RE.match(title):
            generic_titles.append(title)
    if generic_titles:
        add_deduction(dim, min(3, len(generic_titles)), f"存在栏目式标题而非论点型标题：{', '.join(generic_titles[:6])}。")
    if duplicate_titles:
        add_deduction(dim, min(2, len(duplicate_titles)), f"存在重复标题：{', '.join(list(duplicate_titles)[:5])}。")

    finalize_dimension(dim)
    return dim


def evaluate_visual(plan: dict[str, Any] | None, visual: dict[str, Any] | None, rubric: dict[str, Any]) -> dict[str, Any]:
    dim = init_dimension(rubric, "visual_design")
    visual = as_dict(visual)
    blockers = as_list(visual.get("blockers"))
    warnings = as_list(visual.get("warnings"))
    if blockers:
        add_deduction(dim, min(9, 3 * len(blockers)), f"visual_integrity_check 存在 {len(blockers)} 个 blocker。", "blocker")
    if warnings:
        add_deduction(dim, min(6, 0.6 * len(warnings)), f"visual_integrity_check 存在 {len(warnings)} 个 warning。")

    if plan:
        complex_without_container = []
        low_component_pages = []
        for i, slide in enumerate(plan_slides(plan), 1):
            page_type = str(slide.get("page_type") or "")
            layout = as_dict(slide.get("layout_contract"))
            primary = layout.get("primary_container")
            components = as_list(slide.get("component_inventory"))
            if page_type in COMPLEX_PAGE_TYPES and not primary:
                complex_without_container.append(str(slide.get("page_key") or i))
            if len(components) <= 2 and visible_char_count(slide.get("final_on_slide")) < 160:
                low_component_pages.append(str(slide.get("page_key") or i))
        if complex_without_container:
            add_deduction(dim, min(5, 1.5 * len(complex_without_container)), f"复杂页缺少 primary_container：{', '.join(complex_without_container[:6])}。", "blocker")
        if low_component_pages:
            add_deduction(dim, min(3, len(low_component_pages)), f"页面组件和文字都偏少：{', '.join(low_component_pages[:6])}。")
    elif not visual:
        add_deduction(dim, 8, "缺少 plan 和 visual_integrity_check，无法评估页面视觉设计。", "blocker")

    finalize_dimension(dim)
    return dim


def evaluate_readability(plan: dict[str, Any] | None, visual: dict[str, Any] | None, preview_dir: str | None, rubric: dict[str, Any]) -> dict[str, Any]:
    dim = init_dimension(rubric, "readability_accessibility")
    visual = as_dict(visual)
    visual_messages = [str(item) for item in as_list(visual.get("blockers")) + as_list(visual.get("warnings"))]
    readability_hits = [
        msg
        for msg in visual_messages
        if any(word in msg for word in ("文字", "字号", "裁切", "重叠", "页脚", "预览", "来源说明", "空白", "对比"))
    ]
    if readability_hits:
        add_deduction(dim, min(8, 1.2 * len(readability_hits)), f"发现 {len(readability_hits)} 条可读性相关问题。", "blocker" if any("blocker" in msg.lower() for msg in readability_hits) else "warning")

    if plan:
        titles = [str(slide.get("action_title") or "").strip() for slide in plan_slides(plan)]
        if len([t for t in titles if t]) != len(set(t for t in titles if t)):
            add_deduction(dim, 1.5, "存在重复标题，不利于导航和阅读顺序。")
        long_text_pages = []
        for i, slide in enumerate(plan_slides(plan), 1):
            chars = visible_char_count(slide.get("final_on_slide"))
            if chars > 900:
                long_text_pages.append(str(slide.get("page_key") or i))
        if long_text_pages:
            add_deduction(dim, min(4, len(long_text_pages)), f"单页上屏文字过多：{', '.join(long_text_pages[:6])}。")
    else:
        add_deduction(dim, 3, "缺少 plan，无法检查标题唯一性和上屏文字规模。")

    if preview_dir:
        p = Path(preview_dir)
        if not p.exists():
            add_deduction(dim, 3, f"预览目录不存在：{preview_dir}。")
        else:
            tiny = [item.name for item in p.glob("*.png") if item.stat().st_size < 10_000]
            if tiny:
                add_deduction(dim, min(4, len(tiny)), f"存在疑似空白或异常小预览图：{', '.join(tiny[:5])}。")
    else:
        add_deduction(dim, 1.5, "缺少 preview-dir，无法做渲染后人工/机器复核。")

    finalize_dimension(dim)
    return dim


def evaluate_template_editability(plan: dict[str, Any] | None, visual: dict[str, Any] | None, rubric: dict[str, Any]) -> dict[str, Any]:
    dim = init_dimension(rubric, "template_editability")
    visual = as_dict(visual)
    messages = [str(item) for item in as_list(visual.get("blockers")) + as_list(visual.get("warnings"))]
    template_hits = [msg for msg in messages if any(word in msg for word in ("模板", "背景", "残留", "叠卡", "形状", "图片", "分组"))]
    if template_hits:
        add_deduction(dim, min(8, 1.3 * len(template_hits)), f"发现 {len(template_hits)} 条模板/可编辑性相关问题。")

    if plan:
        missing_mapping = []
        missing_slot_mapping = []
        forbidden_free_layout = []
        image_mode_pages = []
        template_policy = as_dict(plan.get("template_usage_policy"))
        strict_template_fill = (
            (template_policy.get("mode") == "strict_fill")
            or str(plan.get("template_fill_mode", "")) == "strict_fill"
            or str(plan.get("route", "")) == "strict_custom_template_fill"
        )
        for i, slide in enumerate(plan_slides(plan), 1):
            if not slide.get("template_mapping") and str(plan.get("route") or "").startswith("custom"):
                missing_mapping.append(str(slide.get("page_key") or i))
            mapping = as_dict(slide.get("template_mapping"))
            if strict_template_fill:
                page = str(slide.get("page_key") or i)
                if not mapping.get("slot_mapping"):
                    missing_slot_mapping.append(page)
                mapping_text = text_blob(mapping)
                if any(word in mapping_text for word in ("作为背景", "叠加", "自由布局", "重排")):
                    forbidden_free_layout.append(page)
            visual_decision = text_blob(slide.get("visual_decision"))
            if "image" in visual_decision.lower() and any(word in visual_decision for word in ("流程", "表格", "矩阵", "中文")):
                image_mode_pages.append(str(slide.get("page_key") or i))
        if missing_mapping:
            add_deduction(dim, min(4, len(missing_mapping)), f"自定义模板路线中部分页面缺少 template_mapping：{', '.join(missing_mapping[:6])}。")
        if missing_slot_mapping:
            add_deduction(dim, min(8, 2 * len(missing_slot_mapping)), f"完整模板填充模式下缺少槽位映射：{', '.join(missing_slot_mapping[:6])}。")
        if forbidden_free_layout:
            add_deduction(dim, min(8, 2 * len(forbidden_free_layout)), f"完整模板填充模式下出现自由重排/背景化表述：{', '.join(forbidden_free_layout[:6])}。", "blocker")
        if image_mode_pages:
            add_deduction(dim, min(4, len(image_mode_pages)), f"疑似把中文流程图/表格/矩阵做成图片：{', '.join(image_mode_pages[:6])}。")
    else:
        add_deduction(dim, 4, "缺少 plan，无法核验模板映射和可编辑性决策。")

    pptx_slides = as_list(visual.get("pptx_slides"))
    ungrouped_dense = [
        str(item.get("slide"))
        for item in pptx_slides
        if isinstance(item, dict) and item.get("shape_count", 0) > 45 and item.get("group_shape_count", 0) == 0
    ]
    if ungrouped_dense:
        add_deduction(dim, min(3, len(ungrouped_dense)), f"形状较多但无分组的页面：{', '.join(ungrouped_dense[:6])}。")

    finalize_dimension(dim)
    return dim


def evaluate_process(
    plan: dict[str, Any] | None,
    assessment: dict[str, Any] | None,
    batches: dict[str, Any] | None,
    visual: dict[str, Any] | None,
    chart_opportunities: dict[str, Any] | None,
    harness_eval: dict[str, Any] | None,
    rubric: dict[str, Any],
) -> dict[str, Any]:
    dim = init_dimension(rubric, "process_reproducibility")
    if not plan:
        add_deduction(dim, 8, "缺少 defense_plan.json，只能评 PPT 文件，无法评 skill 过程。", "blocker")
    if not assessment:
        add_deduction(dim, 3, "缺少 plan_review_assessment.json，无法证明复杂度 gate。")
    if not visual:
        add_deduction(dim, 5, "缺少 visual_integrity_check.json，无法证明渲染自审。")
    if not batches:
        slide_count = len(plan_slides(plan or {}))
        level = str(as_dict(assessment).get("complexity_level") or "")
        if slide_count > 10 or level in {"high", "critical"}:
            add_deduction(dim, 5, "长 deck 或高复杂度任务缺少 production_batches.json。")
        else:
            add_deduction(dim, 1.5, "缺少 production_batches.json。")
    else:
        if batches.get("batch_required") is True and not batches.get("batches"):
            add_deduction(dim, 4, "production_batches.json 要求分段，但 batches 为空。", "blocker")

    if assessment:
        level = str(assessment.get("complexity_level") or "")
        review_required = assessment.get("review_required") is True
        if level in {"high", "critical"} and not review_required:
            add_deduction(dim, 5, f"复杂度为 {level}，但 assessment 未要求 review。", "blocker")
        if review_required and plan and plan.get("approved_by_human") is True and not plan.get("approval_provenance"):
            add_deduction(dim, 3, "plan 声称已人工批准，但缺少 approval_provenance。", "blocker")

    if chart_opportunities is None:
        add_deduction(dim, 1, "缺少 chart_opportunities.json，无法评估图表优先策略是否执行。")
    if harness_eval is None:
        add_deduction(dim, 1, "缺少 harness_eval.json；若做多 skill 对比，建议保留统一评测记录。")

    finalize_dimension(dim)
    return dim


def grade(total_score: float, rubric: dict[str, Any]) -> str:
    scale = as_dict(rubric.get("score_scale"))
    if total_score >= float(scale.get("excellent", 90)):
        return "excellent"
    if total_score >= float(scale.get("deliverable", 80)):
        return "deliverable"
    if total_score >= float(scale.get("review_required", 70)):
        return "review_required"
    if total_score >= float(scale.get("unstable", 60)):
        return "unstable"
    return "fail"


def make_report(args: argparse.Namespace) -> dict[str, Any]:
    rubric = as_dict(load_json(args.rubric) or {})
    plan = load_json(args.plan)
    assessment = load_json(args.assessment)
    batches = load_json(args.batches)
    visual = load_json(args.visual_check)
    chart_opportunities = load_json(args.chart_opportunities)
    harness_eval = load_json(args.harness_eval)

    dimensions = [
        evaluate_content(as_dict(plan) if plan else None, as_dict(visual) if visual else None, rubric),
        evaluate_argument(as_dict(plan) if plan else None, rubric),
        evaluate_visual(as_dict(plan) if plan else None, as_dict(visual) if visual else None, rubric),
        evaluate_readability(as_dict(plan) if plan else None, as_dict(visual) if visual else None, args.preview_dir, rubric),
        evaluate_template_editability(as_dict(plan) if plan else None, as_dict(visual) if visual else None, rubric),
        evaluate_process(
            as_dict(plan) if plan else None,
            as_dict(assessment) if assessment else None,
            as_dict(batches) if batches else None,
            as_dict(visual) if visual else None,
            as_dict(chart_opportunities) if chart_opportunities else None,
            as_dict(harness_eval) if harness_eval else None,
            rubric,
        ),
    ]
    for dimension in dimensions:
        finalize_dimension(dimension)

    total_score = round(sum(float(item["score"]) for item in dimensions), 2)
    blockers = [reason for item in dimensions for reason in item["blockers"]]
    warnings = [reason for item in dimensions for reason in item["warnings"]]
    artifact_coverage = {
        "plan": bool(plan),
        "assessment": bool(assessment),
        "batches": bool(batches),
        "visual_check": bool(visual),
        "chart_opportunities": bool(chart_opportunities),
        "harness_eval": bool(harness_eval),
        "preview_dir": bool(args.preview_dir and Path(args.preview_dir).exists()),
    }
    return {
        "status": "fail" if blockers else "pass",
        "total_score": total_score,
        "max_score": 100,
        "grade": grade(total_score, rubric),
        "blockers": blockers,
        "warnings": warnings,
        "artifact_coverage": artifact_coverage,
        "dimensions": dimensions,
        "notes": [
            "本报告用于横向评测 PPT 结果和 skill 稳定性，不替代交付前人工审稿。",
            "缺失中间产物按过程可复现性扣分，不应在评测阶段手工补造。",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rubric", default=str(default_rubric_path()), help="评分表 JSON，默认使用 assets/ppt-quality-rubric.json。")
    parser.add_argument("--plan", help="可选：defense_plan.json。")
    parser.add_argument("--assessment", help="可选：plan_review_assessment.json。")
    parser.add_argument("--batches", help="可选：production_batches.json。")
    parser.add_argument("--visual-check", help="可选：visual_integrity_check.json。")
    parser.add_argument("--chart-opportunities", help="可选：chart_opportunities.json。")
    parser.add_argument("--harness-eval", help="可选：harness_eval.json。")
    parser.add_argument("--preview-dir", help="可选：PNG 预览目录。")
    parser.add_argument("--out", help="可选：输出 ppt_quality_eval.json。")
    parser.add_argument("--fail-on-blocker", action="store_true", help="存在 blocker 时用非零退出码。")
    args = parser.parse_args(argv)

    report = make_report(args)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if args.fail_on_blocker and report["blockers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
