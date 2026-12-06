"""Render promo flyer klub dengan gaya motion graphic seperti Contoh/Video contoh.mov.

Versi dipilih dgn env VARIANT: "ladies" (default, Ladies Night Party) atau "saturday" (Saturday Night Party).
Pemakaian:  [VARIANT=saturday] python3 render.py <folder_footage> <audio_musik> <output.mp4> [detik,detik,...]
  - Bagian awal (0-5 dtk) memakai <folder_footage>/intro_klub.mov.
  - Argumen ke-4 (opsional) = mode preview: simpan still JPG di detik tersebut.

Susunan layer flyer (belakang -> depan), masing-masing punya kedalaman untuk kamera 3D:
  background video  ->  talent  ->  judul/info/tanggal/logo  ->  kado & salju (Tema Natal - 11)  ->  partikel salju
"""
import math
import os
import random
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FOOT, AUDIO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
FONT_RSVP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "RussoOne-Regular.woff")
FONT_INFO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Montserrat-ExtraBold.woff")
FONT_BOLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Montserrat-Bold.woff")
FONT_MED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Montserrat-Medium.woff")
PERFORMER = "QUEEN"   # pengganti tulisan "MARIPOSA" di kotak Special Performance
W, H, FPS = 1080, 1920, 30

VARIANTS = {
    # timeline: awal judul, flyer 1-3, zoom detail, flyer bertiga, ending RSVP, durasi (semua di ketukan musik)
    "ladies": dict(title="Tema Natal - 7.PNG", date="Tema Natal - 9.PNG", info="Tema Natal - 10.PNG",
                   deco="Tema Natal - 11.PNG", bg="Tema Natal.MP4", patch_info=True,
                   T=dict(title=5.0, s1=6.5, s2=8.23, s3=11.5, pan=14.4, group=18.4, rsvp=19.6, dur=21.25)),
    "saturday": dict(title="Saturday/judul.png", date="Saturday/tanggal.png",
                     info="Saturday/info.png",
                     date_box=("SATURDAY", "26-12-2026"),   # kotak tanggal hijau-emas (gaya flyer referensi)
                     info_ui=True,      # kotak bawah dibuat ulang hijau-emas
                     intro_beat=(0.882, 0.4415),
                     intro_logo_video="Saturday/logo_depan.mp4",   # logo depan = video animasi 3D dari user
                     # time-remap video logo -> momen penting jatuh di ketukan: (detik video, detik logo)
                     # 0.20 = logo muncul (kilatan), 1.75/3.97 = logo menyamping saat berputar, 2.65/4.60 = menghadap depan
                     logo_map=[(0.68, 0.0), (0.882, 0.20), (1.765, 0.77), (2.207, 1.75), (2.648, 2.65),
                               (3.531, 2.97), (3.972, 3.97), (4.414, 4.60), (5.30, 5.0)],
                     sfx=True,          # efek suara transisi (whoosh/impact/riser/chime) disintesis   # (ketukan pertama, jarak ketukan) lagu -> logo intro berputar sesuai tempo
                     intro_grade=True,  # filter tema Natal (hijau-emas + salju) di footage intro
                     face_zoom=False,   # (opsional) zoom wajah di tiap flyer satu-satu
                     pan_style="faces_date_address",   # bertiga: wajah satu per satu -> tanggal -> alamat kiri->kanan
                     deco="Saturday/dekor.png", bg="Saturday/background.mp4", patch_info=False,
                     T=dict(title=5.30, s1=7.95, s2=11.48, s3=15.01, pan=18.54, group=26.49, rsvp=28.26,
                            dur=33.0)),
}
VAR = VARIANTS[os.environ.get("VARIANT", "ladies")]
T = VAR["T"]
DUR = T["dur"]
NF = int(DUR * FPS)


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


def _rrect_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


def gold_green_box(w, h, r, k):
    """Kotak hijau tua + bingkai emas + glow emas (gaya flyer referensi). k = faktor resolusi."""
    pad = 22 * k
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    m = _rrect_mask(w, h, r)
    glow = Image.new("RGBA", out.size, (255, 200, 90, 0))
    gm = Image.new("L", out.size, 0)
    gm.paste(m, (pad, pad))
    glow.putalpha(gm.filter(ImageFilter.GaussianBlur(9 * k)).point(lambda v: int(v * 0.75)))
    out.alpha_composite(glow)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    # bingkai emas (gradasi kilau)
    gl = 0.55 + 0.45 * np.cos((yy * 2.2 + xx * 1.3) * math.pi)
    gold = np.dstack([200 + 55 * gl, 140 + 90 * gl, 40 + 110 * gl, np.asarray(m, np.float32)])
    out.alpha_composite(Image.fromarray(np.clip(gold, 0, 255).astype(np.uint8), "RGBA"), (pad, pad))
    # isi hijau tua dengan sorot lembut di kiri atas
    bw = 4 * k
    mi = _rrect_mask(w - 2 * bw, h - 2 * bw, max(1, r - bw))
    hh, ww = h - 2 * bw, w - 2 * bw
    y2 = np.linspace(0, 1, hh, dtype=np.float32)[:, None]
    x2 = np.linspace(0, 1, ww, dtype=np.float32)[None, :]
    hl = np.exp(-(((x2 - 0.25) / 0.6) ** 2 + ((y2 - 0.1) / 0.7) ** 2))
    yb = np.broadcast_to(y2, (hh, ww))[..., None]
    rgb = (1 - yb) * np.array([16, 92, 44], np.float32) + yb * np.array([6, 52, 24], np.float32)
    rgb = rgb + hl[..., None] * np.array([30, 60, 30], np.float32)
    fill = np.dstack([rgb, np.asarray(mi, np.float32)])
    out.alpha_composite(Image.fromarray(np.clip(fill, 0, 255).astype(np.uint8), "RGBA"), (pad + bw, pad + bw))
    return out, pad


def holly(k):
    """Hiasan daun holly + buah merah kecil."""
    s_ = 70 * k
    im = Image.new("RGBA", (s_, s_), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ang, col in ((-35, (22, 110, 40)), (35, (30, 130, 50)), (-90, (18, 95, 35))):
        a = math.radians(ang)
        cx, cy = s_ / 2 + math.cos(a) * 16 * k, s_ / 2 + math.sin(a) * 16 * k
        pts = []
        for i in range(12):
            t_ = i / 11
            L = 22 * k
            px = (t_ - 0.5) * 2 * L
            wv = 9 * k * math.sin(t_ * math.pi) + (3 * k if i % 2 else -1 * k) * math.sin(t_ * math.pi)
            pts.append((px, -wv))
        pts += [(x, -y) for x, y in reversed(pts)]
        rot = [(cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)) for x, y in pts]
        d.polygon(rot, fill=col + (255,), outline=(10, 60, 20, 255))
    for bx, by in ((0, 0), (9, 6), (-8, 7)):
        x, y, r = s_ / 2 + bx * k, s_ / 2 + by * k + 4 * k, 7 * k
        d.ellipse((x - r, y - r, x + r, y + r), fill=(205, 20, 30, 255), outline=(120, 0, 10, 255))
        d.ellipse((x - r * 0.45, y - r * 0.55, x - r * 0.05, y - r * 0.15), fill=(255, 190, 190, 230))
    return im


def make_date_box(day, date):
    """Kotak tanggal 2 tingkat: hari (kecil) di atas, tanggal (besar) di bawah. Hasil di skala layar."""
    k = 2
    f_day = ImageFont.truetype(FONT_INFO, 26 * k)
    f_date = ImageFont.truetype(FONT_INFO, 50 * k)
    dw = int(f_day.getlength(day))
    tw = int(f_date.getlength(date))
    tab, tp = gold_green_box(dw + 44 * k, 48 * k, 9 * k, k)
    main, mp = gold_green_box(tw + 52 * k, 80 * k, 12 * k, k)
    gap = 6 * k
    W_ = max(tab.width, main.width) + 40 * k
    H_ = tab.height + main.height - tp - mp + gap + 20 * k
    out = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    ty = 20 * k
    out.alpha_composite(main, (0, ty + tab.height - tp - mp + gap))
    out.alpha_composite(tab, (0, ty))
    d = ImageDraw.Draw(out)

    def txt(x, y, text, font):
        d.text((x + 2 * k, y + 2 * k), text, font=font, fill=(0, 25, 8, 170))
        d.text((x, y), text, font=font, fill=(255, 255, 255, 255))

    b = f_day.getbbox(day)
    txt(tp + 22 * k - b[0], ty + tp + (48 * k - (b[3] - b[1])) / 2 - b[1], day, f_day)
    my = ty + tab.height - tp + gap
    b = f_date.getbbox(date)
    txt(mp + 26 * k - b[0], my + (80 * k - (b[3] - b[1])) / 2 - b[1], date, f_date)
    hl = holly(k)
    out.alpha_composite(hl, (tp + dw + 44 * k - hl.width // 2, max(0, ty + tp - hl.height // 2 + 4 * k)))
    return scaled(out, 1 / k)


def _text(d, xy, text, font, fill=(255, 255, 255, 255), stretch=1.0, canvas=None, shadow=True):
    """Tulis teks (opsional dilebarkan horizontal). Kembalikan lebar teks."""
    l, t_, r, b = font.getbbox(text)
    tw, th = r - l, b - t_
    if stretch == 1.0:
        if shadow:
            d.text((xy[0] - l + 2, xy[1] - t_ + 2), text, font=font, fill=(0, 25, 8, 160))
        d.text((xy[0] - l, xy[1] - t_), text, font=font, fill=fill)
        return tw
    m = Image.new("L", (tw + 8, th + 8), 0)
    ImageDraw.Draw(m).text((4 - l, 4 - t_), text, font=font, fill=255)
    m = m.resize((int(m.width * stretch), m.height), Image.LANCZOS)
    lay = Image.new("RGBA", m.size, fill[:3] + (0,))
    lay.putalpha(m)
    if shadow:
        sh = Image.new("RGBA", m.size, (0, 25, 8, 0))
        sh.putalpha(m.point(lambda v: int(v * 0.6)))
        canvas.alpha_composite(sh, (int(xy[0]) - 2, int(xy[1]) - 2))
    canvas.alpha_composite(lay, (int(xy[0]) - 4, int(xy[1]) - 4))
    return int(tw * stretch)


def _icons():
    """Ikon Instagram & TikTok (putih) diambil dari layer info asli."""
    im = np.asarray(load("Saturday/info.png")).astype(np.int32)
    reg = im[2815:2965, 1065:1206]
    a = np.clip((reg[..., :3].min(axis=2) - 150) * 3, 0, 255) * (reg[..., 3] / 255)
    out = np.zeros(reg.shape, np.uint8)
    out[..., :3] = 255
    out[..., 3] = a.astype(np.uint8)
    return trim(Image.fromarray(out, "RGBA"))


def make_info_ui():
    """Kotak bawah gaya flyer referensi: hijau tua + bingkai emas. Hasil: (gambar, posisi) di skala layar."""
    k = 2
    Wc, Hc = W * k, 330 * k
    c = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    x0, x1, gapx = 26 * k, (W - 26) * k, 22 * k
    # baris 1: special performance | sosial media
    r1y, r1h = 10 * k, 74 * k
    wA = int((x1 - x0 - gapx) * 0.46)
    boxA, pA = gold_green_box(wA, r1h, 12 * k, k)
    boxB, pB = gold_green_box(x1 - x0 - gapx - wA, r1h, 12 * k, k)
    c.alpha_composite(boxA, (x0 - pA, r1y - pA))
    c.alpha_composite(boxB, (x0 + wA + gapx - pB, r1y - pB))
    f_lab = ImageFont.truetype(FONT_BOLD, 15 * k)
    f_val = ImageFont.truetype(FONT_INFO, 30 * k)
    _text(d, (x0 + 22 * k, r1y + 12 * k), "SPECIAL PERFORMANCE :", f_lab)
    _text(d, (x0 + 22 * k, r1y + 34 * k), PERFORMER, f_val, stretch=1.12, canvas=c)
    ic = _icons()
    ic = scaled(ic, (34 * k) / ic.height)
    bx = x0 + wA + gapx + 20 * k
    c.alpha_composite(ic, (bx, r1y + (r1h - ic.height) // 2))
    f_soc = ImageFont.truetype(FONT_MED, 24 * k)
    _text(d, (bx + ic.width + 14 * k, r1y + (r1h - 18 * k) // 2), "@INFINITESIGNATURELOUNG", f_soc)
    # baris 2: kotak alamat besar
    r2y, r2h = r1y + r1h + 16 * k, 170 * k
    boxC, pC = gold_green_box(x1 - x0, r2h, 16 * k, k)
    c.alpha_composite(boxC, (x0 - pC, r2y - pC))
    f_name = ImageFont.truetype(FONT_INFO, 34 * k)
    f_addr = ImageFont.truetype(FONT_MED, 19 * k)
    lx = x0 + 30 * k
    _text(d, (lx, r2y + 30 * k), "INFINITE SIGNATURE", f_name, stretch=1.12, canvas=c)
    _text(d, (lx, r2y + 88 * k), "EXT LOBBY GIANT CAKUNG (UJUNG MENTENG", f_addr)
    _text(d, (lx, r2y + 116 * k), "BISNIS CENTER) JAKARTA TIMUR", f_addr)
    dvx = x0 + int((x1 - x0) * 0.655)
    for i in range(3 * k):   # garis pembatas emas
        d.line((dvx + i, r2y + 30 * k, dvx + i, r2y + r2h - 30 * k), fill=(225, 185, 90, 255 - i * 40))
    f_more = ImageFont.truetype(FONT_MED, 17 * k)
    f_ph = ImageFont.truetype(FONT_INFO, 31 * k)
    rx = dvx + 26 * k
    rw = x1 - 24 * k - rx
    for txt_, f_, yy in (("MORE INFO & RSVP", f_more, 30), ("0813-8748-0731", f_ph, 62), ("0813-1121-3053", f_ph, 108)):
        tw = f_.getlength(txt_)
        _text(d, (rx + (rw - tw) / 2, r2y + yy * k), txt_, f_)
    return scaled(c, 1 / k), (0, 1490)


# ================================================================ assets
print("load assets...")


def patch_performer(im):
    """Ganti tulisan MARIPOSA di layer info (koordinat kanvas 4K) dengan PERFORMER."""
    x0, y0, x1, y1 = 480, 3079, 1000, 3131          # kotak tulisan MARIPOSA
    arr = np.asarray(im).astype(np.float32)
    reg = arr[y0 - 8:y1 + 9, x0 - 8:x1 + 9]
    # hapus huruf: isi tiap kolom dgn interpolasi vertikal warna merah di atas & bawahnya
    top, bot = reg[0:3].mean(axis=0), reg[-3:].mean(axis=0)
    k = np.linspace(0, 1, reg.shape[0], dtype=np.float32)[:, None, None]
    fillv = top * (1 - k) + bot * k
    white = (reg[..., :3].min(axis=2) > 120)
    mask = np.asarray(Image.fromarray((white * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))
                      .filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)[..., None] / 255
    reg[:] = reg * (1 - mask) + fillv * mask
    arr[y0 - 8:y1 + 9, x0 - 8:x1 + 9] = reg
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    # tulis teks baru: tinggi huruf & kelebaran disamakan dgn MARIPOSA asli
    cap = y1 - y0
    size = 100
    f = ImageFont.truetype(FONT_INFO, size)
    eh = f.getbbox("E")[3] - f.getbbox("E")[1]
    size = int(size * cap / eh)
    f = ImageFont.truetype(FONT_INFO, size)
    wide = (x1 - x0) / f.getlength("MARIPOSA")
    l, t_, r, b = f.getbbox(PERFORMER)
    txt = Image.new("L", (r - l + 20, b - t_ + 20), 0)
    ImageDraw.Draw(txt).text((10 - l, 10 - t_), PERFORMER, font=f, fill=255)
    txt = txt.resize((int(txt.width * wide), txt.height), Image.LANCZOS)
    layer = Image.new("RGBA", txt.size, (255, 255, 255, 0))
    layer.putalpha(txt)
    et = f.getbbox("E")[1] - t_   # selisih atas huruf E terhadap bbox teks
    out.alpha_composite(layer, (int((x0 + x1) / 2 - txt.width / 2), int(y0 - 10 - et)))
    return out


def layer_piece(name, patch=False):
    """Potong layer flyer (kanvas penuh) -> (potongan resolusi asli, posisi di frame 1080, skala ke frame)."""
    im = load(name)
    if patch:
        im = patch_performer(im)
    ls = W / im.width
    a = im.getchannel("A").point(lambda p: 255 if p > 12 else 0)
    bb = a.getbbox()
    return im.crop(bb), (bb[0] * ls, bb[1] * ls), ls


TITLE_BIG, _, _ = layer_piece(VAR["title"])
TITLE = scaled(TITLE_BIG, 1000 / TITLE_BIG.width)   # judul flyer (lebar 1000 px)
TITLE_PAN_S = 1920 / TITLE_BIG.width                # skala judul raksasa saat pan
LOGO_BIG, _, _ = layer_piece("Tema Natal - 8.PNG")
LOGO = scaled(LOGO_BIG, 0.5)
DATE, DATE_POS, _ls = layer_piece(VAR["date"])
DATE = scaled(DATE, _ls)
if VAR.get("date_box"):
    DATE = make_date_box(*VAR["date_box"])
    DATE_POS = (14, 1005)
INFO, INFO_POS, _ls = layer_piece(VAR["info"], VAR["patch_info"])
INFO = scaled(INFO, _ls)
if VAR.get("info_ui"):
    INFO, INFO_POS = make_info_ui()
DECO, DECO_POS, _ls = layer_piece(VAR["deco"])   # kado + gumpalan salju = layer paling depan
DECO = scaled(DECO, _ls * 1.15)
DECO_POS = ((W - DECO.width) / 2, H - DECO.height + 20)
LOGO_SMALL = scaled(LOGO, 0.32)
LOGO_INTRO = scaled(LOGO, 0.55)
TITLE_Y = 115

T_BLONDE = trim(load("B967BCCD.PNG"))
T_DJ = trim(load("8D1E4B04.PNG"))
T_RAVEN = trim(load("488090C7.PNG"))

# Ukuran seperti referensi: kepala tepat di bawah judul, badan terpotong oleh kotak info di bawah.
# (gambar, cx, top)
SINGLE = {
    "blonde": (rim(fit_h(T_BLONDE, 2350)), W // 2 + 10, 380),   # Sitha lebih besar/dekat seperti referensi
    "dj": (rim(fit_h(T_DJ, 1500)), W // 2, 450),
    "raven": (rim(fit_h(T_RAVEN, 1900)), W // 2, 390),
}
GROUP = [
    (rim(fit_h(T_BLONDE, 1700)), 285, 500, 0.00),   # Sitha kiri
    (rim(fit_h(T_RAVEN, 1700)), 805, 500, 0.08),    # Ochie kanan
    (rim(fit_h(T_DJ, 1260)), 540, 680, 0.16),     # DJ Gee sedikit dinaikkan
]

# Logo nama talent dari nama_talent.png (dipotong dgn margin agar glow/ujung tulisan tidak terpotong)
_nm = Image.open(f"{FOOT}/nama_talent.png").convert("RGBA")


def _cut(box, pad=24):
    x0, y0, x1, y1 = box
    piece = _nm.crop((max(0, x0 - pad), max(0, y0 - pad), min(_nm.width, x1 + pad), min(_nm.height, y1 + pad)))
    bb = piece.getchannel("A").point(lambda v: 255 if v > 2 else 0).getbbox()
    piece = piece.crop(bb)
    out = Image.new("RGBA", (piece.width + 16, piece.height + 16), (0, 0, 0, 0))
    out.alpha_composite(piece, (8, 8))
    return out


def fit_box(im, mw, mh):
    return scaled(im, min(mw / im.width, mh / im.height))


NAMES = {  # Sitha Evellyn = blonde, DJ Gee = DJ, Ochie = rambut hitam
    "blonde": _cut((536, 214, 1209, 457)),
    "dj": _cut((488, 746, 1251, 1127)),
    "raven": _cut((491, 1419, 1234, 1838)),
}
NAME_SINGLE = {k: fit_box(v, 640, 270) for k, v in NAMES.items()}
NAME_Y = 1375          # di atas kotak info, di bawah tanggal (seperti referensi)

# Logo bertiga = baris bawah nama_talent.png (Sitha, DJ Gee, Ochie), susunan & jarak dipertahankan
_ROW = [(160, 555), (673, 1078), (1177, 1654)]
_ROW_S = 860 / (_ROW[-1][1] - _ROW[0][0])
_ROW_C = (_ROW[0][0] + _ROW[-1][1]) / 2
GROUP_NAMES = [(scaled(_cut((x0, 2240, x1, 2509)), _ROW_S), W / 2 + ((x0 + x1) / 2 - _ROW_C) * _ROW_S)
               for x0, x1 in _ROW]

rs = Image.open(f"{FOOT}/Tangkapan Layar.png").convert("RGB")
arr = np.asarray(rs).astype(np.float32)
alpha = np.clip((arr.max(axis=2) - 8) * 20, 0, 255).astype(np.uint8)
_keyed = Image.fromarray(np.dstack([arr.astype(np.uint8), alpha]), "RGBA")


def _glow_of(im, r=16, k=1.2, col=(230, 20, 40)):
    g = Image.new("RGBA", im.size, col + (0,))
    g.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(r)).point(lambda p: min(255, int(p * k))))
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.alpha_composite(g)
    out.alpha_composite(im)
    return out


def _pad(im, p=40):
    o = Image.new("RGBA", (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0))
    o.alpha_composite(im, (p, p))
    return o


# Ending: baris 1 "INFINITE SIGNATURE" & baris 2 "RSVP" dari gambar asli, nomor diketik ulang dgn font Russo One
RS_HEAD1 = _glow_of(_pad(scaled(trim(_keyed.crop((0, 377, _keyed.width, 525))), 0.86)))
RS_HEAD2 = _glow_of(_pad(scaled(trim(_keyed.crop((0, 522, _keyed.width, 732))), 0.86)), 20, 1.3)
RSVP_NUMBERS = ["0878-6482-9147", "0813-8748-0731", "0813-1121-3053", "0812-8579-2938", "0856-9516-8292"]
_probe = ImageFont.truetype(FONT_RSVP, 100).getlength(RSVP_NUMBERS[0])
_nsize = int(100 * 820 / _probe)
RS_NUMS = [chrome_text(n, _nsize) for n in RSVP_NUMBERS]


def vignette_mask():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2)
    return np.clip(1.15 - d * 0.75, 0.35, 1.0)[..., None]


VIG = vignette_mask()


def decode(path, extra=()):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, *extra, "-vf", f"fps={FPS},scale={W}:{H}:flags=bicubic",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


print("decode background & intro...")
BG = decode(f"{FOOT}/{VAR['bg']}")
BG_SEQ = list(range(len(BG))) + list(range(len(BG) - 2, 0, -1))   # loop ping-pong
INTRO = decode(f"{FOOT}/intro_klub.mov", ("-t", str(T["title"])))
LOGO_VID = None
if VAR.get("intro_logo_video"):
    _lw, _lh = 1152, 648   # 1920x1080 diperkecil 0.6 (logo ~830 px lebar)
    _raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{FOOT}/{VAR['intro_logo_video']}", "-vf",
                           f"fps={FPS},scale={_lw}:{_lh}:flags=bicubic", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          capture_output=True, check=True).stdout
    LOGO_VID = np.frombuffer(_raw, np.uint8).reshape(-1, _lh, _lw, 3)


def logo_vid_frame(i):
    """Frame video logo -> RGBA: latar gelap ungu dibuang (luma key), plus bayangan lembut."""
    rgb = LOGO_VID[min(i, len(LOGO_VID) - 1)].astype(np.float32)
    al = np.clip((rgb.max(axis=2) - 40) / 45, 0, 1)
    im = Image.fromarray(np.dstack([rgb, al * 255]).astype(np.uint8), "RGBA")
    sh = Image.fromarray((al * 170).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.putalpha(sh)
    out.alpha_composite(im)
    return out


def bg_frame(f, dark=0.0):
    rgb = BG[BG_SEQ[f % len(BG_SEQ)]].astype(np.float32) * VIG * (1 - dark)
    return Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")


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


# ================================================================ komposisi flyer berlapis
def compose(t, f, talents, t0, intro, cam, front_extra=None):
    """talents: list (img, cx, top, delay). cam: dict z,fx,fy,ox,oy,ry,rx."""
    z, fx, fy = cam.get("z", 1.0), cam.get("fx", 0.5), cam.get("fy", 0.5)
    ox, oy = cam.get("ox", 0.0), cam.get("oy", 0.0)

    # 1) background (paling jauh)
    out = layer_xform(bg_frame(f, 0.08), z, fx, fy, ox, oy, 0.5, overscan=1.06, fill_edges=True)
    out = bokeh_bg(out, max(clamp((z - 1.05) / 0.6), cam.get("bokeh", 0)), t)   # efek bokeh saat zoom

    # 2) judul + logo kecil (di BELAKANG orang)
    tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ts = 1.0 + 0.01 * math.sin(t * 3.1)
    paste(tl, shine(TITLE, prog(t, t0 + 0.25, t0 + 1.0)), W // 2, TITLE_Y + TITLE.height // 2, ts)
    pl = e_out(prog(t, t0 + 0.1, t0 + 0.5)) if intro else 1
    paste(tl, LOGO_SMALL, W // 2, 40 + LOGO_SMALL.height // 2 - (1 - pl) * 80, a=pl)
    if cam.get("dof"):   # depth of field: judul di belakang orang ikut sedikit buram
        tl = tl.filter(ImageFilter.GaussianBlur(3.5 * cam["dof"]))
    out.alpha_composite(layer_xform(tl, z, fx, fy, ox, oy, 0.95))

    # 3) talent (di depan judul). Kanvas lebih tinggi dari frame -> potongan badan bawah tak pernah terlihat
    mid = Image.new("RGBA", (W, H + 900), (0, 0, 0, 0))
    for img, cx, top, dl in talents:
        p = e_back(prog(t, t0 + dl, t0 + dl + 0.55), 1.2)
        a = prog(t, t0 + dl, t0 + dl + 0.2)
        breathe = 1.0 + 0.01 * math.sin((t - t0) * 2.2)
        s = (0.9 + 0.1 * p) * breathe
        paste(mid, img, cx, top + (1 - p) * 320 + img.height * (1 - s) * 0.15, s, a=a, anchor="t")
    out.alpha_composite(layer_xform(mid, z, fx, fy, ox, oy, 1.0))

    # 4) elemen UI depan: info, tanggal, logo nama
    fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pi = e_back(prog(t, t0 + 0.2, t0 + 0.65), 1.1) if intro else 1
    paste(fr, INFO, INFO_POS[0], INFO_POS[1] + (1 - pi) * 420, a=clamp(pi * 2), anchor="tl")
    pdt = e_back(prog(t, t0 + 0.35, t0 + 0.8), 1.6) if intro else 1
    pulse = 1.0 + 0.035 * max(0, math.sin((t - t0) * 6.0)) ** 8
    date = shine(DATE, prog(t, t0 + 0.6, t0 + 1.2))
    paste(fr, date, DATE_POS[0] - (1 - pdt) * 500 + DATE.width / 2, DATE_POS[1] + DATE.height / 2, pulse,
          a=clamp(pdt * 2))
    if front_extra:
        front_extra(fr)
    out.alpha_composite(layer_xform(fr, z, fx, fy, ox, oy, 1.06))

    # 5) kado & gumpalan salju — layer paling depan
    dk = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = e_out(prog(t, t0 + 0.05, t0 + 0.55)) if intro else 1
    paste(dk, DECO, DECO_POS[0], DECO_POS[1] + (1 - pd) * 320, a=pd * cam.get("deco_a", 1.0), anchor="tl")
    out.alpha_composite(layer_xform(dk, z, fx, fy, ox, oy, 1.12, fill_edges=cam.get("deco_pin", True)))

    # 6) partikel salju
    out.alpha_composite(layer_xform(snow_layer(t, ox), z, fx, fy, ox, oy, 1.3))
    return out


# ================================================================ scene
CUTS = [0.33, 0.83, 1.03, 1.83, 2.83, 3.37] + [T[k] for k in ("title", "s1", "s2", "s3", "pan", "group", "rsvp")] \
    + [T["rsvp"] + 0.48]
FLYER_CUTS = {T["s1"], T["s2"], T["s3"], T["group"], T["rsvp"]}
T_LAND = T["s1"] - 0.45   # judul mulai mendarat ke posisi flyer


LOGO_INTRO_HI = scaled(LOGO_BIG, 0.62)   # sumber besar supaya tajam saat logo masih besar


def xmas_grade(rgb, t):
    """Filter tema Natal: bayangan hijau zamrud, highlight emas hangat, kontras + glow lembut + vignette."""
    a = rgb.astype(np.float32) / 255
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    L = np.clip((lum - 0.5) * 1.15 + 0.5, 0, 1)[..., None]    # kontras
    # warna lampu ungu/pink diredam, diganti gradasi tema: hijau zamrud (gelap) -> emas hangat (terang)
    tone = (np.array([0.0, 0.24, 0.13], np.float32) * (1 - L) ** 1.6
            + np.array([0.70, 1.02, 0.78], np.float32) * L ** 1.1)   # terang: hijau muda (tanpa emas)
    m = np.maximum(0, (a[..., 0] + a[..., 2]) / 2 - a[..., 1])[..., None]   # kadar ungu/magenta
    orig = a.copy()
    orig[..., 0:1] -= 0.6 * m; orig[..., 2:3] -= 0.8 * m; orig[..., 1:2] += 0.3 * m   # ungu -> lebih netral/hijau
    orig = np.clip((orig - 0.5) * 1.15 + 0.5, 0, 1)
    a = tone * 0.6 + orig * 0.4
    a = np.clip(a, 0, 1) * 255
    glow = np.asarray(Image.fromarray(np.clip((a - 170) * 1.5, 0, 255).astype(np.uint8)).resize(
        (W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR),
        np.float32) * np.array([0.55, 1.0, 0.65], np.float32)
    a = 255 - (255 - a) * (255 - glow * 0.45) / 255            # screen: bloom hijau
    a = a * VIG[..., :3] if VIG.ndim == 3 else a * VIG[..., None]
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    im.alpha_composite(snow_layer(t))
    return im


def scene_intro_clip(t, f):
    if VAR.get("intro_grade"):
        c = xmas_grade(INTRO[min(f, len(INTRO) - 1)], t)
    else:
        c = Image.fromarray(INTRO[min(f, len(INTRO) - 1)]).convert("RGBA")
    if LOGO_VID is not None:
        lm = VAR.get("logo_map")
        if lm and t < lm[0][0]:
            return c, {}
        lt = float(np.interp(t, [m[0] for m in lm], [m[1] for m in lm])) if lm else t
        lg = logo_vid_frame(int(round(lt * FPS)))
        a = 1 - prog(t, T["title"] - 0.25, T["title"])   # pudar sebelum judul masuk
        paste(c, lg, W // 2, int(H * 0.47), 1.0, a=a)
        return c, {}
    if VAR.get("intro_beat"):
        b0, bp = VAR["intro_beat"]
        end = T["title"]
        if t >= b0:
            k = (t - b0) / bp                    # posisi ketukan
            n_last = (end - b0) / bp             # ketukan saat judul masuk
            # besar -> tengah: menyusut mulus mengikuti ketukan
            gz = e_inout(clamp(k / (n_last - 2)))
            sc = 2.3 - 1.3 * gz
            # tiap ketukan: flip 180 derajat cepat (dorongan di ketukan), arah bolak-balik per 2 ketukan
            kb = int(k)
            fr = clamp((k - kb) / 0.55)
            ry = 180 * kb + 180 * e_inout(fr)
            ry = ry if (kb // 2) % 2 == 0 else -ry
            ry += 6 * math.sin(t * 4)
            rx = 7 * math.sin(t * 2.6)
            bump = 0.07 * (1 - e_out(clamp((k - kb) / 0.4)))     # denyut di setiap ketukan
            y = H * (0.40 + 0.10 * gz)           # bergerak ke tengah layar
            a = clamp((t - b0) / 0.15)
            if t > end - 0.35:                   # keluar: zoom ke kamera + fade
                q = e_in(prog(t, end - 0.35, end))
                sc *= 1 + 2.5 * q
                a *= 1 - q
            s_hi = LOGO_INTRO.width / LOGO_INTRO_HI.width
            paste(c, card3d(LOGO_INTRO_HI, ry, rx), W // 2, int(y), sc * (1 + bump) * s_hi, a=a)
        return c, {}
    if 1.03 <= t < 3.37:
        # flip 3D bolak-balik: masuk berputar, flip penuh tiap cut (arah bergantian), ayun pelan, keluar flip
        ry = -180 * (1 - e_out(prog(t, 1.03, 1.45)))
        ry += 360 * e_inout(prog(t, 1.83, 2.2))
        ry -= 360 * e_inout(prog(t, 2.83, 3.15))
        ry += 18 * math.sin((t - 1.03) * 5.0) * (1 - prog(t, 3.15, 3.2))
        ry += 90 * e_in(prog(t, 3.2, 3.37))
        rx = 8 * math.sin((t - 1.03) * 3.3)
        p = e_back(prog(t, 1.03, 1.35), 1.8)
        a = prog(t, 1.03, 1.12)
        paste(c, card3d(LOGO_INTRO, ry, rx), W // 2, int(H * 0.47), 0.7 + 0.3 * p, a=a)
    return c, {}


def scene_title(t, f):
    """Seperti referensi: background ikut zoom & bergeser kiri->kanan BERSAMA judul (sinkron, parallax),
    lalu kamera zoom-out ke posisi flyer."""
    if t < T_LAND:
        p = 0.7 * prog(t, T["title"], T_LAND) + 0.3 * e_inout(prog(t, T["title"], T_LAND))   # gerak kamera yang sama utk semua layer
        bz, bfx = 1.55, 0.33 + 0.34 * p
        s = TITLE_PAN_S
        tw = TITLE_BIG.width * s
        travel = tw - W + 80
        c = layer_xform(bg_frame(f, 0.15), bz, bfx, 0.32, 0, 0, 1.0, fill_edges=True)  # kiri-atas -> kanan-atas
        paste(c, TITLE_BIG, (tw / 2 - 40) - travel * p, H // 2 - 80, s)
        c.alpha_composite(snow_layer(t, travel * p))
        ry = 10 - 16 * p
    else:
        p = e_back(prog(t, T_LAND, T["s1"]), 1.2)
        q = e_out(prog(t, T_LAND, T["s1"]))
        bz, bfx = 1.55 + (1.04 - 1.55) * q, 0.67 + (0.5 - 0.67) * q
        c = layer_xform(bg_frame(f, 0.15), bz, bfx, 0.32 + 0.18 * q, 0, 0, 1.0, fill_edges=True)
        s0 = TITLE_BIG.width * TITLE_PAN_S / TITLE.width
        s = s0 + (1.0 - s0) * p
        x0 = W / 2 - (TITLE_BIG.width * TITLE_PAN_S / 2 - W / 2 - 40)
        y0, y1 = H // 2 - 80, TITLE_Y + TITLE.height // 2
        paste(c, TITLE, x0 + (W / 2 - x0) * q, y0 + (y1 - y0) * q, s)
        c.alpha_composite(snow_layer(t))
        ry = -6 * (1 - q)
    return c, dict(ry=ry, rx=2.0 * math.sin(t * 2), leak=0.25)


def flyer_cam(t, t0, t1, d):
    """Kamera 3D satu scene: fly-in, lalu drift orbit pelan, whip di akhir."""
    u = e_expo(prog(t, t0, t0 + 0.75))
    dd = prog(t, t0, t1)
    w = e_in(prog(t, t1 - 0.18, t1))  # whip keluar
    return dict(
        z=1.07 - 0.07 * u + 0.015 * dd + 0.03 * w,

        ox=d * (90 * (1 - u) - 30 * (dd - 0.5)) - d * 150 * w,
        oy=-20 * (1 - u),
        ry=d * (6 * (1 - u) - 2 * (dd - 0.5)) - d * 6 * w,
        rx=0.8 * math.sin((t - t0) * 1.7),
    )


FACE = {"blonde": (0.49, 0.31), "dj": (0.50, 0.30), "raven": (0.50, 0.29)}   # posisi wajah di flyer


def face_cam(t, t0, t1, d, key):
    """Mulai close-up wajah, zoom-out halus dgn parallax 3D (layer bergerak beda kedalaman)."""
    u = e_inout(prog(t, t0, t0 + 1.5))
    dd = prog(t, t0, t1)
    w = e_in(prog(t, t1 - 0.18, t1))
    fxf, fyf = FACE[key]
    return dict(
        z=1.0 + 0.8 * (1 - u) + 0.015 * dd + 0.03 * w,
        fx=fxf + (0.5 - fxf) * u, fy=fyf + (0.5 - fyf) * u,
        ox=d * (60 * (1 - u) - 25 * (dd - 0.5)) - d * 150 * w,
        ry=d * (8 * (1 - u) - 2 * (dd - 0.5)) - d * 6 * w,
        rx=-3 * (1 - u) + 0.8 * math.sin((t - t0) * 1.7),
    )


def scene_single(t, f, key, t0, t1, d, first=False):
    if VAR.get("face_zoom"):
        cam = face_cam(t, t0, t1, d, key)
        def names(fr):
            p = e_back(prog(t, t0 + 0.45, t0 + 0.95), 1.8)
            a = prog(t, t0 + 0.45, t0 + 0.6)
            im = shine(NAME_SINGLE[key], prog(t, t0 + 0.95, t0 + 1.6))
            paste(fr, im, W // 2, NAME_Y + 6 * math.sin((t - t0) * 2.5), (0.4 + 0.6 * p), a=a)
        c = compose(t, f, [SINGLE[key] + (-1.0,)], t0, first, cam, names)
        return c, dict(ry=cam["ry"], rx=cam["rx"], leak=0.22)
    cam = flyer_cam(t, t0, t1, d)
    def names(fr):
        p = e_back(prog(t, t0 + 0.45, t0 + 0.95), 1.8)
        a = prog(t, t0 + 0.45, t0 + 0.6)
        im = shine(NAME_SINGLE[key], prog(t, t0 + 0.95, t0 + 1.6))
        paste(fr, im, W // 2, NAME_Y + 6 * math.sin((t - t0) * 2.5), (0.4 + 0.6 * p), a=a)
    c = compose(t, f, [SINGLE[key] + (0.0,)], t0, first, cam, names)
    return c, dict(ry=cam["ry"], rx=cam["rx"], persp_over=1.1, leak=0.22)


_pd = (T["group"] - T["pan"]) / 4
PAN_KEYS = [  # (waktu, zoom, fx, fy)
    (T["pan"], 2.30, 0.30, 0.32),
    (T["pan"] + _pd, 2.10, 0.72, 0.45),
    (T["pan"] + 2 * _pd, 2.00, 0.24, 0.60),
    (T["pan"] + 3 * _pd, 1.40, 0.50, 0.72),
    (T["group"], 1.00, 0.50, 0.50),
]


if VAR.get("pan_style") == "faces_date_address":
    _dcx, _dcy = (DATE_POS[0] + DATE.width / 2) / W, (DATE_POS[1] + DATE.height / 2) / H
    _ay = min((INFO_POS[1] + 0.62 * INFO.height) / H, 1 - 0.5 / 1.75 - 0.004)   # jangan lewat bawah flyer
    P0, P1 = T["pan"], T["group"]
    _ay15 = min((INFO_POS[1] + 0.62 * INFO.height) / H, 1 - 0.5 / 1.5 - 0.004)
    _b = (P1 - P0) / 18   # 18 ketukan
    GF = {"blonde": (0.26, 0.37), "dj": (0.49, 0.41), "raven": (0.74, 0.35)}   # wajah di flyer bertiga
    _d = 0.012   # wajah: kamera tetap melayang pelan (tak berhenti total) -> lebih halus
    PAN_KEYS = [  # wajah Sitha -> DJ Gee -> Ochie -> tanggal -> alamat kiri -> (pelan) alamat kanan -> lepas
        (P0, 2.0, GF["blonde"][0] - _d, GF["blonde"][1]), (P0 + 1.5 * _b, 2.12, GF["blonde"][0] + _d, GF["blonde"][1]),
        (P0 + 3 * _b, 2.0, GF["dj"][0] - _d, GF["dj"][1]), (P0 + 4.5 * _b, 2.12, GF["dj"][0] + _d, GF["dj"][1]),
        (P0 + 6 * _b, 2.0, GF["raven"][0] - _d, GF["raven"][1]), (P0 + 7.5 * _b, 2.12, GF["raven"][0] + _d, GF["raven"][1]),
        (P0 + 9 * _b, 1.9, _dcx + _d, _dcy), (P0 + 10 * _b, 1.95, _dcx - _d, _dcy),
        (P0 + 11.5 * _b, 1.5, 0.335, _ay15),
        (P0 + 13 * _b, 1.5, 0.36, _ay15),    # tahan di alamat supaya terbaca
        (P0 + 16 * _b, 1.5, 0.665, _ay15),   # lalu geser pelan ke kanan (nomor RSVP)
        (P1, 1.00, 0.50, 0.50),
    ]


def _pan_spline(t):
    """Catmull-Rom (Hermite) lewat semua key -> kamera mengalir terus, tak berhenti-berhenti."""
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
        def tan(j):   # tangen monoton (Fritsch-Carlson): halus tanpa kebablasan / bolak-balik
            if j == 0 or j == len(K) - 1:
                return 0.0   # mulai & akhir pelan
            d0 = (K[j][c] - K[j - 1][c]) / (K[j][0] - K[j - 1][0])
            d1 = (K[j + 1][c] - K[j][c]) / (K[j + 1][0] - K[j][0])
            if d0 * d1 <= 0:
                return 0.0
            return 2 / (1 / d0 + 1 / d1)
        out.append(h00 * K[i][c] + h10 * (t1 - t0) * tan(i) + h01 * K[i + 1][c] + h11 * (t1 - t0) * tan(i + 1))
    return tuple(out)


def pan_at(t):
    if VAR.get("pan_style") == "faces_date_address":
        # rata-rata waktu (motion smoothing) -> akselerasi kamera lebih lembut
        ks = [_pan_spline(t + d) for d in np.linspace(-0.22, 0.22, 9)]
        return tuple(sum(k[i] for k in ks) / len(ks) for i in range(3))
    for (ta, za, xa, ya), (tb, zb, xb, yb) in zip(PAN_KEYS, PAN_KEYS[1:]):
        if ta <= t <= tb:
            p = e_inout(prog(t, ta, tb))
            return za + (zb - za) * p, xa + (xb - xa) * p, ya + (yb - ya) * p
    return PAN_KEYS[-1][1:]


def group_names(t, t0):
    def draw(fr):
        for i, (im, x) in enumerate(GROUP_NAMES):
            p = e_back(prog(t, t0 + 0.3 + 0.1 * i, t0 + 0.75 + 0.1 * i), 1.8)
            a = prog(t, t0 + 0.3 + 0.1 * i, t0 + 0.45 + 0.1 * i)
            paste(fr, shine(im, prog(t, t0 + 0.8, t0 + 1.4)), x, NAME_Y + 60, 0.4 + 0.6 * p, a=a)
    return draw


def scene_pan(t, f):
    z, fx, fy = pan_at(t)
    if VAR.get("pan_style") == "faces_date_address":
        # kecepatan kamera -> kemiringan 3D searah gerak + parallax + bokeh makin kuat saat bergerak
        z2, fx2, fy2 = pan_at(t + 0.04)
        vx, vy = (fx2 - fx) / 0.04, (fy2 - fy) / 0.04
        sp = min(1.0, math.hypot(vx, vy) / 0.5)
        ox = -260 * vx * z / 2
        oy = -160 * vy * z / 2
        cam = dict(z=z, fx=fx, fy=fy, ox=ox, oy=oy, deco_pin=False, bokeh=1.0 + 0.6 * sp, dof=0.5 + 0.8 * sp)
        c = compose(t, f, GROUP, 0, False, cam, group_names(t, -10))
        return c, dict(ry=max(-8, min(8, -11 * vx)) + 1.2 * math.sin((t - T["pan"]) * 1.6),
                       rx=max(-6, min(6, 9 * vy)) + 0.6 * math.cos(t * 1.3), leak=0.18,
                       blur=max(0, 1 - (t - T["pan"]) / 0.35) * 18)
    ox = 50 * math.sin((t - T["pan"]) * 1.6)
    c = compose(t, f, GROUP, 0, False, dict(z=z, fx=fx, fy=fy, ox=ox, deco_pin=not VAR.get("pan_style")),
                group_names(t, -10))
    return c, dict(ry=2.5 * math.sin((t - T["pan"]) * 1.6), rx=0.8 * math.cos(t * 1.3), leak=0.18,
                   blur=max(0, 1 - (t - T["pan"]) / 0.35) * 18)


def scene_group(t, f):
    G = T["group"]
    u = e_expo(prog(t, G, G + 0.6))
    cam = dict(z=1.07 - 0.07 * u + 0.015 * prog(t, G, T["rsvp"]), ox=-70 * (1 - u))
    c = compose(t, f, GROUP, G, False, cam, group_names(t, G))
    return c, dict(ry=-5 * (1 - u), rx=0.8 * math.sin(t * 2), leak=0.22)


def scene_rsvp(t, f):
    """Ending 3 motion: (1) INFINITE SIGNATURE flip 3D turun, (2) RSVP slam, (3) nomor masuk bergantian 3D."""
    R0 = T["rsvp"]
    c = layer_xform(bg_frame(f, 0.5), 1.0 + 0.05 * prog(t, R0, DUR), 0.5, 0.5, 0, 0, 0.5, overscan=1.1,
                    fill_edges=True)
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    float_y = 6 * math.sin(t * 2.2)

    # Motion 1: flip 3D dari atas
    p1 = e_out(prog(t, R0, R0 + 0.4))
    if p1 > 0:
        im = card3d(shine(RS_HEAD1, prog(t, R0 + 0.9, R0 + 1.4)), rx=-100 * (1 - p1), persp=2.2)
        paste(card, im, W // 2, 470 - 140 * (1 - p1) + float_y, a=clamp(p1 * 2))

    # Motion 2: RSVP slam (besar -> pas) + getar
    p2 = prog(t, R0 + 0.22, R0 + 0.48)
    if p2 > 0:
        sc = 3.0 - 2.0 * e_in(p2) if p2 < 1 else 1.0 + 0.04 * math.exp(-(t - R0 - 0.48) * 9) * math.cos((t - R0 - 0.48) * 40)
        shake = 14 * math.exp(-(t - R0 - 0.48) * 10) * math.sin((t - R0 - 0.48) * 70) if t > R0 + 0.48 else 0
        im = shine(RS_HEAD2, prog(t, R0 + 1.0, R0 + 1.5))
        paste(card, im, W // 2 + shake, 640 + float_y, sc, a=clamp(p2 * 3))

    # Motion 3: nomor masuk satu per satu dari kiri/kanan dengan putaran 3D
    for i, im in enumerate(RS_NUMS):
        ti = R0 + 0.45 + 0.1 * i
        pi = e_back(prog(t, ti, ti + 0.38), 1.4)
        if pi <= 0:
            continue
        d = -1 if i % 2 == 0 else 1
        im2 = shine(im, prog(t, R0 + 1.15 + 0.06 * i, R0 + 1.55 + 0.06 * i))
        im2 = card3d(im2, ry=d * 75 * (1 - pi), persp=2.0)
        paste(card, im2, W // 2 + d * 650 * (1 - pi), 805 + i * 132 + float_y, a=clamp(prog(t, ti, ti + 0.15)))

    c.alpha_composite(card)
    paste(c, LOGO_SMALL, W // 2, 48 + LOGO_SMALL.height // 2)
    paste(c, DECO, DECO_POS[0], DECO_POS[1], anchor="tl")
    c.alpha_composite(snow_layer(t))
    return c, dict(rx=1.0 * math.sin(t * 1.8), ry=1.5 * math.sin(t * 1.2), leak=0.2)


def render(f):
    t = f / FPS
    if t < T["title"]:
        c, fx = scene_intro_clip(t, f)
    elif t < T["s1"]:
        c, fx = scene_title(t, f)
    elif t < T["s2"]:
        c, fx = scene_single(t, f, "blonde", T["s1"], T["s2"], 1, first=True)
    elif t < T["s3"]:
        c, fx = scene_single(t, f, "dj", T["s2"], T["s3"], -1)
    elif t < T["pan"]:
        c, fx = scene_single(t, f, "raven", T["s3"], T["pan"], 1)
    elif t < T["group"]:
        c, fx = scene_pan(t, f)
    elif t < T["rsvp"]:
        c, fx = scene_group(t, f)
    else:
        c, fx = scene_rsvp(t, f)

    img = c.convert("RGB")
    # punch-zoom di setiap cut
    punch = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.25:
            punch = 0.07 * (1 - e_out((t - ct) / 0.25))
    ry, rx = fx.get("ry", 0.0), fx.get("rx", 0.0)
    over = 1.0 + 0.0125 * abs(ry) + 0.022 * abs(rx) if ("ry" in fx or "rx" in fx) else 1.0
    img = rotate3d(img, ry, rx, over + punch)
    if fx.get("blur", 0) > 0.5:
        img = img.filter(ImageFilter.GaussianBlur(fx["blur"]))
    if T["pan"] - 0.25 <= t < T["pan"]:
        img = img.filter(ImageFilter.GaussianBlur(prog(t, T["pan"] - 0.25, T["pan"]) * 18))
    rgb = np.asarray(img)

    # cahaya: light leak + lens flare saat cut
    fl_amt = 0.0
    for ct in FLYER_CUTS | {T["title"]}:
        if 0 <= t - ct < 0.45:
            fl_amt = 1.0 - (t - ct) / 0.45
    rgb = light_fx(rgb, t, fx.get("leak", 0.0), fl_amt * 0.9, 0.18 if t < T["rsvp"] else 0.45)

    # flash putih
    fla = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.12:
            fla = (0.55 if ct < T["title"] else 0.4) * (1 - (t - ct) / 0.12)
    rgb = flash(rgb, fla)

    # glitch
    rng = random.Random(f)
    g = 0.0
    for ct in (T["s2"], T["s3"]):
        if -0.1 <= t - ct < 0.15:
            g = max(g, 0.7)
    if T["rsvp"] <= t < T["rsvp"] + 0.15:
        g = max(g, 0.8)
    if T["title"] - 0.07 <= t < T["title"] + 0.12:  # glitch masuk dari intro ke judul (seperti referensi)
        g = max(g, 0.9)
    rgb = glitch(rgb, g, rng)

    if t < 0.15:
        rgb = (rgb * (t / 0.15)).astype(np.uint8)
    if t > DUR - 0.4:
        rgb = (rgb * clamp((DUR - t) / 0.4)).astype(np.uint8)
    return np.ascontiguousarray(rgb).tobytes()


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


def build_sfx(path):
    out = np.zeros((int((DUR + 2) * SR), 2))

    def add(sig, at, gain):
        i = int(at * SR)
        if i < 0:
            sig, i = sig[-i:], 0
        j = min(len(out), i + len(sig))
        out[i:j] += sig[:j - i] * gain

    def whoosh_to(t_hit, dur=0.55, gain=0.45, bright=1.0, seed=0):
        add(sfx_whoosh(dur, 0.8, np.random.default_rng(seed), bright), t_hit - 0.8 * dur, gain)

    lm = VAR.get("logo_map") or []
    if lm:
        add(sfx_impact(1.0, 75, 40), lm[1][0], 0.55)            # logo muncul
        add(sfx_chime(), lm[1][0], 0.30)
        whoosh_to(lm[1][0], 0.45, 0.35, seed=10)
        for i, k in enumerate((3, 6)):                         # tiap logo berputar: whoosh tepat di ketukan
            whoosh_to(lm[k][0], 0.7, 0.42, 1.2, seed=11 + i)
            add(sfx_chime(1.2, np.random.default_rng(20 + i)), lm[k + 1][0], 0.16)
    tt = T["title"]
    add(sfx_riser(1.6), tt - 1.6, 0.28)                        # naik ke judul
    add(sfx_impact(1.6, 60, 30), tt, 0.85)                     # DROP judul
    whoosh_to(tt, 0.6, 0.5, seed=30)
    add(sfx_chime(2.2, np.random.default_rng(31)), tt + 0.05, 0.22)
    for i, k in enumerate(("s1", "s2", "s3", "pan", "group", "rsvp")):   # transisi antar adegan
        whoosh_to(T[k], 0.6, 0.48, seed=40 + i)
        add(sfx_impact(0.9, 70, 38, np.random.default_rng(50 + i)), T[k], 0.5)
    if VAR.get("pan_style") == "faces_date_address":            # gerak kamera wajah -> swish halus
        for j, (ta, *_), in enumerate(PAN_KEYS[1:-1]):
            tb = PAN_KEYS[j + 2][0]
            if tb - ta > 0.6 and j % 2 == 0:
                whoosh_to((ta + tb) / 2, 0.7, 0.22, 0.7, seed=60 + j)
    from scipy.io import wavfile
    out = np.tanh(out * 0.9) * 0.9
    wavfile.write(path, SR, (out * 32767).astype(np.int16))


if __name__ == "__main__":
    if len(sys.argv) > 4:  # mode preview
        for ts in sys.argv[4].split(","):
            Image.frombytes("RGB", (W, H), render(int(float(ts) * FPS))).save(f"{OUT}_{ts}.jpg", quality=85)
        sys.exit()

    if VAR.get("sfx"):
        SFX_WAV = OUT + ".sfx.wav"
        build_sfx(SFX_WAV)
        a_in = ["-i", AUDIO, "-i", SFX_WAV]
        a_map = ["-filter_complex",
                 f"[1:a]volume=0.75[m];[2:a]volume=1.35[s];[m][s]amix=inputs=2:duration=first:normalize=0,"
                 f"alimiter=limit=0.95,afade=t=out:st={DUR - 0.8}:d=0.8[a]",
                 "-map", "0:v", "-map", "[a]", "-t", f"{DUR}"]
    else:
        a_in = ["-i", AUDIO]
        a_map = ["-map", "0:v", "-map", "1:a:0", "-t", f"{DUR}", "-af", f"afade=t=out:st={DUR - 0.8}:d=0.8"]
    pool = Pool(4)  # dibuat sebelum ffmpeg agar pipe tidak diwarisi worker
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        *a_in, *a_map,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT,
    ], stdin=subprocess.PIPE)
    print("render...")
    for i, buf in enumerate(pool.imap(render, range(NF), chunksize=4)):
        enc.stdin.write(buf)
        if i % 60 == 0:
            print(f"  {i}/{NF}", flush=True)
    enc.stdin.close()
    enc.wait()
    pool.close()
    if VAR.get("sfx"):
        os.remove(SFX_WAV)
    print("done", OUT)
