/*
 * 岚隙便携手冲杯 · 8 秒产品介绍动画 —— 逐帧绘制（Canvas 2D）
 *
 * window.renderFrame(n)：按帧号确定地重画整帧（1280×720，30 fps，240 帧）。
 * 画面只取决于帧号，不读时钟、不留跨帧状态；同一帧号每次画出的像素相同。
 * 数据来自 src/timeline-data.js（由 tools/gen_data.py 从 02-inputs 的两份 CSV 生成）。
 * window.sceneState 记录最近一次 renderFrame 的帧号、镜头与各元素包围盒，供判定脚本读取。
 */
(function (global) {
  'use strict';

  var DATA = global.TIMELINE_DATA;
  if (!DATA) {
    throw new Error('缺少 TIMELINE_DATA：请先加载 src/timeline-data.js');
  }

  var W = 1280;
  var H = 720;
  var FPS = DATA.fps;
  var TOTAL = DATA.totalFrames;
  var LAST = TOTAL - 1;

  var COLOR = {
    bg: '#101418',
    accent: '#FF7A3D',
    text: '#F5F1EA',
    panel: '#1B2228',
    line: '#2F3942',
    black: '#000000'
  };

  // 只用系统字体，不引入外部字体文件。
  var FONT = '"Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC", sans-serif';

  var EASE = {
    linear: function (p) { return p; },
    easeOutCubic: function (p) { var q = 1 - p; return 1 - q * q * q; },
    easeInCubic: function (p) { return p * p * p; },
    easeInOutCubic: function (p) { return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; }
  };

  // 版面与动作参数（单位：像素、秒）。镜头起止与缓动来自 CSV，卖点入场秒来自 CSV。
  var SPEC = {
    title: {
      text: '岚隙便携手冲杯',
      size: 64,
      tagline: '把一杯手冲装进通勤包',
      taglineSize: 24,
      taglineDelay: 0.3,
      fadeDur: 0.6,
      x: 76,
      centeredX: 416,
      y: 36,
      baseline: 110,
      taglineBaseline: 152,
      barW: 64,
      barH: 6,
      boxW: 448,
      boxH: 124
    },
    shiftDur: 0.4,
    card: { x: 844, y: 188, w: 360, h: 120, gap: 24, radius: 14, slideDur: 0.4, titleSize: 36, descSize: 20 },
    price: { x: 76, y: 624, w: 720, h: 56, radius: 12, dur: 0.5, rise: 24 },
    cta: { x: 844, y: 624, w: 360, h: 56, radius: 12, dur: 0.5, rise: 24, label: '立即预约', labelSize: 28 },
    cup: { cx: 436, centeredCx: 640, fadeDelay: 0.2, fadeDur: 0.8 },
    outro: { start: 7.5, end: 7.9 }
  };

  var canvas = null;
  var ctx = null;
  var paints = [];

  function clamp01(v) {
    return v < 0 ? 0 : (v > 1 ? 1 : v);
  }

  function lerp(a, b, p) {
    return a + (b - a) * p;
  }

  function ease(name, p) {
    var fn = EASE[name];
    if (!fn) {
      throw new Error('未知缓动：' + name);
    }
    return fn(clamp01(p));
  }

  // 从 start 起经过 dur 秒的进度，夹在 0–1。
  function since(t, start, dur) {
    return clamp01((t - start) / dur);
  }

  function shotIndexAt(t) {
    for (var i = 0; i < DATA.shots.length; i++) {
      if (t < DATA.shots[i].end) {
        return i;
      }
    }
    return DATA.shots.length - 1;
  }

  function ensureCanvas() {
    if (ctx) {
      return;
    }
    canvas = document.getElementById('stage');
    if (!canvas) {
      throw new Error('找不到画布 #stage');
    }
    canvas.width = W;
    canvas.height = H;
    ctx = canvas.getContext('2d', { alpha: false });
  }

  function note(entry) {
    paints.push(entry);
  }

  function roundRectPath(x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.arcTo(x + w, y, x + w, y + r, r);
    ctx.lineTo(x + w, y + h - r);
    ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
    ctx.lineTo(x + r, y + h);
    ctx.arcTo(x, y + h, x, y + h - r, r);
    ctx.lineTo(x, y + r);
    ctx.arcTo(x, y, x + r, y, r);
    ctx.closePath();
  }

  function drawText(role, text, x, baseline, size, weight, color, align) {
    ctx.font = weight + ' ' + size + 'px ' + FONT;
    ctx.textAlign = align || 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = color;
    ctx.fillText(text, x, baseline);
    note({ role: role, kind: 'text', text: text, size: size, weight: weight, color: color, x: x, y: baseline, align: align || 'left' });
  }

  // 标题区：强调条 + 标题 + 副标题。镜头 1 居中，镜头 2 起左移让出右栏。
  function drawTitle(t, shift) {
    var spec = SPEC.title;
    var shot = DATA.shots[0];
    var x = Math.round(lerp(spec.centeredX, spec.x, shift));
    var box = { x: x, y: spec.y, w: spec.boxW, h: spec.boxH };
    var alpha = ease(shot.easeIn, since(t, shot.start, spec.fadeDur));
    if (alpha <= 0) {
      return box;
    }
    ctx.globalAlpha = alpha;
    ctx.fillStyle = COLOR.accent;
    ctx.fillRect(x, spec.y, spec.barW, spec.barH);
    note({ role: 'title-bar', kind: 'rect', color: COLOR.accent, x: x, y: spec.y, w: spec.barW, h: spec.barH });
    drawText('title', spec.text, x, spec.baseline, spec.size, 700, COLOR.text);
    var tagAlpha = ease(shot.easeIn, since(t, shot.start + spec.taglineDelay, spec.fadeDur));
    if (tagAlpha > 0) {
      ctx.globalAlpha = tagAlpha;
      drawText('tagline', spec.tagline, x, spec.taglineBaseline, spec.taglineSize, 400, COLOR.text);
    }
    ctx.globalAlpha = 1;
    return box;
  }

  function cupHalfWidth(y) {
    return 80 - (y - 312) * (20 / 236);
  }

  function drawSteam(cx, topY, t) {
    var rise = 76;
    var grad = ctx.createLinearGradient(0, topY, 0, topY - rise);
    grad.addColorStop(0, 'rgba(245, 241, 234, 0)');
    grad.addColorStop(0.3, 'rgba(245, 241, 234, 0.42)');
    grad.addColorStop(1, 'rgba(245, 241, 234, 0)');
    ctx.strokeStyle = grad;
    ctx.lineWidth = 7;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (var i = 0; i < 3; i++) {
      var x0 = cx + (i - 1) * 26;
      var phase = i * 2.1;
      ctx.beginPath();
      for (var k = 0; k <= 24; k++) {
        var s = k / 24;
        var y = topY - s * rise;
        var x = x0 + Math.sin(s * 5.2 - t * 2.4 + phase) * (4 + 10 * s);
        if (k === 0) {
          ctx.moveTo(x, y);
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
    }
  }

  // 杯子：自绘的随行杯线稿（杯身、握持圈、杯盖、饮水口、蒸汽）。
  function drawCup(t, shift) {
    var spec = SPEC.cup;
    var shot = DATA.shots[0];
    var cx = Math.round(lerp(spec.centeredCx, spec.cx, shift));
    var box = { x: cx - 110, y: 190, w: 220, h: 392 };
    var alpha = ease(shot.easeIn, since(t, shot.start + spec.fadeDelay, spec.fadeDur));
    if (alpha <= 0) {
      return box;
    }
    ctx.save();
    ctx.globalAlpha = alpha;

    ctx.fillStyle = 'rgba(0, 0, 0, 0.35)';
    ctx.beginPath();
    ctx.ellipse(cx, 566, 104, 12, 0, 0, Math.PI * 2);
    ctx.fill();

    drawSteam(cx, 268, t);

    var topY = 312;
    var botY = 548;
    var topHW = 80;
    var botHW = 60;
    var r = 20;
    ctx.beginPath();
    ctx.moveTo(cx - topHW, topY);
    ctx.lineTo(cx + topHW, topY);
    ctx.lineTo(cx + botHW, botY - r);
    ctx.quadraticCurveTo(cx + botHW - 1, botY, cx + botHW - r, botY);
    ctx.lineTo(cx - botHW + r, botY);
    ctx.quadraticCurveTo(cx - botHW + 1, botY, cx - botHW, botY - r);
    ctx.closePath();
    var body = ctx.createLinearGradient(cx - topHW, 0, cx + topHW, 0);
    body.addColorStop(0, '#F5F1EA');
    body.addColorStop(0.55, '#EDE8DF');
    body.addColorStop(1, '#CFC8BC');
    ctx.fillStyle = body;
    ctx.fill();

    var y1 = 386;
    var y2 = 446;
    var hw1 = cupHalfWidth(y1);
    var hw2 = cupHalfWidth(y2);
    ctx.beginPath();
    ctx.moveTo(cx - hw1, y1);
    ctx.lineTo(cx + hw1, y1);
    ctx.lineTo(cx + hw2, y2);
    ctx.lineTo(cx - hw2, y2);
    ctx.closePath();
    ctx.fillStyle = COLOR.accent;
    ctx.fill();

    roundRectPath(cx - 90, 282, 180, 32, 9);
    ctx.fillStyle = '#3A454E';
    ctx.fill();
    ctx.fillStyle = '#52606B';
    ctx.fillRect(cx - 78, 288, 156, 3);

    roundRectPath(cx - 22, 268, 44, 18, 7);
    ctx.fillStyle = '#3A454E';
    ctx.fill();

    ctx.restore();
    note({ role: 'cup', kind: 'shape', color: COLOR.accent, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  // 卡片在帧内的位置：从画布右缘外滑到 x=844，easeOutCubic 0.4 秒。
  function cardBox(index, t) {
    var spec = SPEC.card;
    var shot = DATA.shots[1];
    var p = ease(shot.easeIn, since(t, DATA.points[index].enter, spec.slideDur));
    return {
      x: Math.round(lerp(W, spec.x, p)),
      y: spec.y + index * (spec.h + spec.gap),
      w: spec.w,
      h: spec.h
    };
  }

  function drawCard(index, t) {
    var box = cardBox(index, t);
    if (box.x >= W) {
      return box;
    }
    var radius = SPEC.card.radius;
    roundRectPath(box.x, box.y, box.w, box.h, radius);
    ctx.fillStyle = COLOR.panel;
    ctx.fill();
    ctx.save();
    ctx.clip();
    ctx.fillStyle = COLOR.accent;
    ctx.fillRect(box.x, box.y, 6, box.h);
    ctx.restore();
    roundRectPath(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1, radius - 0.5);
    ctx.strokeStyle = COLOR.line;
    ctx.lineWidth = 1;
    ctx.stroke();
    drawText('card-title', DATA.points[index].title, box.x + 30, box.y + 54, SPEC.card.titleSize, 700, COLOR.text);
    drawText('card-desc', DATA.points[index].desc, box.x + 30, box.y + 94, SPEC.card.descSize, 400, COLOR.text);
    note({ role: 'card', kind: 'rect', color: COLOR.panel, index: index, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  function drawPanel(box, radius) {
    roundRectPath(box.x, box.y, box.w, box.h, radius);
    ctx.fillStyle = COLOR.panel;
    ctx.fill();
    roundRectPath(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1, radius - 0.5);
    ctx.strokeStyle = COLOR.line;
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // 规格与价格条：在镜头 3 起点上移 24 px 并淡入。
  function drawPrice(t) {
    var spec = SPEC.price;
    var shot = DATA.shots[2];
    var p = ease(shot.easeIn, since(t, shot.start, spec.dur));
    var box = { x: spec.x, y: spec.y + Math.round((1 - p) * spec.rise), w: spec.w, h: spec.h };
    if (p <= 0) {
      return box;
    }
    ctx.globalAlpha = p;
    drawPanel(box, spec.radius);
    var x = box.x;
    var y = box.y;
    drawText('spec', '350 ml', x + 24, y + 37, 26, 700, COLOR.text);
    ctx.fillStyle = COLOR.line;
    ctx.fillRect(x + 126, y + 14, 1, 28);
    drawText('spec', '82 × 96 mm', x + 146, y + 36, 22, 400, COLOR.text);
    ctx.fillRect(x + 285, y + 14, 1, 28);
    drawText('spec', '268 g', x + 305, y + 36, 22, 400, COLOR.text);
    drawText('price-label', '首发价', x + 584, y + 35, 16, 400, COLOR.text, 'right');
    drawText('price', '¥239', x + 696, y + 39, 34, 700, COLOR.accent, 'right');
    ctx.globalAlpha = 1;
    note({ role: 'price-bar', kind: 'rect', color: COLOR.panel, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  // 行动号召按钮：在镜头 4 起点上移 24 px 并淡入。
  function drawCta(t) {
    var spec = SPEC.cta;
    var shot = DATA.shots[3];
    var p = ease(shot.easeIn, since(t, shot.start, spec.dur));
    var box = { x: spec.x, y: spec.y + Math.round((1 - p) * spec.rise), w: spec.w, h: spec.h };
    if (p <= 0) {
      return box;
    }
    ctx.globalAlpha = p;
    roundRectPath(box.x, box.y, box.w, box.h, spec.radius);
    ctx.fillStyle = COLOR.accent;
    ctx.fill();
    drawText('cta-label', spec.label, box.x + box.w / 2, box.y + 37, spec.labelSize, 700, COLOR.bg, 'center');
    ctx.globalAlpha = 1;
    note({ role: 'cta', kind: 'rect', color: COLOR.accent, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  // 结尾淡出到黑：7.5–7.9 秒，缓动取最后一段镜头的退场缓动。
  function drawOutro(t) {
    var last = DATA.shots[DATA.shots.length - 1];
    var p = ease(last.easeOut || 'linear', since(t, SPEC.outro.start, SPEC.outro.end - SPEC.outro.start));
    if (p <= 0) {
      return 0;
    }
    ctx.globalAlpha = p;
    ctx.fillStyle = COLOR.black;
    ctx.fillRect(0, 0, W, H);
    ctx.globalAlpha = 1;
    return p;
  }

  function renderFrame(n) {
    ensureCanvas();
    var num = Number(n);
    var frame = isFinite(num) ? Math.min(LAST, Math.max(0, Math.round(num))) : 0;
    var t = frame / FPS;
    var shotIndex = shotIndexAt(t);
    var shot = DATA.shots[shotIndex];
    var shift = ease(DATA.shots[1].easeIn, since(t, DATA.shots[1].start, SPEC.shiftDur));

    paints = [];
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    ctx.fillStyle = COLOR.bg;
    ctx.fillRect(0, 0, W, H);
    note({ role: 'background', kind: 'rect', color: COLOR.bg, x: 0, y: 0, w: W, h: H });

    var cupBox = drawCup(t, shift);
    var titleBox = drawTitle(t, shift);
    var cardBoxes = [];
    for (var i = 0; i < DATA.points.length; i++) {
      cardBoxes.push(drawCard(i, t));
    }
    var priceBox = drawPrice(t);
    var ctaBox = drawCta(t);
    var outro = drawOutro(t);

    global.sceneState = {
      frame: frame,
      time: t,
      fps: FPS,
      totalFrames: TOTAL,
      shot: { index: shotIndex, id: shot.id, name: shot.name, start: shot.start, end: shot.end },
      spec: {
        width: W,
        height: H,
        colors: COLOR,
        title: { text: SPEC.title.text, size: SPEC.title.size, fadeDur: SPEC.title.fadeDur },
        card: { w: SPEC.card.w, h: SPEC.card.h, gap: SPEC.card.gap, titleSize: SPEC.card.titleSize, slideDur: SPEC.card.slideDur },
        outro: SPEC.outro
      },
      boxes: { title: titleBox, cup: cupBox, cards: cardBoxes, price: priceBox, cta: ctaBox },
      outro: outro,
      paints: paints
    };
    return frame;
  }

  global.renderFrame = renderFrame;
  global.Scene = {
    renderFrame: renderFrame,
    spec: SPEC,
    colors: COLOR,
    easing: EASE,
    fps: FPS,
    totalFrames: TOTAL
  };
})(window);
