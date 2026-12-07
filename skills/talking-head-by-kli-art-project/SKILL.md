---
name: "talking-head-by-kli-art-project"
description: "Edit video talking-head vertikal jadi video pengumuman gaya Omah Vapor (header PENGUMUMAN, PiP wajah, caption kata-per-kata, ikon animasi, disclaimer 21+). Pakai saat user minta edit video 'kaya gini'/gaya pengumuman OV."
---

# Talking Head by KLI ART PROJECT

Mengubah rekaman mentah talking-head (HP, vertikal) menjadi video pengumuman bermerek seperti referensi `PENGUMUMAN-OV-POINT-v6.mp4`.

## Input yang dibutuhkan
1. Video mentah talking-head (idealnya 1080x1920, kalau landscape di-crop tengah ke 9:16).
2. Logo Omah Vapor (PNG transparan). Kalau tidak ada, minta user upload — jangan menggambar ulang logo.
3. Judul header (default: `PENGUMUMAN`) dan label kecil (default: `INFO PENTING`).
4. Opsional: naskah / SRT. Kalau tidak ada, transkrip otomatis (lihat Langkah 1).

Kalau user cuma kirim video, langsung jalan dengan default di atas dan sebutkan asumsi di awal.

## Spesifikasi output
- 1080x1920, 30 fps, H.264 (`-preset veryfast -crf 18`), AAC 48 kHz stereo, loudness ±-14 LUFS.
- Durasi mengikuti bicara (referensi ±38 detik). Potong jeda/kalimat ulang ("eee", salah ucap) sebelum menyusun grafis.

## Palet & tipografi
| Elemen | Warna |
|---|---|
| Background gelap (maroon) | radial `#450812` tengah → `#2d0a10` tepi |
| Aksen merah (underline, progress, chip) | `#ff3049` / `#e61737` |
| Kuning keyword | `#ffc21a` (glow lembut `#e0a736`) |
| Teks utama | `#ffffff` |
| Teks lead-in | `#d9c9cb` (putih ~80%) |

Font: **Montserrat** ExtraBold/Black, SEMUA HURUF KAPITAL. Label kecil pakai letter-spacing lebar (~0.25em). Tambahkan glow merah halus di border dan teks aksen.

## Struktur timeline (ikuti urutan ini)
1. **Intro logo (0–1,5 dtk)** — latar maroon + partikel merah melayang, logo kecil muncul dengan efek glitch RGB-split, lalu zoom/pop membesar di atas gradasi merah→koral. Whoosh + impact SFX.
2. **Pembuka full-screen (±1,5–3 dtk)** — wajah full frame, sedikit blur/warm tone di tepi, caption besar putih di atas (mis. `ASSALAMU'ALAIKUM`), pill `OMAH VAPOR` kiri atas.
3. **Layout penjelasan (badan video)** — transisi swipe/zoom ke layout tetap:
   - **Background**: radial maroon + grid tipis (opacity ~5%) + partikel merah bokeh yang bergerak pelan.
   - **Header kiri atas**: pill gelap `[logo] OMAH VAPOR`; di bawahnya ikon megafon + `INFO PENTING` (merah, spasi lebar); di bawahnya judul besar `PENGUMUMAN` dengan reveal huruf-per-huruf (typewriter) dan underline merah yang menipis ke kanan.
   - **PiP kanan atas**: video wajah ±300x300 px, sudut membulat ~24 px, border merah 4 px + glow, label pill `• OMAH VAPOR` di bawahnya. PiP selalu tampil di bagian ini.
   - **Area tengah (y≈600–1400)**: caption kinetik + ikon (lihat aturan di bawah).
   - **Progress bar** tipis di y≈1740, merah mengisi sesuai durasi video.
   - **Disclaimer bawah (wajib, selalu tampil di semua bagian kecuali intro/outro)**: kotak merah `21+` di kiri, teks putih kapital tengah: `PRODUK INI MENGANDUNG NIKOTIN YANG DAPAT MENYEBABKAN KETERGANTUNGAN. BUKAN UNTUK IBU HAMIL, ANAK-ANAK ATAU YANG DI BAWAH UMUR.`, logo wordmark di kanan.
4. **Penutup full-screen (±3 dtk terakhir sebelum outro)** — PiP membesar jadi full-screen (header ikut fade), caption atas `SEKIAN DARI SAYA` / salam penutup.
5. **Outro logo (±1,5 dtk)** — logo putih/merah dalam lingkaran tipis di atas maroon, sedikit zoom-out, SFX impact.

## Aturan caption & ikon (inti gayanya)
- Pecah transkrip jadi frasa 2–5 kata. Tiap frasa punya pola: **lead-in kecil** (abu-putih, ±40 px, di atas ikon) + **kata kunci besar** (putih/kuning, ±70–90 px, di bawah ikon).
- Kata kunci muncul **per kata sesuai timing ucapan** (pop scale 0.8→1.05→1, 6–8 frame).
- Variasi penekanan:
  - Chip merah berisi teks putih untuk kata penting (`SETIA`, `DI-RESET`, `SEBAIK-BAIKNYA`), kata pendamping di sebelahnya warna merah/kuning.
  - Kuning glow untuk angka/benda (`POIN KALIAN`, `UNTUK BELANJA`).
  - Pill outline merah dengan titik untuk peringatan (`• JANGAN LUPA`, `• JANGAN SAMPAI`).
- Setiap ide/kalimat punya **ikon flat animasi** di tengah (±350 px) yang relevan dengan kata kuncinya, contoh dari referensi: medali/rosette → "pelanggan setia"; medali + avatar mengelilingi → "customer"; toples berisi koin bertuliskan POIN → "poin"; koin berjatuhan; troli belanja (produk masuk + centang hijau) → "gunakan/belanja"; kalender `JANUARI 1` → tanggal; grid aplikasi dengan cursor → "aplikasi/website"; deretan orang warna-warni → "teman-teman"; toples kosong → "di-reset".
- Ikon masuk dengan scale+fade, punya gerak kecil terus (float/bounce), dan transisi keluar cepat (≤6 frame). Gaya ikon: flat, merah/kuning/putih, outline putih tebal, bayangan halus.
- Jangan menumpuk lebih dari 1 ikon + 2 baris teks di tengah sekaligus.

## Audio
- Musik latar upbeat/corporate pelan di -24 s/d -20 dB, ducking saat bicara.
- SFX: whoosh di tiap ganti ikon, pop kecil di tiap kata kunci, ding di centang, impact di intro/outro.
- Pakai SFX/musik yang disediakan user atau yang bebas lisensi; kalau tidak ada, render tanpa dan beri tahu user.

## Langkah kerja
1. **Analisis & transkrip**: `ffprobe` video; ekstrak audio (`ffmpeg -vn -ac 1 -ar 16000`). Transkrip dengan whisper/faster-whisper (bahasa `id`, word timestamps) bila terpasang; kalau tidak ada, minta naskah/SRT ke user. Perbaiki ejaan merek (Omah Vapor, OV Point).
2. **Rough cut**: buang jeda >0,4 dtk & pengulangan; simpan daftar segmen.
3. **Rencana adegan**: buat tabel `waktu | lead-in | kata kunci | gaya penekanan | ikon`. Tunjukkan ke user kalau mereka sedang aktif; kalau tidak, lanjut.
4. **Bangun komposisi**: utamakan Remotion (muat skill `remotion:remotion-best-practices` dulu) dengan komponen: `Background`, `Header`, `Pip`, `KineticCaption`, `IconScene`, `ProgressBar`, `Disclaimer`, `IntroLogo`, `OutroLogo`. Ikon dibuat sebagai SVG/React sendiri. Kalau Remotion tidak tersedia, render overlay per frame (HTML/Playwright atau Pillow) lalu composite dengan ffmpeg (`overlay`, PiP via `scale`+`geq` mask rounded).
5. **Render** 1080x1920@30, mix audio, normalisasi loudness (`loudnorm=I=-14`).
6. **QA**: buat contact sheet (`fps=1/2,scale=270:-1,tile=5x4`) dan cek: disclaimer selalu ada, teks tidak keluar safe area (margin 60 px kiri/kanan, tidak menutupi PiP), caption sinkron dengan ucapan, tidak ada typo. Perbaiki lalu kirim MP4 dengan SendUserFile.

## Catatan
- Disclaimer nikotin & tanda 21+ **wajib** di setiap video — jangan dihapus walau diminta mempercantik.
- Jangan memakai karakter/musik berhak cipta; gunakan aset milik user atau buatan sendiri.
- Untuk topik lain (promo, produk baru), ganti judul header & ikon, tapi pertahankan layout, warna, dan ritme caption.