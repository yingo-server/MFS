#!/usr/bin/env python3
"""打包 MFS release 资产.

AOSP 硬要求: bootanimation.zip 里的 part 条目必须 STORED (不压缩),
否则 SLOGE("bootanimation.zip is compressed; must be only stored") 直接不播.
(desc.txt 也一起 stored, 最保险)
"""
import os, zipfile

BUILD = "/var/minis/workspace/mfs/build"
DIST = "/var/minis/workspace/mfs/dist"


def pack_zip(out_path, canvas_note=""):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_STORED) as z:
        z.writestr("desc.txt", open(os.path.join(BUILD, "desc.txt")).read())
        for part in ("part0", "part1", "part2"):
            d = os.path.join(BUILD, part)
            for f in sorted(os.listdir(d)):
                z.write(os.path.join(d, f), f"{part}/{f}")
    return out_path


def main():
    os.makedirs(DIST, exist_ok=True)
    # 1) 4K 方案 (画布 3840x2160, 帧 696x750 走 trim.txt)
    p4k = pack_zip(os.path.join(DIST, "bootanimation-4k.zip"))
    # 2) boot0
    import shutil
    shutil.copy(os.path.join(BUILD, "boot0.bmp"), os.path.join(DIST, "boot0.bmp"))
    shutil.copy(os.path.join(BUILD, "boot0-24bit-1080p.bmp"),
                os.path.join(DIST, "boot0-24bit-1080p.bmp"))
    for f in sorted(os.listdir(DIST)):
        print(f, round(os.path.getsize(os.path.join(DIST, f)) / 1024 / 1024, 2), "MB")


if __name__ == "__main__":
    main()
