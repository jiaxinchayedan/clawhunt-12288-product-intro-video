# 岚隙便携手冲杯 · 8 秒产品介绍动画

Visual Coding 代码生成视频 · 产品介绍 · 中等。一道完整的题目：虚构产品「岚隙便携手冲杯」的 8 秒产品介绍动画，在网页里用 Canvas 2D 逐帧绘制，再导出 MP4。题目内容全部在 `task/` 目录下。

## 目录

| 路径 | 内容 |
| --- | --- |
| `task/01-brief/` | 原始需求：自拟委托与 R1–R7 |
| `task/02-inputs/` | 输入素材：分镜脚本、时间轴.csv、卖点.csv |
| `task/03-reference/` | 参考成品：网页、逐帧绘制脚本、导出脚本、MP4、说明 |
| `task/04-rubric/` | 验收 rubric 与自动判定脚本 |
| `task/05-licenses/` | 素材来源与授权 |
| `task/tools/` | 由 CSV 生成页面数据的脚本 |

## 运行

以下命令都在 `task/` 目录下执行：

- 看成片：双击 `03-reference/index.html`，或执行 `python -m http.server 4173 --directory 03-reference` 后打开 <http://127.0.0.1:4173/>
- 导出 MP4：`python 03-reference/export.py`
- 判定：`python 04-rubric/check.py`

网页零构建、零外链；导出与判定需要 Playwright（含 Chromium）和 imageio-ffmpeg。
