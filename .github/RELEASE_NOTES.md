## MFS — Motion For SeeWo

希沃 4K 一体机开机动画。源素材 720×1280 的 Apple logo 呼吸光晕动画，
重新构图到 **4K 横屏**，并用 `trim.txt` 把每帧裁到 logo 附近的 696×750。

### 关键：不需要 4K 图片

AOSP bootanimation 每帧做的是「整屏清 + 在 trim 矩形里画纹理」：

- `desc.txt` 第一行 `W H fps` 只是**逻辑画布**，写成 `3840 2160 25`；
- 每个 part 目录下放一个 `trim.txt`（每帧一行 `WxH+X+Y`），指定这一帧
  **贴到画布的哪个位置、多大**；
- 于是帧 PNG 本身可以只有 `696×750`（logo 附近那块），而不是整幅 3840×2160；
- 正常屏幕 `ratioW=ratioH=1`，**1:1 像素，不缩放，不会糊**。

结果：绘制面积只占画布的 **6.29%**，相对整幅 4K 帧的方案省 **93.7%**。
（`glClear` 那一下不受 scissor 影响、仍是整屏，这部分省不掉。）

### 资产

| 文件 | 内容 | 大小 |
|---|---|---|
| `bootanimation-4k.zip` | 画布 3840×2160 @25fps，帧 696×750，trim +1572+705 | 2.0 MB |
| `bootanimation-1080p.zip` | 画布 1920×1080 @25fps，帧 348×375，trim +786+352 | 0.86 MB |
| `boot0.bmp` | 1920×1080 **8-bit 灰度索引 BMP**，<4MB | **1.98 MB** |
| `boot0-24bit-1080p.bmp` | 1920×1080 24-bit（规格最通用，但超 4MB） | 5.93 MB |
| `boot0-24bit-720p.bmp` | 1280×720 24-bit（要 24-bit 又要 <4MB 时用） | 2.64 MB |

### boot0.bmp 的多方案说明

`boot0.bmp` 是固件阶段（bootanimation 之前）显示的首帧，必须是 1080p **整幅**。

这里有个硬冲突：**BMP 不压缩，1080p 24-bit 必然是 `1920×1080×3 = 5.93 MB`，
怎么都压不到 4 MB**。所以给三个方案：

1. **`boot0.bmp`（推荐）** — 1920×1080 8-bit 索引，灰阶调色板。
   素材是纯灰度（R==G==B），调色板索引 i → 灰 i，**完全无损**
   （校验：最大值 255 保留，回读逐像素相等）。1.98 MB，满足 <4MB。
2. **`boot0-24bit-1080p.bmp`** — 24-bit 规格最通用，很多固件只认 24-bit，
   但 5.93 MB 超过 4MB。
3. **`boot0-24bit-720p.bmp`** — 1280×720 24-bit，2.64 MB，在 4MB 内。
   如果固件只认 24-bit 且工具有 4MB 硬限制，用这个。

三张图**构图完全一致**（logo 高 = 屏高 18%，居中），只差位深/分辨率。
先用 `boot0.bmp`，固件不吃 8-bit 再换 24-bit 那两个。

### 包结构

```
bootanimation-4k.zip
├── desc.txt        3840 2160 25 / c 1 0 part0 / c 0 0 part1 / c 1 0 part2
├── part0/  (1 帧)  f000.png + trim.txt   ← 首帧, 播 1 次
├── part1/  (52 帧) f000..f051.png + trim.txt ← 呼吸循环, 无限
└── part2/  (1 帧)  f000.png + trim.txt   ← 收尾, 播 1 次
```

ZIP 内所有条目必须 **STORED（不压缩）**，否则 AOSP 会报
`bootanimation.zip is compressed; must be only stored`。

### 已验证

- CI 断言：zip 全部条目 STORED；`boot0.bmp` < 4MB；desc 首行为 `3840 2160 25`；
  每个 part 的 `trim.txt` 行数 == 帧数，且每帧落在画布内。
- 用 AOSP 语义模拟渲染了 4K 与 1080p 两版预览视频（`out/`），抽帧确认：
  logo 居中、锐利，光晕正常，无 artifacts；呼吸亮度曲线单调平滑（峰值第 28 帧）。
- boot0 8-bit 无损校验通过（最大 255、逐像素相等）。
