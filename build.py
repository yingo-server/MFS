#!/usr/bin/env python3
"""MFS build pipeline — 一键从 src/ 素材产出 dist/ 全部资产.

用法: python3 build.py [--skip-video]
产出:
  dist/bootanimation-4k.zip       4K 画布 + trim.txt (主推)
  dist/bootanimation-1080p.zip    1080p 画布同款 (小屏/兼容)
  dist/boot0.bmp                  1080p 8-bit 索引 BMP (1.98MB, <4MB)
  dist/boot0-24bit-1080p.bmp      1080p 24-bit (5.93MB, 超 4MB, 备选)
  out/perf.json                   性能统计
  out/sim_4k.mp4 / sim_1080p.mp4  抽帧预览视频
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile

from PIL import Image
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")          # 原素材: part0/part1/part2 (720x1280)
BUILD = os.path.join(ROOT, "build")
OUT = os.path.join(ROOT, "out")
DIST = os.path.join(ROOT, "dist")

# ---------------- 构图参数 ----------------
FPS = 25
SRC_LOGO_W, SRC_LOGO_H = 148, 172
SRC_CX, SRC_CY = 359.5, 639.5
GLOW_PAD = 80                            # 光晕外扩余量(源坐标)
CROP_W, CROP_H = SRC_LOGO_W + 2 * GLOW_PAD, SRC_LOGO_H + 2 * GLOW_PAD
CROP_X0 = round(SRC_CX - CROP_W / 2)
CROP_Y0 = round(SRC_CY - CROP_H / 2)
LOGO_HEIGHT_RATIO = 0.18                 # logo 高占屏高
SCALE = None                             # 由画布高决定


def logo_scale(canvas_h):
    return (canvas_h * LOGO_HEIGHT_RATIO) / SRC_LOGO_H


def frame_size(canvas_h):
    s = logo_scale(canvas_h)
    return round(CROP_W * s), round(CROP_H * s)


def trim_pos(canvas_w, canvas_h, fw, fh):
    return round(canvas_w / 2 - fw / 2), round(canvas_h / 2 - fh / 2)


def load_src_parts():
    parts = []
    for name in ("part0", "part1", "part2"):
        d = os.path.join(SRC, name)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        parts.append([Image.open(os.path.join(d, f)).convert("RGB") for f in files])
    return parts


def build_part(canvas_w, canvas_h, dest, parts):
    """生成 drawable 帧 + trim.txt."""
    fw, fh = frame_size(canvas_h)
    tx, ty = trim_pos(canvas_w, canvas_h, fw, fh)
    os.makedirs(dest, exist_ok=True)
    counts = []
    for ims in parts:
        for i, im in enumerate(ims):
            cut = im.crop((CROP_X0, CROP_Y0, CROP_X0 + CROP_W, CROP_Y0 + CROP_H))
            cut.resize((fw, fh), Image.LANCZOS).save(
                os.path.join(dest, f"f{i:03d}.png"), optimize=True)
        counts.append(len(ims))
    return counts, fw, fh, tx, ty


def write_part_trim(dest, n, fw, fh, tx, ty):
    with open(os.path.join(dest, "trim.txt"), "w") as f:
        for _ in range(n):
            f.write(f"{fw}x{fh}+{tx}+{ty}\n")


def build_anim(canvas_w, canvas_h, out_dir, parts):
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    entry = f"{canvas_w} {canvas_h} {FPS}\n"
    for pi, ims in enumerate(parts):
        pd = os.path.join(out_dir, f"part{pi}")
        os.makedirs(pd)
        fw, fh = frame_size(canvas_h)
        tx, ty = trim_pos(canvas_w, canvas_h, fw, fh)
        for i, im in enumerate(ims):
            cut = im.crop((CROP_X0, CROP_Y0, CROP_X0 + CROP_W, CROP_Y0 + CROP_H))
            cut.resize((fw, fh), Image.LANCZOS).save(
                os.path.join(pd, f"f{i:03d}.png"), optimize=True)
        write_part_trim(pd, len(ims), fw, fh, tx, ty)
        # desc: part0/2 播一次, part1 无限循环
        count = "1" if pi != 1 else "0"
        entry += f"c {count} 0 part{pi}\n"
    with open(os.path.join(out_dir, "desc.txt"), "w") as f:
        f.write(entry)
    return entry


def pack_zip(src_dir, zip_path):
    """AOSP 要求 part 条目 STORED (不压缩)."""
    os.makedirs(os.path.dirname(zip_path), exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:
        z.write(os.path.join(src_dir, "desc.txt"), "desc.txt")
        for part in sorted(d for d in os.listdir(src_dir) if d.startswith("part")):
            pd = os.path.join(src_dir, part)
            for f in sorted(os.listdir(pd)):
                z.write(os.path.join(pd, f), f"{part}/{f}")
    return zip_path


# ---------------- boot0 ----------------
def build_boot0(canvas_w=1920, canvas_h=1080, out_path=None):
    """1080p boot0: 8-bit 灰度索引 BMP (调色板 i->灰 i, 无损)."""
    s = logo_scale(canvas_h)
    w, h = round(CROP_W * s), round(CROP_H * s)
    im = Image.open(os.path.join(SRC, "part0", "techburner00000.png")).convert("L")
    cut = im.crop((CROP_X0, CROP_Y0, CROP_X0 + CROP_W, CROP_Y0 + CROP_H))
    cut = cut.resize((w, h), Image.LANCZOS)
    canvas = Image.new("L", (canvas_w, canvas_h), 0)
    canvas.paste(cut, ((canvas_w - w) // 2, (canvas_h - h) // 2))
    gray = np.array(canvas, dtype=np.uint8)

    palette = bytearray()
    for i in range(256):
        palette += bytes([i, i, i, 0])
    row_stride = (canvas_w + 3) // 4 * 4
    pad = row_stride - canvas_w
    pixels = bytearray()
    for y in range(canvas_h - 1, -1, -1):
        pixels += gray[y].tobytes() + b"\x00" * pad
    off = 14 + 40 + 1024
    hdr = b"BM" + struct.pack("<IHHI", off + len(pixels), 0, 0, off)
    info = struct.pack("<IiiHHIIiiII", 40, canvas_w, canvas_h, 1, 8, 0,
                       len(pixels), 2835, 2835, 256, 0)
    with open(out_path, "wb") as f:
        f.write(hdr + info + bytes(palette) + bytes(pixels))
    return out_path


def build_boot0_24bit(canvas_w=1920, canvas_h=1080, out_path=None):
    s = logo_scale(canvas_h)
    w, h = round(CROP_W * s), round(CROP_H * s)
    im = Image.open(os.path.join(SRC, "part0", "techburner00000.png")).convert("L")
    cut = im.crop((CROP_X0, CROP_Y0, CROP_X0 + CROP_W, CROP_Y0 + CROP_H)).resize((w, h), Image.LANCZOS)
    canvas = Image.new("L", (canvas_w, canvas_h), 0)
    canvas.paste(cut, ((canvas_w - w) // 2, (canvas_h - h) // 2))
    canvas.convert("RGB").save(out_path, "BMP")
    return out_path


# ---------------- 模拟渲染 ----------------
def parse_desc(path):
    lines = [l for l in open(path).read().splitlines() if l.strip()]
    w, h, fps = map(int, lines[0].split()[:3])
    parts = []
    for l in lines[1:]:
        f = l.split()
        parts.append((f[0], int(f[1]), int(f[2]), f[3]))
    return w, h, fps, parts


def render_video(src_dir, out_path, w, h, fps, parts, scale_mode):
    """按 AOSP 语义渲染. scale_mode: 'native' 或 'scale'(缩到屏)."""
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "24", "-threads", "1",
         "-x264-params", "rc-lookahead=0:sync-lookahead=0", "-pix_fmt", "yuv420p",
         out_path], stdin=subprocess.PIPE)
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    n = 0
    draw_px = 0
    for ptype, count, pause, partname in parts:
        d = os.path.join(src_dir, partname)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        trims = None
        tp = os.path.join(d, "trim.txt")
        if os.path.exists(tp):
            trims = [tuple(int(x) for x in ln.replace("x", " ").replace("+", " ").split())
                     for ln in open(tp).read().splitlines() if ln.strip()]
        for i, f in enumerate(files):
            im = Image.open(os.path.join(d, f)).convert("RGB")
            tw, th, tx, ty = trims[i] if trims else (w, h, 0, 0)
            if scale_mode != "native":
                rw, rh = w / scale_mode[0], h / scale_mode[1]
                tw, th, tx, ty = round(tw * rw), round(th * rh), round(tx * rw), round(ty * rh)
            canvas[:] = 0
            arr = np.array(im)
            if arr.shape[1] != tw or arr.shape[0] != th:
                arr = np.array(im.resize((tw, th), Image.LANCZOS))
            canvas[ty:ty + th, tx:tx + tw] = arr[:th, :tw]
            proc.stdin.write(canvas.tobytes())
            n += 1
            draw_px += tw * th
    proc.stdin.close()
    proc.wait()
    return n, draw_px


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-video", action="store_true")
    args = ap.parse_args()

    for d in (BUILD, OUT, DIST):
        os.makedirs(d, exist_ok=True)

    parts = load_src_parts()
    print(f"素材: part0={len(parts[0])} part1={len(parts[1])} part2={len(parts[2])}")

    # ---- 4K ----
    d4k = os.path.join(BUILD, "4k")
    build_anim(3840, 2160, d4k, parts)
    pack_zip(d4k, os.path.join(DIST, "bootanimation-4k.zip"))

    # ---- 1080p (同一素材, 1080p 画布) ----
    d1080 = os.path.join(BUILD, "1080p")
    build_anim(1920, 1080, d1080, parts)
    pack_zip(d1080, os.path.join(DIST, "bootanimation-1080p.zip"))

    # ---- boot0 ----
    build_boot0(1920, 1080, os.path.join(DIST, "boot0.bmp"))
    build_boot0_24bit(1920, 1080, os.path.join(DIST, "boot0-24bit-1080p.bmp"))
    build_boot0_24bit(1280, 720, os.path.join(DIST, "boot0-24bit-720p.bmp"))

    # ---- 模拟渲染 ----
    if not args.skip_video:
        w, h, fps, ps = parse_desc(os.path.join(d4k, "desc.txt"))
        n4k, px4k = render_video(d4k, os.path.join(OUT, "sim_4k.mp4"), 3840, 2160, fps, ps, "native")
        n10, px10 = render_video(d1080, os.path.join(OUT, "sim_1080p.mp4"), 1920, 1080, fps, ps, "native")
        perf = {
            "canvas_4k": [3840, 2160], "canvas_1080p": [1920, 1080], "fps": fps,
            "frames": n4k,
            "frame_png_4k": list(frame_size(2160)),
            "frame_png_1080p": list(frame_size(1080)),
            "draw_ratio_4k": round((px4k / n4k) / (3840 * 2160), 5),
            "draw_ratio_1080p": round((px10 / n10) / (1920 * 1080), 5),
            "clear_px_per_frame_4k": 3840 * 2160,
            "savings_vs_fullscreen_pct": round(100 * (1 - (px4k / n4k) / (3840 * 2160)), 1),
        }
        json.dump(perf, open(os.path.join(OUT, "perf.json"), "w"), indent=2)
        print(json.dumps(perf, indent=2))

    for f in sorted(os.listdir(DIST)):
        print(f, round(os.path.getsize(os.path.join(DIST, f)) / 1024 / 1024, 2), "MB")


if __name__ == "__main__":
    main()
