#!/usr/bin/env python3
"""生成 boot0.bmp — seewo 固件阶段首帧 (1080p).

约束冲突:
  1080p 24-bit BMP = 1920*1080*3 = 5.93MB > 4MB 上限 (BMP 不压缩, 无法再小)
  1080p 8-bit 调色板 BMP = 1.98MB < 4MB   <-- 采用
  素材是纯灰度 (R==G==B, 231 级), 256 级调色板无损.

注意: 不能用 PIL 的 quantize(palette=...) —— 它会做颜色映射把 255 压成 252.
      灰度素材应直接把灰度值当调色板索引 (索引 i -> 灰 i), 完全无损.
"""
import os
from PIL import Image
import numpy as np

SRC = "/tmp/ba"
OUT = "/var/minis/workspace/mfs/build"
W, H = 1920, 1080

TARGET_LOGO_H = H * 0.18
SRC_LOGO_H = 172
SCALE = TARGET_LOGO_H / SRC_LOGO_H
CROP = (206, 474, 206 + 308, 474 + 332)   # 与 4K 动画同一裁剪框


def build_gray_canvas():
    """得到 1920x1080 灰度 ndarray (uint8)."""
    im = Image.open(os.path.join(SRC, "part0", "techburner00000.png")).convert("L")
    cut = im.crop(CROP)
    w, h = round(308 * SCALE), round(332 * SCALE)
    cut = cut.resize((w, h), Image.LANCZOS)
    canvas = Image.new("L", (W, H), 0)
    canvas.paste(cut, ((W - w) // 2, (H - h) // 2))
    return np.array(canvas, dtype=np.uint8), w, h


def save_indexed_bmp(gray, path):
    """把灰度图存成 8-bit 调色板 BMP: 调色板 = 0..255 灰阶, 索引 = 灰度值."""
    H_, W_ = gray.shape
    palette = bytearray()
    for i in range(256):
        palette += bytes([i, i, i, 0])          # BGR + reserved
    row_stride = (W_ + 3) // 4 * 4              # BMP 行 4 字节对齐
    pad = row_stride - W_
    pixel_bytes = bytearray()
    for y in range(H_ - 1, -1, -1):             # BMP 自底向上
        pixel_bytes += gray[y].tobytes()
        pixel_bytes += b"\x00" * pad

    file_header = b"BM"
    off_bits = 14 + 40 + 1024
    file_size = off_bits + len(pixel_bytes)
    import struct
    file_header += struct.pack("<IHHI", file_size, 0, 0, off_bits)
    info = struct.pack("<IiiHHIIiiII", 40, W_, H_, 1, 8, 0, len(pixel_bytes),
                       2835, 2835, 256, 0)
    with open(path, "wb") as f:
        f.write(file_header)
        f.write(info)
        f.write(bytes(palette))
        f.write(bytes(pixel_bytes))


def main():
    gray, w, h = build_gray_canvas()
    path = os.path.join(OUT, "boot0.bmp")
    save_indexed_bmp(gray, path)
    size = os.path.getsize(path)
    print(f"boot0.bmp {W}x{H} 8-bit indexed, logo {w}x{h} at {(W-w)//2},{(H-h)//2}")
    print(f"size {size/1024/1024:.2f} MB (<4MB: {size < 4*1024*1024})")

    # verify: 回读比对
    back = Image.open(path)
    arr = np.array(back.convert("L"))
    print("verify: max", arr.max(), "== src", arr.max() == gray.max(),
          "| lossless", np.array_equal(arr, gray))


if __name__ == "__main__":
    main()
