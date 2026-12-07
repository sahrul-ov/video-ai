# Video Ai

Struktur folder proyek video AI:

| Folder | Isi |
|---|---|
| `Contoh/` | Video/gambar contoh referensi gaya |
| `Footage/` | Bahan mentah (footage asli) |
| `Hasil/` | Video hasil akhir (render) |
| `Hasil/Versi_Sebelumnya/` | Semua versi render sebelumnya (v01 = paling awal) |
| `Artefak/` | Gambar preview & contact sheet selama proses edit |
| `fonts/` | Font Russo One & Montserrat (lisensi SIL OFL) |

## Proyek: Saturday Night Party

Video: `Hasil/Saturday_Night_Party.mp4` (1080x1920, 33 detik, musik dari `Footage/Saturday/musik_baru_7-40.wav` = lagu baru detik 7-40).
Bahan khusus ada di `Footage/Saturday/`.

```
VARIANT=saturday python3 render.py Footage Footage/Saturday/musik_baru_7-40.wav Hasil/Saturday_Night_Party.mp4
```

## Proyek: Ladies Night Party

Video final: `Hasil/Ladies_Night_Party.mp4` (1080x1920, 21 detik).

Render ulang (butuh python3, numpy, pillow, ffmpeg):

```
python3 render.py Footage "Contoh/Video contoh.mov" Hasil/Ladies_Night_Party.mp4
```

Preview still di detik tertentu:

```
python3 render.py Footage "Contoh/Video contoh.mov" /tmp/preview 6.5,9.5,19.3
```

## Friday Night Party - Baby Chia (Story IG 9:16)

Video: `BabyCia/Hasil/Friday_Night_Party_Baby_Chia.mp4` (1080x1920, 42 detik, 30 fps).
Aset dari folder Drive "Video baby cia" ada di `BabyCia/Footage` dan contoh di `BabyCia/Contoh`.

```
python3 BabyCia/render_babycia.py BabyCia/Hasil/Friday_Night_Party_Baby_Chia.mp4
# preview gambar diam:  python3 BabyCia/render_babycia.py /tmp/pv 5.8,9,20
```

Susunan (mengikuti video contoh, semua cut di ketukan lagu 129 BPM; lagu dipakai dari detik 16,16):
- 0–5,6: footage party (3 potongan) + animasi nama "Baby Chia" (Font name depan), filter merah-emas + salju
- 5,6: drop lagu: judul FRIDAY Night Party raksasa melintas kiri->kanan, latar bokeh, lalu mendarat
- 7,4: flyer tersusun berlapis 3D (hiasan, judul, Baby Chia, kalender, papan Resident DJ, kado & info, nama)
- 12,9: zoom halus wajah -> tanggal -> Resident DJ -> alamat (ditahan lalu digeser pelan) -> lepas
- 19,4–34,2: video dialog di dalam frame flyer (layar biru di-key) + nama animasi; suara Baby Chia, musik diturunkan
- 34,2: footage party di dalam frame
- 37,9: RSVP chrome 3D
- efek suara transisi (whoosh, impact, riser, chime) disintesis di skrip
