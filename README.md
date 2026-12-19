# ✍️ Handwritten Math Exam Video Generator（纯代码逐笔手写数学解题视频引擎）

## v3 · 手写带你算

输入文字题或拍照上传，无需提供答案。模型识题、独立求解并复核，再按讲解节奏逐笔写出推导。支持长方形、圆、函数曲线、坐标轴和关键点标注。原有 `cli.py` 与 v2 示例保留。

[观看新版实测视频 · 长方形面积最值（87.8 秒，含中文讲解）](demos/v3-rectangle.mp4) · [源码](v3/run.py) · [测试](v3/test_pipeline.py)

![逐笔配图实测](demos/v3-preview.jpg)

### 快速开始

推荐 Python 3.12，系统需安装带 libx264 的 FFmpeg 和 ffprobe。Linux 建议安装 Noto Serif CJK。先在终端设置 `LLM_API_KEY` 和 `LLM_MODEL`，图片输入需要多模态模型。可用 `LLM_API_URL` 指定完整的 OpenAI 兼容 chat/completions 地址，默认使用 OpenAI 接口。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-v3.txt
python v3/run.py --prompt "长方形周长为36厘米，用配方法求面积最大值" --dub --out rectangle.mp4
python v3/run.py --image question.png --prompt "请逐步推导" --out answer.mp4
python v3/test_pipeline.py
```

去掉 `--dub` 即生成无声视频。读图和复核可用 `VISION_MODEL`、`VISION_API_URL`、`VISION_API_KEY`，解题用 `SOLVE_` 前缀，备用用 `FALLBACK_` 前缀。未指定的字段逐项继承 `LLM_` 设置。使用不同服务商时请成套指定地址和对应密钥，避免把默认密钥发给其他服务商。命令行从环境变量读取配置，不会自动加载 .env 文件。

题目将提交给所配置的模型，配音使用在线 Edge TTS，汉字笔顺首次按需下载。复核和配音并行，未通过的草稿不会用于出片。AI 仍可能误读题目或算错，请核对结果。

### 四核 CPU 实测

| 对比条件 | 优化前 | 优化后 | 耗时缩短 |
| --- | ---: | ---: | ---: |
| 相同板书、时间轴和音频，渲染编码及合成 | 79.6 秒 | 34.4 秒 | 56.8% |
| 两次不同题目的端到端任务，仅供参考 | 148.6 秒 | 91 秒 | 38.8% |

同稿测试输出均为 1920 × 1080、24 FPS、2229 帧，音轨校验一致，文件从 4.7 MiB 增至 5.8 MiB。端到端测试的成片分别长 95.3 和 87.8 秒，模型响应、服务器负载和题目难度都会影响总耗时。

- 复核与最多 8 路语音合成并行，各轮草稿独立保存。
- 缓存奇偶行对齐的 YUV 图层，只刷新笔画所在区域，滚屏时复用已写内容。
- FFmpeg 四线程 H.264 编码，同时生成 AAC 音轨，最后直接封装 MP4。

---


## v2 · 原版使用说明

用 **纯 Python（Pillow + NumPy + FFmpeg）+ 任意 OpenAI 兼容大模型（推荐 Kimi / Gemini / GPT）**，将任意大学数学 / 考研 / 高考题目与解析，全自动生成 **1080p 真实答题卡逐笔手写推导视频**。

> 无需任何视频生成模型、无需 GPU、2 核 CPU 服务器 50~70 秒即可全自主渲染一条 1080p MP4！

---

## 🎬 实测成品预览

| 示例 1：极限与倍角公式（手写精修版） | 示例 2：常微分方程变量分离（Kimi 全自主生成，7.3s 写分镜 + 42s 渲染） |
| :---: | :---: |
| ![Gemini Limit Preview](demos/preview_gemini_limit.png) | ![Kimi ODE Preview](demos/preview_kimi_ode.png) |
| [▶️ 下载/观看 demo_gemini_limit.mp4](demos/demo_gemini_limit.mp4) | [▶️ 下载/观看 demo_kimi_ode.mp4](demos/demo_kimi_ode.mp4) |


### 🆕 v2 升级：0.8× 真人手写节奏 + 手绘数形结合草图
- 每笔加入 **Minimum-Jerk S 曲线加减速**与行间自然思考停顿，书写节奏更像真人老师。
- 新增 `sketch_strokes.py`（支持蓝黑/墨绿/红笔三色手绘坐标系、函数曲线、圆弧、虚线箭头、空心点与公式标注）：

![v2 Hand-Drawn Sketch Preview](demos/preview_v2_sketch.png)
[▶️ 下载/观看 demo_v2_sketch.mp4](demos/demo_v2_sketch.mp4)

---

## ✨ 核心特性

1. **真实逐笔书写（非打字机/淡入）**：
   - **汉字真实笔顺**：自动按需拉取并本地缓存 `hanzi-writer-data` 矢量笔顺数据，经 Catmull-Rom 样条平滑 + 轻微斜度/缩放/落笔抖动微扰，每个字都像真人手写。
   - **手写数学公式库**：内置完整多笔画手写字母、数字、全套希腊字母（$\alpha,\beta,\dots,\xi,\omega,\Delta,\Sigma,\Omega$）与数学符号（`\lim`, `\frac`, `\sqrt`, `\int`, `\sum`, `^`, `_`, `≠`, `≤`, `≥`, `→`, `∞`, `∵`, `∴`）。
   - **递归下降 LaTeX 解析器**：直接解析标准 LaTeX 数学表达式（含多层分式、上下标、根号、积分上下限与 `\text{中文}` 混排），支持长行自动换行与宽公式自适应缩放。
2. **高仿真考研/高考答题卡质感**：
   - 暖白细颗粒纸纹 + 左侧双红线装订边 + 深灰答题框 + 右侧相邻题栏。
   - 经典 **蓝黑中性笔墨水色**（`#1E416C`），起笔/收笔自然滞墨加粗，行笔中段轻快微细；最终结论自动配 **红笔双下划线**。
   - 随书写进度平滑纵向跟拍（Critically-damped camera follow）。
3. **LLM 极简 JSON 分镜协议（方便任意 AI 复刻）**：
   - 大模型只需负责「数学严谨推导 + 按行输出极简 JSON 分镜」，所有排版、笔顺、防越界、防乱码全由确定性 Python 引擎兜底，**0 编译报错、0 裸 LaTeX 泄露**。

---

## 🏗️ 架构与文件说明

```text
handwrite_engine/
├── hanzi_strokes.py     # 汉字真实笔顺拉取、本地缓存与手写自然化（Catmull-Rom + 微扰）
├── math_strokes.py      # 手写数学符号、数字、拉丁字母、全套希腊字母多笔画矢量库
├── layout_engine.py     # 组合排版 AST（Text/Row/Frac/Sup/Lim/BigParen）与人类书写节奏模型
├── latex_parser.py      # 递归下降 LaTeX 解析器（支持 Sub/SubSup/Sqrt/Frac/Lim/自动换行）
├── renderer.py          # 答题卡画布、抗锯齿软圆笔刷、平滑跟拍与 FFmpeg 管道编码（无声 1080p）
└── kimi_storyboard.py   # OpenAI 兼容 LLM 分镜生成（含系统提示词、few-shot 与 SSE 流式调用）
cli.py                   # 命令行一键出片入口
demos/                   # 实测 MP4 成片与预览截图
```

---

## 🚀 快速复刻运行

### 1. 环境准备
- Python 3.9+
- 安装依赖与 `ffmpeg`：
```bash
pip install -r requirements.txt
# macOS: brew install ffmpeg
# Ubuntu/Debian: sudo apt-get install -y ffmpeg fonts-noto-cjk
```

### 2. 配置大模型 API（支持任意 OpenAI 兼容接口）
```bash
cp .env.example .env
export LLM_API_URL="https://api.moonshot.cn/v1/chat/completions"
export LLM_API_KEY="sk-your-key"
export LLM_MODELS="kimi-k3.1-pro"
```

### 3. 一键生成手写视频
```bash
python3 cli.py \
  --title "常微分方程 · 变量分离法" \
  --stem '求解方程 $\frac{\mathrm{d}y}{\mathrm{d}x}=-\frac{x}{y}$。' \
  --out demo_out.mp4
```

也可以直接从 JSON 分镜离线渲染（不消耗任何 API）：
```bash
python3 cli.py --storyboard my_storyboard.json --out demo_out.mp4
```

---

## 🤖 给其他 AI / 开发者接入网站的建议

- **分镜 JSON 协议**（见 `handwrite_engine/kimi_storyboard.py` 中的 `SYSTEM_PROMPT`）：
  ```json
  {
    "header": "简短题目标题",
    "problem": "题干（支持中文 + $LaTeX$）",
    "lines": [
      {"kind": "text", "content": "解："},
      {"kind": "text", "content": "中文说明 + 行内公式 $x \\neq 0$。"},
      {"kind": "display", "content": "\\frac{1}{2}y^2 = -\\frac{1}{2}x^2 + C_1."},
      {"kind": "final", "content": "x^2 + y^2 = C, \\quad C > 0."}
    ]
  }
  ```
- **2 核服务器性能参考**：使用 `fps=24`、`libx264 -preset veryfast -crf 20`，搭配 `reasoning_effort="low"` + SSE 流式拉取 LLM 分镜，一条 500 笔左右的视频总耗时约 **50~70 秒**，文件体积仅 **1.7~2.5 MB**，非常适合接入在线题库网站的异步任务队列（建议配合 48 小时自动清理策略节省磁盘）。
