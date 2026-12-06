"""Render promo 'Ladies Night Party' dengan gaya motion graphic seperti Contoh/Video contoh.mov.

Pemakaian:  python3 render.py <folder_footage> <audio_referensi> <output.mp4> [detik,detik,...]
  - Bagian awal (0-5 dtk) memakai <folder_footage>/intro_klub.mov.
  - Argumen ke-4 (opsional) = mode preview: simpan still JPG di detik tersebut.

Susunan layer flyer (belakang -> depan), masing-masing punya kedalaman untuk kamera 3D:
  background video  ->  talent  ->  judul/info/tanggal/logo  ->  kado & salju (Tema Natal - 11)  ->  partikel salju
"""
import math
import random
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FOOT, AUDIO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS = 1080, 1920, 30
DUR = 21.25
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


# ================================================================ assets
print("load assets...")


def layer_piece(name):
    im = load(name)
    a = im.getchannel("A").point(lambda p: 255 if p > 12 else 0)
    bb = a.getbbox()
    return im.crop(bb), (bb[0] / 2, bb[1] / 2)


TITLE_BIG, _ = layer_piece("Tema Natal - 7.PNG")
TITLE = scaled(TITLE_BIG, 0.5 * 1.3)   # judul flyer diperbesar
LOGO_BIG, _ = layer_piece("Tema Natal - 8.PNG")
LOGO = scaled(LOGO_BIG, 0.5)
DATE, DATE_POS = layer_piece("Tema Natal - 9.PNG")
DATE = scaled(DATE, 0.5)
INFO, INFO_POS = layer_piece("Tema Natal - 10.PNG")
INFO = scaled(INFO, 0.5)
DECO, DECO_POS = layer_piece("Tema Natal - 11.PNG")   # kado + gumpalan salju = layer paling depan
DECO = scaled(DECO, 0.5 * 1.15)
DECO_POS = ((W - DECO.width) / 2, H - DECO.height + 20)
LOGO_SMALL = scaled(LOGO, 0.32)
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
    (rim(fit_h(T_DJ, 1260)), 540, 760, 0.16),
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
RSVP = trim(Image.fromarray(np.dstack([arr.astype(np.uint8), alpha]), "RGBA"))
RSVP = scaled(RSVP, 960 / RSVP.width)
_ra = RSVP.getchannel("A").filter(ImageFilter.GaussianBlur(16)).point(lambda p: min(255, int(p * 1.2)))
RSVP_GLOW = Image.new("RGBA", RSVP.size, (230, 20, 40, 0))
RSVP_GLOW.putalpha(_ra)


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
BG = decode(f"{FOOT}/Tema Natal.MP4")
BG_SEQ = list(range(len(BG))) + list(range(len(BG) - 2, 0, -1))   # loop ping-pong
INTRO = decode(f"{FOOT}/intro_klub.mov", ("-t", "5.0"))


def bg_frame(f, dark=0.0):
    rgb = BG[BG_SEQ[f % len(BG_SEQ)]].astype(np.float32) * VIG * (1 - dark)
    return Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")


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

    # 2) judul + logo kecil (di BELAKANG orang)
    tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ts = 1.0 + 0.01 * math.sin(t * 3.1)
    paste(tl, shine(TITLE, prog(t, t0 + 0.25, t0 + 1.0)), W // 2, TITLE_Y + TITLE.height // 2, ts)
    pl = e_out(prog(t, t0 + 0.1, t0 + 0.5)) if intro else 1
    paste(tl, LOGO_SMALL, W // 2, 40 + LOGO_SMALL.height // 2 - (1 - pl) * 80, a=pl)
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
    paste(dk, DECO, DECO_POS[0], DECO_POS[1] + (1 - pd) * 320, a=pd, anchor="tl")
    out.alpha_composite(layer_xform(dk, z, fx, fy, ox, oy, 1.12, fill_edges=True))  # selalu menempel di bawah

    # 6) partikel salju
    out.alpha_composite(layer_xform(snow_layer(t, ox), z, fx, fy, ox, oy, 1.3))
    return out


# ================================================================ scene
CUTS = [0.33, 0.83, 1.03, 1.83, 2.83, 3.37, 5.0, 6.5, 8.23, 11.5, 14.4, 18.4, 19.6]
FLYER_CUTS = {6.5, 8.23, 11.5, 18.4, 19.6}


def scene_intro_clip(t, f):
    c = Image.fromarray(INTRO[min(f, len(INTRO) - 1)]).convert("RGBA")
    if 1.03 <= t < 3.37:
        p = e_back(prog(t, 1.03, 1.3), 1.8)
        a = prog(t, 1.03, 1.15) * (1 - prog(t, 3.2, 3.37))
        paste(c, scaled(LOGO, 0.55), W // 2, int(H * 0.47), 0.6 + 0.4 * p, a=a)
    return c, {}


def scene_title(t, f):
    """Seperti referensi: background ikut zoom & bergeser kiri->kanan BERSAMA judul (sinkron, parallax),
    lalu kamera zoom-out ke posisi flyer."""
    if t < 6.05:
        p = 0.7 * prog(t, 5.0, 6.05) + 0.3 * e_inout(prog(t, 5.0, 6.05))   # gerak kamera yang sama utk semua layer
        bz, bfx = 1.55, 0.33 + 0.34 * p
        s = 1.25
        tw = TITLE_BIG.width * s
        travel = tw - W + 80
        c = layer_xform(bg_frame(f, 0.15), bz, bfx, 0.32, 0, 0, 1.0, fill_edges=True)  # kiri-atas -> kanan-atas
        paste(c, TITLE_BIG, (tw / 2 - 40) - travel * p, H // 2 - 80, s)
        c.alpha_composite(snow_layer(t, travel * p))
        ry = 10 - 16 * p
    else:
        p = e_back(prog(t, 6.05, 6.5), 1.2)
        q = e_out(prog(t, 6.05, 6.5))
        bz, bfx = 1.55 + (1.04 - 1.55) * q, 0.67 + (0.5 - 0.67) * q
        c = layer_xform(bg_frame(f, 0.15), bz, bfx, 0.32 + 0.18 * q, 0, 0, 1.0, fill_edges=True)
        s0 = TITLE_BIG.width * 1.25 / TITLE.width
        s = s0 + (1.0 - s0) * p
        x0 = W / 2 - (TITLE_BIG.width * 1.25 / 2 - W / 2 - 40)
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


def scene_single(t, f, key, t0, t1, d, first=False):
    cam = flyer_cam(t, t0, t1, d)
    def names(fr):
        p = e_back(prog(t, t0 + 0.45, t0 + 0.95), 1.8)
        a = prog(t, t0 + 0.45, t0 + 0.6)
        im = shine(NAME_SINGLE[key], prog(t, t0 + 0.95, t0 + 1.6))
        paste(fr, im, W // 2, NAME_Y + 6 * math.sin((t - t0) * 2.5), (0.4 + 0.6 * p), a=a)
    c = compose(t, f, [SINGLE[key] + (0.0,)], t0, first, cam, names)
    return c, dict(ry=cam["ry"], rx=cam["rx"], persp_over=1.1, leak=0.22)


PAN_KEYS = [  # (waktu, zoom, fx, fy)
    (14.40, 2.30, 0.30, 0.32),
    (15.40, 2.10, 0.72, 0.45),
    (16.40, 2.00, 0.24, 0.60),
    (17.40, 1.40, 0.50, 0.72),
    (18.40, 1.00, 0.50, 0.50),
]


def pan_at(t):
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
    ox = 50 * math.sin((t - 14.4) * 1.6)
    c = compose(t, f, GROUP, 0, False, dict(z=z, fx=fx, fy=fy, ox=ox), group_names(t, -10))
    return c, dict(ry=2.5 * math.sin((t - 14.4) * 1.6), rx=0.8 * math.cos(t * 1.3), leak=0.18,
                   blur=max(0, 1 - (t - 14.4) / 0.35) * 18)


def scene_group(t, f):
    u = e_expo(prog(t, 18.4, 19.0))
    cam = dict(z=1.07 - 0.07 * u + 0.015 * prog(t, 18.4, 19.6), ox=-70 * (1 - u))
    c = compose(t, f, GROUP, 18.4, False, cam, group_names(t, 18.4))
    return c, dict(ry=-5 * (1 - u), rx=0.8 * math.sin(t * 2), leak=0.22)


def scene_rsvp(t, f):
    p = e_expo(prog(t, 19.6, 20.3))
    c = layer_xform(bg_frame(f, 0.5), 1.0 + 0.05 * prog(t, 19.6, DUR), 0.5, 0.5, 0, 0, 0.5, overscan=1.1,
                    fill_edges=True)
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s = 0.85 + 0.15 * p + 0.02 * prog(t, 20.3, DUR)
    paste(card, RSVP_GLOW, W // 2, H // 2 - 40, s, a=clamp(p * 1.5) * (0.75 + 0.25 * math.sin(t * 5)))
    paste(card, shine(RSVP, prog(t, 20.2, 21.0)), W // 2, H // 2 - 40, s, a=clamp(p * 1.5))
    card = rotate3d(card, ry=28 * (1 - p), rx=-6 * (1 - p))
    c.alpha_composite(card)
    paste(c, LOGO_SMALL, W // 2, 48 + LOGO_SMALL.height // 2)
    paste(c, DECO, DECO_POS[0], DECO_POS[1], anchor="tl")
    c.alpha_composite(snow_layer(t))
    return c, dict(rx=1.2 * math.sin(t * 1.8), ry=1.5 * math.sin(t * 1.2), persp_over=1.06, leak=0.2)


def render(f):
    t = f / FPS
    if t < 5.0:
        c, fx = scene_intro_clip(t, f)
    elif t < 6.5:
        c, fx = scene_title(t, f)
    elif t < 8.23:
        c, fx = scene_single(t, f, "blonde", 6.5, 8.23, 1, first=True)
    elif t < 11.5:
        c, fx = scene_single(t, f, "dj", 8.23, 11.5, -1)
    elif t < 14.4:
        c, fx = scene_single(t, f, "raven", 11.5, 14.4, 1)
    elif t < 18.4:
        c, fx = scene_pan(t, f)
    elif t < 19.6:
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
    if 14.15 <= t < 14.4:
        img = img.filter(ImageFilter.GaussianBlur(prog(t, 14.15, 14.4) * 18))
    rgb = np.asarray(img)

    # cahaya: light leak + lens flare saat cut
    fl_amt = 0.0
    for ct in FLYER_CUTS | {5.0}:
        if 0 <= t - ct < 0.45:
            fl_amt = 1.0 - (t - ct) / 0.45
    rgb = light_fx(rgb, t, fx.get("leak", 0.0), fl_amt * 0.9, 0.18 if t < 19.6 else 0.45)

    # flash putih
    fla = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.12:
            fla = (0.55 if ct < 5 else 0.4) * (1 - (t - ct) / 0.12)
    rgb = flash(rgb, fla)

    # glitch
    rng = random.Random(f)
    g = 0.0
    for ct in (8.23, 11.5):
        if -0.1 <= t - ct < 0.15:
            g = max(g, 0.7)
    if 19.6 <= t < 20.4:
        g = max(g, 1.0 - prog(t, 19.6, 20.4))
    if 4.93 <= t < 5.12:  # glitch masuk dari intro ke judul (seperti referensi)
        g = max(g, 0.9)
    if t >= 20.4 and rng.random() < 0.06:
        g = 0.35
    rgb = glitch(rgb, g, rng)

    if t < 0.15:
        rgb = (rgb * (t / 0.15)).astype(np.uint8)
    if t > DUR - 0.4:
        rgb = (rgb * clamp((DUR - t) / 0.4)).astype(np.uint8)
    return np.ascontiguousarray(rgb).tobytes()


if __name__ == "__main__":
    if len(sys.argv) > 4:  # mode preview
        for ts in sys.argv[4].split(","):
            Image.frombytes("RGB", (W, H), render(int(float(ts) * FPS))).save(f"{OUT}_{ts}.jpg", quality=85)
        sys.exit()

    pool = Pool(4)  # dibuat sebelum ffmpeg agar pipe tidak diwarisi worker
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", AUDIO, "-map", "0:v", "-map", "1:a", "-t", f"{DUR}",
        "-af", f"afade=t=out:st={DUR - 0.8}:d=0.8",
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
    print("done", OUT)
