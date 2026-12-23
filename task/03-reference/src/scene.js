/*
 * 岚隙便携手冲杯 · 8 秒产品介绍动画 —— 逐帧绘制（Canvas 2D）
 *
 * window.renderFrame(n)：按帧号确定地重画整帧（1280×720，30 fps，240 帧）。
 * 画面只取决于帧号，不读时钟、不留跨帧状态；同一帧号每次画出的像素相同。
 * 数据来自 src/timeline-data.js（由 tools/gen_data.py 从 02-inputs 的两份 CSV 生成）。
 * window.sceneState 记录最近一次 renderFrame 的帧号、镜头与各元素包围盒，供判定脚本读取。
 *
 * 画面规则：底色平涂；全场一个光源，在左上；强调色只用在杯套、价格、行动号召按钮和图标的活动部件。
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
  var TAU = Math.PI * 2;

  var COLOR = {
    bg: '#101418',
    accent: '#FF7A3D',
    text: '#F5F1EA',
    panel: '#1B2228',
    line: '#2F3942',
    black: '#000000',
    muted: 'rgba(245, 241, 234, 0.74)'
  };

  // 只用系统字体，不引入外部字体文件。
  var FONT = '"Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC", sans-serif';

  var EASE = {
    linear: function (p) { return p; },
    easeOutCubic: function (p) { var q = 1 - p; return 1 - q * q * q; },
    easeInQuad: function (p) { return p * p; },
    easeInCubic: function (p) { return p * p * p; },
    easeInOutCubic: function (p) { return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; }
  };

  // 版面与动作参数（单位：像素、秒）。镜头起止与缓动来自 CSV，卖点入场秒来自 CSV。
  // 左栏放「杯子 + 标题」这一组：镜头 1 居中，镜头 2 起整体左移，让出右栏给卖点卡片。
  var SPEC = {
    title: {
      text: '岚隙便携手冲杯',
      size: 64,
      weight: 400,
      x: 328,
      centeredX: 532,
      baseline: 352,
      tagline: '把一杯手冲装进通勤包',
      taglineSize: 24,
      taglineWeight: 300,
      taglineBaseline: 432,
      fadeDur: 0.6,
      taglineDelay: 0.3,
      taglineDur: 0.5,
      boxW: 448,
      boxH: 150
    },
    cup: {
      cx: 184,
      centeredCx: 388,
      top: 286,
      bottom: 528,
      sleeveTop: 352,
      sleeveBottom: 432,
      riseDelay: 0.1,
      riseDur: 0.5,
      riseFrom: 470,
      lidDelay: 0.35,
      lidDur: 0.4,
      lidStart: -40,
      steamDur: 0.6,
      lift: 30
    },
    shiftDur: 0.4,
    card: { x: 844, y: 188, w: 360, h: 120, gap: 24, radius: 14, slideDur: 0.4, titleSize: 36, titleWeight: 400, descSize: 20, iconX: 52, iconY: 60, textX: 100 },
    price: { x: 76, y: 624, w: 720, h: 56, radius: 14, dur: 0.4 },
    cta: { x: 844, y: 624, w: 360, h: 56, radius: 14, dur: 0.5, label: '立即预约', labelSize: 26 },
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

  // 面板：平涂底 + 发丝边 + 上沿与左沿的受光（光源在左上）。
  function drawPanel(box, radius) {
    roundRectPath(box.x, box.y, box.w, box.h, radius);
    ctx.fillStyle = COLOR.panel;
    ctx.fill();
    roundRectPath(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1, radius - 0.5);
    ctx.strokeStyle = COLOR.line;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.save();
    roundRectPath(box.x, box.y, box.w, box.h, radius);
    ctx.clip();
    var top = ctx.createLinearGradient(0, box.y, 0, box.y + 10);
    top.addColorStop(0, 'rgba(255, 255, 255, 0.07)');
    top.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = top;
    ctx.fillRect(box.x, box.y, box.w, 10);
    var left = ctx.createLinearGradient(box.x, 0, box.x + 10, 0);
    left.addColorStop(0, 'rgba(255, 255, 255, 0.05)');
    left.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = left;
    ctx.fillRect(box.x, box.y, 10, box.h);
    ctx.restore();
  }

  // 标题区：标题 + 副标题，放在杯子右侧。标题基线对齐杯套上沿，副标题基线对齐杯套下沿。
  function drawTitle(t, shift) {
    var spec = SPEC.title;
    var shot = DATA.shots[0];
    var x = Math.round(lerp(spec.centeredX, spec.x, shift));
    var baseline = spec.baseline - shotLift(shift);
    var box = { x: x, y: baseline - 58, w: spec.boxW, h: spec.boxH };
    var alpha = ease(shot.easeIn, since(t, shot.start, spec.fadeDur));
    if (alpha > 0) {
      ctx.globalAlpha = alpha;
      drawText('title', spec.text, x, baseline, spec.size, spec.weight, COLOR.text);
      ctx.globalAlpha = 1;
    }
    var p = ease(shot.easeIn, since(t, shot.start + spec.taglineDelay, spec.taglineDur));
    if (p > 0) {
      // 副标题从自己的行框下沿升起（遮罩上升），不淡入。
      ctx.save();
      ctx.beginPath();
      ctx.rect(x - 4, baseline + 52, spec.boxW + 8, 38);
      ctx.clip();
      drawText('tagline', spec.tagline, x, baseline + 80 + Math.round((1 - p) * 38), spec.taglineSize, spec.taglineWeight, COLOR.muted);
      ctx.restore();
    }
    return box;
  }

  // 镜头 1 里整组上抬 30 px 贴近画面中心，镜头 2 起回到与左栏对齐的位置。
  function shotLift(shift) {
    return Math.round(SPEC.cup.lift * (1 - shift));
  }

  function cupHalfWidth(y) {
    var spec = SPEC.cup;
    return 84 - 22 * (y - spec.top) / (spec.bottom - spec.top);
  }

  function drawSteam(x, y, t, grow) {
    if (grow <= 0) {
      return;
    }
    var rise = 92 * grow;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (var i = 0; i < 3; i++) {
      var phase = i * 2.1 + 0.6;
      var x0 = x + (i - 1) * 15;
      var grad = ctx.createLinearGradient(0, y, 0, y - rise);
      grad.addColorStop(0, 'rgba(245, 241, 234, 0)');
      grad.addColorStop(0.18, 'rgba(245, 241, 234, 0.34)');
      grad.addColorStop(0.7, 'rgba(245, 241, 234, 0.16)');
      grad.addColorStop(1, 'rgba(245, 241, 234, 0)');
      ctx.strokeStyle = grad;
      for (var pass = 0; pass < 2; pass++) {
        ctx.lineWidth = pass === 0 ? 11 : 4;
        ctx.globalAlpha = pass === 0 ? 0.45 : 0.9;
        ctx.beginPath();
        for (var k = 0; k <= 28; k++) {
          var s = k / 28;
          var px = x0 + Math.sin(s * 4.6 - t * 2.6 + phase) * (2 + 13 * s) + s * s * 10 * (i - 1);
          var py = y - s * rise;
          if (k === 0) {
            ctx.moveTo(px, py);
          } else {
            ctx.lineTo(px, py);
          }
        }
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
  }

  // 杯子：自绘的随行杯。杯身柱面明暗、杯口与杯底椭圆、杯盖接缝、杯套、接触阴影、高光；光源在左上。
  // 入场：杯身从画外升起，杯盖下落落位（杯身下沉 4 px 再回位），蒸汽随后升起。
  function drawCup(t, shift) {
    var spec = SPEC.cup;
    var shot = DATA.shots[0];
    var cx = Math.round(lerp(spec.centeredCx, spec.cx, shift));
    var rise = ease(shot.easeIn, since(t, shot.start + spec.riseDelay, spec.riseDur));
    var lidT = since(t, shot.start + spec.lidDelay, spec.lidDur);
    var lidFall = EASE.easeInQuad(lidT);
    var seat = t - (shot.start + spec.lidDelay + spec.lidDur);
    var dip = seat >= 0 && seat < 0.2 ? Math.round(4 * (1 - EASE.easeOutCubic(seat / 0.2))) : 0;
    var dy = Math.round((1 - rise) * spec.riseFrom) + dip;
    var steam = ease(shot.easeIn, since(t, shot.start + spec.lidDelay + spec.lidDur, spec.steamDur));
    dy -= shotLift(shift);
    // 杯盖轨迹按画布坐标算：从画布上缘外（盖顶 y=-40）单调下落到落位处，不随杯身升起而回飘。
    var lidTop = Math.round(lerp(spec.lidStart, spec.top - 30 - shotLift(shift), lidFall)) + dip;
    var box = { x: cx - 100, y: spec.top - 120, w: 200, h: spec.bottom - spec.top + 150 };
    if (rise <= 0) {
      return box;
    }

    var top = spec.top + dy;
    var bottom = spec.bottom + dy;
    var a0 = 84;
    var a1 = 62;

    // 接触阴影：向右下偏，杯身到位时收紧
    var spread = lerp(1.22, 1, rise) + dip * 0.015;
    ctx.save();
    ctx.translate(cx + 18, bottom + 6);
    ctx.scale(spread, spread * 0.15);
    var shadow = ctx.createRadialGradient(0, 0, 24, 0, 0, 132);
    shadow.addColorStop(0, 'rgba(0, 0, 0, ' + (0.62 * rise).toFixed(3) + ')');
    shadow.addColorStop(0.5, 'rgba(0, 0, 0, ' + (0.3 * rise).toFixed(3) + ')');
    shadow.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = shadow;
    ctx.beginPath();
    ctx.arc(0, 0, 132, 0, TAU);
    ctx.fill();
    ctx.restore();

    function bodyPath() {
      ctx.beginPath();
      ctx.moveTo(cx - a0, top);
      ctx.lineTo(cx - a1, bottom);
      ctx.ellipse(cx, bottom, a1, 11, 0, Math.PI, 0, true);
      ctx.lineTo(cx + a0, top);
      ctx.ellipse(cx, top, a0, 15, 0, 0, Math.PI, false);
      ctx.closePath();
    }

    // 杯身：柱面明暗（左侧受光、右侧暗部、最右一点反光）
    bodyPath();
    var body = ctx.createLinearGradient(cx - a0, 0, cx + a0, 0);
    body.addColorStop(0, '#A8A196');
    body.addColorStop(0.1, '#E6E1D7');
    body.addColorStop(0.24, '#FBFAF6');
    body.addColorStop(0.42, '#E9E4DA');
    body.addColorStop(0.72, '#B9B2A6');
    body.addColorStop(0.9, '#8E887D');
    body.addColorStop(1, '#B3ACA0');
    ctx.fillStyle = body;
    ctx.fill();

    ctx.save();
    bodyPath();
    ctx.clip();
    var ao = ctx.createLinearGradient(0, bottom - 70, 0, bottom + 12);
    ao.addColorStop(0, 'rgba(20, 16, 10, 0)');
    ao.addColorStop(1, 'rgba(20, 16, 10, 0.22)');
    ctx.fillStyle = ao;
    ctx.fillRect(cx - a0, bottom - 70, a0 * 2, 84);
    var streak = ctx.createLinearGradient(0, top + 20, 0, bottom - 30);
    streak.addColorStop(0, 'rgba(255, 255, 255, 0)');
    streak.addColorStop(0.25, 'rgba(255, 255, 255, 0.55)');
    streak.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.strokeStyle = streak;
    ctx.lineWidth = 7;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(cx - 0.56 * a0, top + 26);
    ctx.lineTo(cx - 0.56 * a1, bottom - 34);
    ctx.stroke();
    ctx.restore();

    // 杯口：外沿 + 内壁（杯盖落位前可见）
    ctx.beginPath();
    ctx.ellipse(cx, top, a0, 15, 0, 0, TAU);
    var rim = ctx.createLinearGradient(cx - a0, 0, cx + a0, 0);
    rim.addColorStop(0, '#B8B1A5');
    rim.addColorStop(0.3, '#F7F4EE');
    rim.addColorStop(1, '#9A9489');
    ctx.fillStyle = rim;
    ctx.fill();
    ctx.beginPath();
    ctx.ellipse(cx, top + 0.5, a0 - 7, 11, 0, 0, TAU);
    var inner = ctx.createLinearGradient(cx - a0, 0, cx + a0, 0);
    inner.addColorStop(0, '#0E1216');
    inner.addColorStop(0.55, '#262B30');
    inner.addColorStop(1, '#6E695F');
    ctx.fillStyle = inner;
    ctx.fill();

    // 杯套：强调色平涂，右侧压暗、左侧一道高光；中段保持纯强调色
    var s1 = spec.sleeveTop + dy;
    var s2 = spec.sleeveBottom + dy;
    var h1 = cupHalfWidth(spec.sleeveTop);
    var h2 = cupHalfWidth(spec.sleeveBottom);
    ctx.beginPath();
    ctx.moveTo(cx - h1, s1);
    ctx.ellipse(cx, s1, h1, h1 * 0.18, 0, Math.PI, 0, true);
    ctx.lineTo(cx + h2, s2);
    ctx.ellipse(cx, s2, h2, h2 * 0.18, 0, 0, Math.PI, false);
    ctx.closePath();
    ctx.fillStyle = COLOR.accent;
    ctx.fill();
    ctx.save();
    ctx.clip();
    var shade = ctx.createLinearGradient(cx - h1, 0, cx + h1, 0);
    shade.addColorStop(0, 'rgba(70, 20, 0, 0)');
    shade.addColorStop(0.62, 'rgba(70, 20, 0, 0)');
    shade.addColorStop(1, 'rgba(70, 20, 0, 0.42)');
    ctx.fillStyle = shade;
    ctx.fillRect(cx - h1, s1 - 20, h1 * 2, s2 - s1 + 40);
    var gloss = ctx.createLinearGradient(cx - h1 * 0.78, 0, cx - h1 * 0.36, 0);
    gloss.addColorStop(0, 'rgba(255, 255, 255, 0)');
    gloss.addColorStop(0.5, 'rgba(255, 255, 255, 0.24)');
    gloss.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = gloss;
    ctx.fillRect(cx - h1 * 0.78, s1 - 20, h1 * 0.42, s2 - s1 + 40);
    ctx.restore();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = 'rgba(255, 226, 208, 0.42)';
    ctx.beginPath();
    ctx.ellipse(cx, s1, h1, h1 * 0.18, 0, Math.PI, 0, true);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(96, 34, 4, 0.55)';
    ctx.beginPath();
    ctx.ellipse(cx, s2, h2, h2 * 0.18, 0, 0, Math.PI, false);
    ctx.stroke();

    if (lidT > 0) {
      // 杯盖：盖侧、盖顶、盖顶受光弧、饮水口、盖底接缝
      var l0 = lidTop;
      var l1 = lidTop + 28;
      var lr = 88;
      ctx.beginPath();
      ctx.moveTo(cx - lr, l0);
      ctx.lineTo(cx - lr, l1);
      ctx.ellipse(cx, l1, lr, 16, 0, Math.PI, 0, true);
      ctx.lineTo(cx + lr, l0);
      ctx.closePath();
      var side = ctx.createLinearGradient(cx - lr, 0, cx + lr, 0);
      side.addColorStop(0, '#56626D');
      side.addColorStop(0.2, '#3D4852');
      side.addColorStop(0.6, '#2A323A');
      side.addColorStop(0.9, '#1E252B');
      side.addColorStop(1, '#2B333A');
      ctx.fillStyle = side;
      ctx.fill();
      ctx.beginPath();
      ctx.ellipse(cx, l0, lr, 16, 0, 0, TAU);
      var lidTop = ctx.createRadialGradient(cx - 34, l0 - 6, 4, cx - 34, l0 - 6, 118);
      lidTop.addColorStop(0, '#515D68');
      lidTop.addColorStop(1, '#323C45');
      ctx.fillStyle = lidTop;
      ctx.fill();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.2)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.ellipse(cx, l0, lr - 1, 15, 0, Math.PI * 1.05, Math.PI * 1.6);
      ctx.stroke();
      ctx.beginPath();
      ctx.ellipse(cx + 36, l0 + 4, 17, 6, 0, 0, TAU);
      ctx.fillStyle = '#0F1317';
      ctx.fill();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.ellipse(cx + 36, l0 + 4, 17, 6, 0, 0.1, Math.PI - 0.1);
      ctx.stroke();
      ctx.strokeStyle = '#0C1014';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(cx, l1, lr, 16, 0, 0, Math.PI);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.1)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.ellipse(cx, l1 - 3, lr, 16, 0, 0.15, Math.PI - 0.15);
      ctx.stroke();
      drawSteam(cx + 36, l0 - 1, t, steam);
    }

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

  // 图标：自绘线条，活动部件用强调色。t0 是卡片落定的时刻，之后图标保持小动作。
  function iconClock(ix, iy, t, t0) {
    ctx.lineCap = 'round';
    ctx.strokeStyle = COLOR.text;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(ix, iy, 22, 0, TAU);
    ctx.stroke();
    for (var k = 0; k < 4; k++) {
      var a = k * Math.PI / 2;
      ctx.beginPath();
      ctx.moveTo(ix + Math.cos(a) * 16.5, iy + Math.sin(a) * 16.5);
      ctx.lineTo(ix + Math.cos(a) * 19.5, iy + Math.sin(a) * 19.5);
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(ix, iy);
    ctx.lineTo(ix + Math.cos(-2.2) * 9, iy + Math.sin(-2.2) * 9);
    ctx.moveTo(ix, iy);
    ctx.lineTo(ix + Math.cos(-0.5) * 14, iy + Math.sin(-0.5) * 14);
    ctx.stroke();
    // 秒针匀速走：每 3 秒一圈
    var sweep = Math.max(0, t - t0) * (TAU / 3) - Math.PI / 2;
    ctx.strokeStyle = COLOR.accent;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(ix - Math.cos(sweep) * 4, iy - Math.sin(sweep) * 4);
    ctx.lineTo(ix + Math.cos(sweep) * 17, iy + Math.sin(sweep) * 17);
    ctx.stroke();
    ctx.fillStyle = COLOR.accent;
    ctx.beginPath();
    ctx.arc(ix, iy, 2.6, 0, TAU);
    ctx.fill();
  }

  function iconThermo(ix, iy, t, t0) {
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = COLOR.text;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(ix - 6, iy + 5.6);
    ctx.lineTo(ix - 6, iy - 17);
    ctx.arc(ix, iy - 17, 6, Math.PI, 0, false);
    ctx.lineTo(ix + 6, iy + 5.6);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(ix, iy + 13, 9.5, 0, TAU);
    ctx.stroke();
    for (var k = 0; k < 3; k++) {
      ctx.beginPath();
      ctx.moveTo(ix + 11, iy - 14 + k * 8);
      ctx.lineTo(ix + 15, iy - 14 + k * 8);
      ctx.stroke();
    }
    // 液柱：落定后升起，再缓慢起伏
    var level = 0.3;
    if (t > t0) {
      level = lerp(0.3, 0.74, EASE.easeOutCubic(since(t, t0, 0.9)));
      if (t > t0 + 0.9) {
        level += 0.07 * Math.sin((t - t0 - 0.9) * 2.4);
      }
    }
    var columnTop = iy + 9 - level * 30;
    ctx.fillStyle = COLOR.accent;
    ctx.beginPath();
    ctx.arc(ix, iy + 13, 5.5, 0, TAU);
    ctx.fill();
    ctx.fillRect(ix - 2.2, columnTop, 4.4, iy + 13 - columnTop);
  }

  function iconDrop(ix, iy, t, t0) {
    ctx.lineJoin = 'round';
    ctx.strokeStyle = COLOR.text;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(ix, iy - 23);
    ctx.bezierCurveTo(ix + 5, iy - 13, ix + 16, iy - 3, ix + 16, iy + 7);
    ctx.arc(ix, iy + 7, 16, 0, Math.PI, false);
    ctx.bezierCurveTo(ix - 16, iy - 3, ix - 5, iy - 13, ix, iy - 23);
    ctx.closePath();
    ctx.stroke();
    // 水滴：每 1.5 秒落一次，落到底部泛起一圈涟漪
    var phase = t < t0 ? 0 : ((t - t0) / 1.5) % 1;
    if (phase < 0.62) {
      var fall = phase / 0.62;
      var y = iy - 9 + 15 * fall * fall;
      // 每轮开头 3 帧由 0 长到 1，不在轮廓顶部一帧内凭空出现
      var grow = Math.max(0, Math.min(1, phase * 15));
      ctx.save();
      ctx.translate(ix, y);
      ctx.scale(grow, grow);
      ctx.fillStyle = COLOR.accent;
      ctx.beginPath();
      ctx.moveTo(0, -6.5);
      ctx.bezierCurveTo(2, -3, 3.6, -1, 3.6, 1);
      ctx.arc(0, 1, 3.6, 0, Math.PI, false);
      ctx.bezierCurveTo(-3.6, -1, -2, -3, 0, -6.5);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    } else {
      var q = (phase - 0.62) / 0.38;
      ctx.strokeStyle = 'rgba(255, 122, 61, ' + (1 - q).toFixed(3) + ')';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(ix, iy + 14, 3 + 7 * q, 1 + 2.5 * q, 0, 0, TAU);
      ctx.stroke();
    }
  }

  var ICONS = [iconClock, iconThermo, iconDrop];

  function drawCard(index, t) {
    var box = cardBox(index, t);
    if (box.x >= W) {
      return box;
    }
    drawPanel(box, SPEC.card.radius);
    ICONS[index](box.x + SPEC.card.iconX, box.y + SPEC.card.iconY, t, DATA.points[index].enter + SPEC.card.slideDur);
    drawText('card-title', DATA.points[index].title, box.x + SPEC.card.textX, box.y + 54, SPEC.card.titleSize, SPEC.card.titleWeight, COLOR.text);
    drawText('card-desc', DATA.points[index].desc, box.x + SPEC.card.textX, box.y + 92, SPEC.card.descSize, 400, COLOR.muted);
    note({ role: 'card', kind: 'rect', color: COLOR.panel, index: index, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  // 规格与价格条：在镜头 3 起点从左向右擦除。
  function drawPrice(t) {
    var spec = SPEC.price;
    var shot = DATA.shots[2];
    var p = ease(shot.easeIn, since(t, shot.start, spec.dur));
    var box = { x: spec.x, y: spec.y, w: spec.w, h: spec.h };
    if (p <= 0) {
      return box;
    }
    var x = box.x;
    var y = box.y;
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, Math.round(box.w * p), box.h);
    ctx.clip();
    drawPanel(box, spec.radius);
    drawText('spec-label', '容量', x + 28, y + 35, 16, 400, COLOR.muted);
    drawText('spec', '350 ml', x + 72, y + 36, 22, 400, COLOR.text);
    drawText('spec-label', '尺寸', x + 178, y + 35, 16, 400, COLOR.muted);
    drawText('spec', '82 × 96 mm', x + 222, y + 36, 22, 400, COLOR.text);
    drawText('spec-label', '重量', x + 374, y + 35, 16, 400, COLOR.muted);
    drawText('spec', '268 g', x + 418, y + 36, 22, 400, COLOR.text);
    ctx.fillStyle = COLOR.line;
    ctx.fillRect(x + 158, y + 16, 1, 24);
    ctx.fillRect(x + 354, y + 16, 1, 24);
    drawText('price-label', '首发价', x + 584, y + 35, 16, 400, COLOR.muted, 'right');
    drawText('price', '¥239', x + 696, y + 39, 34, 700, COLOR.accent, 'right');
    ctx.restore();
    note({ role: 'price-bar', kind: 'rect', color: COLOR.panel, x: box.x, y: box.y, w: box.w, h: box.h });
    return box;
  }

  // 行动号召按钮：在镜头 4 起点从右缘推入。
  function drawCta(t) {
    var spec = SPEC.cta;
    var shot = DATA.shots[3];
    var p = ease(shot.easeIn, since(t, shot.start, spec.dur));
    var box = { x: Math.round(lerp(W, spec.x, p)), y: spec.y, w: spec.w, h: spec.h };
    if (p <= 0) {
      return box;
    }
    roundRectPath(box.x, box.y, box.w, box.h, spec.radius);
    ctx.fillStyle = COLOR.accent;
    ctx.fill();
    ctx.save();
    ctx.clip();
    var lit = ctx.createLinearGradient(0, box.y, 0, box.y + 6);
    lit.addColorStop(0, 'rgba(255, 255, 255, 0.22)');
    lit.addColorStop(1, 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = lit;
    ctx.fillRect(box.x, box.y, box.w, 6);
    ctx.restore();
    var mid = box.x + box.w / 2;
    drawText('cta-label', spec.label, mid - 12, box.y + 37, spec.labelSize, 700, COLOR.bg, 'center');
    ctx.strokeStyle = COLOR.bg;
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(mid + 50, box.y + 28);
    ctx.lineTo(mid + 72, box.y + 28);
    ctx.moveTo(mid + 64, box.y + 20);
    ctx.lineTo(mid + 72, box.y + 28);
    ctx.lineTo(mid + 64, box.y + 36);
    ctx.stroke();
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
