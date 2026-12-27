## MFS — 1080p 版（Motion For SeeWo）

希沃 1080p 一体机开机动画。和 4K 版同一套素材、同一套 trim 裁剪逻辑，
只是画布换成 1920×1080。

### 为什么要有 1080p 版

seewo 走的是 **CPU 路径**（Skia 软解 PNG + CPU 光栅化），4K 版每帧 PNG 是
696×750（约 38 KB），PIL 实测解码 **29.6 ms/帧**；1080p 版帧只有 348×375
（约 16 KB），解码 **10.8 ms/帧** —— 25fps 的帧预算是 40ms，4K 那档已经吃掉
大半，1080p 这档才舒服。

> 帧 PNG 必须是 RGB/RGBA（`AImageView` 解码后只处理 RGBA_8888 / RGB_565 两种
> 位图格式，单通道灰度 PNG 会落进 `default` 分支导致不生成纹理）。所以省解
> 码的办法只有「把帧做小」，这正是 trim 裁剪做的事。

### 资产

| 文件 | 规格 | 大小 |
|---|---|---|
| `bootanimation-1080p.zip` | 画布 1920×1080 @25fps，帧 348×375，trim +786+352 | 0.86 MB |
| `boot0.bmp` | 1920×1080 **8-bit 灰度索引 BMP**，<4MB | 1.98 MB |
| `boot0-24bit-1080p.bmp` | 1920×1080 24-bit（规格最通用，但超 4MB） | 5.93 MB |
| `boot0-24bit-720p.bmp` | 1280×720 24-bit（要 24-bit 又要 <4MB 时用） | 2.64 MB |

1080p 屏用 `bootanimation-1080p.zip`；`boot0.bmp` 三方案任选其一
（构图一致，logo 高 = 屏高 18%，居中；先用 8-bit，固件不吃再换 24-bit）。

### 机制

AOSP bootanimation 每帧：「整屏 glClear」+「在 trim 矩形里画纹理」。
`desc.txt` 第一行 `W H fps` 是逻辑画布；每个 part 目录下的 `trim.txt`
每帧一行 `WxH+X+Y`，指定这一帧贴到画布的哪个位置、多大。

- 没有 trim.txt → 整帧铺满画布（每帧纹理 = 整屏）
- 有 trim.txt → 只画这块矩形，帧 PNG 只需做那么大

1080p 版：帧 348×375，占画布 **6.29%**（绘制面积省 93.7%）。

```
bootanimation-1080p.zip
├── desc.txt        1920 1080 25 / c 1 0 part0 / c 0 0 part1 / c 1 0 part2
├── part0/  (1 帧)  f000.png + trim.txt   ← 首帧
├── part1/  (52 帧) f000..f051.png + trim.txt ← 呼吸循环
└── part2/  (1 帧)  f000.png + trim.txt   ← 收尾
```

ZIP 条目必须 **STORED（不压缩）**，否则 AOSP 会报
`bootanimation.zip is compressed; must be only stored`。

### 性能（1080p 屏，CPU 路径）

| 项 | 整幅 1080p 帧 | 本包 trim 方案 |
|---|---|---|
| 每帧绘制面积 | 2,073,600 px | **130,500 px**（6.3%） |
| 每帧纹理上传 | 8.3 MB | **0.51 MB** |
| 52 帧纹理常驻 | 411 MB | **25.9 MB** |
| 每帧 PNG 解码（PIL 实测） | — | 10.8 ms |
