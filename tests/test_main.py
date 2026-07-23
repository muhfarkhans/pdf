from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.main import app


client = TestClient(app)


def create_pdf(page_count: int) -> bytes:
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=100, height=100)

    output = BytesIO()
    writer.write(output)
    writer.close()
    return output.getvalue()


def create_image(
    image_format: str = "PNG",
    mode: str = "RGB",
    color: str = "red",
) -> bytes:
    image = Image.new(mode, (100, 50), color)
    output = BytesIO()
    image.save(output, format=image_format)
    image.close()
    return output.getvalue()


def test_root() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "PDF Processor API",
        "docs": "/docs",
    }


def test_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_swagger_documentation() -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_merge_pdf() -> None:
    response = client.post(
        "/pdf/merge",
        files=[
            ("files", ("first.pdf", create_pdf(1), "application/pdf")),
            ("files", ("second.pdf", create_pdf(2), "application/pdf")),
        ],
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="merged.pdf"'
    assert len(PdfReader(BytesIO(response.content)).pages) == 3


def test_merge_pdf_requires_at_least_two_files() -> None:
    response = client.post(
        "/pdf/merge",
        files=[("files", ("only.pdf", create_pdf(1), "application/pdf"))],
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Minimal dua file PDF diperlukan."}


def test_merge_pdf_rejects_invalid_pdf() -> None:
    response = client.post(
        "/pdf/merge",
        files=[
            ("files", ("valid.pdf", create_pdf(1), "application/pdf")),
            ("files", ("invalid.pdf", b"not a pdf", "application/pdf")),
        ],
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'invalid.pdf' bukan PDF yang valid."
    }


def test_split_pdf() -> None:
    response = client.post(
        "/pdf/split",
        files={"file": ("document.pdf", create_pdf(3), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == 'attachment; filename="split.zip"'

    with ZipFile(BytesIO(response.content)) as archive:
        assert archive.namelist() == [
            "page-001.pdf",
            "page-002.pdf",
            "page-003.pdf",
        ]
        for filename in archive.namelist():
            assert len(PdfReader(BytesIO(archive.read(filename))).pages) == 1


def test_split_pdf_rejects_non_pdf_filename() -> None:
    response = client.post(
        "/pdf/split",
        files={"file": ("document.txt", create_pdf(1), "text/plain")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "File 'document.txt' bukan PDF."}


def test_split_pdf_rejects_invalid_pdf() -> None:
    response = client.post(
        "/pdf/split",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'broken.pdf' bukan PDF yang valid."
    }


def test_extract_pages() -> None:
    response = client.post(
        "/pdf/extract",
        data={"pages": "1, 3-4"},
        files={"file": ("document.pdf", create_pdf(5), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="extracted.pdf"'
    )
    assert len(PdfReader(BytesIO(response.content)).pages) == 3


def test_extract_pages_rejects_invalid_format() -> None:
    response = client.post(
        "/pdf/extract",
        data={"pages": "1,abc"},
        files={"file": ("document.pdf", create_pdf(3), "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Format halaman tidak valid. Gunakan format seperti '1,3-5'."
    }


def test_extract_pages_rejects_descending_range() -> None:
    response = client.post(
        "/pdf/extract",
        data={"pages": "3-1"},
        files={"file": ("document.pdf", create_pdf(3), "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Rentang halaman tidak valid."}


def test_extract_pages_rejects_page_out_of_bounds() -> None:
    response = client.post(
        "/pdf/extract",
        data={"pages": "1,4"},
        files={"file": ("document.pdf", create_pdf(3), "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Nomor halaman melebihi jumlah halaman PDF (3)."
    }


def test_watermark_pdf() -> None:
    response = client.post(
        "/pdf/watermark",
        files={
            "file": ("document.pdf", create_pdf(3), "application/pdf"),
            "watermark": ("watermark.pdf", create_pdf(1), "application/pdf"),
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="watermarked.pdf"'
    )
    assert len(PdfReader(BytesIO(response.content)).pages) == 3


def test_watermark_pdf_requires_single_watermark_page() -> None:
    response = client.post(
        "/pdf/watermark",
        files={
            "file": ("document.pdf", create_pdf(2), "application/pdf"),
            "watermark": ("watermark.pdf", create_pdf(2), "application/pdf"),
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "PDF watermark harus memiliki tepat satu halaman."
    }


def test_watermark_pdf_rejects_invalid_watermark() -> None:
    response = client.post(
        "/pdf/watermark",
        files={
            "file": ("document.pdf", create_pdf(2), "application/pdf"),
            "watermark": ("watermark.pdf", b"not a pdf", "application/pdf"),
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'watermark.pdf' bukan PDF yang valid."
    }


def test_compress_pdf() -> None:
    response = client.post(
        "/pdf/compress",
        data={"compression_level": "9"},
        files={"file": ("document.pdf", create_pdf(3), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="compressed.pdf"'
    )
    assert len(PdfReader(BytesIO(response.content)).pages) == 3


def test_compress_pdf_uses_default_level() -> None:
    response = client.post(
        "/pdf/compress",
        files={"file": ("document.pdf", create_pdf(1), "application/pdf")},
    )

    assert response.status_code == 200
    assert len(PdfReader(BytesIO(response.content)).pages) == 1


def test_compress_pdf_rejects_invalid_level() -> None:
    response = client.post(
        "/pdf/compress",
        data={"compression_level": "10"},
        files={"file": ("document.pdf", create_pdf(1), "application/pdf")},
    )

    assert response.status_code == 422


def test_compress_pdf_rejects_invalid_pdf() -> None:
    response = client.post(
        "/pdf/compress",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'broken.pdf' bukan PDF yang valid."
    }


def test_convert_images_to_pdf() -> None:
    response = client.post(
        "/pdf/image-to-pdf",
        files=[
            ("images", ("first.png", create_image("PNG"), "image/png")),
            ("images", ("second.jpg", create_image("JPEG"), "image/jpeg")),
        ],
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="images.pdf"'
    )
    assert len(PdfReader(BytesIO(response.content)).pages) == 2


def test_convert_transparent_image_to_pdf() -> None:
    response = client.post(
        "/pdf/image-to-pdf",
        files=[
            (
                "images",
                ("transparent.png", create_image("PNG", "RGBA"), "image/png"),
            )
        ],
    )

    assert response.status_code == 200
    assert len(PdfReader(BytesIO(response.content)).pages) == 1


def test_convert_image_to_pdf_rejects_invalid_image() -> None:
    response = client.post(
        "/pdf/image-to-pdf",
        files=[("images", ("broken.png", b"not an image", "image/png"))],
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'broken.png' bukan gambar yang valid."
    }


def test_convert_pdf_to_images() -> None:
    response = client.post(
        "/pdf/pdf-to-image",
        data={"dpi": "72"},
        files={"file": ("document.pdf", create_pdf(2), "application/pdf")},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == (
        'attachment; filename="images.zip"'
    )

    with ZipFile(BytesIO(response.content)) as archive:
        assert archive.namelist() == ["page-001.png", "page-002.png"]
        for filename in archive.namelist():
            with Image.open(BytesIO(archive.read(filename))) as image:
                assert image.format == "PNG"
                assert image.size == (100, 100)


def test_convert_pdf_to_images_uses_default_dpi() -> None:
    response = client.post(
        "/pdf/pdf-to-image",
        files={"file": ("document.pdf", create_pdf(1), "application/pdf")},
    )

    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        with Image.open(BytesIO(archive.read("page-001.png"))) as image:
            assert image.size == (209, 209)


def test_convert_pdf_to_images_rejects_invalid_dpi() -> None:
    response = client.post(
        "/pdf/pdf-to-image",
        data={"dpi": "301"},
        files={"file": ("document.pdf", create_pdf(1), "application/pdf")},
    )

    assert response.status_code == 422


def test_convert_pdf_to_images_rejects_invalid_pdf() -> None:
    response = client.post(
        "/pdf/pdf-to-image",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "File 'broken.pdf' bukan PDF yang valid."
    }
