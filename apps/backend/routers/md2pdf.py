"""Markdown to PDF endpoints. The browser renders Markdown; this turns it into a PDF file."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from services.md2pdf_service import (
    PdfOptions,
    PdfRenderUnavailable,
    build_document,
    pdf_renderer,
    safe_filename,
)

from services.tools_common import require_orbit_origin

router = APIRouter(prefix="/md2pdf", tags=["md2pdf"], dependencies=[Depends(require_orbit_origin)])

# Embedded images travel as data: URLs, so allow generous documents.
_MAX_HTML = 40_000_000


class PdfRequest(BaseModel):
    html: str = Field(..., max_length=_MAX_HTML)
    title: str = Field("Document", max_length=300)
    author: str = Field("", max_length=200)
    date: str = Field("", max_length=100)
    filename: str = Field("", max_length=200)
    theme: str = Field("orbit", max_length=30)
    classes: str = Field("", max_length=200)
    font_size: float = 14.5
    line_height: float = 1.65
    page_size: Literal["A4", "Letter", "Legal", "A5"] = "A4"
    landscape: bool = False
    margin: Literal["narrow", "normal", "wide"] = "normal"
    header: str = Field("", max_length=300)
    footer: str = Field("", max_length=300)
    outline: bool = True


def _base_url(request: Request) -> str:
    # The print page loads Orbit's own CSS and KaTeX fonts from this server.
    return str(request.base_url).rstrip("/")


@router.get("/status")
async def status():
    return await pdf_renderer.status()


@router.post("/pdf")
async def make_pdf(body: PdfRequest, request: Request):
    opts = PdfOptions(
        title=body.title, author=body.author, date=body.date,
        page_size=body.page_size, landscape=body.landscape, margin=body.margin,
        header=body.header, footer=body.footer, outline=body.outline,
    )
    base = _base_url(request)
    doc = build_document(body.html, opts, base, body.theme, body.font_size, body.line_height, body.classes)
    try:
        pdf = await pdf_renderer.render(doc, opts, base)
    except PdfRenderUnavailable as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        raise HTTPException(500, f"PDF rendering failed: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
    name = safe_filename(body.filename or body.title)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )
