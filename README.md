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
