#!/usr/bin/env python3
"""把 index.html 逐帧导出为 out/product_intro.mp4。

做法：用 Playwright 以 1280×720 视口打开 index.html?export=1（file://），对 0–239 帧逐帧调用
window.renderFrame(n) 并截图；PNG 帧经管道直接交给 imageio-ffmpeg 自带的 ffmpeg 编码成 H.264 MP4，
不落盘中间帧。

用法（任意目录下均可）：
    python 03-reference/export.py
    python 03-reference/export.py --out some/other.mp4 --crf 16
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIDTH = 1280
HEIGHT = 720
FPS = 30
FRAMES = 240


def main():
    parser = argparse.ArgumentParser(description="逐帧导出产品介绍动画为 MP4")
    parser.add_argument("--out", default=str(HERE / "out" / "product_intro.mp4"), help="输出文件")
    parser.add_argument("--crf", type=int, default=16, help="x264 质量，数值越小越清晰")
    args = parser.parse_args()

    try:
        import imageio_ffmpeg
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        sys.exit(f"缺少依赖：{exc}。请先安装 playwright 与 imageio-ffmpeg，并执行 playwright install chromium。")

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    url = (HERE / "index.html").as_uri() + "?export=1"
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-loglevel", "error",
        "-f", "image2pipe",
        "-framerate", str(FPS),
        "-c:v", "png",
        "-i", "-",
        "-an",
        "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(args.crf),
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", "tv",
        "-r", str(FPS),
        "-movflags", "+faststart",
        "-fflags", "+bitexact",
        "-flags:v", "+bitexact",
        "-map_metadata", "-1",
        str(out),
    ]

    encoder = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.goto(url)
            page.wait_for_function("typeof window.renderFrame === 'function'")
            for frame in range(FRAMES):
                page.evaluate("n => window.renderFrame(n)", frame)
                png = page.screenshot(clip={"x": 0, "y": 0, "width": WIDTH, "height": HEIGHT})
                encoder.stdin.write(png)
            browser.close()
    finally:
        encoder.stdin.close()
        code = encoder.wait()
    if code != 0:
        sys.exit(f"ffmpeg 编码失败，退出码 {code}")
    print(f"已导出 {out}：{FRAMES} 帧，{WIDTH}×{HEIGHT}，{FPS} fps")


if __name__ == "__main__":
    main()
