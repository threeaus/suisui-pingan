#!/usr/bin/env python3
"""相似度验收：游戏渲染的成品图 vs 原作。用法：verify.py <原作.png> <名称=图.png> ...
指标：SSIM（灰度结构相似度，越高越好）、平均色差 CIEDE2000（越低越好）。都在 256 宽、轻微模糊后比较，
因为要比的是「远看像不像」，不是笔触细节。"""
import sys, numpy as np, cv2
from skimage.metrics import structural_similarity as ssim
from skimage.color import rgb2lab, deltaE_ciede2000
ref = cv2.imread(sys.argv[1]); W = 256; H = round(W * ref.shape[0] / ref.shape[1])
prep = lambda im: cv2.GaussianBlur(cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA), (0, 0), 1.5)
r = prep(ref); rl = rgb2lab(cv2.cvtColor(r, cv2.COLOR_BGR2RGB))
for arg in sys.argv[2:]:
    name, path = arg.split('=', 1); im = prep(cv2.imread(path))
    s = ssim(cv2.cvtColor(r, cv2.COLOR_BGR2GRAY), cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    de = deltaE_ciede2000(rl, rgb2lab(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))).mean()
    print(f'{name}: SSIM {s:.3f}  平均色差 {de:.1f}')
