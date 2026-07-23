# PDF Processor API

REST API berbasis FastAPI untuk menggabungkan, memisahkan, mengekstrak halaman,
menambahkan watermark, mengompresi, serta melakukan konversi PDF dan gambar.

## Menjalankan project

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API tersedia di `http://127.0.0.1:8000`. Dokumentasi Swagger tersedia di
`http://127.0.0.1:8000/docs`.

## Endpoint

- `GET /` — informasi API
- `GET /health` — status kesehatan API
- `POST /pdf/merge` — gabungkan minimal dua PDF sesuai urutan upload
- `POST /pdf/split` — pisahkan setiap halaman PDF ke dalam arsip ZIP
- `POST /pdf/extract` — ekstrak halaman terpilih menjadi satu PDF
- `POST /pdf/watermark` — tambahkan PDF watermark satu halaman ke semua halaman
- `POST /pdf/compress` — kompres content stream dan objek duplikat PDF
- `POST /pdf/image-to-pdf` — konversi satu atau beberapa gambar menjadi PDF
- `POST /pdf/pdf-to-image` — render setiap halaman PDF menjadi PNG dalam ZIP

Contoh penggunaan fitur merge:

```bash
curl -X POST http://127.0.0.1:8000/pdf/merge \
  -F "files=@dokumen-1.pdf" \
  -F "files=@dokumen-2.pdf" \
  --output merged.pdf
```

Contoh penggunaan fitur split:

```bash
curl -X POST http://127.0.0.1:8000/pdf/split \
  -F "file=@dokumen.pdf" \
  --output split.zip
```

Contoh ekstraksi halaman 1, 3, 4, dan 5:

```bash
curl -X POST http://127.0.0.1:8000/pdf/extract \
  -F "file=@dokumen.pdf" \
  -F "pages=1,3-5" \
  --output extracted.pdf
```

Contoh menambahkan watermark:

```bash
curl -X POST http://127.0.0.1:8000/pdf/watermark \
  -F "file=@dokumen.pdf" \
  -F "watermark=@watermark.pdf" \
  --output watermarked.pdf
```

Contoh kompresi dengan level maksimum:

```bash
curl -X POST http://127.0.0.1:8000/pdf/compress \
  -F "file=@dokumen.pdf" \
  -F "compression_level=9" \
  --output compressed.pdf
```

Level kompresi dapat diatur dari `0` sampai `9` dan menggunakan nilai default
`6`. Ukuran hasil dapat tetap atau membesar jika PDF sumber sebelumnya sudah
terkompresi secara optimal, terutama jika isinya didominasi gambar.

Contoh konversi beberapa gambar sesuai urutan upload:

```bash
curl -X POST http://127.0.0.1:8000/pdf/image-to-pdf \
  -F "images=@gambar-1.png" \
  -F "images=@gambar-2.jpg" \
  --output images.pdf
```

Format yang didukung: BMP, GIF, JPEG, PNG, TIFF, dan WebP.

Contoh konversi PDF menjadi PNG dengan resolusi 150 DPI:

```bash
curl -X POST http://127.0.0.1:8000/pdf/pdf-to-image \
  -F "file=@dokumen.pdf" \
  -F "dpi=150" \
  --output images.zip
```

Nilai `dpi` dapat diatur dari `72` sampai `300` dan menggunakan default `150`.

## Menjalankan test

```bash
pip install -r requirements-dev.txt
pytest
```
