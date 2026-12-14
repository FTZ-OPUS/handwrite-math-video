"""Kimi-powered handwritten math storyboard generator + server rendering pipeline.

Teaches Kimi (workbuddy/kimi-k3.1-pro with qoder-cn/kmodel_latest fallback) to
convert any university math exercise (stem + reference solution) into a rigorous,
concise, exam-grade handwritten storyboard JSON, then renders a silent 1080p MP4.
"""
import json
import os
import random
import re
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from hanzi_strokes import prefetch_hanzi
from layout_engine import (
    Node, Text, Row, Space, TimedStroke,
    INK_BLUE_BLACK, INK_RED, build_underline_strokes,
)
from latex_parser import parse_math_latex, parse_mixed_line
from renderer import render_handwriting_video, draw_simple_printed_problem
from sketch_strokes import emit_sketch

KIMI_URL = os.environ.get("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
KIMI_KEY = os.environ.get("LLM_API_KEY", "sk-your-api-key")
KIMI_MODELS = [m.strip() for m in os.environ.get("LLM_MODELS", "kimi-k3.1-pro").split(",") if m.strip()]

SYSTEM_PROMPT = """你是一位顶尖大学数学名师，擅长在考研/高校考试答题卡上「逐笔手写、严谨规范地推导解题」。
现在你需要把一道数学题的题干与参考解析，转化为一份供「逐笔手写视频渲染引擎」直接执行的 JSON 分镜脚本。

【严格输出格式】只输出一个纯 JSON 对象（不要 markdown 代码块外多余解释），结构如下：
{
  "header": "简短题目标题（如：高等数学 · 极限求解，不超过 24 字）",
  "problem": "简洁清晰的题干（纯中文 + 简单 $LaTeX$，尽量 1-2 行）",
  "lines": [
    {"kind": "text", "content": "解："},
    {"kind": "text", "content": "说明文字与行内公式，行内公式用 $...$ 包裹。"},
    {"kind": "display", "content": "单独成行的核心推导公式（不要写 $ 符号，直接写 LaTeX）"},
    {"kind": "final", "content": "最终结论公式（引擎会自动在末尾用红笔双下划线标出）"}
  ]
}

【书写与数学规范（极其重要）】
1. **考试级严谨**：必须交代关键前提（如分母不为0、连续/可导条件、收敛性依据等），每一步推导准确无跳步、无错误。
2. **手写精炼度**：像老师在答题卡上真手写一样精炼，总行数控制在 **7 ~ 13 行**（视频约 45~85 秒最佳，不要啰嗦废话）。
3. **公式兼容性**：只使用标准常见 LaTeX 命令：
   - 分式 `\\frac{a}{b}`，上下标 `x^2`、`a_n`、`2^n`，极限 `\\lim_{x\\to 0}`、`\\lim_{n\\to\\infty}`
   - 根号 `\\sqrt{...}`，积分 `\\int_a^b`，求和 `\\sum_{k=1}^n`
   - 希腊字母 `\\alpha,\\beta,\\gamma,\\delta,\\varepsilon,\\theta,\\lambda,\\mu,\\pi,\\sigma,\\phi,\\omega,\\Delta,\\Sigma,\\Omega`
   - 常见符号 `\\neq,\\leq,\\geq,\\pm,\\cdot,\\cdots,\\times,\\to,\\Rightarrow,\\Leftrightarrow,\\infty,\\because,\\therefore,\\in,\\subset,\\forall,\\exists,\\partial`
   - **禁止**使用复杂环境（如 `\\begin{cases}`、`\\begin{matrix}`、`\\begin{aligned}`、`\\xrightarrow`、`\\overset`、`\\boxed`），如需分段或对齐，请拆成多条 `display` 行来写！
4. **严禁在 `display`/`final` 里写 `\text{...}` 或长段中文**：中文说明一律放在 `text` 行，`display` 和 `final` 行只放简洁纯净的数学公式（不要写 `$`、不要写 `\text{}`）。
5. **数形结合手绘配图（可选，适合画图的题强烈推荐加 1 幅）**：
   如果题目涉及函数图像、几何区域、切线、积分面积、微分方程积分曲线、解析几何或复平面，可在合适步骤后插入 1 个 `{"kind": "sketch", ...}` 块：
   ```json
   {
     "kind": "sketch",
     "xlim": [-3, 3], "ylim": [-2.5, 2.5], "equal_aspect": true, "axes": true,
     "elements": [
       {"type": "arc", "cx": 0, "cy": 0, "r": 1.8, "a0": 5, "a1": 175, "color": "teal"},
       {"type": "curve", "points": [[-2, 4], [-1, 1], [0, 0], [1, 1], [2, 4]], "color": "ink"},
       {"type": "line", "x0": 0, "y0": 0, "x1": 1.2, "y1": 1.2, "color": "red", "dashed": true, "arrow": true},
       {"type": "hole", "x": 1.8, "y": 0, "color": "red"},
       {"type": "dot", "x": 1, "y": 1, "color": "red"},
       {"type": "label", "x": 1.2, "y": 1.5, "text": "y=x^2", "color": "teal"}
     ]
   }
   ```
   - `color` 可选 `"ink"`（蓝黑）、`"teal"`（墨绿）、`"red"`（红笔）；纯代数/抽象证明题不需要强行画图。
6. **单行 display 公式长度**：每条 `display` 公式尽量不要过长（不超过 55 个字符等效宽度），长连等式拆成两行，第二行以 `= ...` 开头。

【示例输出】
{
  "header": "例 1.1.1（极限求解）",
  "problem": "求 $\\\\lim_{x\\\\to 0}\\\\lim_{n\\\\to\\\\infty}\\\\cos\\\\frac{3x}{2}\\\\cdots\\\\cos\\\\frac{3x}{2^n}$",
  "lines": [
    {"kind": "text", "content": "解："},
    {"kind": "text", "content": "当 $x \\\\neq 0$ 时，对充分大的正整数 $n$，有 $\\\\sin\\\\frac{3x}{2^n} \\\\neq 0$。"},
    {"kind": "text", "content": "将分子分母同乘 $2^n\\\\sin\\\\frac{3x}{2^n}$，反复利用倍角公式 $\\\\sin 2\\\\alpha = 2\\\\sin\\\\alpha\\\\cos\\\\alpha$，得"},
    {"kind": "display", "content": "\\\\cos\\\\frac{3x}{2}\\\\cos\\\\frac{3x}{2^2}\\\\cdots\\\\cos\\\\frac{3x}{2^n} = \\\\frac{\\\\sin 3x}{2^n\\\\sin\\\\frac{3x}{2^n}}."},
    {"kind": "text", "content": "令 $n\\\\to\\\\infty$，由重要极限 $\\\\lim_{u\\\\to 0}\\\\frac{\\\\sin u}{u} = 1$，得"},
    {"kind": "display", "content": "\\\\lim_{n\\\\to\\\\infty}\\\\cos\\\\frac{3x}{2}\\\\cdots\\\\cos\\\\frac{3x}{2^n} = \\\\frac{\\\\sin 3x}{3x}."},
    {"kind": "text", "content": "再令 $x\\\\to 0$，得"},
    {"kind": "final", "content": "\\\\lim_{x\\\\to 0}\\\\frac{\\\\sin 3x}{3x} = 1."}
  ]
}
"""


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    # Strip markdown fences if present
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S)
    if m:
        raw = m.group(1)
    else:
        i = raw.find("{")
        j = raw.rfind("}")
        if i != -1 and j != -1 and j > i:
            raw = raw[i : j + 1]
    return json.loads(raw)


def call_kimi_storyboard(exercise_label: str, stem: str, reference_sol: str) -> dict:
    """Call Kimi (WorkBuddy primary, Qoder fallback) to generate handwritten storyboard JSON."""
    user_msg = (
        f"题目编号：{exercise_label}\n\n"
        f"【题目】\n{stem.strip()}\n\n"
        f"【参考解析】\n{(reference_sol or '暂无参考解析，请独立严谨求解并验算。').strip()[:3500]}\n\n"
        f"请严格按要求输出纯 JSON 分镜脚本。"
    )
    last_err = None
    for model in KIMI_MODELS:
        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.2,
            "max_tokens": 2400,
            "reasoning_effort": "low",
            "stream": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            KIMI_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {KIMI_KEY}",
            },
        )
        try:
            chunks = []
            with urllib.request.urlopen(req, timeout=90) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        break
                    try:
                        obj = json.loads(body)
                        delta = (obj.get("choices") or [{}])[0].get("delta") or {}
                        c = delta.get("content")
                        if c:
                            chunks.append(c)
                    except Exception:
                        pass
            content = "".join(chunks)
            sb = _extract_json(content)
            if isinstance(sb, dict) and isinstance(sb.get("lines"), list) and len(sb["lines"]) >= 2:
                return sb
            last_err = ValueError("Kimi JSON missing valid lines")
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Kimi storyboard generation failed: {last_err}")


def build_strokes_from_storyboard(sb: dict, seed: int = 2026) -> Tuple[List[TimedStroke], str, str]:
    """Convert Kimi storyboard JSON into timed handwritten strokes."""
    header = str(sb.get("header") or "数学解题演示")[:40]
    problem = str(sb.get("problem") or "")
    lines = sb.get("lines") or []

    # Prefetch all CJK characters across all lines
    all_text = "".join(str(item.get("content", "")) for item in lines)
    prefetch_hanzi(all_text)

    rng = random.Random(seed)
    strokes: List[TimedStroke] = []
    t = 0.45
    left_x = 300.0
    max_w = 1280.0
    speed = 1.32  # 0.8x natural human teacher pace

    y = 305.0
    for item in lines:
        kind = str(item.get("kind") or "text").lower()
        content = str(item.get("content") or "").strip()
        if not content:
            continue

        if kind == "text":
            sz = 44.0 if content not in ("解：", "证明：", "解:", "证明:") else 48.0
            indent = 0.0 if content in ("解：", "证明：", "解:", "证明:") else 38.0
            wrapped_rows = parse_mixed_line(content, max_w - indent, sz)
            for r_idx, row_node in enumerate(wrapped_rows):
                rw, asc, desc = row_node.measure(sz)
                # Ensure enough vertical room above baseline for inline fractions
                if asc > sz * 1.05:
                    y += (asc - sz * 0.95)
                t = row_node.emit(left_x + indent, y, sz, t, rng, strokes, INK_BLUE_BLACK, speed=speed)
                y += max(78.0, desc + sz * 1.15)
            t += rng.uniform(0.42, 0.58)

        elif kind == "sketch":
            t += 0.30
            t = emit_sketch(item, box_x=430.0, box_y=y - 10.0, box_w=920.0, box_h=500.0, t=t, rng=rng, out=strokes, speed=1.22)
            y += 535.0
            t += 0.45

        elif kind in ("display", "final"):
            sz = 45.0 if kind == "final" else 43.0
            if "$" in content:
                rows = parse_mixed_line(content, max_w - 80, sz)
                node = rows[0] if rows else Text("")
            else:
                node = parse_math_latex(content)

            nw, asc, desc = node.measure(sz)
            # Auto-shrink slightly if display formula is wide
            if nw > max_w - 80:
                scale_fit = max(0.70, (max_w - 80) / nw)
                sz *= scale_fit
                nw, asc, desc = node.measure(sz)

            y += max(18.0, asc - sz * 0.72)
            dx = left_x + max(60.0, (max_w - nw) * 0.36)
            if content.startswith("="):
                dx = left_x + 360.0
            t = node.emit(dx, y, sz, t, rng, strokes, INK_BLUE_BLACK, speed=speed)

            if kind == "final":
                t += 0.18
                ul_x0 = max(dx, dx + nw - min(nw, 240.0))
                t = build_underline_strokes(ul_x0, dx + nw + 8, y + desc + 10, t, rng, strokes, INK_RED, double=True, speed=1.2)
            y += max(96.0, desc + sz * 1.32)
            t += rng.uniform(0.50, 0.66)

    return strokes, header, problem


def generate_handwrite_video(
    exercise_label: str,
    stem: str,
    reference_sol: str,
    out_mp4: str,
    progress_cb: Optional[Callable[[str, int], None]] = None,
) -> str:
    """Full pipeline: Kimi storyboard -> stroke-by-stroke silent 1080p MP4."""
    if progress_cb:
        progress_cb("llm", 15)
    sb = call_kimi_storyboard(exercise_label, stem, reference_sol)

    if progress_cb:
        progress_cb("render", 35)
    strokes, header, problem = build_strokes_from_storyboard(sb)
    if not strokes:
        raise RuntimeError("No strokes generated from storyboard")

    def _on_render_pct(pct: int):
        if progress_cb:
            # Map render 0..100 -> overall 35..98
            progress_cb("render", 35 + int(pct * 0.63))

    render_handwriting_video(
        strokes=strokes,
        out_mp4=out_mp4,
        header_title=header,
        problem_text=problem,
        fps=24,
        tail_hold=2.4,
        silent=True,
        progress_cb=_on_render_pct,
    )
    if progress_cb:
        progress_cb("done", 100)
    return out_mp4
