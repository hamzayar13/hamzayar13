"""Bloom, filmic tone curve and light vignette: linear EXR -> 8-bit PNG."""
import os, sys, glob
import cv2, numpy as np, OpenEXR
def read(path):
    with OpenEXR.File(path) as f:
        c = f.channels(); k = next((k for k in c if k.endswith(("RGB", "RGBA"))), None)
        rgb = c[k].pixels[..., :3] if k else np.stack([c[x].pixels for x in "RGB"], -1)
    return rgb[..., ::-1].astype(np.float32)
def grade(path, exposure=1.0):
    im = read(path); im = np.nan_to_num(im).clip(0, 60) * exposure
    h, w = im.shape[:2]; q = cv2.resize(im, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    lum = q.max(2, keepdims=True); hot = q * np.clip((lum - 1.1) / np.maximum(lum, 1e-4), 0, 1); hot = np.minimum(hot, 14)
    glow = sum(k * cv2.GaussianBlur(hot, (0, 0), s * w / 1200) for s, k in ((1.6, .22), (6, .13), (20, .09)))
    im = im + cv2.resize(glow, (w, h), interpolation=cv2.INTER_CUBIC)
    a, b, c, d, e = 2.51, .03, 2.43, .59, .14; x = im * .82
    x = np.clip(x * (a * x + b) / (x * (c * x + d) + e), 0, 1)
    yy, xx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]; x *= (1 - .2 * np.clip((xx ** 2 * .7 + yy ** 2 * .6) - .25, 0, 1))[..., None].astype(np.float32)
    return (np.clip(np.where(x <= .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055), 0, 1) * 255 + .5).astype(np.uint8)
if __name__ == "__main__":
    src, dst = sys.argv[1:3]; os.makedirs(dst, exist_ok=True)
    for p in sorted(glob.glob(src + "/*.exr")): cv2.imwrite(f"{dst}/{os.path.basename(p)[:-4]}.png", grade(p))
