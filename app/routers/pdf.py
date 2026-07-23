"""PDF processing endpoints."""

from io import BytesIO
import re
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
import pymupdf
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError


router = APIRouter(prefix="/pdf", tags=["PDF"])

SUPPORTED_IMAGE_FORMATS = {"BMP", "GIF", "JPEG", "PNG", "TIFF", "WEBP"}


def parse_page_selection(selection: str, page_count: int) -> list[int]:
    """Parse a one-based page selection into zero-based page indexes."""
    indexes: list[int] = []

    for part in selection.split(","):
        part = part.strip()
        if not re.fullmatch(r"\d+(?:\s*-\s*\d+)?", part):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Format halaman tidak valid. Gunakan format seperti '1,3-5'.",
            )

        bounds = [int(value.strip()) for value in part.split("-")]
        start = bounds[0]
        end = bounds[-1]

        if start < 1 or end < start:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rentang halaman tidak valid.",
            )
        if end > page_count:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Nomor halaman melebihi jumlah halaman PDF ({page_count}).",
            )

        indexes.extend(range(start - 1, end))

    return indexes


def validate_pdf_filename(uploaded_file: UploadFile) -> None:
    """Reject uploads that do not have a PDF filename."""
    if not uploaded_file.filename or not uploaded_file.filename.lower().endswith(
        ".pdf"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{uploaded_file.filename or 'tanpa nama'}' bukan PDF.",
        )


async def read_pdf(uploaded_file: UploadFile) -> PdfReader:
    """Read an uploaded PDF and return a validated reader."""
    validate_pdf_filename(uploaded_file)
    content = await uploaded_file.read()

    try:
        reader = PdfReader(BytesIO(content))
        len(reader.pages)
        return reader
    except (PdfReadError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{uploaded_file.filename}' bukan PDF yang valid.",
        ) from exc


@router.post(
    "/merge",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "PDF berhasil digabungkan.",
        },
        400: {"description": "Jumlah file kurang atau file PDF tidak valid."},
    },
    summary="Merge PDF",
)
async def merge_pdf(files: list[UploadFile] = File(...)) -> Response:
    """Merge two or more PDF files in their upload order."""
    if len(files) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Minimal dua file PDF diperlukan.",
        )

    writer = PdfWriter()

    try:
        for uploaded_file in files:
            reader = await read_pdf(uploaded_file)
            writer.append(reader)

        output = BytesIO()
        writer.write(output)
        merged_pdf = output.getvalue()
    finally:
        writer.close()
        for uploaded_file in files:
            await uploaded_file.close()

    return Response(
        content=merged_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="merged.pdf"'},
    )


@router.post(
    "/split",
    response_class=Response,
    responses={
        200: {
            "content": {"application/zip": {}},
            "description": "Setiap halaman PDF dikembalikan sebagai file dalam ZIP.",
        },
        400: {"description": "File PDF tidak valid atau tidak memiliki halaman."},
    },
    summary="Split PDF",
)
async def split_pdf(file: UploadFile = File(...)) -> Response:
    """Split a PDF into one PDF file per page and return a ZIP archive."""
    try:
        reader = await read_pdf(file)
        if not reader.pages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF tidak memiliki halaman.",
            )

        archive_buffer = BytesIO()
        page_number_width = max(3, len(str(len(reader.pages))))

        with ZipFile(archive_buffer, mode="w", compression=ZIP_DEFLATED) as archive:
            for page_number, page in enumerate(reader.pages, start=1):
                writer = PdfWriter()
                try:
                    writer.add_page(page)
                    page_buffer = BytesIO()
                    writer.write(page_buffer)
                    filename = f"page-{page_number:0{page_number_width}d}.pdf"
                    archive.writestr(filename, page_buffer.getvalue())
                finally:
                    writer.close()

        split_archive = archive_buffer.getvalue()
    finally:
        await file.close()

    return Response(
        content=split_archive,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="split.zip"'},
    )


@router.post(
    "/extract",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "Halaman terpilih dikembalikan sebagai satu PDF.",
        },
        400: {"description": "PDF atau pilihan halaman tidak valid."},
    },
    summary="Extract Pages",
)
async def extract_pages(
    file: UploadFile = File(...),
    pages: str = Form(..., description="Nomor halaman, contoh: 1,3-5"),
) -> Response:
    """Extract selected one-based page numbers into a new PDF."""
    writer = PdfWriter()

    try:
        reader = await read_pdf(file)
        page_indexes = parse_page_selection(pages, len(reader.pages))

        for page_index in page_indexes:
            writer.add_page(reader.pages[page_index])

        output = BytesIO()
        writer.write(output)
        extracted_pdf = output.getvalue()
    finally:
        writer.close()
        await file.close()

    return Response(
        content=extracted_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="extracted.pdf"'},
    )


@router.post(
    "/watermark",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "PDF dengan watermark pada setiap halaman.",
        },
        400: {"description": "PDF utama atau watermark tidak valid."},
    },
    summary="Watermark PDF",
)
async def watermark_pdf(
    file: UploadFile = File(..., description="PDF utama"),
    watermark: UploadFile = File(..., description="PDF watermark satu halaman"),
) -> Response:
    """Overlay a single-page watermark PDF onto every page of a PDF."""
    writer = PdfWriter()

    try:
        reader = await read_pdf(file)
        watermark_reader = await read_pdf(watermark)

        if len(watermark_reader.pages) != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF watermark harus memiliki tepat satu halaman.",
            )

        watermark_page = watermark_reader.pages[0]
        for page in reader.pages:
            writer.add_page(page)
            writer.pages[-1].merge_page(watermark_page)

        output = BytesIO()
        writer.write(output)
        watermarked_pdf = output.getvalue()
    finally:
        writer.close()
        await file.close()
        await watermark.close()

    return Response(
        content=watermarked_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="watermarked.pdf"'},
    )


@router.post(
    "/compress",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "PDF yang content stream-nya telah dikompresi.",
        },
        400: {"description": "File PDF tidak valid."},
        422: {"description": "Level kompresi harus berada antara 0 dan 9."},
    },
    summary="Compress PDF",
)
async def compress_pdf(
    file: UploadFile = File(...),
    compression_level: int = Form(
        6,
        ge=0,
        le=9,
        description="Level zlib: 0 (tanpa kompresi) sampai 9 (maksimal)",
    ),
) -> Response:
    """Compress page content streams and remove duplicate PDF objects."""
    writer = PdfWriter()

    try:
        reader = await read_pdf(file)
        writer.append(reader)

        for page in writer.pages:
            page.compress_content_streams(level=compression_level)

        writer.compress_identical_objects(
            remove_duplicates=True,
            remove_unreferenced=True,
        )

        output = BytesIO()
        writer.write(output)
        compressed_pdf = output.getvalue()
    finally:
        writer.close()
        await file.close()

    return Response(
        content=compressed_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="compressed.pdf"'},
    )


@router.post(
    "/image-to-pdf",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "Gambar dikembalikan sebagai halaman-halaman PDF.",
        },
        400: {"description": "Tidak ada gambar atau salah satu gambar tidak valid."},
    },
    summary="Convert Image to PDF",
)
async def image_to_pdf(images: list[UploadFile] = File(...)) -> Response:
    """Convert one or more uploaded images into a multi-page PDF."""
    if not images:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Minimal satu file gambar diperlukan.",
        )

    converted_images: list[Image.Image] = []

    try:
        for uploaded_image in images:
            content = await uploaded_image.read()
            try:
                with Image.open(BytesIO(content)) as source_image:
                    source_image.load()
                    if source_image.format not in SUPPORTED_IMAGE_FORMATS:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=(
                                f"Format gambar '{source_image.format}' tidak didukung."
                            ),
                        )

                    if source_image.mode in ("RGBA", "LA") or (
                        source_image.mode == "P" and "transparency" in source_image.info
                    ):
                        rgba_image = source_image.convert("RGBA")
                        rgb_image = Image.new("RGB", rgba_image.size, "white")
                        rgb_image.paste(rgba_image, mask=rgba_image.getchannel("A"))
                        converted_images.append(rgb_image)
                    else:
                        converted_images.append(source_image.convert("RGB"))
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"File '{uploaded_image.filename or 'tanpa nama'}' "
                        "bukan gambar yang valid."
                    ),
                ) from exc

        output = BytesIO()
        first_image, *remaining_images = converted_images
        first_image.save(
            output,
            format="PDF",
            save_all=True,
            append_images=remaining_images,
        )
        image_pdf = output.getvalue()
    finally:
        for converted_image in converted_images:
            converted_image.close()
        for uploaded_image in images:
            await uploaded_image.close()

    return Response(
        content=image_pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="images.pdf"'},
    )


@router.post(
    "/pdf-to-image",
    response_class=Response,
    responses={
        200: {
            "content": {"application/zip": {}},
            "description": "Setiap halaman PDF dirender sebagai PNG dalam ZIP.",
        },
        400: {"description": "File PDF tidak valid atau terenkripsi."},
        422: {"description": "DPI harus berada antara 72 dan 300."},
    },
    summary="Convert PDF to Image",
)
async def pdf_to_image(
    file: UploadFile = File(...),
    dpi: int = Form(150, ge=72, le=300, description="Resolusi PNG dalam DPI"),
) -> Response:
    """Render every PDF page as a PNG and return a ZIP archive."""
    document = None

    try:
        validate_pdf_filename(file)
        content = await file.read()

        try:
            document = pymupdf.open(stream=content, filetype="pdf")
        except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{file.filename}' bukan PDF yang valid.",
            ) from exc

        if document.needs_pass:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF terenkripsi harus didekripsi terlebih dahulu.",
            )
        if document.page_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF tidak memiliki halaman.",
            )

        archive_buffer = BytesIO()
        page_number_width = max(3, len(str(document.page_count)))
        scale = dpi / 72
        matrix = pymupdf.Matrix(scale, scale)

        with ZipFile(archive_buffer, mode="w", compression=ZIP_DEFLATED) as archive:
            for page_number, page in enumerate(document, start=1):
                pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                filename = f"page-{page_number:0{page_number_width}d}.png"
                archive.writestr(filename, pixmap.tobytes("png"))

        image_archive = archive_buffer.getvalue()
    finally:
        if document is not None:
            document.close()
        await file.close()

    return Response(
        content=image_archive,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="images.zip"'},
    )
