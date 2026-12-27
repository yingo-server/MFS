# MFS — Motion For SeeWo

希沃（seewo）4K 一体机开机动画。源素材 720×1280 的 Apple logo 呼吸光晕动画，
重新构图到 4K 横屏，并用 `trim.txt` 把每帧从整幅 3840×2160 裁到 logo 附近的
696×750 —— 绘制面积只占画布的 **6.3%**。

## 机制（这一节是重点，先看懂再动手）

依据 AOSP `frameworks/base/cmds/bootanimation/BootAnimation.cpp`：

1. `desc.txt` 第一行 `W H fps` 是**逻辑画布**尺寸。
2. 每帧的处理是：
   ```
   glClearColor(part.backgroundColor);   // 整屏清成该 part 的背景色
   glClear(GL_COLOR_BUFFER_BIT);          // 不受 scissor 影响, 整屏清
   drawTexturedQuad(xc, yc, trimW, trimH)  // 只在这块矩形上画纹理
   ```
   其中
   ```
   animationX = (display.width  - animation.width ) / 2      // ratioW=1 时
   animationY = (display.height - animation.height) / 2
   xc = animationX + trimX
   yc = animationY + trimY
   ```
3. **没有 `trim.txt`**：`trimW/trimH = W/H`（画布尺寸），`trimX/trimY = 0`。
   也就是整幅图铺满画布 → 页面越大，每帧纹理上传/绘制的像素越多。
4. **有 `trim.txt`**：每个 part 目录下放一个 `trim.txt`，**每帧一行 `WxH+X+Y`**，
   覆盖上面的默认值。于是：
   - 帧 PNG 本身就可以做成 `WxH` 那么小（只是 logo 附近那块）；
   - `+X+Y` 决定它贴到画布的哪个位置；
   - 屏上显示时按 `display/画布` 等比（正常就是 1:1，不缩放，像素锐利）。

> 所以「必须 4K 图片」是误解：**画布写 4K，帧图只需要画布上的那一小块**。
> 清屏那一下是躲不掉的（无 scissor），但纹理上传和绘制面积是省得掉的。

### 本包的数据

| | 4K 版 | 1080p 版 |
|---|---|---|
| 画布（desc 首行） | 3840 2160 25 | 1920 1080 25 |
| 每帧 PNG | 696×750 | 348×375 |
| trim 位置 | +1572+705 | +786+352 |
| 面积占画布 | 6.29% | 6.29% |
| 整屏清屏/帧 | 8,294,400 px | 2,073,600 px |

绘制面积相对「整幅 4K 帧」的方案省 **93.7%**。

## 性能（seewo 走 CPU 路径）

帧 PNG 必须是 RGB/RGBA —— AOSP 的 `initTexture()` 解码后只处理
`RGBA_8888` / `RGB_565` 两种位图格式，单通道灰度 PNG 会落进 `default`
分支，**不生成纹理**（渲染直接异常）。所以省解码的办法只有「把帧做小」，
这正是 trim 裁剪做的事。

`glClear` 是整屏的（`glDisable(GL_SCISSOR_TEST)` 之后才清），省不掉，
但那是固定功能填充，几乎免费。省下来的是「PNG 解码 + 纹理上传 + 着色」。

| 项（25fps） | 整幅 4K 帧 | 4K 版 trim | 1080p 版 trim |
|---|---|---|---|
| 每帧绘制面积 | 8,294,400 px | 522,000 px | 130,500 px |
| 每帧纹理上传 | 31.6 MB | 1.99 MB | 0.51 MB |
| 52 帧纹理常驻 | 1.6 GB | 103 MB | 25.9 MB |
| 每帧 PNG 解码（PIL 实测） | — | 29.6 ms | 10.8 ms |
| 帧 PNG 体积 | MB 级 | 38 KB | 16 KB |

25fps 的帧预算是 40ms。4K 版解码 29.6ms 已经吃掉大半，**如果机器 CPU 弱，
用 1080p 版**（10.8ms）。

## 包结构

```
bootanimation-4k.zip
├── desc.txt          3840 2160 25 / c 1 0 part0 / c 0 0 part1 / c 1 0 part2
├── part0/  (1 帧)    f000.png + trim.txt
├── part1/  (52 帧)   f000..f051.png + trim.txt  (呼吸光晕, 无限循环)
└── part2/  (1 帧)    f000.png + trim.txt
```

- `part0` = 首帧，播 1 次。
- `part1` = `c 0 0`，无限循环（开机过程中一直转）。
- `part2` = 收尾帧，播 1 次。
- ZIP 内所有条目必须 **STORED（不压缩）**，否则 AOSP 会报
  `bootanimation.zip is compressed; must be only stored` 直接不播。

## boot0.bmp（多方案）

`boot0.bmp` 是固件阶段（bootanimation 起来之前）显示的首帧，**必须 1080p 整幅**。
这里有一个硬冲突：BMP 不压缩，1080p 24-bit 必然是 `1920×1080×3 = 5.93 MB`，
**怎么也压不到 4 MB**。所以给了三个方案：

| 文件 | 规格 | 体积 | 说明 |
|---|---|---|---|
| `boot0.bmp` | 1920×1080 **8-bit 索引**（灰阶调色板） | **1.98 MB** | 推荐。满足 <4MB。素材是纯灰度，调色板索引 i → 灰 i，**无损**（校验过：最大 255 保留，回读逐像素相等） |
| `boot0-24bit-1080p.bmp` | 1920×1080 24-bit | 5.93 MB | 规格最通用（很多固件只认 24-bit），但超 4MB |
| `boot0-24bit-720p.bmp` | 1280×720 24-bit | 2.64 MB | 想要 24-bit 又必须 <4MB 时的折中 |

> 三个文件的**构图完全一致**（logo 高 = 屏高 18%，居中），只是位深/分辨率不同。
> 刷机前先确认你的 seewo 固件支不支持 8-bit 索引 BMP；只认 24-bit 就用第二个，
> 如果那个工具对大小有 4MB 硬限制，就用第三个。

生成方式：`build.py` 里 `build_boot0()` 是手工拼 BMP 头 + 调色板 + 自底向上像素行，
**不能**用 `PIL.Image.quantize(palette=...)`——它会做颜色映射把 255 压成 252。

## 本地重现

```bash
pip install pillow numpy
sudo apt-get install -y ffmpeg
python3 build.py        # -> dist/ out/
```

`build.py` 会：从 `src/`（原 720×1280 素材）裁出 logo 框 → 放大 → 生成 4K 与 1080p
两套 → 写 desc/trim → 打包（STORED）→ 生成 boot0 → 用 AOSP 语义渲染
`out/sim_4k.mp4` 和 `out/sim_1080p.mp4` → 输出 `out/perf.json`。

CI（`.github/workflows/build.yml`）做同样的事，并额外断言：

- zip 内所有条目 `compress_type == STORED`；
- `boot0.bmp` < 4MB；
- desc 首行是 `3840 2160 25`；
- 每个 part 的 `trim.txt` 行数 == 帧数，且所有帧落在画布内。

推 tag（`v1.0.0`）时自动发布 release 并挂上 4 个资产。

## 换素材

把新的帧序列按 `src/part0|part1|part2/` 放进来（第一版素材是 720×1280），
`build.py` 顶部的构图参数需要跟着素材改：

```python
SRC_LOGO_W, SRC_LOGO_H = 148, 172      # logo 包围盒
SRC_CX, SRC_CY = 359.5, 639.5          # logo 中心
GLOW_PAD = 80                          # 光晕外扩余量
LOGO_HEIGHT_RATIO = 0.18               # logo 高占屏高
```

> 素材是纯灰度（R==G==B）才能用 8-bit boot0 无损；如果是彩色，`boot0.bmp`
> 得走 24-bit 方案（会超 4MB，需要按上面的折中处理）。

## 素材来源

原始 `bootanimation.zip`（720×1280，52 帧呼吸光晕）由用户提供。
本仓库只做 4K 构图重排 + trim 裁剪 + boot0 适配。
