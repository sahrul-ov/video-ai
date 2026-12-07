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

Video: `BabyCia/Hasil/Friday_Night_Party_Baby_Chia.mp4` (1080x1920, 55,5 detik, 30 fps).
Aset dari folder Drive "Video baby cia" ada di `BabyCia/Footage` dan contoh di `BabyCia/Contoh`.

```
python3 BabyCia/render_babycia.py BabyCia/Hasil/Friday_Night_Party_Baby_Chia.mp4
# preview gambar diam:  python3 BabyCia/render_babycia.py /tmp/pv 9.5,20,35
```

Lagu: file asli detik 12,44-47,55, lalu bagian drop kedua (40,17-47,55) diulang 16 ketukan, lalu 47,55-selesai.
Susunan (mengikuti video contoh, semua cut di ketukan lagu 129 BPM):
- 0-9,3: footage party (5 potongan) + animasi nama "Baby Chia", filter merah-emas + salju
- 9,3: drop lagu: judul FRIDAY Night Party raksasa melintas kiri->kanan, latar bokeh, lalu mendarat
- 13,0: flyer tersusun berlapis 3D; 14,8-18,5 flyer penuh dengan kamera mengorbit (parallax 3D)
- 18,5-31,4: zoom halus + parallax 3D: wajah -> tanggal -> Resident DJ -> alamat (ditahan lalu digeser pelan)
- 31,4-46,2: video dialog di dalam frame flyer (layar biru di-key) + nama animasi; suara Baby Chia, musik diturunkan
- 46,2: footage party di dalam frame (2 potongan)
- 49,9: ending seperti video contoh ending (flyer `11_1FGIZ.MP4`: elemen diam, latar zoom pelan, hiasan berayun);
  52,2: nomor reservasi ditampilkan besar di baris bawah flyer
- efek suara transisi (whoosh, impact, riser, chime) disintesis di skrip
