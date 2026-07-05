#!/usr/bin/env python
"""视觉 QA：检查答辩 PPT 计划或 PPTX 的整体性、模板残留和组件归属风险。"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


COMPLEX_PAGE_TYPES = {
    "closed-loop-system",
    "strategy-matrix",
    "technical-route",
    "risk-dashboard",
    "roadmap-gate",
}


RESIDUAL_TEMPLATE_BACKGROUNDS = {
    "template_slide_02": "模板页本身含目录标题、编号块和横线；叠加新目录或正文会形成双重结构。",
    "template_slide_07": "模板页含嵌入示例图片和红框；不适合作为普通正文背景。",
}

COVER_ONLY_BACKGROUNDS = {
    "template_slide_01": "模板页含封面视觉和旧页脚/机构信息，只能用于封面并需要遮罩核验。",
}

STACK_PRONE_TEMPLATE_BACKGROUNDS = {
    "template_slide_10": "模板页底层已有大块内容框，叠加多张白卡片时容易形成卡片套卡片。",
}

EMU_PER_INCH = 914400


def visible_char_count(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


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


def load_plan(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    return data if isinstance(data, dict) else {}


def plan_slides(plan: dict[str, Any]) -> list[dict[str, Any]]:
    slides = plan.get("slides", [])
    return [slide for slide in slides if isinstance(slide, dict)] if isinstance(slides, list) else []


def check_plan(plan: dict[str, Any]) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    blockers: list[str] = []
    warnings: list[str] = []
    slide_reports: list[dict[str, Any]] = []
    template_policy = plan.get("template_usage_policy", {})
    strict_template_fill = (
        (isinstance(template_policy, dict) and template_policy.get("mode") == "strict_fill")
        or str(plan.get("template_fill_mode", "")) == "strict_fill"
        or str(plan.get("route", "")) == "strict_custom_template_fill"
    )

    for index, slide in enumerate(plan_slides(plan), 1):
        prefix = f"第 {index} 页"
        page_key = str(slide.get("page_key") or f"page_{index:02d}")
        page_type = str(slide.get("page_type") or "")
        page_role = str(slide.get("page_role") or "")
        final_text = " ".join(walk_text(slide.get("final_on_slide", {})))
        text_chars = visible_char_count(final_text)
        layout = slide.get("layout_contract", {})
        components = slide.get("component_inventory", [])
        component_count = len(components) if isinstance(components, list) else 0
        template_mapping = slide.get("template_mapping", {})
        template_slide = ""
        slot_mapping = None
        if isinstance(template_mapping, dict):
            template_slide = str(template_mapping.get("layout_name_or_slide") or "")
            slot_mapping = template_mapping.get("slot_mapping")

        containers = []
        container_ids: set[str] = set()
        primary_container = ""
        if isinstance(layout, dict):
            primary_container = str(layout.get("primary_container") or "")
            raw_containers = layout.get("containers", [])
            if isinstance(raw_containers, list):
                containers = [item for item in raw_containers if isinstance(item, dict)]
                container_ids = {str(item.get("id")) for item in containers if item.get("id")}

        primary_component_count = 0
        orphan_components = 0
        if isinstance(components, list):
            for component in components:
                if not isinstance(component, dict):
                    continue
                container_id = str(component.get("container_id") or "")
                if primary_container and container_id == primary_container:
                    primary_component_count += 1
                if not container_id or (container_ids and container_id not in container_ids):
                    orphan_components += 1

        if page_type in COMPLEX_PAGE_TYPES and not primary_container:
            blockers.append(f"{prefix} 是复杂页面类型 {page_type}，但没有 primary_container。")
        if page_type in COMPLEX_PAGE_TYPES and primary_container and primary_component_count < 3:
            warnings.append(f"{prefix} 主容器组件数为 {primary_component_count}，复杂页面可能还没有形成整体图。")
        if orphan_components:
            blockers.append(f"{prefix} 存在 {orphan_components} 个未归属到有效容器的组件。")
        if component_count <= 2 and text_chars < 160:
            warnings.append(f"{prefix} 组件和文字都偏少，可能显得空。")
        if component_count >= 8 and not primary_container:
            warnings.append(f"{prefix} 组件较多但没有主容器，可能出现散乱素材感。")
        if template_slide in RESIDUAL_TEMPLATE_BACKGROUNDS:
            blockers.append(f"{prefix} 使用了有残留结构的模板背景 {template_slide}：{RESIDUAL_TEMPLATE_BACKGROUNDS[template_slide]}")
        if template_slide in COVER_ONLY_BACKGROUNDS and "封面" not in page_role and page_type != "cover":
            warnings.append(f"{prefix} 使用了封面型模板背景 {template_slide}：{COVER_ONLY_BACKGROUNDS[template_slide]}")
        if template_slide in STACK_PRONE_TEMPLATE_BACKGROUNDS and component_count >= 4:
            mapping_text = " ".join(walk_text(template_mapping))
            if not any(word in mapping_text for word in ("弱化", "遮罩", "安全区", "对齐模板")):
                warnings.append(
                    f"{prefix} 使用了易叠卡背景 {template_slide}：{STACK_PRONE_TEMPLATE_BACKGROUNDS[template_slide]}，"
                    "template_mapping.adaptation 应说明弱化背景或安全区策略。"
                )
        if strict_template_fill:
            if not template_slide:
                blockers.append(f"{prefix} strict_fill 模式下缺少模板页映射，无法证明按完整模板填充。")
            if slot_mapping in (None, "", [], {}):
                blockers.append(f"{prefix} strict_fill 模式下缺少 slot_mapping，可能不是按模板槽位填充。")
            mapping_text = " ".join(walk_text(template_mapping))
            if any(word in mapping_text for word in ("作为背景", "叠加", "自由布局", "重排")):
                blockers.append(f"{prefix} strict_fill 模式下出现背景化/自由重排表述，应改为填充模板槽位。")
            if component_count >= 8 and "槽位" not in mapping_text and "占位" not in mapping_text:
                warnings.append(f"{prefix} 组件较多但未说明槽位归属，完整模板下可能形成新元素堆叠。")

        slide_reports.append(
            {
                "page_key": page_key,
                "page_type": page_type,
                "page_role": page_role,
                "template_slide": template_slide,
                "text_chars": text_chars,
                "component_count": component_count,
                "container_count": len(containers),
                "primary_container": primary_container,
                "primary_component_count": primary_component_count,
                "orphan_components": orphan_components,
                "strict_template_fill": strict_template_fill,
                "has_slot_mapping": slot_mapping not in (None, "", [], {}),
            }
        )

    return blockers, warnings, slide_reports


def iter_slide_paths(zf: zipfile.ZipFile) -> list[str]:
    paths = [
        name
        for name in zf.namelist()
        if name.startswith("ppt/slides/slide") and name.endswith(".xml")
    ]

    def key(path: str) -> int:
        match = re.search(r"slide(\d+)\.xml$", path)
        return int(match.group(1)) if match else 0

    return sorted(paths, key=key)


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def element_text(elem: ET.Element) -> str:
    parts: list[str] = []
    for child in elem.iter():
        if local_name(child.tag) == "t" and child.text:
            parts.append(child.text)
    return "".join(parts)


def xfrm_inches(elem: ET.Element) -> tuple[float, float, float, float] | None:
    for child in elem.iter():
        if local_name(child.tag) != "xfrm":
            continue
        off = None
        ext = None
        for xchild in child:
            name = local_name(xchild.tag)
            if name == "off":
                off = xchild
            elif name == "ext":
                ext = xchild
        if off is None or ext is None:
            continue
        try:
            x = int(off.attrib.get("x", "0")) / EMU_PER_INCH
            y = int(off.attrib.get("y", "0")) / EMU_PER_INCH
            w = int(ext.attrib.get("cx", "0")) / EMU_PER_INCH
            h = int(ext.attrib.get("cy", "0")) / EMU_PER_INCH
        except ValueError:
            return None
        return x, y, w, h
    return None


def check_pptx(path: str | None) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    if not path:
        return [], [], []

    pptx = Path(path)
    if not pptx.exists():
        return [f"PPTX 不存在：{pptx}"], [], []

    blockers: list[str] = []
    warnings: list[str] = []
    slide_reports: list[dict[str, Any]] = []

    try:
        with zipfile.ZipFile(pptx) as zf:
            for index, slide_path in enumerate(iter_slide_paths(zf), 1):
                root = ET.fromstring(zf.read(slide_path))
                counts = {"sp": 0, "pic": 0, "grpSp": 0, "graphicFrame": 0}
                texts: list[str] = []
                source_boxes: list[tuple[float, float, float, float]] = []
                conclusion_boxes: list[tuple[float, float, float, float]] = []
                invalid_ext_count = 0
                for elem in root.iter():
                    name = local_name(elem.tag)
                    if name in counts:
                        counts[name] += 1
                    if name in {"sp", "pic", "grpSp", "graphicFrame"}:
                        box = xfrm_inches(elem)
                        if box and (box[2] < 0 or box[3] < 0):
                            invalid_ext_count += 1
                    if name == "t" and elem.text:
                        texts.append(elem.text)
                    if name == "sp":
                        text = element_text(elem)
                        box = xfrm_inches(elem)
                        if box and "依据：" in text:
                            source_boxes.append(box)
                        if box and "结论：" in text:
                            conclusion_boxes.append(box)
                text_chars = visible_char_count("".join(texts))
                total_shapes = counts["sp"] + counts["pic"] + counts["graphicFrame"]
                if text_chars < 100:
                    warnings.append(f"第 {index} 页 PPTX 可见文本约 {text_chars} 字，信息密度可能不足。")
                if total_shapes < 8 and text_chars < 160:
                    warnings.append(f"第 {index} 页 PPTX 元素和文字都偏少，可能显得空。")
                if total_shapes > 45 and counts["grpSp"] == 0:
                    warnings.append(f"第 {index} 页 PPTX 形状较多但没有分组形状，可能存在散乱风险。")
                if counts["pic"] > 2 and text_chars < 140:
                    warnings.append(f"第 {index} 页 图片较多但解释文字偏少，可能变成素材拼贴。")
                if invalid_ext_count:
                    blockers.append(f"第 {index} 页存在 {invalid_ext_count} 个负宽/负高形状，PowerPoint 可能直接判定文件损坏。")
                for _, y, _, h in source_boxes:
                    if y < 6.95:
                        warnings.append(f"第 {index} 页 来源说明不在页脚安全区，可能挤压主体内容或结论条。")
                        break
                    for _, cy, _, ch in conclusion_boxes:
                        gap = y - (cy + ch)
                        if -0.02 <= gap < 0.12:
                            warnings.append(f"第 {index} 页 来源说明与结论条距离过近，应统一放入页脚安全区。")
                            break
                slide_reports.append(
                    {
                        "slide": index,
                        "text_chars": text_chars,
                        "shape_count": total_shapes,
                        "picture_count": counts["pic"],
                        "group_shape_count": counts["grpSp"],
                        "graphic_frame_count": counts["graphicFrame"],
                        "invalid_ext_count": invalid_ext_count,
                    }
                )
    except Exception as exc:  # noqa: BLE001
        blockers.append(f"无法解析 PPTX：{exc}")

    return blockers, warnings, slide_reports


def check_preview_dir(path: str | None, expected_count: int | None) -> tuple[list[str], list[str], dict[str, Any]]:
    if not path:
        return [], [], {}
    preview_dir = Path(path)
    if not preview_dir.exists():
        return [f"预览目录不存在：{preview_dir}"], [], {}
    pngs = sorted(preview_dir.glob("*.png"))
    blockers: list[str] = []
    warnings: list[str] = []
    tiny = [p.name for p in pngs if p.stat().st_size < 10_000]
    if expected_count and len(pngs) != expected_count:
        warnings.append(f"预览 PNG 数量为 {len(pngs)}，与计划/幻灯片数量 {expected_count} 不一致。")
    if tiny:
        warnings.append(f"存在疑似空白或异常小的预览图：{', '.join(tiny[:5])}")
    return blockers, warnings, {"preview_png_count": len(pngs), "tiny_preview_count": len(tiny)}


def make_report(plan_path: str | None, pptx_path: str | None, preview_dir: str | None) -> dict[str, Any]:
    plan = load_plan(plan_path)
    plan_blockers, plan_warnings, plan_slides_report = check_plan(plan) if plan else ([], [], [])
    pptx_blockers, pptx_warnings, pptx_slides_report = check_pptx(pptx_path)
    expected = len(pptx_slides_report) or len(plan_slides_report) or None
    preview_blockers, preview_warnings, preview_report = check_preview_dir(preview_dir, expected)

    blockers = plan_blockers + pptx_blockers + preview_blockers
    warnings = plan_warnings + pptx_warnings + preview_warnings
    return {
        "status": "fail" if blockers else "pass",
        "blockers": blockers,
        "warnings": warnings,
        "summary": {
            "plan_slide_count": len(plan_slides_report),
            "pptx_slide_count": len(pptx_slides_report),
            **preview_report,
        },
        "plan_slides": plan_slides_report,
        "pptx_slides": pptx_slides_report,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", help="可选：defense_plan.json 路径。")
    parser.add_argument("--pptx", help="可选：待检查 PPTX 路径。")
    parser.add_argument("--preview-dir", help="可选：渲染 PNG 预览目录。")
    parser.add_argument("--out", help="可选：输出视觉整体性检查 JSON。")
    args = parser.parse_args(argv)

    report = make_report(args.plan, args.pptx, args.preview_dir)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if report["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
