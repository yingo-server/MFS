#!/usr/bin/env python3
"""MFS (Motion For SeeWo) — 4K seewo 开机动画生成器

机制依据 (AOSP cmds/bootanimation/BootAnimation.cpp):
  desc.txt 首行  W H fps  -> 逻辑画布
  每帧绘制: glClear(整屏黑) + drawTexturedQuad(xc, yc, trimW, trimH)
  无 trim.txt  -> trimW=W, trimH=H (整帧铺满画布, 全屏清屏+全屏纹理)
  有 trim.txt  -> 每帧一行 "WxH+X+Y", 只在这块矩形上画纹理 (X/Y 为画布像素)
  正常屏幕 ratioW=ratioH=1 -> xc=trimX, yc=trimY  (1:1 像素, 无缩放)

=> 4K 性能方案: 画布 3840x2160, 但每帧 PNG 只有 logo 附近一小块,
   配 trim.txt 把它摆到画布中心。纹理上传/绘制面积降 ~6 倍。
"""
import os, sys, shutil, zipfile
from PIL import Image
import numpy as np

SRC = "/tmp/ba"
OUT = "/var/minis/workspace/mfs/build"

# ---------- 构图参数 (4K 横屏) ----------
CANVAS_W, CANVAS_H = 3840, 2160
FPS = 25

# 源素材: 720x1280 竖屏, logo 148x172, 光晕最远 ~273x291 (t=2)
SRC_LOGO_W, SRC_LOGO_H = 148, 172
SRC_CX, SRC_CY = 359.5, 639.5          # logo 中心 (源图坐标)

# 目标: logo 高度占 4K 屏高 18%  (4K 大屏远看, 约 390px; 源图 logo 172px -> 2.26x)
TARGET_LOGO_H = CANVAS_H * 0.18
SCALE = TARGET_LOGO_H / SRC_LOGO_H       # ~2.26

# 裁剪框: logo + 光晕余量 (实测光晕外扩 ~73px 后衰减到 2/255, 取 80)
GLOW_PAD_SRC = 80
CROP_W_SRC = SRC_LOGO_W + 2 * GLOW_PAD_SRC   # 308
CROP_H_SRC = SRC_LOGO_H + 2 * GLOW_PAD_SRC   # 332

FRAME_W = round(CROP_W_SRC * SCALE)
FRAME_H = round(CROP_H_SRC * SCALE)

# trim 位置: 裁剪框在 4K 画布上的左上角 (logo 居中)
TRIM_X = round(CANVAS_W / 2 - FRAME_W / 2)
TRIM_Y = round(CANVAS_H / 2 - FRAME_H / 2)

# 源图裁剪框左上角 (源图坐标)
SRC_CROP_X0 = round(SRC_CX - CROP_W_SRC / 2)
SRC_CROP_Y0 = round(SRC_CY - CROP_H_SRC / 2)


def load_frames():
    """按 part 顺序载入所有帧 (RGB PIL)."""
    parts = []
    for i, name in enumerate(["part0", "part1", "part2"]):
        d = os.path.join(SRC, name)
        fs = sorted(os.listdir(d))
        parts.append([Image.open(os.path.join(d, f)).convert("RGB") for f in fs])
    return parts


def crop_and_scale(im, seed=0):
    """从 720x1280 源帧裁出 logo 框并放大到 FRAME_W x FRAME_H.

    不做抖动: 4K 屏上帧被放大 2.26x 显示, 像素间距大于屏幕像素,
    8-bit 色带在观感上不可见; 而噪声会让 PNG 压缩率崩掉 (2MB -> 22MB).
    """
    box = (SRC_CROP_X0, SRC_CROP_Y0,
           SRC_CROP_X0 + CROP_W_SRC, SRC_CROP_Y0 + CROP_H_SRC)
    c = im.crop(box)
    return c.resize((FRAME_W, FRAME_H), Image.LANCZOS)


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    parts = load_frames()
    print(f"源帧: part0={len(parts[0])} part1={len(parts[1])} part2={len(parts[2])}")
    print(f"裁剪框(源) {SRC_CROP_X0},{SRC_CROP_Y0} {CROP_W_SRC}x{CROP_H_SRC}")
    print(f"帧尺寸 {FRAME_W}x{FRAME_H}  trim {TRIM_X}+{TRIM_Y}")
    print(f"面积比: 帧/画布 = {(FRAME_W*FRAME_H)/(CANVAS_W*CANVAS_H):.2%}")

    manifest = []
    for pi, part in enumerate(parts):
        pd = os.path.join(OUT, f"part{pi}")
        os.makedirs(pd)
        for fi, im in enumerate(part):
            out = crop_and_scale(im, seed=pi * 1000 + fi)
            out.save(os.path.join(pd, f"f{fi:03d}.png"), optimize=True)
        manifest.append(len(part))

    desc = f"{CANVAS_W} {CANVAS_H} {FPS}\nc 1 0 part0\nc 0 0 part1\nc 1 0 part2\n"
    with open(os.path.join(OUT, "desc.txt"), "w") as f:
        f.write(desc)

    # trim.txt: 每个 part 一份, 每帧一行
    for pi, n in enumerate(manifest):
        with open(os.path.join(OUT, f"part{pi}", "trim.txt"), "w") as f:
            for _ in range(n):
                f.write(f"{FRAME_W}x{FRAME_H}+{TRIM_X}+{TRIM_Y}\n")

    print("生成完成:", OUT)


if __name__ == "__main__":
    main()
