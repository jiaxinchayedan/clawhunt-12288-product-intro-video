/*
 * 本文件由 tools/gen_data.py 生成，来源：02-inputs/时间轴.csv、02-inputs/卖点.csv。
 * 请勿手改；改完 CSV 后重新运行：python tools/gen_data.py
 */
(function (global) {
  'use strict';
  global.TIMELINE_DATA = {
      "fps": 30,
      "totalFrames": 240,
      "duration": 8.0,
      "shots": [
        {
          "id": "S1",
          "name": "标题",
          "start": 0.0,
          "end": 2.0,
          "easeIn": "easeOutCubic",
          "easeOut": null
        },
        {
          "id": "S2",
          "name": "卖点",
          "start": 2.0,
          "end": 5.0,
          "easeIn": "easeOutCubic",
          "easeOut": null
        },
        {
          "id": "S3",
          "name": "规格与价格",
          "start": 5.0,
          "end": 6.5,
          "easeIn": "easeOutCubic",
          "easeOut": null
        },
        {
          "id": "S4",
          "name": "行动号召",
          "start": 6.5,
          "end": 8.0,
          "easeIn": "easeOutCubic",
          "easeOut": "easeInCubic"
        }
      ],
      "points": [
        {
          "index": 1,
          "title": "30 秒出咖啡",
          "desc": "注水即萃，办公室也能喝到手冲",
          "enter": 2.2
        },
        {
          "index": 2,
          "title": "保温 6 小时",
          "desc": "双层真空杯身，热饮久放不凉",
          "enter": 2.5
        },
        {
          "index": 3,
          "title": "杯盖可拆洗",
          "desc": "旋转取下冲洗，不留咖啡残渣",
          "enter": 2.8
        }
      ]
    };
})(window);
