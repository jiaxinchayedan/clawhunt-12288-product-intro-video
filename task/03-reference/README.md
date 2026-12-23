# 参考成品：岚隙便携手冲杯 8 秒产品介绍动画

Canvas 2D 逐帧绘制的网页成品：1280×720、30 fps、240 帧（8 秒）。零构建、零外链：页面只加载同目录下的两个经典脚本，不联网，不引入第三方库和字体，文字用系统字体。

## 文件

| 文件 | 作用 |
| --- | --- |
| `index.html` | 页面与播放器（播放/暂停按钮、时间轴、帧号读数、镜头标签） |
| `src/scene.js` | 逐帧绘制，`window.renderFrame(n)` 按帧号重画整帧 |
| `src/timeline-data.js` | 镜头与卖点数据，由 `tools/gen_data.py` 从 `02-inputs` 的两份 CSV 生成 |
| `export.py` | 逐帧截图并编码为 `out/product_intro.mp4` |
| `out/product_intro.mp4` | 导出的成片 |

## 运行

以下命令都在 `task/` 目录下执行。

- 双击 `03-reference/index.html`，或
- `python -m http.server 4173 --directory 03-reference`，然后打开 <http://127.0.0.1:4173/>。

## 导出

    python 03-reference/export.py

依赖 Playwright 及其 Chromium、imageio-ffmpeg。脚本以 1280×720 视口打开 `index.html?export=1`，对 0–239 帧逐帧调用 `renderFrame` 并截图；PNG 帧经管道交给 imageio-ffmpeg 自带的 ffmpeg 编码，不落盘中间帧。

## 判定

    python 04-rubric/check.py

依赖 Playwright 及其 Chromium、imageio-ffmpeg：`pip install playwright`、`playwright install chromium`、`pip install imageio-ffmpeg`。缺依赖时 check.py 会打印对应的安装命令，并把相关判据记为 FAIL。

## 重新生成数据

改完 `02-inputs/时间轴.csv` 或 `02-inputs/卖点.csv` 后执行 `python tools/gen_data.py`。

## 帧接口

- `window.renderFrame(n)`：n 为 0–239 的帧号，越界钳制到范围内，返回实际帧号。
- `window.sceneState`：最近一次 `renderFrame` 的帧号、镜头、各元素包围盒与绘制记录。
- 导出模式：`index.html?export=1` 时画布按 1280×720 原尺寸贴在左上角并隐藏控件。
