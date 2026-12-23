#!/usr/bin/env python3
"""把 02-inputs/时间轴.csv 与 02-inputs/卖点.csv 转成 03-reference/src/timeline-data.js。

页面用经典 <script src> 直接加载生成的文件，不 fetch 本地文件，所以这里把 CSV 写成 JS 数据。
生成结果只取决于两份 CSV 和 --fps，重复运行得到逐字节相同的文件。

用法（任意目录下均可）：
    python tools/gen_data.py
    python tools/gen_data.py --fps 30
"""
import argparse
import csv
import json
from pathlib import Path

TASK_DIR = Path(__file__).resolve().parents[1]
INPUTS_DIR = TASK_DIR / "02-inputs"
OUTPUT_PATH = TASK_DIR / "03-reference" / "src" / "timeline-data.js"

EASING_NAMES = {"linear", "easeOutCubic", "easeInCubic", "easeInOutCubic"}


def read_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def build_shots(rows):
    shots = []
    for row in rows:
        ease_out = row["退场缓动"].strip()
        shots.append(
            {
                "id": row["镜头编号"].strip(),
                "name": row["镜头名"].strip(),
                "start": float(row["起始秒"]),
                "end": float(row["结束秒"]),
                "easeIn": row["入场缓动"].strip(),
                "easeOut": None if ease_out in ("", "无") else ease_out,
            }
        )
    if len(shots) != 4:
        raise ValueError(f"时间轴.csv 应有 4 段镜头，实际 {len(shots)} 段")
    for index, shot in enumerate(shots):
        if not shot["start"] < shot["end"]:
            raise ValueError(f"镜头 {shot['id']} 的起始秒应小于结束秒")
        if index and abs(shot["start"] - shots[index - 1]["end"]) > 1e-9:
            raise ValueError(f"镜头 {shot['id']} 与上一段不相接")
        for key in ("easeIn", "easeOut"):
            if shot[key] is not None and shot[key] not in EASING_NAMES:
                raise ValueError(f"镜头 {shot['id']} 的缓动 {shot[key]} 不在 {sorted(EASING_NAMES)} 中")
    if abs(shots[0]["start"]) > 1e-9:
        raise ValueError("第一段镜头应从 0 秒开始")
    return shots


def build_points(rows):
    points = []
    for row in rows:
        points.append(
            {
                "index": int(row["序号"]),
                "title": row["卖点标题"].strip(),
                "desc": row["卖点说明"].strip(),
                "enter": float(row["入场秒"]),
            }
        )
    if len(points) != 3:
        raise ValueError(f"卖点.csv 应有 3 条卖点，实际 {len(points)} 条")
    enters = [point["enter"] for point in points]
    if enters != sorted(enters) or len(set(enters)) != len(enters):
        raise ValueError("卖点入场秒应互不相同且递增")
    return points


def render_module(data):
    body = json.dumps(data, ensure_ascii=False, indent=2)
    body = "\n".join("    " + line for line in body.splitlines())
    return (
        "/*\n"
        " * 本文件由 tools/gen_data.py 生成，来源：02-inputs/时间轴.csv、02-inputs/卖点.csv。\n"
        " * 请勿手改；改完 CSV 后重新运行：python tools/gen_data.py\n"
        " */\n"
        "(function (global) {\n"
        "  'use strict';\n"
        "  global.TIMELINE_DATA = "
        + body.lstrip()
        + ";\n"
        "})(window);\n"
    )


def main():
    parser = argparse.ArgumentParser(description="从两份 CSV 生成 src/timeline-data.js")
    parser.add_argument("--fps", type=int, default=30, help="帧率，默认 30")
    args = parser.parse_args()

    shots = build_shots(read_rows(INPUTS_DIR / "时间轴.csv"))
    points = build_points(read_rows(INPUTS_DIR / "卖点.csv"))
    duration = shots[-1]["end"]
    data = {
        "fps": args.fps,
        "totalFrames": round(duration * args.fps),
        "duration": duration,
        "shots": shots,
        "points": points,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_module(data))
    print(f"已生成 {OUTPUT_PATH.relative_to(TASK_DIR)}：{len(shots)} 段镜头，{len(points)} 条卖点，{data['totalFrames']} 帧")


if __name__ == "__main__":
    main()
