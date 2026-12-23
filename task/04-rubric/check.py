#!/usr/bin/env python3
"""自动判定：逐条核对 rubric.md 的判据与交付结构。

用法（任意目录下均可）：
    python 04-rubric/check.py
    python task/04-rubric/check.py

依赖：Python 标准库、Playwright（含 Chromium）、imageio-ffmpeg。
页面类判据在 file:// 与 http:// 两种打开方式下各跑一遍；任一断言失败，退出码为 1。
输出首行是运行时间与判定对象目录，便于核对一份输出来自哪一次运行。
"""
import base64
import csv
import functools
import http.server
import math
import re
import subprocess
import sys
import tempfile
import threading
import time
from html.parser import HTMLParser
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TASK = Path(__file__).resolve().parents[1]
BRIEF = TASK / "01-brief" / "需求原文.md"
INPUTS = TASK / "02-inputs"
REF = TASK / "03-reference"
RUBRIC = TASK / "04-rubric" / "rubric.md"
LICENSES = TASK / "05-licenses" / "来源与授权.md"
MP4 = REF / "out" / "product_intro.mp4"

W, H, FPS, FRAMES = 1280, 720, 30, 240
BG = [16, 20, 24]
ACCENT = [255, 122, 61]
TEXT = [245, 241, 234]

# 画面分区（x0, y0, x1, y1），按 02-inputs/分镜脚本.md 的版面。
TITLE_BAND_SHOT1 = (510, 250, 1000, 345)
TITLE_AREA = (310, 290, 800, 470)
TITLE_INK_BAND = (310, 290, 800, 395)
SLEEVE_AREA = (100, 340, 270, 455)
CARD_AREA = (820, 175, 1240, 615)
PRICE_AREA = (60, 612, 812, 712)
CTA_AREA = (830, 612, 1240, 712)
CARD_ROWS = [248, 392, 536]
CARD_COLUMN = 1024
BACKGROUND_POINTS = [(8, 8), (1271, 8), (8, 711), (1271, 711), (700, 200), (700, 500), (1000, 100), (640, 700)]
LID_BAND = (290, 0, 486, 200)

# 需求原文写死的数值：四段镜头的名称与起止秒、三条卖点与入场秒、卡片滑入 0.4 秒（12 帧）。
EXPECTED_SHOTS = [("标题", 0.0, 2.0), ("卖点", 2.0, 5.0), ("规格与价格", 5.0, 6.5), ("行动号召", 6.5, 8.0)]
EXPECTED_TITLES = ["30 秒出咖啡", "保温 6 小时", "杯盖可拆洗"]
EXPECTED_ENTERS = [2.2, 2.5, 2.8]
CARD_SLIDE_FRAMES = 12

DELIVERABLES = [
    "01-brief/需求原文.md",
    "02-inputs/分镜脚本.md",
    "02-inputs/时间轴.csv",
    "02-inputs/卖点.csv",
    "03-reference/index.html",
    "03-reference/src/scene.js",
    "03-reference/src/timeline-data.js",
    "03-reference/export.py",
    "03-reference/README.md",
    "03-reference/out/product_intro.mp4",
    "04-rubric/rubric.md",
    "04-rubric/check.py",
    "05-licenses/来源与授权.md",
    "tools/gen_data.py",
]
PART_DIRS = ["01-brief", "02-inputs", "03-reference", "04-rubric"]
SAMPLE_LICENSE = "本单样本许可"

SUBIDS = {
    "S1": ["S1.1", "S1.2", "S1.3", "S1.4", "S1.5"],
    "S2": ["S2.1", "S2.2", "S2.3", "S2.4", "S2.5", "S2.6"],
    "S3": ["S3.1", "S3.2", "S3.3", "S3.4", "S3.5"],
    "S4": ["S4.1", "S4.2", "S4.3"],
    "V1": ["V1.1", "V1.2", "V1.3", "V1.4", "V1.5", "V1.6"],
    "V2": ["V2.1", "V2.2", "V2.3", "V2.4", "V2.5"],
    "V3": ["V3.1", "V3.2", "V3.3", "V3.4", "V3.5"],
    "F1": ["F1.1", "F1.2", "F1.3", "F1.4"],
    "F2": ["F2.1", "F2.2", "F2.3", "F2.4", "F2.5", "F2.6"],
    "F3": ["F3.1", "F3.2", "F3.3", "F3.4", "F3.5", "F3.6", "F3.7", "F3.8", "F3.9", "F3.10"],
    "F4": ["F4.1", "F4.2", "F4.3", "F4.4"],
    "Q1": ["Q1.1"],
    "Q2": ["Q2.1", "Q2.2", "Q2.3", "Q2.4"],
    "Q3": ["Q3.1", "Q3.2", "Q3.3", "Q3.4", "Q3.5"],
}


class Result:
    def __init__(self, cid, name, mode=""):
        self.cid = cid
        self.name = name
        self.mode = mode
        self.items = []

    def sub(self, sid, ok, label, measured):
        if sid not in SUBIDS[self.cid] or any(item[0] == sid for item in self.items):
            raise ValueError(f"断言编号 {sid} 不属于 {self.cid} 或重复")
        self.items.append((sid, bool(ok), label, str(measured)))

    def fail_rest(self, message):
        done = {item[0] for item in self.items}
        for sid in SUBIDS[self.cid]:
            if sid not in done:
                self.items.append((sid, False, "未执行", message))

    @property
    def ok(self):
        return len(self.items) == len(SUBIDS[self.cid]) and all(item[1] for item in self.items)


def emit(result):
    status = "PASS" if result.ok else "FAIL"
    mode = f"  [{result.mode}]" if result.mode else ""
    passed = sum(1 for item in result.items if item[1])
    print(f"{status}  {result.cid}  {result.name}{mode}  {passed}/{len(SUBIDS[result.cid])} 条断言通过")
    for sid, ok, label, measured in result.items:
        print(f'  {"PASS" if ok else "FAIL"}  {sid}  {label}  {measured}')


def hex_color(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def box_text(box):
    return f"x {box['x']}–{box['x'] + box['w'] - 1}，y {box['y']}–{box['y'] + box['h'] - 1}（{box['w']}×{box['h']}）"


def boxes_intersect(a, b):
    return not (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"])


def js_round(value):
    return math.floor(value + 0.5)


def read_text(path):
    return path.read_text(encoding="utf-8")


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# --------------------------------------------------------------------------- 结构判据

def check_s1():
    result = Result("S1", "四部分目录与交付文件齐全")
    missing_dirs = [name for name in PART_DIRS if not (TASK / name).is_dir()]
    result.sub("S1.1", not missing_dirs, "四个目录都在", f"存在 {len(PART_DIRS) - len(missing_dirs)}/4" + (f"，缺 {missing_dirs}" if missing_dirs else ""))
    missing = [rel for rel in DELIVERABLES if not (TASK / rel).is_file() or (TASK / rel).stat().st_size == 0]
    result.sub("S1.2", not missing, "交付文件齐全", f"存在且非空 {len(DELIVERABLES) - len(missing)}/{len(DELIVERABLES)}" + (f"，缺 {missing}" if missing else ""))
    actual = sorted(p.relative_to(TASK).as_posix() for p in TASK.rglob("*") if p.is_file())
    extras = [rel for rel in actual if rel not in DELIVERABLES]
    # 只拦缓存、临时文件与字体文件；清单外的笔记、截图等不影响判定（委托方可能往 task/ 里另存文件）。
    unwanted = [rel for rel in extras
                if Path(rel).suffix.lower() in (".pyc", ".pyo", ".ttf", ".otf", ".woff", ".woff2", ".tmp", ".bak", ".log")
                or "__pycache__" in Path(rel).parts or "node_modules" in Path(rel).parts]
    result.sub("S1.3", not unwanted, "无缓存、临时文件与字体文件",
               f"task/ 下共 {len(actual)} 个文件，清单外 {len(extras)} 个；缓存/临时/字体文件 {len(unwanted)} 个" + (f"：{unwanted}" if unwanted else ""))
    pattern = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|(?<![A-Za-z0-9_])/(?:home|Users|tmp|var|opt|mnt|srv)/")
    hits = []
    for rel in DELIVERABLES:
        if Path(rel).suffix.lower() in (".md", ".py", ".js", ".html", ".csv") and (TASK / rel).is_file():
            for number, line in enumerate(read_text(TASK / rel).splitlines(), 1):
                if pattern.search(line):
                    hits.append(f"{rel}:{number}")
    result.sub("S1.4", not hits, "文本文件不含本机绝对路径", f"命中 {len(hits)} 处" + (f"：{hits[:5]}" if hits else ""))

    board = parse_storyboard(read_text(INPUTS / "分镜脚本.md"))
    board_pairs = [(name, start, end) for name, start, end, _, _ in board]
    csv_pairs = [(row["镜头名"].strip(), float(row["起始秒"]), float(row["结束秒"])) for row in read_csv_rows(INPUTS / "时间轴.csv")]
    frames_ok = len(board) == 4 and all(first is not None and last is not None and first == int(round(start * FPS)) and last == int(round(end * FPS)) - 1 for _, start, end, first, last in board)
    ok = board_pairs == EXPECTED_SHOTS == csv_pairs and frames_ok
    measured = "；".join(f"{name} {start}–{end} 秒（帧 {first}–{last}）" for name, start, end, first, last in board)
    measured += f"；与时间轴.csv 一致：{board_pairs == csv_pairs}；与需求原文一致：{board_pairs == EXPECTED_SHOTS}"
    result.sub("S1.5", ok, "分镜脚本镜头表与时间轴.csv、需求原文一致", measured)
    return result


def parse_storyboard(text):
    """从分镜脚本的镜头标题里读出：名称、起止秒、起止帧。"""
    pattern = re.compile(r"^##\s*镜头\s*\d+\s*(.+?)（(\d+(?:\.\d+)?)[–-](\d+(?:\.\d+)?)\s*秒(?:，帧\s*(\d+)[–-](\d+))?）", re.M)
    shots = []
    for match in pattern.finditer(text):
        shots.append((match.group(1).strip(), float(match.group(2)), float(match.group(3)), int(match.group(4)) if match.group(4) else None, int(match.group(5)) if match.group(5) else None))
    return shots


def parse_rubric(text):
    items = {}
    reverse = {}
    category = ""
    current = None
    for line in text.splitlines():
        match = re.match(r"##\s+(视觉|功能|定量)\s*$", line)
        if match:
            category = match.group(1)
            continue
        match = re.match(r"###\s+([VFQ]\d)\s", line)
        if match:
            current = match.group(1)
            items[current] = {"category": category, "needs": [], "asserts": []}
            continue
        match = re.match(r"-\s*对应需求[：:]\s*(.+)", line)
        if match and current:
            items[current]["needs"] = re.findall(r"R\d", match.group(1))
            continue
        match = re.match(r"-\s*check\.py 断言[：:]\s*(.+)", line)
        if match and current:
            items[current]["asserts"] = re.findall(r"[VFQ]\d\.\d+", match.group(1))
            continue
        match = re.match(r"\|\s*(R\d)\s*\|[^|]*\|\s*([^|]+)\|", line)
        if match:
            reverse[match.group(1)] = re.findall(r"[VFQ]\d", match.group(2))
    return items, reverse


def check_s2():
    result = Result("S2", "R1–R7 与 rubric 判据双向覆盖")
    brief_ids = re.findall(r"^###\s+(R\d)\s", read_text(BRIEF), re.M)
    want_r = [f"R{i}" for i in range(1, 8)]
    result.sub("S2.1", sorted(brief_ids) == want_r, "需求原文含 R1–R7", f"解析到 {len(brief_ids)} 条：{'、'.join(brief_ids)}")

    items, reverse = parse_rubric(read_text(RUBRIC))
    want_items = ["V1", "V2", "V3", "F1", "F2", "F3", "F4", "Q1", "Q2", "Q3"]
    counts = {name: sum(1 for item in items.values() if item["category"] == name) for name in ("视觉", "功能", "定量")}
    ok = set(items) == set(want_items) and counts == {"视觉": 3, "功能": 4, "定量": 3}
    result.sub("S2.2", ok, "rubric 含视觉 3 条、功能 4 条、定量 3 条", f"解析到 {len(items)} 条：视觉 {counts['视觉']}、功能 {counts['功能']}、定量 {counts['定量']}")

    uncovered = [rid for rid in want_r if not reverse.get(rid)]
    unknown = [cid for row in reverse.values() for cid in row if cid not in items]
    result.sub("S2.3", not uncovered and not unknown, "每条需求至少对应一条判据", f"有判据的需求 {len(want_r) - len(uncovered)}/7" + (f"，缺 {uncovered}" if uncovered else "") + (f"，未知判据 {unknown}" if unknown else ""))

    bad = [cid for cid, item in items.items() if not item["needs"] or not set(item["needs"]) <= set(want_r)]
    result.sub("S2.4", not bad, "每条判据至少对应一条需求", f"有需求的判据 {len(items) - len(bad)}/{len(items)}" + (f"，异常 {bad}" if bad else ""))

    mismatch = [rid for rid in want_r if {cid for cid, item in items.items() if rid in item["needs"]} != set(reverse.get(rid, []))]
    result.sub("S2.5", not mismatch, "条目内「对应需求」与对照表一致", f"不一致的需求 {len(mismatch)} 条" + (f"：{mismatch}" if mismatch else ""))

    diff = [cid for cid in want_items if cid in items and items[cid]["asserts"] != SUBIDS[cid]]
    result.sub("S2.6", not diff, "每条判据在 check.py 里有对应断言", f"断言编号与 check.py 登记一致 {len(items) - len(diff)}/{len(items)}" + (f"，不一致 {diff}" if diff else ""))
    return result


def check_s3():
    result = Result("S3", "素材来源与授权条目齐全")
    text = read_text(LICENSES)
    lines = text.splitlines()
    # 只核对交付清单里 02-inputs/ 与 03-reference/ 下的文件；委托方另存的文件不需要授权条目。
    files = sorted(rel for rel in DELIVERABLES
                   if rel.startswith(("02-inputs/", "03-reference/")) and (TASK / rel).is_file())
    rows = {}
    for rel in files:
        rows[rel] = next((line for line in lines if f"`{rel}`" in line), None)
    missing = [rel for rel, line in rows.items() if line is None]
    result.sub("S3.1", not missing, "02-inputs 与 03-reference 每个文件都有条目", f"有条目 {len(files) - len(missing)}/{len(files)}" + (f"，缺 {missing}" if missing else ""))
    unlicensed = [rel for rel, line in rows.items() if line is not None and SAMPLE_LICENSE not in line]
    no_cc_by = "CC BY 4.0" not in text
    measured = f"写「{SAMPLE_LICENSE}」的条目 {len(files) - len(unlicensed)}/{len(files)}；全文无 CC BY 4.0：{no_cc_by}"
    result.sub("S3.2", not unlicensed and no_cc_by, "每个条目都写「本单样本许可」，全文无 CC BY 4.0", measured + (f"，缺 {unlicensed}" if unlicensed else ""))
    tools = [("Playwright", "Apache-2.0"), ("Chromium", "BSD-3-Clause"), ("imageio-ffmpeg", "BSD-2-Clause"), ("ffmpeg", "LGPL/GPL"), ("libx264", "GPL-2.0-or-later")]
    absent = [f"{tool}/{lic}" for tool, lic in tools if not any(tool in line and lic in line for line in lines)]
    measured = "、".join(f"{tool}/{lic}" for tool, lic in tools) + f"，缺 {len(absent)} 项"
    result.sub("S3.3", not absent, "第三方工具与编码器写明许可证", measured + (f"：{absent}" if absent else ""))
    keywords = [word for word in ("训练", "评测", "改写加工", "不转售") if word not in text]
    result.sub("S3.4", not keywords, "授权声明含训练、评测、改写加工、不转售", "关键词 训练、评测、改写加工、不转售" + (f"缺 {keywords}" if keywords else " 均在文中"))
    media = sorted(rel for rel in DELIVERABLES if (TASK / rel).is_file() and Path(rel).suffix.lower() in (".ttf", ".otf", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"))
    ok = "系统字体" in text and not media
    result.sub("S3.5", ok, "字体只用系统字体，交付文件里没有字体与图片", f"文中声明系统字体：{'系统字体' in text}；交付文件里的字体/图片 {len(media)} 个" + (f"：{media}" if media else ""))
    return result


class PageMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.meta = {}
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            attrs = dict(attrs)
            if attrs.get("name") in ("task-scene", "task-type", "task-difficulty"):
                self.meta[attrs["name"]] = attrs.get("content", "")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def check_s4():
    result = Result("S4", "选题的场景、题型、难度吻合")
    brief = read_text(BRIEF)
    section = re.search(r"##\s*选题\s*\n(.*?)(?=\n##\s)", brief, re.S)
    section = section.group(1) if section else ""

    def field(name):
        match = re.search(r"-\s*" + name + r"[：:]\s*(.+)", section)
        return match.group(1).strip() if match else ""

    topic = {name: field(name) for name in ("场景", "题型", "难度")}
    ok = topic == {"场景": "产品介绍", "题型": "Visual Coding 代码生成视频", "难度": "中等"}
    result.sub("S4.1", ok, "需求原文选题段写明场景、题型、难度", "；".join(f"{k}={v}" for k, v in topic.items()))

    parser = PageMeta()
    parser.feed(read_text(REF / "index.html"))
    meta = {"场景": parser.meta.get("task-scene", ""), "题型": parser.meta.get("task-type", ""), "难度": parser.meta.get("task-difficulty", "")}
    in_title = all(value and value in parser.title for value in topic.values())
    ok = meta == topic and in_title
    result.sub("S4.2", ok, "页面标题与 meta 写明同样的场景、题型、难度", f"meta：{'；'.join(f'{k}={v}' for k, v in meta.items())}；标题：{parser.title.strip()}")

    head = "\n".join(brief.splitlines()[:6])
    ok = "自拟委托" in head and "不是真实委托脱敏" in head
    result.sub("S4.3", ok, "需求原文开头声明自拟委托", f"文首含「自拟委托」：{'自拟委托' in head}；含「不是真实委托脱敏」：{'不是真实委托脱敏' in head}")
    return result


# --------------------------------------------------------------------------- 页面探针

PROBE_JS = r"""
() => {
  const W = 1280, H = 720, TOTAL = window.TIMELINE_DATA.totalFrames;
  const BG = [16, 20, 24];
  const canvas = document.getElementById('stage');
  const ctx = canvas.getContext('2d');
  function image(frame) {
    if (frame !== undefined && frame !== null) { window.renderFrame(frame); }
    return ctx.getImageData(0, 0, W, H).data;
  }
  function isBg(d, i) { return d[i] === BG[0] && d[i + 1] === BG[1] && d[i + 2] === BG[2]; }
  function hash(frame) {
    const d = image(frame);
    let h = 0x811c9dc5;
    for (let i = 0; i < d.length; i++) { h ^= d[i]; h = Math.imul(h, 0x01000193); }
    return (h >>> 0).toString(16).padStart(8, '0');
  }
  function dataUrl(frame) { image(frame); return canvas.toDataURL('image/png'); }
  function points(frame, pts) {
    const d = image(frame);
    return pts.map(function (p) { const i = (p[1] * W + p[0]) * 4; return [d[i], d[i + 1], d[i + 2]]; });
  }
  function runsV(frame, x, y0, y1) {
    const d = image(frame); const runs = []; let start = -1;
    for (let y = y0; y < y1; y++) {
      const on = !isBg(d, (y * W + x) * 4);
      if (on && start < 0) { start = y; }
      if (!on && start >= 0) { runs.push([start, y - start]); start = -1; }
    }
    if (start >= 0) { runs.push([start, y1 - start]); }
    return runs;
  }
  function runsH(frame, y, x0, x1) {
    const d = image(frame); const runs = []; let start = -1;
    for (let x = x0; x < x1; x++) {
      const on = !isBg(d, (y * W + x) * 4);
      if (on && start < 0) { start = x; }
      if (!on && start >= 0) { runs.push([start, x - start]); start = -1; }
    }
    if (start >= 0) { runs.push([start, x1 - start]); }
    return runs;
  }
  function cardRows(frame, rows, x0, x1) { return rows.map(function (y) { return runsH(frame, y, x0, x1); }); }
  function region(frame, x0, y0, x1, y1) {
    const d = image(frame); let count = 0, minX = W, minY = H, maxX = -1, maxY = -1;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        if (!isBg(d, (y * W + x) * 4)) {
          count++;
          if (x < minX) { minX = x; }
          if (x > maxX) { maxX = x; }
          if (y < minY) { minY = y; }
          if (y > maxY) { maxY = y; }
        }
      }
    }
    return count ? { count: count, x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1 } : { count: 0, x: 0, y: 0, w: 0, h: 0 };
  }
  function countColor(frame, x0, y0, x1, y1, rgb) {
    const d = image(frame); let n = 0;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (d[i] === rgb[0] && d[i + 1] === rgb[1] && d[i + 2] === rgb[2]) { n++; }
      }
    }
    return n;
  }
  // 指定底色以外的像素包围盒：标题画在画布底色上，卡片标题画在卡片底色上。
  function inkBox(frame, x0, y0, x1, y1, bg) {
    const d = image(frame); let count = 0, minX = W, minY = H, maxX = -1, maxY = -1;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (d[i] !== bg[0] || d[i + 1] !== bg[1] || d[i + 2] !== bg[2]) {
          count++;
          if (x < minX) { minX = x; }
          if (x > maxX) { maxX = x; }
          if (y < minY) { minY = y; }
          if (y > maxY) { maxY = y; }
        }
      }
    }
    return count ? { count: count, x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1 } : { count: 0, x: 0, y: 0, w: 0, h: 0 };
  }
  function luma(frame, x0, y0, x1, y1) {
    const d = image(frame); let s = 0;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) { const i = (y * W + x) * 4; s += d[i] + d[i + 1] + d[i + 2]; }
    }
    return s;
  }
  function ink(frame, x0, y0, x1, y1) {
    const d = image(frame); let s = 0;
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * W + x) * 4;
        if (!isBg(d, i)) { s += d[i] + d[i + 1] + d[i + 2] - (BG[0] + BG[1] + BG[2]); }
      }
    }
    return s;
  }
  function stats(frame) {
    const d = image(frame); let bg = 0, nonBg = 0, max = 0, sum = 0, minX = W, minY = H, maxX = -1, maxY = -1;
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const i = (y * W + x) * 4;
        const r = d[i], g = d[i + 1], b = d[i + 2];
        sum += r + g + b;
        const m = Math.max(r, g, b);
        if (m > max) { max = m; }
        if (isBg(d, i)) { bg++; } else {
          nonBg++;
          if (x < minX) { minX = x; }
          if (x > maxX) { maxX = x; }
          if (y < minY) { minY = y; }
          if (y > maxY) { maxY = y; }
        }
      }
    }
    const bbox = nonBg ? { x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1 } : { x: 0, y: 0, w: 0, h: 0 };
    return { bg: bg, nonBg: nonBg, max: max, sum: sum, bbox: bbox };
  }
  function sameTwice(frame) {
    const h1 = hash(frame); const u1 = dataUrl();
    hash((frame * 7 + 13) % TOTAL); hash((frame + 101) % TOTAL);
    const h2 = hash(frame); const u2 = dataUrl();
    return { equal: h1 === h2 && u1 === u2, hash: h1, pngBytes: u1.length };
  }
  function rgbBase64(frame) {
    const d = image(frame); const out = new Uint8Array(W * H * 3);
    for (let i = 0, j = 0; i < d.length; i += 4) { out[j++] = d[i]; out[j++] = d[i + 1]; out[j++] = d[i + 2]; }
    let s = ''; const chunk = 0x8000;
    for (let i = 0; i < out.length; i += chunk) { s += String.fromCharCode.apply(null, out.subarray(i, i + chunk)); }
    return btoa(s);
  }
  // 独立测量字号：记下页面绘制时实际用的字体串，再在离屏 canvas 上按给定字号量同一行文字的宽度。
  function captureFonts(frame) {
    const calls = [];
    const proto = CanvasRenderingContext2D.prototype;
    const original = proto.fillText;
    proto.fillText = function (text, x, y) {
      calls.push({ text: String(text), font: this.font, x: x, y: y });
      return original.apply(this, arguments);
    };
    try { window.renderFrame(frame); } finally { proto.fillText = original; }
    return calls;
  }
  function measureTextWidth(font, text) {
    const off = document.createElement('canvas').getContext('2d');
    off.font = font;
    return off.measureText(text).width;
  }
  window.__probe = { hash: hash, dataUrl: dataUrl, points: points, runsV: runsV, runsH: runsH, cardRows: cardRows,
    region: region, inkBox: inkBox, countColor: countColor, luma: luma, ink: ink, stats: stats, sameTwice: sameTwice, rgbBase64: rgbBase64,
    captureFonts: captureFonts, measureTextWidth: measureTextWidth };
}
"""

LAYOUT_JS = r"""
() => {
  const doc = document.documentElement;
  const rect = (el) => { const b = el.getBoundingClientRect(); return { x: b.left, y: b.top, w: b.width, h: b.height }; };
  const canvas = document.getElementById('stage');
  const button = document.getElementById('play');
  const seek = document.getElementById('seek');
  const top = (el) => {
    const b = el.getBoundingClientRect();
    const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
    return hit === el || el.contains(hit);
  };
  return {
    vw: window.innerWidth, vh: window.innerHeight,
    scrollWidth: doc.scrollWidth, clientWidth: doc.clientWidth, scrollHeight: doc.scrollHeight, clientHeight: doc.clientHeight,
    canvas: rect(canvas), button: rect(button), seek: rect(seek),
    canvasAttr: { w: canvas.width, h: canvas.height },
    canvasVisible: top(canvas), buttonVisible: top(button), seekVisible: top(seek)
  };
}
"""

STYLE_JS = r"""
() => {
  const cs = getComputedStyle(document.getElementById('stage'));
  const bs = getComputedStyle(document.getElementById('play'));
  return { canvasBg: cs.backgroundColor, canvasSize: [cs.width, cs.height], buttonBg: bs.backgroundColor };
}
"""

UI_JS = r"""
() => ({
  seek: document.getElementById('seek').value,
  time: document.getElementById('time').textContent,
  shot: document.getElementById('shot').textContent,
  button: document.getElementById('play').textContent
})
"""

SAMPLE_JS = "() => ({ frame: window.player.currentFrame(), now: window.performance.now(), playing: window.player.isPlaying() })"


class Session:
    def __init__(self, page, mode, base):
        self.page = page
        self.mode = mode
        self.base = base
        self.errors = []
        self.requests = []
        page.on("console", lambda msg: self.errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: self.errors.append(str(err)))
        page.on("request", lambda req: self.requests.append(req.url))

    def is_external(self, url):
        if self.base and url.startswith(self.base):
            return False
        return not (url.startswith("file://") or url.startswith("data:"))

    def probe(self, name, *args):
        return self.page.evaluate("([name, args]) => window.__probe[name](...args)", [name, list(args)])

    def frame(self, number):
        return self.page.evaluate("n => window.renderFrame(n)", number)

    def state(self):
        return self.page.evaluate("() => window.sceneState")

    def visible_cards(self, frame):
        rows = self.probe("cardRows", frame, CARD_ROWS, CARD_AREA[0], CARD_AREA[2])
        return sum(1 for row in rows if row)

    def card_boxes(self, frame):
        boxes = []
        for y, h in self.probe("runsV", frame, CARD_COLUMN, CARD_AREA[1], CARD_AREA[3]):
            horizontal = self.probe("runsH", frame, y + h // 2, CARD_AREA[0], CARD_AREA[2])
            if horizontal:
                boxes.append({"x": horizontal[0][0], "y": y, "w": horizontal[0][1], "h": h})
        return boxes


def layout_fits(m):
    """画布与控件是否都完整落在视口内、未被遮挡，且没有横纵向滚动。"""
    def inside(box):
        return box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["w"] <= m["vw"] and box["y"] + box["h"] <= m["vh"]

    canvas = m["canvas"]
    return (
        m["canvasAttr"] == {"w": W, "h": H}
        and abs(canvas["w"] / canvas["h"] - W / H) <= 0.01
        and inside(canvas) and inside(m["button"]) and inside(m["seek"])
        and m["canvasVisible"] and m["buttonVisible"] and m["seekVisible"]
        and m["scrollWidth"] <= m["clientWidth"] and m["scrollHeight"] <= m["clientHeight"]
    )


def layout_text(m):
    canvas, button, seek = m["canvas"], m["button"], m["seek"]
    return (
        f"视口 {m['vw']}×{m['vh']}：画布 {canvas['w']:.0f}×{canvas['h']:.0f} @ ({canvas['x']:.0f},{canvas['y']:.0f})，"
        f"按钮 {button['w']:.0f}×{button['h']:.0f} @ ({button['x']:.0f},{button['y']:.0f})，"
        f"时间轴 {seek['w']:.0f}×{seek['h']:.0f} @ ({seek['x']:.0f},{seek['y']:.0f})，"
        f"scrollWidth={m['scrollWidth']}，scrollHeight={m['scrollHeight']}"
    )


def check_v1(s):
    result = Result("V1", "视口版面与同屏可见", s.mode)
    m = s.page.evaluate(LAYOUT_JS)
    result.sub("V1.1", m["scrollWidth"] <= m["clientWidth"], "1440×900 无横向滚动条", f"scrollWidth={m['scrollWidth']}，clientWidth={m['clientWidth']}")

    def inside(box):
        return box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["w"] <= m["vw"] and box["y"] + box["h"] <= m["vh"]

    canvas = m["canvas"]
    ok = m["canvasAttr"] == {"w": W, "h": H} and round(canvas["w"]) == W and round(canvas["h"]) == H and inside(canvas) and m["canvasVisible"]
    result.sub("V1.2", ok, "1440×900 画布 1280×720 且完整在视口内", f"画布 {canvas['w']:.0f}×{canvas['h']:.0f} @ ({canvas['x']:.0f},{canvas['y']:.0f})，视口 {m['vw']}×{m['vh']}，未被遮挡：{m['canvasVisible']}")

    button, seek = m["button"], m["seek"]
    ok = inside(button) and inside(seek) and m["buttonVisible"] and m["seekVisible"]
    result.sub("V1.3", ok, "1440×900 播放按钮与时间轴同屏可见", f"按钮 {button['w']:.0f}×{button['h']:.0f} @ ({button['x']:.0f},{button['y']:.0f})，时间轴 {seek['w']:.0f}×{seek['h']:.0f} @ ({seek['x']:.0f},{seek['y']:.0f})，未被遮挡：{m['buttonVisible'] and m['seekVisible']}")

    result.sub("V1.4", m["scrollHeight"] <= m["clientHeight"], "1440×900 无纵向滚动", f"scrollHeight={m['scrollHeight']}，clientHeight={m['clientHeight']}")

    for sid, width, height in (("V1.5", 1366, 768), ("V1.6", 1366, 650)):
        s.page.set_viewport_size({"width": width, "height": height})
        small = s.page.evaluate(LAYOUT_JS)
        result.sub(sid, layout_fits(small), f"{width}×{height} 画布与控件同屏可见、无滚动", layout_text(small))
    s.page.set_viewport_size({"width": 1440, "height": 900})
    return result


def check_v2(s):
    result = Result("V2", "配色与字号", s.mode)
    first = s.probe("stats", 0)
    result.sub("V2.1", first["nonBg"] == 0 and first["bg"] == W * H, "底色 #101418", f"第 0 帧等于 #101418 的像素 {first['bg']}/{W * H}")

    sleeve = s.probe("countColor", 135, *SLEEVE_AREA, ACCENT)
    price = s.probe("countColor", 180, *PRICE_AREA, ACCENT)
    button = s.probe("points", 225, [[900, 652]])[0]
    ratio = s.probe("countColor", 225, 0, 0, W, H, ACCENT) / (W * H)
    ok = sleeve > 1000 and price > 0 and button == ACCENT and ratio <= 0.1
    measured = f"杯套内 #FF7A3D 像素 {sleeve} 个；价格条内 {price} 个；按钮像素 {hex_color(button)}；第 7.5 秒帧强调色占比 {ratio:.1%}（上限 10%）"
    result.sub("V2.2", ok, "强调色 #FF7A3D 只在杯套、价格、按钮", measured)

    text_pixels = s.probe("countColor", 135, *TITLE_AREA, TEXT)
    result.sub("V2.3", text_pixels > 1000, "正文 #F5F1EA", f"标题区 #F5F1EA 实色像素 {text_pixels} 个")

    # 字号独立测量：页面绘制时用的字体串由 fillText 钩子记下；同一字体族在离屏 canvas 上按 64 px / 36 px
    # 量同一行文字的宽度，与第 4.5 秒帧里该行文字的墨迹包围盒宽度比对。文字内容取自需求原文与卖点.csv。
    title_text = re.search(r"标题「([^」]+)」", read_text(BRIEF)).group(1)
    card_titles = [row["卖点标题"].strip() for row in read_csv_rows(INPUTS / "卖点.csv")]
    calls = s.probe("captureFonts", 135)
    cards = s.state()["boxes"]["cards"]
    panel_hex = s.page.evaluate("() => window.Scene.colors.panel")
    panel = [int(panel_hex[i:i + 2], 16) for i in (1, 3, 5)]
    targets = [(title_text, 64, TITLE_INK_BAND, BG)]
    for text, box in zip(card_titles, cards):
        targets.append((text, 36, (box["x"] + 96, box["y"] + 14, box["x"] + 355, box["y"] + 64), panel))
    reports = []
    ok = len(targets) == 4
    for text, size, band, base in targets:
        call = next((item for item in calls if item["text"] == text), None)
        # 浏览器回读的 ctx.font 会把 700 写成 bold、把 400 省略，所以字重按可选处理。
        font = re.match(r"^\s*(?:(\d+|bold|normal)\s+)?(\d+(?:\.\d+)?)px\s+(.+)$", call["font"]) if call else None
        if font is None:
            ok = False
            reports.append(f"{text}：未捕获到绘制或字体串无法解析")
            continue
        expected = s.probe("measureTextWidth", f"{font.group(1) or 'normal'} {size}px {font.group(3)}", text)
        ink = s.probe("inkBox", 135, *band, base)
        delta = (ink["w"] - expected) / expected if expected else 1.0
        ok = ok and ink["count"] > 0 and abs(delta) <= 0.03
        reports.append(f"{text}：页面绘制参数 {font.group(2)} px，墨迹宽 {ink['w']} px，按 {size} px 独立测量 {expected:.1f} px，偏差 {delta:+.1%}")
    result.sub("V2.4", ok, "标题 64 px、卖点标题 36 px（墨迹宽度独立测量，±3%）", "；".join(reports))

    style = s.page.evaluate(STYLE_JS)
    ok = style["canvasBg"] == "rgb(16, 20, 24)" and style["buttonBg"] == "rgb(255, 122, 61)" and style["canvasSize"] == ["1280px", "720px"]
    result.sub("V2.5", ok, "计算样式与规范一致", f"画布底色 {style['canvasBg']}，按钮底色 {style['buttonBg']}，画布 {style['canvasSize'][0]}×{style['canvasSize'][1]}")
    return result


def check_v3(s):
    result = Result("V3", "第 4.5 秒帧版面", s.mode)
    title = s.probe("region", 135, *TITLE_AREA)
    result.sub("V3.1", title["count"] > 0, "标题区包围盒", box_text(title) if title["count"] else "标题区为空")

    cards = s.card_boxes(135)
    result.sub("V3.2", len(cards) == 3, "三张卡片包围盒", "；".join(box_text(box) for box in cards) if cards else "未检出卡片")

    disjoint = len(cards) == 3 and all(not boxes_intersect(title, box) for box in cards)
    gaps = [cards[i + 1]["y"] - (cards[i]["y"] + cards[i]["h"]) for i in range(len(cards) - 1)]
    result.sub("V3.3", disjoint, "标题区与卡片包围盒互不相交", f"标题区与 {len(cards)} 张卡片逐对不相交：{disjoint}；卡片纵向间隔 {gaps} px")

    colors = s.probe("points", 135, [list(p) for p in BACKGROUND_POINTS])
    stats = s.probe("stats", 135)
    ok = all(color == BG for color in colors)
    result.sub("V3.4", ok, "背景像素等于 #101418", "8 个采样点 " + "、".join(hex_color(color) for color in colors) + f"；背景占比 {stats['bg'] / (W * H):.1%}")

    bbox = stats["bbox"]
    ok = bbox["x"] >= 24 and bbox["y"] >= 24 and bbox["x"] + bbox["w"] <= W - 24 and bbox["y"] + bbox["h"] <= H - 24
    result.sub("V3.5", ok, "文字与元素不出画", f"非背景像素范围 x {bbox['x']}–{bbox['x'] + bbox['w'] - 1}，y {bbox['y']}–{bbox['y'] + bbox['h'] - 1}；安全边距 24 px")
    return result


def check_f1(s):
    result = Result("F1", "页面加载与 renderFrame 入口", s.mode)
    result.sub("F1.1", not s.errors, "无控制台 error", f"控制台 error {len(s.errors)} 条" + (f"：{s.errors[:3]}" if s.errors else ""))

    external = [url for url in s.requests if s.is_external(url)]
    result.sub("F1.2", not external, "无外部请求", f"请求 {len(s.requests)} 个，外部 {len(external)} 个" + (f"：{external[:3]}" if external else ""))

    kind = s.page.evaluate("() => typeof window.renderFrame")
    returned = s.frame(135)
    hash0, hash135 = s.probe("hash", 0), s.probe("hash", 135)
    ui = s.page.evaluate(UI_JS)
    ok = kind == "function" and returned == 135 and hash0 != hash135 and ui["seek"] == "135" and "帧 135" in ui["time"]
    result.sub("F1.3", ok, "renderFrame(n) 按帧号重画", f"typeof={kind}，renderFrame(135) 返回 {returned}，像素哈希 {hash0}→{hash135}，读数「{ui['time']}」")

    high = s.frame(999)
    hash_high = s.probe("hash")
    low = s.frame(-5)
    hash_low = s.probe("hash")
    same_high = hash_high == s.probe("hash", 239)
    same_low = hash_low == s.probe("hash", 0)
    result.sub("F1.4", high == 239 and same_high and low == 0 and same_low, "越界帧号钳制到 0–239", f"renderFrame(999)→{high}（与第 239 帧同像素：{same_high}），renderFrame(-5)→{low}（与第 0 帧同像素：{same_low}）")
    return result


def check_f2(s):
    result = Result("F2", "播放、暂停与时间轴", s.mode)
    page = s.page
    if page.evaluate("() => window.player.isPlaying()"):
        page.click("#play")
    s.frame(0)

    page.click("#play")
    a = page.evaluate(SAMPLE_JS)
    page.wait_for_function("() => window.player.currentFrame() >= 30", timeout=5000)
    b = page.evaluate(SAMPLE_JS)
    rate = (b["frame"] - a["frame"]) / ((b["now"] - a["now"]) / 1000)
    ok = b["frame"] >= 30 and 27 <= rate <= 33 and b["playing"]
    result.sub("F2.1", ok, "点播放后按 30 fps 推进", f"第 {a['frame']} 帧→第 {b['frame']} 帧，用时 {(b['now'] - a['now']) / 1000:.2f} s，{rate:.1f} fps")

    page.click("#play")
    c = page.evaluate(SAMPLE_JS)
    time.sleep(0.3)
    d = page.evaluate(SAMPLE_JS)
    result.sub("F2.2", not c["playing"] and c["frame"] == d["frame"], "点暂停后停在当前帧", f"暂停在第 {c['frame']} 帧，0.3 s 后仍为第 {d['frame']} 帧")

    thumb = 16

    def drag_to(target):
        box = page.locator("#seek").bounding_box()
        y = box["y"] + box["height"] / 2
        x_from = box["x"] + thumb / 2 + (box["width"] - thumb) * (int(page.input_value("#seek")) / 239)
        x_to = box["x"] + thumb / 2 + (box["width"] - thumb) * (target / 239)
        page.mouse.move(x_from, y)
        page.mouse.down()
        page.mouse.move(x_to, y, steps=12)
        page.mouse.up()
        return int(page.input_value("#seek"))

    value = drag_to(120)
    e = page.evaluate(SAMPLE_JS)
    same = s.probe("hash") == s.probe("hash", value)
    ui = page.evaluate(UI_JS)
    ok = abs(value - 120) <= 1 and e["frame"] == value and not e["playing"] and same and f"帧 {value}" in ui["time"]
    result.sub("F2.3", ok, "拖动时间轴到第 120 帧（±1）并暂停", f"拖动后滑块值 {value}，画布为第 {e['frame']} 帧且与 renderFrame({value}) 同像素：{same}，读数「{ui['time']}」")

    adjust = 0
    while value != 120 and adjust < 5:
        page.keyboard.press("ArrowRight" if value < 120 else "ArrowLeft")
        value = int(page.input_value("#seek"))
        adjust += 1
    e = page.evaluate(SAMPLE_JS)
    same = s.probe("hash") == s.probe("hash", 120)
    ok = value == 120 and e["frame"] == 120 and not e["playing"] and same
    result.sub("F2.4", ok, "方向键微调到第 120 帧", f"微调 {adjust} 次后滑块值 {value}，画布为第 {e['frame']} 帧且与 renderFrame(120) 同像素：{same}")

    page.click("#play")
    f = page.evaluate(SAMPLE_JS)
    page.wait_for_function("() => window.player.currentFrame() >= 135", timeout=5000)
    g = page.evaluate(SAMPLE_JS)
    page.click("#play")
    rate2 = (g["frame"] - f["frame"]) / ((g["now"] - f["now"]) / 1000)
    ok = f["frame"] >= 120 and g["frame"] > 120 and g["frame"] - 120 <= 30 and 27 <= rate2 <= 33
    result.sub("F2.5", ok, "再点播放从第 120 帧继续", f"点击后首帧第 {f['frame']} 帧，{(g['now'] - f['now']) / 1000:.2f} s 后第 {g['frame']} 帧，{rate2:.1f} fps")

    start = drag_to(225)
    page.click("#play")
    page.wait_for_function("() => !window.player.isPlaying()", timeout=5000)
    h = page.evaluate(SAMPLE_JS)
    time.sleep(0.3)
    i = page.evaluate(SAMPLE_JS)
    ui = page.evaluate(UI_JS)
    stopped = start < 239 and h["frame"] == 239 and not h["playing"] and i["frame"] == 239 and ui["button"] == "播放"
    page.click("#play")
    j = page.evaluate(SAMPLE_JS)
    page.wait_for_function("() => window.player.currentFrame() >= 15", timeout=5000)
    k = page.evaluate(SAMPLE_JS)
    page.click("#play")
    rate3 = (k["frame"] - j["frame"]) / ((k["now"] - j["now"]) / 1000)
    replay = j["playing"] and j["frame"] <= 8 and k["frame"] >= 15 and 27 <= rate3 <= 33
    measured = (
        f"从第 {start} 帧播到第 {h['frame']} 帧后停住，0.3 s 后仍为第 {i['frame']} 帧，按钮「{ui['button']}」；"
        f"再点播放首帧第 {j['frame']} 帧，{(k['now'] - j['now']) / 1000:.2f} s 后第 {k['frame']} 帧，{rate3:.1f} fps"
    )
    result.sub("F2.6", stopped and replay, "播到最后一帧停住，再点播放从第 0 帧重播", measured)
    return result


def check_f3(s):
    result = Result("F3", "镜头切分与入场时序", s.mode)
    data = s.page.evaluate("() => window.TIMELINE_DATA")
    shots = data["shots"]
    csv_shots = [
        {
            "id": row["镜头编号"].strip(),
            "name": row["镜头名"].strip(),
            "start": float(row["起始秒"]),
            "end": float(row["结束秒"]),
            "easeIn": row["入场缓动"].strip(),
            "easeOut": None if row["退场缓动"].strip() in ("", "无") else row["退场缓动"].strip(),
        }
        for row in read_csv_rows(INPUTS / "时间轴.csv")
    ]
    easing = s.page.evaluate("() => Object.keys(window.Scene.easing)")
    contiguous = all(abs(shots[i]["start"] - shots[i - 1]["end"]) < 1e-9 for i in range(1, len(shots)))
    page_pairs = [(shot["name"], shot["start"], shot["end"]) for shot in shots]
    csv_pairs = [(shot["name"], shot["start"], shot["end"]) for shot in csv_shots]
    shot_ids = []
    for number in (24, 90, 180, 225):
        s.frame(number)
        shot_ids.append(s.state()["shot"]["id"])
    ok = (
        len(shots) == 4 and contiguous and shots[0]["start"] == 0 and shots[-1]["end"] == 8
        and data["fps"] == FPS and data["totalFrames"] == FRAMES and shots == csv_shots
        and page_pairs == EXPECTED_SHOTS and csv_pairs == EXPECTED_SHOTS
        and all(shot["easeIn"] in easing and (shot["easeOut"] is None or shot["easeOut"] in easing) for shot in shots)
        and shot_ids == ["S1", "S2", "S3", "S4"]
    )
    measured = "；".join(f"{shot['id']} {shot['name']} {shot['start']}–{shot['end']} s" for shot in shots)
    measured += f"；与时间轴.csv 一致：{shots == csv_shots}；与需求原文的 0–2 / 2–5 / 5–6.5 / 6.5–8 秒一致：页面 {page_pairs == EXPECTED_SHOTS}，CSV {csv_pairs == EXPECTED_SHOTS}；第 24/90/180/225 帧所在镜头 {'、'.join(shot_ids)}"
    result.sub("F3.1", ok, "四段镜头首尾相接、覆盖 0–8 秒", measured)

    title = s.probe("region", 24, *TITLE_BAND_SHOT1)
    cards = s.visible_cards(24)
    others = [s.probe("region", 24, *area)["count"] for area in (PRICE_AREA, CTA_AREA)]
    result.sub("F3.2", title["count"] > 0 and cards == 0 and sum(others) == 0, "0.8 秒帧标题出现且非空", f"标题文字带非背景像素 {title['count']} 个；可见卡片 {cards} 张；价格条/行动号召区域 {others} 个")

    cards = s.probe("region", 90, *CARD_AREA)
    visible = s.visible_cards(90)
    result.sub("F3.3", visible == 3 and cards["count"] > 0, "3 秒帧三张卡片出现且非空", f"可见卡片 {visible} 张，卡片区非背景像素 {cards['count']} 个")

    price = s.probe("region", 180, *PRICE_AREA)
    result.sub("F3.4", price["count"] > 0, "6 秒帧价格条出现且非空", f"价格条区域非背景像素 {price['count']} 个")

    cta = s.probe("region", 225, *CTA_AREA)
    result.sub("F3.5", cta["count"] > 0, "7.5 秒帧行动号召出现且非空", f"行动号召区域非背景像素 {cta['count']} 个")

    early = [s.visible_cards(59)] + [s.probe("region", n, *area)["count"] for n, area in ((149, PRICE_AREA), (194, CTA_AREA))]
    result.sub("F3.6", early == [0, 0, 0], "镜头起点之前不出现", f"第 59 帧可见卡片 {early[0]} 张，第 149 帧价格条区 {early[1]} 个，第 194 帧行动号召区 {early[2]} 个")

    ink = [s.probe("ink", n, *TITLE_BAND_SHOT1) for n in range(0, 25)]
    rising = all(ink[i] <= ink[i + 1] for i in range(24))
    saturated = all(ink[i] == ink[18] for i in range(18, 25))
    ok = ink[0] == 0 and rising and 0 < ink[5] < ink[18] and saturated
    measured = "第 0–24 帧逐帧标题文字墨量（高于底色的亮度和） " + "、".join(str(v) for v in ink) + f"；逐帧不降：{rising}；第 18–24 帧相等：{saturated}"
    result.sub("F3.7", ok, "标题在镜头 1 内淡入，第 18 帧已完全显示", measured)

    enters = [point["enter"] for point in data["points"]]
    counts = [s.visible_cards(js_round(enter * data["fps"]) + 2) for enter in enters]
    result.sub("F3.8", counts == [1, 2, 3], "卖点卡片依次入场", "入场秒 " + "、".join(str(e) for e in enters) + "；入场后 2 帧的可见卡片数 " + "、".join(str(c) for c in counts))

    csv_points = [
        {
            "index": int(row["序号"]),
            "title": row["卖点标题"].strip(),
            "desc": row["卖点说明"].strip(),
            "enter": float(row["入场秒"]),
        }
        for row in read_csv_rows(INPUTS / "卖点.csv")
    ]
    titles = [point["title"] for point in data["points"]]
    enters = [point["enter"] for point in data["points"]]
    same_points = data["points"] == csv_points and titles == EXPECTED_TITLES and enters == EXPECTED_ENTERS
    measured = (
        f"页面 {len(data['points'])} 条，卖点.csv {len(csv_points)} 条，逐行一致：{data['points'] == csv_points}；"
        "页面标题 " + "、".join(titles) + f"（与需求原文一致：{titles == EXPECTED_TITLES}）；入场秒 " + "、".join(str(e) for e in enters) + f"（与需求原文的 2.2 / 2.5 / 2.8 秒一致：{enters == EXPECTED_ENTERS}）"
    )
    result.sub("F3.9", same_points, "卖点数据与卖点.csv、需求原文一致", measured)

    # 杯盖：第 0–24 帧里，画布上缘到杯口上方这一带只可能出现杯盖。
    lid = [s.probe("region", n, *LID_BAND) for n in range(0, 25)]
    visible = [n for n in range(25) if lid[n]["count"] > 0]
    tops = [lid[n]["y"] for n in visible]
    first = visible[0] if visible else None
    absent_before = first is not None and all(lid[n]["count"] == 0 for n in range(first))
    from_top = first is not None and lid[first]["y"] == 0
    downward = all(tops[i] <= tops[i + 1] for i in range(len(tops) - 1)) and all(tops[i] < tops[i + 1] for i in range(len(tops) - 1) if tops[i] > 0)
    ok = absent_before and from_top and downward
    if first is None:
        measured = "第 0–24 帧该区域没有出现杯盖"
    else:
        measured = f"第 {first} 帧起进入画布，此前该区域无非背景像素：{absent_before}；首帧盖顶贴画布上缘（y=0）：{from_top}；第 {first}–{visible[-1]} 帧盖顶上缘 y：" + "、".join(str(v) for v in tops) + f"，单调向下：{downward}"
    result.sub("F3.10", ok, "杯盖从画布上缘外进入并单调下落", measured)
    return result


def check_f4(s):
    result = Result("F4", "价格条与结尾淡出", s.mode)
    accent = s.probe("countColor", 180, *PRICE_AREA, ACCENT)
    text = s.probe("countColor", 180, *PRICE_AREA, TEXT)
    result.sub("F4.1", accent > 0 and text > 0, "6 秒帧价格条含价格与规格文字", f"价格条区域 #FF7A3D 像素 {accent} 个，#F5F1EA 像素 {text} 个")

    button = s.probe("countColor", 225, *CTA_AREA, ACCENT)
    result.sub("F4.2", button > 10000, "7.5 秒帧行动号召为强调色实底", f"行动号召区域 #FF7A3D 像素 {button} 个")

    sums = [s.probe("stats", n)["sum"] for n in range(225, 240)]
    ok = all(sums[i] >= sums[i + 1] for i in range(14)) and sums[0] > sums[-1]
    result.sub("F4.3", ok, "7.5–7.97 秒整帧亮度单调下降", "第 225–239 帧整帧亮度（相对第 225 帧） " + "、".join(f"{v / sums[0]:.2f}" for v in sums))

    last = s.probe("stats", 239)
    result.sub("F4.4", last["max"] == 0, "最后一帧全黑", f"第 239 帧最大通道值 {last['max']}")
    return result


def check_q1(s):
    result = Result("Q1", "逐帧确定性", s.mode)
    frames = [0, 24, 67, 90, 135, 180, 225, 232, 239]
    runs = [s.probe("sameTwice", n) for n in frames]
    ok = all(run["equal"] for run in runs)
    result.sub("Q1.1", ok, "同一帧渲染两次像素无差异", f"抽样帧 {frames}；两次渲染的像素哈希与 PNG 数据相同：{ok}；哈希 " + "、".join(run["hash"] for run in runs))
    return result


def check_q2(s):
    result = Result("Q2", "卡片尺寸、间距与入场缓动", s.mode)
    boxes = s.card_boxes(135)
    widths = [box["w"] for box in boxes]
    heights = [box["h"] for box in boxes]
    ok = len(boxes) == 3 and all(abs(w - 360) <= 1 for w in widths) and all(abs(h - 120) <= 1 for h in heights)
    result.sub("Q2.1", ok, "卡片 360×120（±1）", f"实测宽 {widths} px，高 {heights} px")

    gaps = [boxes[i + 1]["y"] - (boxes[i]["y"] + boxes[i]["h"]) for i in range(len(boxes) - 1)]
    ok = len(gaps) == 2 and all(abs(gap - 24) <= 2 for gap in gaps)
    result.sub("Q2.2", ok, "卡片间距 24 px（±2）", f"实测间距 {gaps} px")

    state = s.state()
    data = s.page.evaluate("() => window.TIMELINE_DATA")
    final_x = state["boxes"]["cards"][0]["x"]
    slide_dur = state["spec"]["card"]["slideDur"]
    steps = CARD_SLIDE_FRAMES
    worst = 0
    decel = True
    traces = []
    for index, point in enumerate(data["points"]):
        first = js_round(point["enter"] * data["fps"])
        lefts = []
        for k in range(1, steps + 1):
            runs = s.probe("runsH", first + k, CARD_ROWS[index], CARD_AREA[0], W)
            left = runs[0][0] if runs else W
            lefts.append(left)
            expected = js_round(W - (W - final_x) * (1 - (1 - k / steps) ** 3))
            worst = max(worst, abs(left - expected))
        shifts = [W - lefts[0]] + [lefts[i - 1] - lefts[i] for i in range(1, len(lefts))]
        decel = decel and all(shifts[i] >= shifts[i + 1] - 1 for i in range(len(shifts) - 1))
        traces.append(f"{lefts[0]}→{lefts[-1]}")
    ok = worst <= 1 and slide_dur == 0.4
    result.sub("Q2.3", ok, "滑入左缘与 easeOutCubic 0.4 秒公式吻合（±1 px）", f"三张卡片各 {steps} 帧（0.4 秒 × 30 fps），左缘 {', '.join(traces)} px，与公式最大偏差 {worst} px；页面 slideDur={slide_dur} s")
    result.sub("Q2.4", decel, "滑入逐帧位移不增", f"三张卡片逐帧位移单调不增：{decel}")
    return result


# --------------------------------------------------------------------------- 成片判据

def psnr(a, b):
    total = 0
    for x, y in zip(a, b):
        diff = x - y
        total += diff * diff
    mse = total / len(a)
    return float("inf") if mse == 0 else 10 * math.log10(255 * 255 / mse)


def check_q3(canvas_rgb):
    result = Result("Q3", "成片规格与内容")
    if not MP4.is_file():
        result.fail_rest(f"缺少 {MP4.relative_to(TASK)}")
        return result
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        result.fail_rest(f"未安装 imageio-ffmpeg：{exc}")
        return result
    exe = imageio_ffmpeg.get_ffmpeg_exe()

    info = subprocess.run([exe, "-hide_banner", "-i", str(MP4)], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    duration = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info)
    video = re.search(r"Stream #0:\d+.*?Video:.*?[\s,](\d{2,5})x(\d{2,5})[\s,].*?([\d.]+) fps", info)
    seconds = int(duration.group(1)) * 3600 + int(duration.group(2)) * 60 + float(duration.group(3)) if duration else None

    size = W * H * 3
    count = 0
    frame135 = None
    last = None
    with tempfile.TemporaryFile() as errfile:
        decoder = subprocess.Popen([exe, "-v", "error", "-i", str(MP4), "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=errfile)
        while True:
            buf = decoder.stdout.read(size)
            if len(buf) < size:
                break
            if count == 135:
                frame135 = buf
            last = buf
            count += 1
        decoder.wait()
        errfile.seek(0)
        errors = errfile.read().decode("utf-8", errors="replace").strip()
    decoded = decoder.returncode == 0 and not errors and count > 0
    result.sub("Q3.1", decoded, "MP4 存在且可解码", f"{MP4.relative_to(TASK)}，{MP4.stat().st_size} 字节，解码 {count} 帧，ffmpeg 报错：{errors or '无'}")

    ok = seconds is not None and abs(seconds - 8.0) <= 0.05 and video is not None and (int(video.group(1)), int(video.group(2))) == (W, H) and abs(float(video.group(3)) - FPS) < 0.01
    measured = f"时长 {seconds} s，分辨率 {video.group(1)}×{video.group(2)}，{video.group(3)} fps" if video and seconds is not None else "未能从 -i 输出解析时长或视频流"
    result.sub("Q3.2", ok, "时长 8 秒、1280×720、30 fps", measured)

    result.sub("Q3.3", count == FRAMES, "帧数 240", f"解码得到 {count} 帧")

    if canvas_rgb is None or frame135 is None:
        result.sub("Q3.4", False, "成片第 135 帧与网页第 135 帧一致", "缺少网页第 135 帧像素或成片第 135 帧")
    else:
        value = psnr(frame135, canvas_rgb)
        result.sub("Q3.4", value >= 30, "成片第 135 帧与网页第 135 帧一致（PSNR ≥ 30 dB）", f"PSNR {value:.2f} dB")

    if last is None:
        result.sub("Q3.5", False, "成片最后一帧为黑", "没有解码出帧")
    else:
        peak = max(last)
        result.sub("Q3.5", peak <= 8, "成片最后一帧为黑", f"最后一帧最大通道值 {peak}")
    return result


# --------------------------------------------------------------------------- 主流程

STRUCTURAL = [
    ("S1", "四部分目录与交付文件齐全", check_s1),
    ("S2", "R1–R7 与 rubric 判据双向覆盖", check_s2),
    ("S3", "素材来源与授权条目齐全", check_s3),
    ("S4", "选题的场景、题型、难度吻合", check_s4),
]

PAGE_CHECKS = [
    ("V1", "视口版面与同屏可见", check_v1),
    ("V2", "配色与字号", check_v2),
    ("V3", "第 4.5 秒帧版面", check_v3),
    ("F1", "页面加载与 renderFrame 入口", check_f1),
    ("F2", "播放、暂停与时间轴", check_f2),
    ("F3", "镜头切分与入场时序", check_f3),
    ("F4", "价格条与结尾淡出", check_f4),
    ("Q1", "逐帧确定性", check_q1),
    ("Q2", "卡片尺寸、间距与入场缓动", check_q2),
]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def failed(cid, name, mode, message):
    result = Result(cid, name, mode)
    result.fail_rest(message)
    return result


def run_page_checks(playwright, mode, url, base, canvas_rgb):
    results = []
    browser = playwright.chromium.launch()
    try:
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        try:
            page = context.new_page()
            session = Session(page, mode, base)
            page.goto(url)
            page.wait_for_function("typeof window.renderFrame === 'function' && typeof window.player === 'object'")
            page.evaluate(PROBE_JS)
            for cid, name, check in PAGE_CHECKS:
                try:
                    result = check(session)
                except Exception as exc:
                    result = failed(cid, name, mode, f"{type(exc).__name__}: {exc}")
                results.append(result)
                if mode == "file://" and cid == "V3" and canvas_rgb[0] is None:
                    try:
                        canvas_rgb[0] = base64.b64decode(session.probe("rgbBase64", 135))
                    except Exception:
                        canvas_rgb[0] = None
        finally:
            context.close()
    finally:
        browser.close()
    return results


def main():
    print(f"运行时间：{time.strftime('%Y-%m-%d %H:%M:%S')}；判定对象：{TASK}")
    results = []

    def record(result):
        results.append(result)
        emit(result)

    for cid, name, check in STRUCTURAL:
        try:
            record(check())
        except Exception as exc:
            record(failed(cid, name, "", f"{type(exc).__name__}: {exc}"))

    canvas_rgb = [None]
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        for mode in ("file://", "http://"):
            for cid, name, _ in PAGE_CHECKS:
                record(failed(cid, name, mode, f"未安装 Playwright：{exc}；安装：pip install playwright && playwright install chromium"))
    else:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(REF)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with sync_playwright() as playwright:
                for mode, url, origin in (("file://", (REF / "index.html").as_uri(), None), ("http://", base + "/", base)):
                    try:
                        for result in run_page_checks(playwright, mode, url, origin, canvas_rgb):
                            record(result)
                    except Exception as exc:
                        for cid, name, _ in PAGE_CHECKS:
                            record(failed(cid, name, mode, f"{type(exc).__name__}: {exc}"))
        finally:
            server.shutdown()
            server.server_close()

    try:
        record(check_q3(canvas_rgb[0]))
    except ImportError as exc:
        record(failed("Q3", "成片规格与内容", "", f"未安装 imageio-ffmpeg：{exc}；安装：pip install imageio-ffmpeg"))
    except Exception as exc:
        record(failed("Q3", "成片规格与内容", "", f"{type(exc).__name__}: {exc}"))

    failed_results = [result for result in results if not result.ok]
    print()
    print(f"合计：{len(results)} 项结果，PASS {len(results) - len(failed_results)}，FAIL {len(failed_results)}")
    if failed_results:
        print("未通过：" + "、".join(f"{result.cid}[{result.mode}]" if result.mode else result.cid for result in failed_results))
    return 1 if failed_results else 0


if __name__ == "__main__":
    sys.exit(main())
