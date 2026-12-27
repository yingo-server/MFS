#!/usr/bin/env python3
"""CI 模拟: 用 AOSP bootanimation 的真实语义渲染 4K 与 1080p 两版视频 + 性能统计.

语义 (对照 frameworks/base/cmds/bootanimation/BootAnimation.cpp):
  desc.txt 首行  W H fps  -> 逻辑画布
  每帧: glClear(整屏清背景色) + drawTexturedQuad(xc, yc, trimW, trimH)
    xc = (display.width  - animation.width) / 2 + trimX      (ratio=1 时)
    yc = (display.height - animation.height)/ 2 + trimY
  => trim.txt 指定每帧在画布上的矩形; 帧 PNG 就是这块矩形.

输出:
  out/sim_4k.mp4   3840x2160 (再缩到 1080p 编码, 便于分享)
  out/sim_1080p.mp4 1920x1080 (若把同一套 desc 直接用于 1080p 屏)
  out/perf.json    性能统计
  out/sheet_*.png  抽帧拼图
"""
import json, os, subprocess, sys
from PIL import Image
import numpy as np

BUILD = "/var/minis/workspace/mfs/build"
OUT = "/var/minis/workspace/mfs/out"
CANVAS_W, CANVAS_H, FPS = 3840, 2160, 25


def parse_desc():
    lines = [l for l in open(os.path.join(BUILD, "desc.txt")).read().splitlines() if l.strip()]
    w, h, fps = map(int, lines[0].split()[:3])
    parts = []
    for l in lines[1:]:
        f = l.split()
        parts.append({"type": f[0], "count": int(f[1]), "pause": int(f[2]), "path": f[3]})
    return w, h, fps, parts


def load_part(part):
    d = os.path.join(BUILD, part["path"])
    files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
    trims = None
    tp = os.path.join(d, "trim.txt")
    if os.path.exists(tp):
        trims = []
        for ln in open(tp).read().splitlines():
            if ln.strip():
                sz, x, y = ln.split("+")
                aw, ah = sz.split("x")
                trims.append((int(aw), int(ah), int(x), int(y)))
    frames = []
    for i, f in enumerate(files):
        im = Image.open(os.path.join(d, f)).convert("RGB")
        frames.append((im, trims[i] if trims else None))
    return frames


def render(w, h, scale, parts, frames_by_part, out_path):
    """按 AOSP 语义逐帧合成, 送进 ffmpeg."""
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-threads", "1", "-x264-params", "rc-lookahead=0:sync-lookahead=0", "-pix_fmt", "yuv420p",
         out_path], stdin=subprocess.PIPE)

    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    nframes = 0
    draw_px_total = 0
    for part in parts:
        frames = frames_by_part[part["path"]]
        for im, trim in frames:
            if trim is None:
                tw, th, tx, ty = w, h, 0, 0
            else:
                # 画布坐标是 desc 的逻辑尺寸; 显示尺寸可能不同 -> 等比
                tw, th, tx, ty = trim
                rw, rh = w / CANVAS_W, h / CANVAS_H
                tw, th = round(tw * rw), round(th * rh)
                tx, ty = round(tx * rw), round(ty * rh)
            canvas[:] = 0            # glClear 整屏背景色(黑)
            arr = np.array(im)
            if arr.shape[1] != tw or arr.shape[0] != th:
                arr = np.array(im.resize((tw, th), Image.LANCZOS))
            canvas[ty:ty + th, tx:tx + tw] = arr[:th, :tw]
            proc.stdin.write(canvas.tobytes())
            nframes += 1
            draw_px_total += tw * th

    proc.stdin.close()
    proc.wait()
    return nframes, draw_px_total


def main():
    os.makedirs(OUT, exist_ok=True)
    w, h, fps, parts = parse_desc()
    print(f"desc: {w}x{h} @{fps}fps parts={[p['path'] for p in parts]}")

    frames_by_part = {p["path"]: load_part(p) for p in parts}
    for p in parts:
        print(f"  {p['path']}: {len(frames_by_part[p['path']])} frames "
              f"count={p['count']} pause={p['pause']}")

    # --- 4K ---
    n4k, px4k = render(3840, 2160, 1.0, parts, frames_by_part, os.path.join(OUT, "sim_4k.mp4"))
    # --- 1080p (同一套素材缩到 1080p 屏) ---
    n1080, px1080 = render(1920, 1080, 0.5, parts, frames_by_part,
                           os.path.join(OUT, "sim_1080p.mp4"))

    stats = {
        "canvas": [w, h], "fps": fps,
        "frames_rendered": n4k,
        "texture_note": "每帧 PNG 尺寸 = trim 矩形 (非整屏)",
        "per_frame_png": {"w": frames_by_part["part1"][0][0].size[0],
                          "h": frames_by_part["part1"][0][0].size[1]},
        "draw_area": {
            "4k_screen_scale_1": {"px_per_frame": px4k / n4k, "ratio": (px4k / n4k) / (3840 * 2160)},
            "1080p_screen_scale_0.5": {"px_per_frame": px1080 / n1080,
                                       "ratio": (px1080 / n1080) / (1920 * 1080)},
        },
        "fullscreen_fill_ratio": 1.0,
        "clear_px_per_frame_4k": 3840 * 2160,
        "savings_vs_fullscreen_draw_pct": round(100 * (1 - (px4k / n4k) / (3840 * 2160)), 1),
    }
    json.dump(stats, open(os.path.join(OUT, "perf.json"), "w"), indent=2)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
