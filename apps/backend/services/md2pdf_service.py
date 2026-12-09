"""Markdown to PDF: turns an already-rendered document into a real PDF with headless Chrome.

The browser side (static/md2pdf.js) parses the Markdown and renders maths and diagrams, so
the PDF matches the live preview exactly. This service only lays the result out on pages:
page size, orientation, margins, running header and footer with page numbers, and a PDF
outline (bookmarks) built from the headings.

Safety: the page that gets printed has JavaScript turned off, and it may only fetch
data: URLs, Orbit's own /ui/static/ assets and public http(s) images. Requests to
localhost, private networks and file:// are blocked so a document can't poke local services.
"""
from __future__ import annotations

import asyncio
import html
import ipaddress
import logging
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

THEMES = ("orbit", "github", "academic", "editorial", "technical", "nord")
PAGE_SIZES = ("A4", "Letter", "Legal", "A5")
MARGINS = {
    # top/bottom, left/right
    "narrow": ("12mm", "12mm"),
    "normal": ("20mm", "18mm"),
    "wide": ("28mm", "25mm"),
}
# Room the running header/footer needs, so it never sits on top of body text.
_MIN_WITH_HF = 18

_IDLE_CLOSE_SECONDS = 300
_RENDER_TIMEOUT_MS = 60_000


@dataclass
class PdfOptions:
    title: str = "Document"
    author: str = ""
    date: str = ""
    page_size: str = "A4"
    landscape: bool = False
    margin: str = "normal"
    header: str = ""
    footer: str = ""
    outline: bool = True


# ── Header and footer templates ───────────────────────────────────────────────

_TOKEN_RE = re.compile(r"\{(title|author|date|page|pages)\}")


def _fill_zone(text: str, opts: PdfOptions) -> str:
    """Escape user text, then swap placeholders for values or Chrome's page counters."""
    out, pos = [], 0
    for m in _TOKEN_RE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        key = m.group(1)
        if key == "page":
            out.append('<span class="pageNumber"></span>')
        elif key == "pages":
            out.append('<span class="totalPages"></span>')
        else:
            out.append(html.escape(getattr(opts, key) or ""))
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def build_hf_template(spec: str, opts: PdfOptions, side_margin: str) -> str:
    """`spec` is "left | centre | right". Fewer zones are fine: "a" centres, "a | b" splits."""
    spec = (spec or "").strip()
    if not spec:
        return "<div></div>"
    parts = [p.strip() for p in spec.split("|")]
    if len(parts) == 1:
        zones = ["", parts[0], ""]
    elif len(parts) == 2:
        zones = [parts[0], "", parts[1]]
    else:
        zones = [parts[0], parts[1], " | ".join(parts[2:])]
    cells = "".join(
        f'<span style="flex:1;text-align:{align};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
        f"{_fill_zone(z, opts)}</span>"
        for z, align in zip(zones, ("left", "center", "right"))
    )
    # Chrome renders these templates with a zero default font size, so everything is inline.
    return (
        '<div style="width:100%;display:flex;gap:12px;box-sizing:border-box;'
        f"padding:0 {side_margin};font-family:'Noto Sans','Lato','Helvetica Neue',Arial,sans-serif;"
        'font-size:8px;color:#8a8f98;-webkit-print-color-adjust:exact">'
        f"{cells}</div>"
    )


def page_margins(opts: PdfOptions) -> dict:
    tb, lr = MARGINS.get(opts.margin, MARGINS["normal"])
    tb_mm = int(tb[:-2])
    top = f"{max(tb_mm, _MIN_WITH_HF)}mm" if opts.header.strip() else tb
    bottom = f"{max(tb_mm, _MIN_WITH_HF)}mm" if opts.footer.strip() else tb
    return {"top": top, "bottom": bottom, "left": lr, "right": lr}


# ── Document shell ────────────────────────────────────────────────────────────

_CLASS_RE = re.compile(r"[^a-zA-Z0-9 _-]")


def build_document(body_html: str, opts: PdfOptions, base_url: str, theme: str,
                   font_size: float, line_height: float, extra_classes: str = "") -> str:
    """Wrap the rendered article in a print shell that loads the same CSS as the preview."""
    theme = theme if theme in THEMES else "orbit"
    font_size = min(max(float(font_size), 9.0), 22.0)
    line_height = min(max(float(line_height), 1.1), 2.4)
    classes = _CLASS_RE.sub("", extra_classes)[:200]
    base = html.escape(base_url.rstrip("/") + "/ui/static/", quote=True)
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        f"<base href=\"{base}\">"
        f"<title>{html.escape(opts.title or 'Document')}</title>"
        '<link rel="stylesheet" href="vendor/katex/katex.min.css">'
        '<link rel="stylesheet" href="vendor/hljs-github.min.css">'
        '<link rel="stylesheet" href="md2pdf-doc.css">'
        "<style>html,body{margin:0;padding:0;background:#fff}</style>"
        "</head><body class=\"mdp-print\">"
        f"<article class=\"mdp-doc theme-{theme} {classes}\" "
        f"style=\"--mdp-fs:{font_size:g}px;--mdp-lh:{line_height:g}\">"
        f"{body_html}</article></body></html>"
    )


# ── Network guard for the print page ──────────────────────────────────────────

def _is_private_host(host: str) -> bool:
    host = (host or "").strip("[]").lower()
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified


def is_allowed_url(url: str, base_url: str) -> bool:
    """data: URLs, Orbit's own static assets, and public http(s) resources only."""
    if url.startswith("data:") or url == "about:blank":
        return True
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return False
    base = urlsplit(base_url)
    if (parts.scheme, parts.netloc) == (base.scheme, base.netloc):
        return parts.path.startswith("/ui/static/")
    return not _is_private_host(parts.hostname or "")


def safe_filename(name: str) -> str:
    # ASCII only: HTTP headers are latin-1 and some download managers choke on more.
    name = re.sub(r"[^A-Za-z0-9_\- .()]+", "", (name or "").strip())
    name = re.sub(r"\s+", " ", name).strip(" .")[:120]
    return (name or "document") + ".pdf"


# ── Renderer ──────────────────────────────────────────────────────────────────

class PdfRenderUnavailable(RuntimeError):
    """No Chrome/Chromium could be started; the UI falls back to the print dialog."""


class PdfRenderer:
    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._engine = ""
        self._lock = asyncio.Lock()
        self._last_used = 0.0
        self._idle_task: asyncio.Task | None = None
        self._launch_error = ""

    async def _ensure_browser(self):
        async with self._lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser
            try:
                from playwright.async_api import async_playwright
            except ImportError as e:
                self._launch_error = "Playwright is not installed (pip install playwright)."
                raise PdfRenderUnavailable(self._launch_error) from e
            if self._pw is None:
                self._pw = await async_playwright().start()
            errors = []
            # System Chrome first (no extra download), then Playwright's own Chromium.
            for label, kwargs in (("Google Chrome", {"channel": "chrome"}),
                                  ("Chromium", {}),
                                  ("Chromium", {"channel": "chromium"})):
                try:
                    self._browser = await self._pw.chromium.launch(headless=True, **kwargs)
                    self._engine = label
                    self._launch_error = ""
                    break
                except Exception as e:  # try the next engine
                    errors.append(f"{label}: {str(e).splitlines()[0]}")
            if self._browser is None:
                self._launch_error = "No Chrome or Chromium found. " + "; ".join(errors)
                raise PdfRenderUnavailable(self._launch_error)
            if self._idle_task is None or self._idle_task.done():
                self._idle_task = asyncio.create_task(self._idle_closer(), name="md2pdf-idle")
            return self._browser

    async def _idle_closer(self) -> None:
        while True:
            await asyncio.sleep(60)
            if self._browser is not None and time.monotonic() - self._last_used > _IDLE_CLOSE_SECONDS:
                await self.close(keep_task=True)
                return

    async def status(self) -> dict:
        try:
            await self._ensure_browser()
            return {"available": True, "engine": self._engine}
        except PdfRenderUnavailable as e:
            return {"available": False, "engine": "", "error": str(e)}

    async def render(self, document: str, opts: PdfOptions, base_url: str) -> bytes:
        browser = await self._ensure_browser()
        self._last_used = time.monotonic()
        context = await browser.new_context(java_script_enabled=False)
        try:
            page = await context.new_page()

            async def guard(route):
                if is_allowed_url(route.request.url, base_url):
                    await route.continue_()
                else:
                    await route.abort()

            await page.route("**/*", guard)
            await page.set_content(document, wait_until="networkidle", timeout=_RENDER_TIMEOUT_MS)
            margins = page_margins(opts)
            show_hf = bool(opts.header.strip() or opts.footer.strip())
            pdf = await page.pdf(
                format=opts.page_size if opts.page_size in PAGE_SIZES else "A4",
                landscape=bool(opts.landscape),
                margin=margins,
                print_background=True,
                display_header_footer=show_hf,
                header_template=build_hf_template(opts.header, opts, margins["left"]) if show_hf else "",
                footer_template=build_hf_template(opts.footer, opts, margins["left"]) if show_hf else "",
                outline=bool(opts.outline),
                tagged=True,
                prefer_css_page_size=False,
            )
            self._last_used = time.monotonic()
            return pdf
        finally:
            await context.close()

    async def close(self, keep_task: bool = False) -> None:
        if not keep_task and self._idle_task is not None:
            self._idle_task.cancel()
            self._idle_task = None
        browser, pw = self._browser, self._pw
        self._browser, self._pw = None, None
        try:
            if browser is not None:
                await browser.close()
        except Exception:
            logger.debug("md2pdf: browser close failed", exc_info=True)
        try:
            if pw is not None:
                await pw.stop()
        except Exception:
            logger.debug("md2pdf: playwright stop failed", exc_info=True)


pdf_renderer = PdfRenderer()
