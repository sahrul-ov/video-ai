"""Render promo 'Ladies Night Party' dengan gaya motion graphic seperti Contoh/Video contoh.mov.

Pemakaian:  python3 render.py <folder_footage> <audio_referensi> <output.mp4>
Bagian awal (0-5 dtk) memakai <folder_footage>/intro_klub.mov.
"""
import math
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageEnhance

FOOT, AUDIO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS = 1080, 1920, 30
DUR = 21.25
NF = int(DUR * FPS)
random.seed(7)


# ---------------------------------------------------------------- helpers
def load(name):
    return Image.open(f"{FOOT}/{name}").convert("RGBA")


def trim(im):
    a = im.getchannel("A").point(lambda p: 255 if p > 12 else 0)
    return im.crop(a.getbbox())


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, t0, t1):
    return clamp((t - t0) / (t1 - t0)) if t1 > t0 else 1.0


def e_out(x):  # easeOutCubic
    return 1 - (1 - x) ** 3


def e_expo(x):
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def e_back(x, s=1.7):
    x -= 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def e_inout(x):
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def scaled(im, s):
    w, h = max(1, int(im.width * s)), max(1, int(im.height * s))
    return im.resize((w, h), Image.LANCZOS if s < 1 else Image.BILINEAR)


def with_alpha(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda p: int(p * a)))
    return im


def paste(canvas, im, cx, cy, s=1.0, a=1.0, anchor="c"):
    """Tempel RGBA `im` dengan skala s; anchor c=tengah, b=tengah-bawah, tl=kiri-atas."""
    if a <= 0.003 or s <= 0.01:
        return
    im = scaled(im, s) if abs(s - 1) > 1e-3 else im
    im = with_alpha(im, a)
    if anchor == "c":
        x, y = cx - im.width // 2, cy - im.height // 2
    elif anchor == "b":
        x, y = cx - im.width // 2, cy - im.height
    else:
        x, y = cx, cy
    canvas.alpha_composite(im, (int(x), int(y))) if 0 <= x and 0 <= y and x + im.width <= canvas.width and y + im.height <= canvas.height else canvas.paste(Image.alpha_composite(canvas.crop((int(x), int(y), int(x) + im.width, int(y) + im.height)), im), (int(x), int(y)))


def camera(img, zoom=1.0, cx=0.5, cy=0.5, rot=0.0):
    """Zoom/pan seluruh frame (cx,cy = titik pusat relatif)."""
    if abs(zoom - 1) < 1e-3 and abs(rot) < 1e-3 and cx == 0.5 and cy == 0.5:
        return img
    if abs(rot) > 1e-3:
        img = img.rotate(rot, resample=Image.BILINEAR, center=(W * cx, H * cy))
    cw, ch = W / zoom, H / zoom
    x0 = clamp(W * cx - cw / 2, 0, W - cw)
    y0 = clamp(H * cy - ch / 2, 0, H - ch)
    return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def glow(im, color=(255, 40, 60), radius=22, strength=1.6):
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(radius))
    a = a.point(lambda p: min(255, int(p * strength)))
    g = Image.new("RGBA", im.size, color + (0,))
    g.putalpha(a)
    pad = radius * 2
    out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    gb = Image.new("RGBA", out.size, color + (0,))
    a2 = Image.new("L", out.size, 0)
    a2.paste(im.getchannel("A"), (pad, pad))
    a2 = a2.filter(ImageFilter.GaussianBlur(radius)).point(lambda p: min(255, int(p * strength)))
    gb.putalpha(a2)
    out.alpha_composite(gb)
    out.alpha_composite(im, (pad, pad))
    return out


def glitch(rgb, amt, rng):
    """RGB split + geser irisan horizontal. rgb: np.uint8 HxWx3."""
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


def flash(rgb, a, color=(255, 255, 255)):
    if a <= 0:
        return rgb
    c = np.array(color, dtype=np.float32)
    return (rgb.astype(np.float32) * (1 - a) + c * a).astype(np.uint8)


def vignette_mask():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W * 0.75)) ** 2 + ((y - H / 2) / (H * 0.7)) ** 2)
    return np.clip(1.15 - d * 0.75, 0.35, 1.0)[..., None]


VIG = vignette_mask()


def grade_photo(im, w=W, h=H):
    """Foto talent -> grade merah/magenta khas klub + vignette (seperti klip intro referensi)."""
    im = im.convert("RGB")
    im = ImageEnhance.Contrast(im).enhance(1.15)
    arr = np.asarray(im).astype(np.float32) / 255
    tint = np.array([1.0, 0.45, 0.6], dtype=np.float32)
    lum = arr.mean(axis=2, keepdims=True)
    arr = arr * 0.62 + (lum * tint) * 0.55 + np.array([0.10, 0.0, 0.05]) * (1 - lum)
    return Image.fromarray(np.clip(arr * 255, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- assets
print("load assets...")
L_TITLE4K = load("Tema Natal - 7.PNG")
L_LOGO4K = load("Tema Natal - 8.PNG")
L_DATE4K = load("Tema Natal - 9.PNG")
L_INFO4K = load("Tema Natal - 10.PNG")
L_DECO4K = load("Tema Natal - 11.PNG")

# posisi asli layer (kanvas 2160x3840) -> 1080x1920
def layer_piece(im4k):
    a = im4k.getchannel("A").point(lambda p: 255 if p > 12 else 0)
    bb = a.getbbox()
    piece = im4k.crop(bb)
    return piece, (bb[0] / 2, bb[1] / 2)


TITLE_BIG, TITLE_POS = layer_piece(L_TITLE4K)     # resolusi 4K, dipakai saat pan besar
TITLE = scaled(TITLE_BIG, 0.5)
LOGO_BIG, _ = layer_piece(L_LOGO4K)
LOGO = scaled(LOGO_BIG, 0.5)
DATE, DATE_POS = layer_piece(L_DATE4K)
DATE = scaled(DATE, 0.5)
INFO, INFO_POS = layer_piece(L_INFO4K)
INFO = scaled(INFO, 0.5)
DECO, DECO_POS = layer_piece(L_DECO4K)
DECO = scaled(DECO, 0.5)

LOGO_SMALL = scaled(LOGO, 0.32)
TITLE_Y = 150  # judul sedikit dinaikkan
TITLE_CX = W // 2

T_BLONDE = trim(load("B967BCCD.PNG"))
T_DJ = trim(load("8D1E4B04.PNG"))
T_RAVEN = trim(load("488090C7.PNG"))


def fit_h(im, h):
    return scaled(im, h / im.height)


TAL = {
    "blonde": glow(fit_h(T_BLONDE, 1360), (255, 60, 70), 26, 1.5),
    "dj": glow(fit_h(T_DJ, 1300), (255, 60, 70), 26, 1.3),
    "raven": glow(fit_h(T_RAVEN, 1360), (255, 60, 70), 26, 1.5),
}
GRP = {
    "raven": glow(fit_h(T_RAVEN, 1180), (255, 60, 70), 20, 1.4),
    "blonde": glow(fit_h(T_BLONDE, 1180), (255, 60, 70), 20, 1.4),
    "dj": glow(fit_h(T_DJ, 1060), (255, 60, 70), 20, 1.3),
}

PHOTOS = {
    "raven": grade_photo(Image.open(f"{FOOT}/50f2113e.JPG")),
    "blonde": grade_photo(Image.open(f"{FOOT}/d6308336.JPG")),
    "dj": grade_photo(Image.open(f"{FOOT}/IMG_3159.JPG")),
}

# RSVP: screenshot latar hitam -> luma key
rs = Image.open(f"{FOOT}/Tangkapan Layar.png").convert("RGB")
arr = np.asarray(rs).astype(np.float32)
alpha = np.clip((arr.max(axis=2) - 8) * 20, 0, 255).astype(np.uint8)
RSVP = Image.fromarray(np.dstack([arr.astype(np.uint8), alpha]), "RGBA")
RSVP = trim(RSVP)
RSVP = glow(scaled(RSVP, 960 / RSVP.width), (230, 20, 40), 18, 1.2)

# Background loop (ping-pong)
print("decode background...")
raw = subprocess.run(
    ["ffmpeg", "-v", "error", "-i", f"{FOOT}/Tema Natal.MP4", "-vf", f"scale={W}:{H}:flags=bicubic",
     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
BG = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
BG_SEQ = list(range(len(BG))) + list(range(len(BG) - 2, 0, -1))


print("decode intro...")
raw = subprocess.run(
    ["ffmpeg", "-v", "error", "-i", f"{FOOT}/intro_klub.mov", "-t", "5.0", "-vf", f"fps={FPS},scale={W}:{H}",
     "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
INTRO = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


def scene_intro_clip(t, f):
    """0 - 5.0: klip klub + logo kecil pop-in (1.03 - 3.37) seperti referensi."""
    c = Image.fromarray(INTRO[min(f, len(INTRO) - 1)]).convert("RGBA")
    if 1.03 <= t < 3.37:
        p = e_back(prog(t, 1.03, 1.3), 1.8)
        a = prog(t, 1.03, 1.15) * (1 - prog(t, 3.2, 3.37))
        paste(c, scaled(LOGO, 0.55), W // 2, int(H * 0.47), 0.6 + 0.4 * p, a=a)
    return c, dict(zoom=1.0)


def bg_frame(f, dark=0.0):
    rgb = BG[BG_SEQ[f % len(BG_SEQ)]].astype(np.float32) * VIG
    if dark:
        rgb *= 1 - dark
    return Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")


# ---------------------------------------------------------------- scenes
# Waktu potong mengikuti musik / cut di video referensi
CUTS = [0.33, 0.83, 1.03, 1.83, 2.83, 3.37, 5.0, 6.5, 8.23, 11.5, 14.4, 18.4, 19.6]


def scene_logo_intro(t, f):
    """0 - 0.97: logo raksasa zoom-out dari blur."""
    c = bg_frame(f, dark=0.55)
    p = e_expo(prog(t, 0.0, 0.95))
    s = 3.2 - 2.2 * p
    logo = LOGO_BIG if s > 0.6 else LOGO
    base = 0.5 if logo is LOGO_BIG else 1.0
    lg = logo
    if p < 0.6:
        lg = logo.filter(ImageFilter.GaussianBlur((0.6 - p) * 25))
    paste(c, lg, W // 2, H // 2 - 40, s * base, a=clamp(t / 0.25))
    return c, dict(zoom=1.0 + 0.04 * (1 - p))


def scene_photo(t, f, key, t0, t1, crop, logo=True):
    """Close-up foto talent dengan push-in (klip intro referensi)."""
    ph = PHOTOS[key]
    p = prog(t, t0, t1)
    # crop = (cx, cy, zoomStart, zoomEnd) relatif foto
    cx, cy, z0, z1 = crop
    z = z0 + (z1 - z0) * e_out(p)
    pw, phh = ph.size
    ar = W / H
    cw = pw / z
    ch = cw / ar
    if ch > phh / z * 1.0:
        ch = phh / z
        cw = ch * ar
    x0 = clamp(pw * cx - cw / 2, 0, pw - cw)
    y0 = clamp(phh * cy - ch / 2, 0, phh - ch)
    img = ph.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch)).convert("RGBA")
    arr = (np.asarray(img).astype(np.float32))
    arr[..., :3] *= VIG
    img = Image.fromarray(arr.astype(np.uint8), "RGBA")
    if logo:
        paste(img, scaled(LOGO, 0.55), W // 2, int(H * 0.80), 1.0, a=0.95)
    return img, dict(zoom=1.0)


def scene_cutout(t, f, key, t0, t1):
    """Cutout talent besar di atas background, zoom keras (beat)."""
    c = bg_frame(f, dark=0.25)
    p = e_expo(prog(t, t0, t0 + 0.4))
    tal = TAL[key]
    s = 2.0 - 0.35 * p + 0.08 * prog(t, t0, t1)
    paste(c, tal, W // 2, 230 + int(tal.height * s), s, anchor="b")
    paste(c, scaled(LOGO, 0.55), W // 2, int(H * 0.12), 1.0, a=0.9)
    return c, dict(zoom=1.0)


def scene_title(t, f):
    """5.0 - 6.5: judul raksasa dipan kiri->kanan, lalu mengecil ke posisi flyer."""
    c = bg_frame(f, dark=0.15)
    if t < 6.05:
        p = e_inout(prog(t, 5.0, 6.05))
        s = 1.25  # skala relatif TITLE_BIG (4K) -> lebar ~1920
        tw = TITLE_BIG.width * s
        x_center = (tw / 2 - 40) - (tw - W + 80) * p
        y = H // 2 - 80
        paste(c, TITLE_BIG, int(x_center), y, s)
    else:
        p = e_back(prog(t, 6.05, 6.5), 1.2)
        s0, s1 = 1.25 * 2, 1.0
        s = s0 + (s1 - s0) * p
        y0, y1 = H // 2 - 80, TITLE_Y + TITLE.height // 2
        x0, x1 = W / 2 - (TITLE_BIG.width * 1.25 / 2 - W / 2 - 40), TITLE_CX
        paste(c, TITLE, int(x0 + (x1 - x0) * p), int(y0 + (y1 - y0) * p), s)
    return c, dict(zoom=1.0 + 0.05 * prog(t, 5.0, 6.5))


def flyer(c, t, f, t0, talents, intro=False, talent_in=0.0):
    """Susun flyer: talent, judul, dekorasi, info, tanggal, logo kecil.
    intro=True -> semua elemen animasi masuk; talents: list (img, cx, bottom, delay)."""
    # talent
    for img, cx, bottom, dl in talents:
        p = e_back(prog(t, t0 + dl, t0 + dl + 0.45), 1.3)
        a = prog(t, t0 + dl, t0 + dl + 0.2)
        breathe = 1.0 + 0.012 * math.sin((t - t0) * 2.4)
        paste(c, img, cx, bottom + int((1 - p) * 260), (0.86 + 0.14 * p) * breathe, a=a, anchor="b")
    # judul (shimmer kecil)
    ts = 1.0 + 0.015 * math.sin(t * 3.1)
    paste(c, TITLE, TITLE_CX, TITLE_Y + TITLE.height // 2, ts)
    # dekor bawah
    pd = e_out(prog(t, t0 + 0.05, t0 + 0.5)) if intro else 1
    paste(c, DECO, int(DECO_POS[0]), int(DECO_POS[1] + (1 - pd) * 300), anchor="tl", a=pd)
    # info bar
    pi = e_back(prog(t, t0 + 0.2, t0 + 0.65), 1.1) if intro else 1
    paste(c, INFO, int(INFO_POS[0]), int(INFO_POS[1] + (1 - pi) * 420), anchor="tl", a=clamp(pi * 2))
    # tanggal (slide dari kiri + pulse)
    pdt = e_back(prog(t, t0 + 0.35, t0 + 0.8), 1.6) if intro else 1
    pulse = 1.0 + 0.03 * max(0, math.sin((t - t0) * 6.0)) ** 8
    dx = int(DATE_POS[0] - (1 - pdt) * 500)
    paste(c, DATE, dx + DATE.width // 2, int(DATE_POS[1]) + DATE.height // 2, pulse, a=clamp(pdt * 2))
    # logo kecil atas
    pl = e_out(prog(t, t0 + 0.1, t0 + 0.5)) if intro else 1
    paste(c, LOGO_SMALL, W // 2, 48 + LOGO_SMALL.height // 2 - int((1 - pl) * 80), a=pl)


def scene_single(t, f, key, t0, t1, first=False):
    c = bg_frame(f, dark=0.1)
    tal = TAL[key]
    cx = W // 2 + (0 if key != "dj" else 0)
    flyer(c, t, f, t0, [(tal, cx, 1745, 0.0)], intro=first)
    p = prog(t, t0, t1)
    return c, dict(zoom=1.0 + 0.045 * p, cy=0.5)


def group_canvas(t, f, t0, intro):
    c = bg_frame(f, dark=0.1)
    flyer(c, t, f, t0, [
        (GRP["raven"], 290, 1660, 0.0),
        (GRP["blonde"], 800, 1660, 0.08),
        (GRP["dj"], 545, 1760, 0.16),
    ], intro=intro)
    return c


# zoom-pan detail (14.4 - 18.4) di atas flyer grup
PAN_KEYS = [  # (waktu, zoom, cx, cy)
    (14.40, 2.30, 0.30, 0.30),
    (15.40, 2.10, 0.70, 0.45),
    (16.40, 2.00, 0.25, 0.62),
    (17.40, 1.70, 0.50, 0.88),
    (18.40, 1.00, 0.50, 0.50),
]


def pan_at(t):
    for (ta, za, xa, ya), (tb, zb, xb, yb) in zip(PAN_KEYS, PAN_KEYS[1:]):
        if ta <= t <= tb:
            p = e_inout(prog(t, ta, tb))
            return za + (zb - za) * p, xa + (xb - xa) * p, ya + (yb - ya) * p
    return PAN_KEYS[-1][1:]


def scene_pan(t, f):
    c = group_canvas(t, f, 0, intro=False)
    z, cx, cy = pan_at(t)
    return c, dict(zoom=z, cx=cx, cy=cy, blur=max(0, 1 - (t - 14.4) / 0.35) * 18)


def scene_group(t, f):
    c = group_canvas(t, f, 18.4, intro=False)
    return c, dict(zoom=1.0 + 0.03 * prog(t, 18.4, 19.6))


def scene_rsvp(t, f):
    c = bg_frame(f, dark=0.5)
    p = e_out(prog(t, 19.6, 20.0))
    paste(c, RSVP, W // 2, H // 2 - 40, 0.9 + 0.1 * p + 0.02 * prog(t, 20.0, DUR), a=clamp(p * 1.5))
    paste(c, LOGO_SMALL, W // 2, 48 + LOGO_SMALL.height // 2)
    paste(c, DECO, int(DECO_POS[0]), int(DECO_POS[1]), anchor="tl")
    return c, dict(zoom=1.0)


def render(f):
    t = f / FPS
    if t < 5.0:
        c, cam = scene_intro_clip(t, f)
    elif t < 6.5:
        c, cam = scene_title(t, f)
    elif t < 8.23:
        c, cam = scene_single(t, f, "blonde", 6.5, 8.23, first=True)
    elif t < 11.5:
        c, cam = scene_single(t, f, "dj", 8.23, 11.5)
    elif t < 14.4:
        c, cam = scene_single(t, f, "raven", 11.5, 14.4)
    elif t < 18.4:
        c, cam = scene_pan(t, f)
    elif t < 19.6:
        c, cam = scene_group(t, f)
    else:
        c, cam = scene_rsvp(t, f)

    # punch-zoom di setiap cut (beat)
    punch = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.25:
            punch = 0.07 * (1 - e_out((t - ct) / 0.25))
    img = c.convert("RGB")
    blur = cam.pop("blur", 0)
    img = camera(img, cam.get("zoom", 1.0) + punch, cam.get("cx", 0.5), cam.get("cy", 0.5))
    if blur > 0.5:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    # blur transisi menjelang 14.4 (seperti referensi)
    if 14.15 <= t < 14.4:
        img = img.filter(ImageFilter.GaussianBlur(prog(t, 14.15, 14.4) * 18))
    rgb = np.asarray(img)

    # flash putih di cut
    fl = 0.0
    for ct in CUTS:
        if 0 <= t - ct < 0.12:
            fl = 0.55 * (1 - (t - ct) / 0.12)
    if t < 0.12:
        fl = 0
    rgb = flash(rgb, fl)

    # glitch: transisi antar talent, & masuknya RSVP
    rng = random.Random(f)
    g = 0.0
    for ct in (8.23, 11.5):
        if -0.1 <= t - ct < 0.15:
            g = max(g, 0.7)
    if 19.6 <= t < 20.4:
        g = max(g, 1.0 - prog(t, 19.6, 20.4))
    if t >= 20.4 and rng.random() < 0.06:
        g = 0.35
    rgb = glitch(rgb, g, rng)

    # fade in/out
    if t < 0.15:
        rgb = (rgb * (t / 0.15)).astype(np.uint8)
    if t > DUR - 0.4:
        rgb = (rgb * clamp((DUR - t) / 0.4)).astype(np.uint8)
    return rgb


if len(sys.argv) > 4:  # mode preview: simpan still di detik tertentu
    for ts in sys.argv[4].split(","):
        Image.fromarray(render(int(float(ts) * FPS))).save(f"{OUT}_{ts}.jpg", quality=85)
    sys.exit()

print("render...")
enc = subprocess.Popen([
    "ffmpeg", "-v", "error", "-y",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-i", AUDIO,
    "-map", "0:v", "-map", "1:a", "-t", f"{DUR}",
    "-af", f"afade=t=out:st={DUR - 0.8}:d=0.8",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT,
], stdin=subprocess.PIPE)
for f in range(NF):
    enc.stdin.write(render(f).tobytes())
    if f % 60 == 0:
        print(f"  {f}/{NF}", flush=True)
enc.stdin.close()
enc.wait()
print("done", OUT)
