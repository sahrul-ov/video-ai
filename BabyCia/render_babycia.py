#!/usr/bin/env python3
"""Video promo "Friday Night Party - Baby Chia" (rasio Story IG 9:16, 1080x1920).

Pemakaian:  python3 BabyCia/render_babycia.py [output.mp4] [detik,detik,...]
  - folder aset: BabyCia/Footage (layer PNG flyer, video dialog, frame layar biru, animasi nama, musik)
  - argumen ke-2 (opsional) = mode preview: simpan gambar diam di detik tsb sebagai <output>_<t>.jpg
Struktur mengikuti video contoh (BabyCia/Contoh): footage party + nama -> judul (drop) -> flyer 3D ->
zoom detail (wajah, tanggal, resident DJ, alamat) -> dialog dalam frame -> party dalam frame -> RSVP.
Fungsi bantu (kamera 3D, efek cahaya, salju, bokeh, efek suara) disalin dari render.py.
"""
import math
import os
import random
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FOOT = os.path.join(HERE, "Footage")
ROOT = os.path.dirname(HERE)
FONT_RSVP = os.path.join(ROOT, "fonts", "RussoOne-Regular.woff")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "Hasil", "Friday_Night_Party_Baby_Chia.mp4")
W, H, FPS = 1080, 1920, 30
# susunan lagu (detik di file asli): mulai 12,44 (drop jatuh di detik 9,29 video), bagian drop kedua
# diulang 16 ketukan (40,17-47,55) supaya video lebih panjang; sambungan tepat di ketukan.
MUSIC_SEG = [(12.44, 47.55), (40.17, 47.55), (47.55, 61.0)]
DUR = 55.5
NF = int(DUR * FPS)

# ---- timeline (semua di ketukan lagu, 129 BPM: 1 ketukan = 0,4645 dtk)
BEAT = 0.4645
T = dict(c2=1.904, c3=3.738, c4=5.573, c5=7.43, title=9.288, fly=12.957, land=14.791, spin=16.649,
         pan=18.483, dlg=31.417, party=46.184, p2=48.042, rsvp=49.876, rsvp_bar=52.207)
# ================================================================ helpers
def load(name):
    return Image.open(f"{FOOT}/{name}").convert("RGBA")


def trim(im):
    a = im.getchannel("A").point(lambda p: 255 if p > 12 else 0)
    return im.crop(a.getbbox())


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, t1):
    return clamp((t - t0) / (t1 - t0)) if t1 > t0 else 1.0


def e_out(x):
    return 1 - (1 - x) ** 3


def e_in(x):
    return x ** 3


def e_expo(x):
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def e_back(x, s=1.7):
    x -= 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def e_inout(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def scaled(im, s):
    w, h = max(1, round(im.width * s)), max(1, round(im.height * s))
    return im.resize((w, h), Image.LANCZOS if s < 1 else Image.BILINEAR)


def fit_h(im, h):
    return scaled(im, h / im.height)


def with_alpha(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda p: int(p * a)))
    return im


def put(canvas, im, x, y):
    """alpha_composite dengan kliping (x,y boleh negatif / keluar kanvas)."""
    x, y = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(im.width, canvas.width - x), min(im.height, canvas.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    canvas.alpha_composite(im, (x + sx0, y + sy0), (sx0, sy0, sx1, sy1))


def paste(canvas, im, cx, cy, s=1.0, a=1.0, anchor="c"):
    """anchor: c = tengah, t = tengah-atas, tl = kiri-atas."""
    if a <= 0.003 or s <= 0.01:
        return
    if abs(s - 1) > 1e-3:
        im = scaled(im, s)
    im = with_alpha(im, a)
    if anchor == "c":
        put(canvas, im, cx - im.width / 2, cy - im.height / 2)
    elif anchor == "t":
        put(canvas, im, cx - im.width / 2, cy)
    else:
        put(canvas, im, cx, cy)


def rim(im, color=(255, 210, 215), radius=3, strength=1.4):
    """Outline tipis & lembut (pengganti glow tebal)."""
    pad = radius * 3
    out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), color + (0,))
    a = Image.new("L", out.size, 0)
    a.paste(im.getchannel("A"), (pad, pad))
    a = a.filter(ImageFilter.GaussianBlur(radius)).point(lambda p: min(255, int(p * strength * 0.55)))
    out.putalpha(a)
    out.alpha_composite(im, (pad, pad))
    return out


def shine(im, p, width=0.16, strength=0.85):
    """Kilau cahaya diagonal menyapu layer (p: 0..1 posisi sapuan)."""
    if p <= 0 or p >= 1:
        return im
    arr = np.asarray(im).astype(np.float32)
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pos = (xx + yy * 0.45) / (w + h * 0.45)
    c = -width + p * (1 + 2 * width)
    band = np.clip(1 - np.abs(pos - c) / width, 0, 1) ** 2 * strength
    arr[..., :3] = np.clip(arr[..., :3] + band[..., None] * 255 * (arr[..., 3:4] / 255), 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


# ================================================================ kamera 3D
def layer_xform(img, z, fx, fy, ox, oy, k, overscan=1.0, fill_edges=False):
    """Transform 1 layer sesuai kamera. k = faktor kedalaman (bg kecil, depan besar)."""
    zk = (1 + (z - 1) * k) * overscan
    FX, FY = fx * W, fy * H
    if fill_edges:  # background: jangan sampai tepi kosong terlihat
        hw, hh = W / (2 * zk), H / (2 * zk)
        FX = clamp(FX - ox * k / zk, hw, W - hw) + ox * k / zk
        FY = clamp(FY - oy * k / zk, hh, H - hh) + oy * k / zk
    if abs(zk - 1) < 1e-4 and abs(FX - W / 2) < 0.5 and abs(FY - H / 2) < 0.5 and abs(ox * k) < 0.5 and abs(oy * k) < 0.5:
        return img
    a = 1 / zk
    c = FX - (W / 2 + ox * k) / zk
    f = FY - (H / 2 + oy * k) / zk
    return img.transform((W, H), Image.AFFINE, (a, 0, c, 0, a, f), Image.BILINEAR)


def persp_coeffs(dst, src):
    m = []
    for (x, y), (u, v) in zip(dst, src):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    A = np.array(m, dtype=np.float64)
    B = np.array(src, dtype=np.float64).reshape(8)
    return np.linalg.solve(A, B).tolist()


def rotate3d(img, ry=0.0, rx=0.0, overscan=1.0):
    """Putar seluruh bidang frame secara 3D (derajat) dengan proyeksi perspektif."""
    if abs(ry) < 0.05 and abs(rx) < 0.05 and abs(overscan - 1) < 1e-3:
        return img
    D = 2.4 * H
    a, b = math.radians(ry), math.radians(rx)
    pts = []
    for X, Y in ((-W / 2, -H / 2), (W / 2, -H / 2), (W / 2, H / 2), (-W / 2, H / 2)):
        x1, z1 = X * math.cos(a), X * math.sin(a)
        y2, z2 = Y * math.cos(b) - z1 * math.sin(b), Y * math.sin(b) + z1 * math.cos(b)
        s = D / (D + z2) * overscan
        pts.append((W / 2 + x1 * s, H / 2 + y2 * s))
    src = [(0, 0), (W, 0), (W, H), (0, H)]
    return img.transform((W, H), Image.PERSPECTIVE, persp_coeffs(pts, src), Image.BILINEAR)


def card3d(im, ry=0.0, rx=0.0, persp=1.8):
    """Putar 1 elemen (logo/teks) seperti kartu 3D dua sisi. Hasil: kanvas lebih besar, tengahnya = tengah elemen."""
    w, h = im.size
    pad = int(max(w, h) * 0.3)
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    a, b = math.radians(ry), math.radians(rx)
    if abs(math.cos(a)) < 0.03 or abs(math.cos(b)) < 0.03:
        return out
    src_im = im.transpose(Image.FLIP_LEFT_RIGHT) if math.cos(a) < 0 else im   # sisi belakang tetap terbaca
    if math.cos(b) < 0:
        src_im = src_im.transpose(Image.FLIP_TOP_BOTTOM)
    out.paste(src_im, (pad, pad))
    D = persp * max(w, h)
    cx, cy = out.width / 2, out.height / 2
    pts = []
    for X, Y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        x1, z1 = X * math.cos(a), X * math.sin(a)
        y2, z2 = Y * math.cos(b) - z1 * math.sin(b), Y * math.sin(b) + z1 * math.cos(b)
        k = D / (D + z2)
        pts.append((cx + x1 * k, cy + y2 * k))
    src = [(pad, pad), (pad + w, pad), (pad + w, pad + h), (pad, pad + h)]
    return out.transform(out.size, Image.PERSPECTIVE, persp_coeffs(pts, src), Image.BILINEAR)


def chrome_text(txt, size):
    """Teks gaya chrome: isi gradasi perak, outline merah, glow & bayangan."""
    font = ImageFont.truetype(FONT_RSVP, size)
    sw = max(3, size // 18)
    l, t_, r, b = font.getbbox(txt, stroke_width=sw)
    pad = 30
    w, h = r - l + pad * 2, b - t_ + pad * 2
    fill_m = Image.new("L", (w, h), 0)
    strk_m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(fill_m).text((pad - l, pad - t_), txt, font=font, fill=255)
    ImageDraw.Draw(strk_m).text((pad - l, pad - t_), txt, font=font, fill=255, stroke_width=sw, stroke_fill=255)
    yy = np.linspace(0, 1, h, dtype=np.float32)
    g0, g1 = (pad - 4) / h, (h - pad + 4) / h
    u = np.clip((yy - g0) / (g1 - g0), 0, 1)
    lum = np.interp(u, [0, 0.42, 0.5, 0.62, 1.0], [255, 236, 140, 118, 245])
    fill = np.zeros((h, w, 4), np.uint8)
    fill[..., 0] = lum[:, None]
    fill[..., 1] = (lum * 0.97)[:, None]
    fill[..., 2] = np.minimum(255, lum * 1.02)[:, None]
    fill[..., 3] = np.asarray(fill_m)
    red = np.interp(u, [0, 1], [255, 150])
    strk = np.zeros((h, w, 4), np.uint8)
    strk[..., 0] = red[:, None]
    strk[..., 1] = (red * 0.15)[:, None]
    strk[..., 2] = (red * 0.25)[:, None]
    strk[..., 3] = np.asarray(strk_m)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh.putalpha(strk_m.filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.8)))
    out.alpha_composite(sh, (0, 0))
    glow = Image.new("RGBA", (w, h), (255, 30, 60, 0))
    glow.putalpha(strk_m.filter(ImageFilter.GaussianBlur(12)).point(lambda v: int(v * 0.7)))
    out.alpha_composite(glow)
    out.alpha_composite(Image.fromarray(strk, "RGBA"))
    out.alpha_composite(Image.fromarray(fill, "RGBA"))
    return out



def vignette_mask():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2)
    return np.clip(1.15 - d * 0.75, 0.35, 1.0)[..., None]


VIG = vignette_mask()


# bokeh (bulatan cahaya buram) untuk background saat zoom
_rb = random.Random(5)
BOKEH = [dict(x=_rb.uniform(0, W), y=_rb.uniform(0, H), r=_rb.uniform(18, 75), sp=_rb.uniform(8, 30),
              ph=_rb.uniform(0, 6.28), a=_rb.uniform(0.18, 0.45),
              c=_rb.choice(((255, 205, 120), (255, 90, 90), (255, 240, 220), (255, 160, 80))))
         for _ in range(46)]


def bokeh_bg(img, amt, t):
    """Background jadi buram (depth of field) + bulatan bokeh melayang. amt 0..1."""
    if amt <= 0.02:
        return img
    small = img.resize((W // 2, H // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * amt))
    # sorot cahaya terang -> bokeh lembut dari isi background
    arr = np.asarray(small).astype(np.float32)
    hi = np.clip((arr[..., :3].max(axis=2, keepdims=True) - 170) / 85, 0, 1) * arr[..., :3]
    hi = np.asarray(Image.fromarray(hi.astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(np.float32)
    arr[..., :3] = np.clip(arr[..., :3] + hi * 0.9 * amt, 0, 255)
    small = Image.fromarray(arr.astype(np.uint8), "RGBA")
    disc = Image.new("RGBA", small.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(disc)
    for b in BOKEH:
        x = (b["x"] + 25 * math.sin(t * 0.6 + b["ph"])) / 2
        y = ((b["y"] - t * b["sp"]) % (H + 160) - 80) / 2
        r = b["r"] / 2
        tw = 0.75 + 0.25 * math.sin(t * 2.3 + b["ph"] * 3)
        al = int(255 * b["a"] * tw * amt)
        dr.ellipse((x - r, y - r, x + r, y + r), fill=b["c"] + (int(al * 0.55),), outline=b["c"] + (al,), width=2)
    disc = disc.filter(ImageFilter.GaussianBlur(1.6))
    small.alpha_composite(disc)
    return small.resize((W, H), Image.BILINEAR)


# partikel salju (3 kedalaman)
_rng = random.Random(11)
FLAKES = [dict(x=_rng.uniform(0, W), y=_rng.uniform(0, H), d=_rng.choice((0.5, 1.0, 1.0, 1.6, 2.4)),
               ph=_rng.uniform(0, 6.28), sw=_rng.uniform(10, 40), a=_rng.uniform(0.45, 0.95)) for _ in range(170)]


def snow_layer(t, ox=0.0):
    im = Image.new("RGBA", (W // 2, H // 2), (255, 255, 255, 0))
    dr = ImageDraw.Draw(im)
    for fl in FLAKES:
        d = fl["d"]
        y = (fl["y"] + t * 70 * d) % (H + 40) - 20
        x = (fl["x"] + math.sin(t * 1.3 + fl["ph"]) * fl["sw"] - ox * 0.35 * d) % W
        r = 1.2 * d
        dr.ellipse((x / 2 - r, y / 2 - r, x / 2 + r, y / 2 + r), fill=(255, 255, 255, int(255 * fl["a"])))
    return im.filter(ImageFilter.GaussianBlur(0.6)).resize((W, H), Image.BILINEAR)


_YY = np.linspace(0, 1, H // 4, dtype=np.float32)[:, None]
_XX = np.linspace(0, 1, W // 4, dtype=np.float32)[None, :]


def light_fx(rgb, t, leak=0.0, flare=0.0, flare_y=0.5):
    """Light leak hangat bergerak + lens flare horizontal (mode screen)."""
    if leak <= 0 and flare <= 0:
        return rgb
    add = np.zeros((H // 4, W // 4, 3), np.float32)
    if leak > 0:
        for (cx, cy, r, col, sp, ph) in ((0.1, 0.25, 0.35, (1.0, 0.45, 0.15), 0.35, 0.0),
                                         (0.9, 0.7, 0.4, (1.0, 0.1, 0.25), 0.27, 2.0)):
            x = cx + 0.25 * math.sin(t * sp + ph)
            y = cy + 0.15 * math.cos(t * sp * 0.8 + ph)
            g = np.exp(-(((_XX - x) * 0.5625) ** 2 + (_YY - y) ** 2) / (2 * (r * 0.5) ** 2))
            add += g[..., None] * np.array(col, np.float32) * leak
    if flare > 0:
        streak = np.exp(-((_YY - flare_y) / 0.006) ** 2) * (0.35 + 0.65 * np.exp(-((_XX - 0.5) / 0.35) ** 2))
        core = np.exp(-(((_XX - 0.5) * 0.5625) ** 2 + (_YY - flare_y) ** 2) / (2 * 0.06 ** 2))
        add += (streak[..., None] * np.array((1.0, 0.75, 0.8)) + core[..., None] * np.array((1.0, 0.5, 0.55))) * flare
    add = np.clip(add, 0, 1)
    add = np.asarray(Image.fromarray((add * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)).astype(np.float32) / 255
    out = 1 - (1 - rgb.astype(np.float32) / 255) * (1 - add)
    return (out * 255).astype(np.uint8)


def glitch(rgb, amt, rng):
    if amt <= 0:
        return rgb
    out = rgb.copy()
    sh = int(18 * amt)
    out[:, :, 0] = np.roll(rgb[:, :, 0], sh, axis=1)
    out[:, :, 2] = np.roll(rgb[:, :, 2], -sh, axis=1)
    for _ in range(int(14 * amt) + 1):
        y = rng.randint(0, H - 10)
        h = rng.randint(6, int(30 + 120 * amt))
        dx = rng.randint(-int(120 * amt) - 1, int(120 * amt) + 1)
        out[y:y + h] = np.roll(out[y:y + h], dx, axis=1)
    return out


def flash(rgb, a):
    if a <= 0:
        return rgb
    return (rgb.astype(np.float32) * (1 - a) + 255 * a).astype(np.uint8)


# ================================================================ efek suara (disintesis, tanpa file luar)
SR = 44100


def _bp_noise(n, lo, hi, rng):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(2, [lo, hi], btype="band", fs=SR, output="sos"), rng.standard_normal(n))


def sfx_whoosh(dur, peak=0.75, rng=None, bright=1.0):
    """Whoosh: noise yang 'menyapu' dari rendah ke tinggi lalu turun, puncak di peak*dur."""
    rng = rng or np.random.default_rng(1)
    n = int(dur * SR); x = np.linspace(0, 1, n)
    bands = [(150, 600), (600, 2200), (2200, 7000 * bright)]
    env_all = np.where(x < peak, (x / peak) ** 2.2, np.exp(-(x - peak) / max(1e-3, 1 - peak) * 4))
    out = np.zeros(n)
    for i, (lo, hi) in enumerate(bands):
        c = i / 2   # pita tinggi memuncak dekat puncak sapuan
        w = np.exp(-((x - peak * (0.6 + 0.4 * c)) / 0.25) ** 2)
        out += _bp_noise(n, lo, min(hi, SR / 2 - 100), rng) * w
    out *= env_all
    pan = np.sin(np.pi * x)   # bergerak kiri -> kanan
    return np.stack([out * (1.2 - 0.6 * pan), out * (0.6 + 0.6 * pan)], 1) / (np.abs(out).max() + 1e-9)


def sfx_impact(dur=1.2, f0=62, f1=34, rng=None):
    rng = rng or np.random.default_rng(2)
    n = int(dur * SR); tt = np.arange(n) / SR
    fr = f1 + (f0 - f1) * np.exp(-tt * 9)
    boom = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-tt * 3.2)
    click = _bp_noise(n, 1500, 9000, rng) * np.exp(-tt * 60) * 0.5
    body = _bp_noise(n, 80, 900, rng) * np.exp(-tt * 12) * 0.35
    o = np.tanh((boom + click + body) * 1.5)
    return np.stack([o, o], 1) / (np.abs(o).max() + 1e-9)


def sfx_chime(dur=1.8, rng=None):
    """Denting lonceng Natal berkilau."""
    rng = rng or np.random.default_rng(3)
    n = int(dur * SR); tt = np.arange(n) / SR
    o = np.zeros((n, 2))
    for k in range(9):
        f = rng.uniform(1800, 5200); d = k * 0.035 + rng.uniform(0, 0.02)
        m = tt >= d; e = np.exp(-(tt[m] - d) * rng.uniform(3, 6))
        tone = (np.sin(2 * np.pi * f * (tt[m] - d)) + 0.4 * np.sin(2 * np.pi * f * 2.76 * (tt[m] - d))) * e
        p = rng.uniform(0.2, 0.8)
        o[m, 0] += tone * (1 - p); o[m, 1] += tone * p
    return o / (np.abs(o).max() + 1e-9)


def sfx_riser(dur, rng=None):
    rng = rng or np.random.default_rng(4)
    n = int(dur * SR); x = np.linspace(0, 1, n); tt = np.arange(n) / SR
    nz = _bp_noise(n, 1200, 9000, rng) * x ** 2.5
    f = 200 + 900 * x ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * x ** 2 * 0.35
    o = nz / (np.abs(nz).max() + 1e-9) + tone
    return np.stack([o, o], 1) / (np.abs(o).max() + 1e-9)




# ================================================================ aset
def full_layer(name):
    """Layer PNG kanvas penuh (3105x5520) -> 1080x1920, posisi asli flyer terjaga."""
    return Image.open(f"{FOOT}/{name}").convert("RGBA").resize((W, H), Image.LANCZOS)


print("load layer...")
L_ORN = full_layer("11 - 6.PNG")       # hiasan bola Natal atas
L_BOTTOM = full_layer("11 - 7.PNG")    # kado + kotak info bawah
L_TITLE = full_layer("11 - 8.PNG")     # judul FRIDAY Night Party
L_DATE = full_layer("11 - 9.PNG")      # kalender FRIDAY 11 DEC 2026
L_SIGN = full_layer("11 - 10.PNG")     # papan Resident DJ
L_TALENT = full_layer("11 - 11.PNG")   # Baby Chia
TITLE_BIG = Image.open(f"{FOOT}/97EACB7A-2762-4EDA-BF54-AA8AB0CEEAAF.PNG").convert("RGBA")
_lg = Image.open(f"{FOOT}/Salinan dari Tema Natal - 8.PNG").convert("RGBA")
LOGO = scaled(_lg.crop(_lg.getbbox()), 230 / (_lg.getbbox()[2] - _lg.getbbox()[0]))
_nm = Image.open(f"{FOOT}/IMG_3332.PNG").convert("RGBA")
NAME = scaled(_nm.crop(_nm.getbbox()), 420 / (_nm.getbbox()[2] - _nm.getbbox()[0]))


def glow(im, r=14, k=1.4, col=(200, 10, 40)):
    g = Image.new("RGBA", (im.width + 4 * r, im.height + 4 * r), col + (0,))
    a = Image.new("L", g.size, 0)
    a.paste(im.getchannel("A"), (2 * r, 2 * r))
    g.putalpha(a.filter(ImageFilter.GaussianBlur(r)).point(lambda p: min(255, int(p * k))))
    g.alpha_composite(im, (2 * r, 2 * r))
    return g


NAME = glow(NAME)
NAME_POS = (W // 2, 1235)


def bbox_c(im):
    b = im.getbbox()
    return ((b[0] + b[2]) / 2 / W, (b[1] + b[3]) / 2 / H), b


(DATE_C, DATE_BB), (SIGN_C, SIGN_BB) = bbox_c(L_DATE), bbox_c(L_SIGN)
TITLE_BB = L_TITLE.getbbox()


def decode(path, ss=0.0, t=None, size=(W, H), gray=False):
    args = ["ffmpeg", "-v", "error", "-ss", str(ss), "-i", path]
    if t:
        args += ["-t", str(t)]
    vf = f"fps={FPS},scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,crop={size[0]}:{size[1]}"
    pf = "gray" if gray else "rgb24"
    raw = subprocess.run(args + ["-vf", vf, "-f", "rawvideo", "-pix_fmt", pf, "-"], capture_output=True,
                         check=True).stdout
    ch = 1 if gray else 3
    return np.frombuffer(raw, np.uint8).reshape(-1, size[1], size[0], ch) if not gray else \
        np.frombuffer(raw, np.uint8).reshape(-1, size[1], size[0])


print("decode video...")
PARTY = f"{FOOT}/copy_8642634B-DC81-4765-8739-C6B2B88242C6.MOV"
CLIPS = {  # (detik di video, detik sumber, durasi)
    "o1": (0.0, 0.05, T["c2"]), "o2": (T["c2"], 2.1, T["c3"] - T["c2"]), "o3": (T["c3"], 4.6, T["c4"] - T["c3"]),
    "o4": (T["c4"], 7.1, T["c5"] - T["c4"]), "o5": (T["c5"], 16.2, T["title"] - T["c5"]),
    "p1": (T["party"], 10.6, T["p2"] - T["party"]), "p2": (T["p2"], 18.3, T["rsvp"] - T["p2"]),
}
CLIP_FR = {k: decode(PARTY, ss, d + 0.2, (720, 1280)) for k, (_, ss, d) in CLIPS.items()}
BG = decode(f"{FOOT}/Backgrond.mp4")
BG_SEQ = list(range(len(BG))) + list(range(len(BG) - 2, 0, -1))
FRAME = decode(f"{FOOT}/Frame dialog dan frame. Party.MP4")
FRAME_SEQ = list(range(len(FRAME))) + list(range(len(FRAME) - 2, 0, -1))
DIALOG = decode(f"{FOOT}/8729f357-8f8a-42ec-9912-8242e6b8af2e.MP4", 0, T["party"] - T["dlg"] + 0.2, (720, 1280))
NAME_IN = decode(f"{FOOT}/Font name depan .MP4", gray=True)      # animasi nama pembuka (4 dtk)
NAME_LOOP = decode(f"{FOOT}/Font name .mp4", gray=True)          # animasi nama berulang (10 dtk)


def up(fr):
    return Image.fromarray(fr).resize((W, H), Image.BILINEAR)


def bg_frame(f, dark=0.0):
    rgb = BG[BG_SEQ[f % len(BG_SEQ)]].astype(np.float32) * VIG * (1 - dark)
    return Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")


def party_grade(rgb, amt=0.45):
    """Filter tema Natal (merah-emas) lembut untuk footage party."""
    a = rgb.astype(np.float32) / 255
    lum = (a @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
    L_ = np.clip((lum - 0.5) * 1.12 + 0.5, 0, 1)
    tone = np.array([0.30, 0.02, 0.05], np.float32) * (1 - L_) ** 1.5 + np.array([1.05, 0.86, 0.55], np.float32) * L_ ** 1.1
    a = a * (1 - amt) + tone * amt
    return np.clip(a * VIG * 255, 0, 255).astype(np.uint8)


def luma_layer(g, lo=22, hi=90, shadow=True):
    """Video nama (perak di latar hitam) -> RGBA (latar hitam dibuang)."""
    al = np.clip((g.astype(np.float32) - lo) / (hi - lo), 0, 1)
    v = np.clip(g.astype(np.float32) * 1.15 + 20, 0, 255)
    im = Image.fromarray(np.dstack([v, v, v * 1.02, al * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    if not shadow:
        return im
    sh = Image.new("RGBA", im.size, (90, 0, 15, 0))
    sh.putalpha(Image.fromarray((al * 200).astype(np.uint8)).filter(ImageFilter.GaussianBlur(16)))
    sh.alpha_composite(im)
    return sh


def frame_overlay(f):
    """Frame flyer layar biru -> RGBA (bagian biru transparan, tepi dibersihkan dari tumpahan biru)."""
    rgb = FRAME[FRAME_SEQ[f % len(FRAME_SEQ)]].astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    key = b - np.maximum(r, g)
    al = 1 - np.clip((key - 40) / 70, 0, 1)
    rgb[..., 2] = np.minimum(b, np.maximum(r, g) + 25)   # despill
    return Image.fromarray(np.dstack([rgb, al * 255]).astype(np.uint8), "RGBA")


# ================================================================ flyer berlapis (kamera 3D + parallax)
def cam_clamp(z, fx, fy):
    hz = 0.5 / max(z, 1.0)
    return clamp(fx, hz, 1 - hz), clamp(fy, hz, 1 - hz)


def compose(t, f, cam, ent=1.0):
    """ent: 0..1 animasi masuk elemen flyer (dipakai saat flyer pertama muncul)."""
    z, fx, fy = cam["z"], cam["fx"], cam["fy"]
    ox, oy = cam.get("ox", 0.0), cam.get("oy", 0.0)
    par = cam.get("par", 1.0)   # kekuatan parallax 3D (jarak kedalaman antar layer)

    def X(im, k, **kw):
        """Transform layer sesuai kedalaman; geser (ox,oy) relatif thd bidang talent -> parallax."""
        kk = max(0.25, 1 + (k - 1) * par)
        r = (kk - 1) / kk
        return layer_xform(im, z, fx, fy, ox * r, oy * r, kk, **kw)

    out = X(bg_frame(f, 0.05), 0.5, overscan=1.08, fill_edges=True)
    out = bokeh_bg(out, max(clamp((z - 1.05) / 0.6), cam.get("bokeh", 0)), t)

    def lay(im, k, dx=0.0, dy=0.0, a=1.0, blur=0.0):
        if a <= 0.01:
            return
        if dx or dy:
            im2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            put(im2, im, dx, dy)
            im = im2
        if a < 0.999:
            im = with_alpha(im, a)
        if blur > 0.3:
            im = im.filter(ImageFilter.GaussianBlur(blur))
        out.alpha_composite(X(im, k))

    te = t - T["fly"]
    p_orn = e_back(prog(te, 0.0, 0.5), 1.3) if ent < 1 else 1
    lay(L_ORN, 0.85, dy=-420 * (1 - p_orn))
    tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tl.alpha_composite(shine(L_TITLE, cam.get("shine", 0)))
    paste(tl, LOGO, W // 2, 62 + LOGO.height // 2, a=prog(te, 0.3, 0.7) if ent < 1 else 1)
    lay(tl, 0.92, blur=3.0 * cam.get("dof", 0))
    p_tal = e_back(prog(te, 0.0, 0.6), 1.2) if ent < 1 else 1
    lay(L_TALENT, 1.0, dy=900 * (1 - p_tal))
    p_d = e_back(prog(te, 0.55, 0.95), 1.6) if ent < 1 else 1
    if p_d > 0:
        d = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cx, cy = (DATE_BB[0] + DATE_BB[2]) / 2, (DATE_BB[1] + DATE_BB[3]) / 2
        piece = card3d(L_DATE.crop(DATE_BB), ry=-90 * (1 - p_d) + 4 * math.sin(t * 2.1))
        paste(d, piece, cx, cy, max(0.02, p_d))
        sx, sy = (SIGN_BB[0] + SIGN_BB[2]) / 2, (SIGN_BB[1] + SIGN_BB[3]) / 2
        sw = 6 * math.sin(t * 2.4)   # papan berayun pelan
        sg = L_SIGN.crop(SIGN_BB).rotate(sw + 25 * (1 - p_d), Image.BICUBIC, expand=True)
        paste(d, sg, sx + 300 * (1 - p_d), sy, a=clamp(p_d * 2))
        lay(d, 1.05)
    p_b = e_out(prog(te, 0.15, 0.6)) if ent < 1 else 1
    lay(L_BOTTOM, 1.03, dy=520 * (1 - p_b))
    # nama Baby Chia: masuk flip 3D, lalu berputar 360 di ketukan tertentu
    p_n = e_back(prog(te, 0.95, 1.35), 1.5) if ent < 1 else 1
    if p_n > 0:
        ry = -120 * (1 - p_n) + cam.get("name_spin", 0.0) + 7 * math.sin(t * 1.7)
        nm = card3d(shine(NAME, cam.get("shine", 0)), ry=ry, rx=4 * math.sin(t * 2.3))
        n = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        paste(n, nm, NAME_POS[0], NAME_POS[1], 0.6 + 0.4 * p_n, a=clamp(p_n * 2))
        lay(n, 1.1, a=cam.get("name_a", 1.0))
    sn = snow_layer(t, ox)
    out.alpha_composite(X(sn, 1.3))
    return out


# ================================================================ scene
def scene_open(t, f):
    """Footage party (dipotong di ketukan) + animasi nama 'Baby Chia' di depan."""
    for k in ("o5", "o4", "o3", "o2", "o1"):
        t0, _, d = CLIPS[k]
        if t >= t0:
            fr = CLIP_FR[k][min(int((t - t0) * FPS), len(CLIP_FR[k]) - 1)]
            break
    c = Image.fromarray(party_grade(np.asarray(up(fr)))).convert("RGBA")
    c.alpha_composite(snow_layer(t))
    ni = int((t - T["c2"]) * FPS)   # nama masuk di ketukan cut ke-2
    if 0 <= ni:
        c.alpha_composite(luma_layer(NAME_IN[min(ni, len(NAME_IN) - 1)]))
    k = min(1.0, t / T["title"])
    return c, dict(ry=2.0 * math.sin(t * 1.4), rx=1.0 * math.cos(t * 1.7), leak=0.25 + 0.2 * k)


def scene_title(t, f):
    """DROP: judul raksasa melintas kiri->kanan di atas background bokeh, lalu mengecil ke posisi flyer."""
    t0, t1 = T["title"], T["fly"]
    p = prog(t, t0, t1)
    c = layer_xform(bg_frame(f, 0.1), 1.5 - 0.2 * p, 0.3 + 0.4 * p, 0.35, 0, 0, 1.0, overscan=1.06, fill_edges=True)
    c = bokeh_bg(c, 1.3, t)
    s_big = 1900 / TITLE_BIG.width
    s_end = (TITLE_BB[2] - TITLE_BB[0]) / TITLE_BIG.width
    q = e_inout(prog(t, t1 - 0.55, t1))   # mendarat
    pan = e_out(prog(t, t0, t1 - 0.4))
    x_big = W / 2 + 430 - 860 * pan
    x = x_big + (( TITLE_BB[0] + TITLE_BB[2]) / 2 - x_big) * q
    y = H * 0.42 + ((TITLE_BB[1] + TITLE_BB[3]) / 2 - H * 0.42) * q
    sc = (s_big * (1.25 - 0.25 * e_out(prog(t, t0, t0 + 0.35)))) * (1 - q) + s_end * q
    im = card3d(shine(TITLE_BIG, prog(t, t0 + 0.4, t0 + 1.2)), ry=-14 * (1 - pan) + 6 * pan * (1 - q),
                rx=4 * math.sin(t * 2))
    paste(c, im, x, y, sc)
    c.alpha_composite(snow_layer(t))
    return c, dict(ry=3 * (1 - q) * math.sin(t * 2), leak=0.3, blur=max(0, 1 - (t - t0) / 0.2) * 14)


def scene_flyer(t, f):
    """Flyer tersusun (elemen masuk satu-satu) + kamera mundur, lalu flyer penuh dengan gerak 3D halus."""
    t0, tl, t1 = T["fly"], T["land"], T["pan"]
    pz = e_out(prog(t, t0, tl + 0.3))
    z = 1.28 - 0.28 * pz + 0.035 * prog(t, tl, t1)
    spin_t = T["spin"]                     # nama berputar 360 tepat di ketukan
    spin = 360 * e_inout(prog(t, spin_t, spin_t + 0.55))
    # kamera mengorbit pelan -> layer bergeser beda kecepatan (parallax 3D)
    orb_x, orb_y = math.sin((t - t0) * 0.9), math.cos((t - t0) * 0.7)
    cam = dict(z=z, fx=0.5, fy=0.42 + 0.08 * pz, ox=110 * orb_x, oy=50 * orb_y, par=1.9,
               shine=prog(t, tl, tl + 0.9) if t < tl + 1 else prog(t, tl + 2.5, tl + 3.3), name_spin=spin)
    c = compose(t, f, cam, ent=0.0)
    return c, dict(ry=-6 * (1 - pz) - 2.6 * orb_x, rx=1.2 * orb_y, leak=0.22, over=1.04)


# ---- zoom detail: wajah -> tanggal -> resident DJ -> alamat (pelan, kiri->kanan) -> lepas
P0, P1 = T["pan"], T["dlg"]
_b = BEAT
FACE = (0.495, 0.245)
_ay = 0.905
PAN_KEYS = [  # 28 ketukan (~13 dtk): tiap titik didekati pelan & kamera tetap melayang (tak berhenti)
    (P0, 1.04, 0.5, 0.5),
    (P0 + 2.5 * _b, 1.95, FACE[0] - 0.015, FACE[1] + 0.005), (P0 + 5 * _b, 2.12, FACE[0] + 0.015, FACE[1]),
    (P0 + 7.5 * _b, 2.0, DATE_C[0] + 0.015, DATE_C[1]), (P0 + 10 * _b, 2.1, DATE_C[0] - 0.01, DATE_C[1] - 0.01),
    (P0 + 12.5 * _b, 2.0, SIGN_C[0] - 0.015, SIGN_C[1]), (P0 + 15 * _b, 2.1, SIGN_C[0] + 0.01, SIGN_C[1] - 0.01),
    (P0 + 17.5 * _b, 1.45, 0.31, _ay), (P0 + 19.5 * _b, 1.47, 0.35, _ay),   # tahan: alamat terbaca
    (P0 + 24.5 * _b, 1.45, 0.69, _ay),                                        # geser pelan ke kanan
    (P1, 1.0, 0.5, 0.5),
]


def _spline(t):
    K = PAN_KEYS
    if t <= K[0][0]:
        return K[0][1:]
    if t >= K[-1][0]:
        return K[-1][1:]
    i = max(j for j in range(len(K) - 1) if K[j][0] <= t)
    t0, t1 = K[i][0], K[i + 1][0]
    u = (t - t0) / (t1 - t0)
    h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
    out = []
    for c in range(1, 4):
        def tan(j):
            if j == 0 or j == len(K) - 1:
                return 0.0
            d0 = (K[j][c] - K[j - 1][c]) / (K[j][0] - K[j - 1][0])
            d1 = (K[j + 1][c] - K[j][c]) / (K[j + 1][0] - K[j][0])
            return 0.0 if d0 * d1 <= 0 else 2 / (1 / d0 + 1 / d1)
        out.append(h00 * K[i][c] + h10 * (t1 - t0) * tan(i) + h01 * K[i + 1][c] + h11 * (t1 - t0) * tan(i + 1))
    return tuple(out)


def pan_at(t):
    ks = [_spline(t + d) for d in np.linspace(-0.32, 0.32, 13)]   # perhalus akselerasi
    z, fx, fy = (sum(k[i] for k in ks) / len(ks) for i in range(3))
    fx, fy = cam_clamp(z, fx, fy)
    return z, fx, fy


def scene_pan(t, f):
    z, fx, fy = pan_at(t)
    z2, fx2, fy2 = pan_at(t + 0.04)
    vx, vy = (fx2 - fx) / 0.04, (fy2 - fy) / 0.04
    sp = min(1.0, math.hypot(vx, vy) / 0.5)
    orb_x, orb_y = math.sin((t - P0) * 0.8), math.cos((t - P0) * 0.6)
    # parallax 3D: geser kamera (arah gerak + orbit pelan) -> layer dekat bergeser lebih jauh dari layer belakang
    cam = dict(z=z, fx=fx, fy=fy, ox=-520 * vx + 90 * orb_x, oy=-320 * vy + 45 * orb_y, par=2.0,
               bokeh=1.0 + 0.6 * sp, dof=0.6 + 0.8 * sp,
               name_a=1 - clamp((z - 1.1) / 0.3))   # nama disembunyikan saat zoom detail
    c = compose(t, f, cam)
    return c, dict(ry=max(-8, min(8, -11 * vx)) - 2.0 * orb_x,
                   rx=max(-6, min(6, 9 * vy)) + 0.8 * orb_y, leak=0.18, over=1.03)


def scene_framed(t, f, rgb_inner, name=True):
    """Video (dialog / party) di dalam frame flyer layar biru + nama Baby Chia animasi."""
    inner = Image.fromarray(rgb_inner).resize((int(W * 1.08), int(H * 1.08)), Image.BILINEAR)
    dx, dy = 40 * (1 + math.sin(t * 0.8)), 77 * (0.5 + 0.5 * math.cos(t * 0.6))
    c = inner.crop((int(dx), int(dy), int(dx) + W, int(dy) + H)).convert("RGBA")
    c.alpha_composite(frame_overlay(f))
    if name:
        ni = int((t - T["dlg"]) * FPS) % len(NAME_LOOP)
        nm = luma_layer(NAME_LOOP[ni])
        paste(c, nm, W // 2, int(H * 0.695), 0.42)   # di bawah wajah, di antara tanggal & papan DJ
    c.alpha_composite(snow_layer(t))
    return c


def scene_dialog(t, f):
    i = min(int((t - T["dlg"]) * FPS), len(DIALOG) - 1)
    inner = np.asarray(up(DIALOG[i]))
    c = scene_framed(t, f, inner)
    pi = e_out(prog(t, T["dlg"], T["dlg"] + 0.5))
    return c, dict(ry=-10 * (1 - pi) - 2.2 * math.sin(t * 0.8), rx=0.9 * math.cos(t * 0.6), leak=0.12)


def scene_party(t, f):
    k = "p2" if t >= T["p2"] else "p1"
    t0 = CLIPS[k][0]
    fr = CLIP_FR[k][min(int((t - t0) * FPS), len(CLIP_FR[k]) - 1)]
    c = scene_framed(t, f, party_grade(np.asarray(up(fr)), 0.3))
    return c, dict(ry=2 * math.sin(t * 1.6), rx=0.8 * math.sin(t * 2), leak=0.22)


# ---- ending: flyer seperti video contoh (11_1FGIZ.MP4: semua elemen diam di posisinya, latar zoom pelan,
#      bola hiasan berayun), lalu nomor reservasi diperbesar di baris bawah supaya mudah dibaca
END_V = decode(f"{FOOT}/11_1FGIZ.MP4")
FONT_XB = os.path.join(ROOT, "fonts", "Montserrat-ExtraBold.woff")


def make_rsvp_bar():
    w, h = 1060, 118
    bar = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    yy = np.linspace(0, 1, h)[:, None]
    body = np.zeros((h, w, 4), np.uint8)
    body[..., 0] = (150 - 70 * yy).astype(np.uint8)
    body[..., 1] = (8 + 0 * yy).astype(np.uint8)
    body[..., 2] = (18 - 6 * yy).astype(np.uint8)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 26, fill=255)
    body[..., 3] = np.asarray(m)
    bar.alpha_composite(Image.fromarray(body, "RGBA"))
    d = ImageDraw.Draw(bar)
    for i, col in enumerate(((255, 214, 120), (190, 140, 50))):   # bingkai emas 2 lapis
        d.rounded_rectangle((2 + i * 3, 2 + i * 3, w - 3 - i * 3, h - 3 - i * 3), 26 - i * 3, outline=col + (255,),
                            width=3 if i == 0 else 1)
    f1 = ImageFont.truetype(FONT_XB, 30)
    lab = "MORE INFO & RESERVASI"
    d.text(((w - d.textlength(lab, font=f1)) / 2, 10), lab, font=f1, fill=(255, 214, 120, 255))
    num = "0813-8748-0731  |  0813-1121-3053"
    sz = 60
    while ImageFont.truetype(FONT_XB, sz).getlength(num) > w - 70:
        sz -= 1
    f2 = ImageFont.truetype(FONT_XB, sz)
    tx = (w - f2.getlength(num)) / 2
    d.text((tx + 3, 47 + 3), num, font=f2, fill=(40, 0, 5, 200))
    d.text((tx, 47), num, font=f2, fill=(255, 255, 255, 255))
    g = Image.new("RGBA", (w + 80, h + 80), (255, 170, 60, 0))
    gm = Image.new("L", g.size, 0)
    gm.paste(m, (40, 40))
    g.putalpha(gm.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.55)))
    g.alpha_composite(bar, (40, 40))
    return g


RSVP_BAR = make_rsvp_bar()
RSVP_BAR_Y = 1853   # menutupi baris RSVP kecil di flyer (di antara 2 garis emas)


def scene_rsvp(t, f):
    R0, RB = T["rsvp"], T["rsvp_bar"]
    i = min(int((t - R0) * FPS * 0.88), len(END_V) - 1)   # 5 dtk animasi flyer direntang ke sisa durasi
    c = Image.fromarray(END_V[i]).convert("RGBA")
    p = e_out(prog(t, R0, R0 + 0.6))
    if p < 1:   # masuk: kamera mundur dari dekat
        c = layer_xform(c, 1.15 - 0.15 * p, 0.5, 0.45, 0, 0, 1.0)
    c.alpha_composite(snow_layer(t))
    pb = prog(t, RB, RB + 0.45)
    if pb > 0:
        wx = e_out(clamp(pb / 0.6))                       # bar membuka dari tengah
        bar = RSVP_BAR
        bar = bar.resize((max(2, int(bar.width * wx)), bar.height), Image.BILINEAR)
        bar = shine(bar, prog(t, RB + 0.5, RB + 1.3))
        k = (t - RB) / BEAT
        pulse = 1 + 0.018 * math.exp(-((k % 2) * 3)) if t > RB + 0.45 else 1   # denyut tiap 2 ketukan
        sc = (0.85 + 0.15 * e_back(pb, 1.8)) * pulse
        paste(c, bar, W // 2, RSVP_BAR_Y, sc, a=clamp(pb * 3))
    return c, dict(ry=-5 * (1 - p), leak=0.15)


CUTS = [T[k] for k in ("c2", "c3", "c4", "c5", "title", "fly", "dlg", "party", "p2", "rsvp")]
BIG_CUTS = {T["title"], T["fly"], T["dlg"], T["party"], T["rsvp"]}


def render(f):
    t = f / FPS
    if t < T["title"]:
        c, fx = scene_open(t, f)
    elif t < T["fly"]:
        c, fx = scene_title(t, f)
    elif t < T["pan"]:
        c, fx = scene_flyer(t, f)
    elif t < T["dlg"]:
        c, fx = scene_pan(t, f)
    elif t < T["party"]:
        c, fx = scene_dialog(t, f)
    elif t < T["rsvp"]:
        c, fx = scene_party(t, f)
    else:
        c, fx = scene_rsvp(t, f)

    img = c.convert("RGB")
    punch = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.25:
            punch = 0.07 * (1 - e_out((t - ct) / 0.25))
    ry, rx = fx.get("ry", 0.0), fx.get("rx", 0.0)
    over = max(fx.get("over", 1.0), 1.0 + 0.0125 * abs(ry) + 0.022 * abs(rx))
    img = rotate3d(img, ry, rx, over + punch)
    if fx.get("blur", 0) > 0.5:
        img = img.filter(ImageFilter.GaussianBlur(fx["blur"]))
    for ct in (T["title"], T["dlg"]):   # blur masuk ke transisi besar
        if ct - 0.2 <= t < ct:
            img = img.filter(ImageFilter.GaussianBlur(prog(t, ct - 0.2, ct) * 16))
    rgb = np.asarray(img)
    fl = 0.0
    for ct in BIG_CUTS:
        if 0 <= t - ct < 0.45:
            fl = 1.0 - (t - ct) / 0.45
    rgb = light_fx(rgb, t, fx.get("leak", 0.0), fl * 0.9, 0.2)
    fla = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.12:
            fla = (0.55 if ct in BIG_CUTS else 0.35) * (1 - (t - ct) / 0.12)
    rgb = flash(rgb, fla)
    g = 0.0
    for ct in (T["title"], T["party"]):
        if -0.07 <= t - ct < 0.13:
            g = 0.85
    rgb = glitch(rgb, g, random.Random(f))
    if t < 0.15:
        rgb = (rgb * (t / 0.15)).astype(np.uint8)
    if t > DUR - 0.4:
        rgb = (rgb * clamp((DUR - t) / 0.4)).astype(np.uint8)
    return np.ascontiguousarray(rgb).tobytes()


# ================================================================ audio: musik + suara dialog + efek suara
def load_audio(path, ss, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(ss), "-i", path, "-t", str(dur), "-vn", "-ac", "2",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def build_audio(path):
    n = int(DUR * SR)
    tt = np.arange(n) / SR
    mus = np.zeros((n, 2))
    parts = [load_audio(f"{FOOT}/musik.wav", a, b - a) for a, b in MUSIC_SEG]
    xf = int(0.02 * SR)   # crossfade 20 ms di sambungan
    m = parts[0]
    for q in parts[1:]:
        r = np.linspace(0, 1, xf)[:, None]
        m = np.concatenate([m[:-xf], m[-xf:] * (1 - r) + q[:xf] * r, q[xf:]])
    mus[:min(n, len(m))] = m[:n]
    # musik turun (ducking) saat Baby Chia bicara
    d0, d1 = T["dlg"], T["party"]
    duck = 1 - 0.68 * np.clip(np.minimum((tt - (d0 - 0.15)) / 0.3, ((d1 + 0.1) - tt) / 0.3), 0, 1)
    mus *= (0.85 * duck)[:, None]
    voice = load_audio(f"{FOOT}/8729f357-8f8a-42ec-9912-8242e6b8af2e.MP4", 0, d1 - d0)
    voice *= 0.16 / (np.sqrt((voice ** 2).mean()) + 1e-9)        # samakan level suara
    fade = np.minimum(1, np.minimum(np.arange(len(voice)) / (0.05 * SR), (len(voice) - np.arange(len(voice))) / (0.2 * SR)))
    i0 = int(d0 * SR)
    mus[i0:i0 + len(voice)] += voice[:n - i0] * fade[:n - i0, None]

    fx = np.zeros((n + SR * 2, 2))

    def add(sig, at, gain):
        i = int(at * SR)
        if i < 0:
            sig, i = sig[-i:], 0
        j = min(len(fx), i + len(sig))
        fx[i:j] += sig[:j - i] * gain

    def whoosh_to(t_hit, dur=0.55, gain=0.45, bright=1.0, seed=0):
        add(sfx_whoosh(dur, 0.8, np.random.default_rng(seed), bright), t_hit - 0.8 * dur, gain)

    add(sfx_chime(2.0, np.random.default_rng(7)), T["c2"], 0.25)             # nama muncul
    for i, ct in enumerate((T["c2"], T["c3"], T["c4"], T["c5"])):
        whoosh_to(ct, 0.5, 0.35, seed=1 + i)
    add(sfx_riser(1.8), T["title"] - 1.8, 0.3)
    add(sfx_impact(1.6, 60, 30), T["title"], 0.85)                           # DROP
    whoosh_to(T["title"], 0.6, 0.5, seed=5)
    whoosh_to(T["fly"], 0.6, 0.45, seed=6)
    add(sfx_impact(1.0, 72, 38), T["fly"], 0.5)
    add(sfx_chime(2.2, np.random.default_rng(8)), T["fly"] + 0.95, 0.22)     # nama di flyer
    whoosh_to(T["spin"] + 0.3, 0.6, 0.3, 1.2, seed=9)                         # nama berputar
    whoosh_to(T["pan"] + 0.5, 0.7, 0.35, seed=10)
    for j, (ta, *_) in enumerate(PAN_KEYS[1:-1]):
        tb = PAN_KEYS[j + 2][0]
        if tb - ta > 0.6 and j % 2 == 1:
            whoosh_to((ta + tb) / 2, 0.7, 0.22, 0.7, seed=20 + j)
    for i, ct in enumerate((T["dlg"], T["party"], T["p2"], T["rsvp"])):
        whoosh_to(ct, 0.6, 0.42 if ct != T["dlg"] else 0.3, seed=30 + i)
        add(sfx_impact(0.9, 70, 38, np.random.default_rng(40 + i)), ct, 0.45 if ct != T["dlg"] else 0.3)
    add(sfx_chime(2.0, np.random.default_rng(50)), T["rsvp"] + 0.1, 0.2)
    whoosh_to(T["rsvp_bar"], 0.45, 0.3, 1.2, seed=60)                        # nomor reservasi muncul
    add(sfx_chime(1.6, np.random.default_rng(61)), T["rsvp_bar"], 0.22)

    out = mus + fx[:n] * 1.2
    out *= np.clip((DUR - tt) / 1.0, 0, 1)[:, None]          # fade akhir
    out = np.tanh(out * 1.05) * 0.95
    from scipy.io import wavfile
    wavfile.write(path, SR, (out * 32767).astype(np.int16))


if __name__ == "__main__":
    if len(sys.argv) > 2:  # mode preview
        for ts in sys.argv[2].split(","):
            Image.frombytes("RGB", (W, H), render(int(float(ts) * FPS))).save(f"{OUT}_{ts}.jpg", quality=85)
        sys.exit()
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    wav = OUT + ".audio.wav"
    build_audio(wav)
    pool = Pool(4)
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", wav, "-map", "0:v", "-map", "1:a", "-t", f"{DUR}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT,
    ], stdin=subprocess.PIPE)
    print("render...")
    for i, buf in enumerate(pool.imap(render, range(NF), chunksize=4)):
        enc.stdin.write(buf)
        if i % 90 == 0:
            print(f"  {i}/{NF}", flush=True)
    enc.stdin.close()
    enc.wait()
    pool.close()
    os.remove(wav)
    print("done", OUT)
