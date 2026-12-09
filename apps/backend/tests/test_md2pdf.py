"""Markdown to PDF: header/footer templates, margins, the print page's network guard, and a real render."""
import asyncio
import shutil

import pytest

from services import md2pdf_service as M


def _opts(**kw):
    return M.PdfOptions(**{"title": "Report", "author": "Alex", "date": "May 1, 2026", **kw})


# ── header / footer ───────────────────────────────────────────────────────────

def test_hf_placeholders_and_zones():
    t = M.build_hf_template("{title} | | {page} / {pages}", _opts(), "18mm")
    assert "Report" in t
    assert '<span class="pageNumber"></span> / <span class="totalPages"></span>' in t
    assert t.count("flex:1") == 3
    assert "padding:0 18mm" in t


def test_hf_single_zone_is_centred_and_two_zones_split():
    one = M.build_hf_template("{date}", _opts(), "18mm")
    spans = one.split("<span ")[1:]
    assert "May 1, 2026" in spans[1] and "May 1, 2026" not in spans[0]
    two = M.build_hf_template("{author} | {page}", _opts(), "18mm")
    spans = two.split("<span ")[1:]
    assert "Alex" in spans[0] and "pageNumber" in spans[-1]


def test_hf_escapes_user_text():
    t = M.build_hf_template("<img src=x onerror=alert(1)> {title}", _opts(title="<b>x</b>"), "18mm")
    assert "<img" not in t and "<b>" not in t
    assert "&lt;img" in t and "&lt;b&gt;x&lt;/b&gt;" in t


def test_hf_empty_is_blank_div():
    assert M.build_hf_template("   ", _opts(), "18mm") == "<div></div>"


# ── margins ───────────────────────────────────────────────────────────────────

def test_margins_grow_to_fit_header_and_footer():
    assert M.page_margins(_opts(margin="narrow")) == {"top": "12mm", "bottom": "12mm", "left": "12mm", "right": "12mm"}
    m = M.page_margins(_opts(margin="narrow", header="{title}", footer="{page}"))
    assert m["top"] == "18mm" and m["bottom"] == "18mm"
    assert M.page_margins(_opts(margin="wide", footer="{page}"))["bottom"] == "28mm"
    assert M.page_margins(_opts(margin="bogus"))["left"] == "18mm"


# ── document shell ────────────────────────────────────────────────────────────

def test_document_clamps_values_and_rejects_unknown_theme():
    doc = M.build_document("<p>hi</p>", _opts(), "http://127.0.0.1:8765", "evil\" onload=x", 99, 0.1, 'a" b<c')
    assert "theme-orbit" in doc
    assert "--mdp-fs:22px" in doc and "--mdp-lh:1.1" in doc
    assert 'onload' not in doc and 'a b' in doc and '<c' not in doc
    assert '<base href="http://127.0.0.1:8765/ui/static/">' in doc
    assert "<title>Report</title>" in doc


def test_document_escapes_title():
    doc = M.build_document("", _opts(title="</title><script>x</script>"), "http://h", "orbit", 14, 1.6)
    assert "<script>" not in doc


# ── network guard ─────────────────────────────────────────────────────────────

BASE = "http://127.0.0.1:8765"


@pytest.mark.parametrize("url,ok", [
    ("data:image/png;base64,AAAA", True),
    ("about:blank", True),
    (BASE + "/ui/static/md2pdf-doc.css", True),
    (BASE + "/ui/static/vendor/katex/fonts/KaTeX_Main-Regular.woff2", True),
    (BASE + "/tasks", False),
    (BASE + "/md2pdf/status", False),
    ("http://localhost:8765/ui/static/x.css", False),  # different origin string than BASE: blocked
    ("http://localhost:3000/", False),
    ("http://127.0.0.1:4000/key/info", False),
    ("http://10.0.0.5/", False),
    ("http://192.168.1.1/admin", False),
    ("http://169.254.169.254/latest/meta-data/", False),
    ("http://[::1]:8765/", False),
    ("http://printer.local/", False),
    ("file:///etc/passwd", False),
    ("ftp://example.com/x", False),
    ("https://images.example.com/pic.png", True),
])
def test_url_guard(url, ok):
    assert M.is_allowed_url(url, BASE) is ok


def test_safe_filename():
    assert M.safe_filename('My "Report": Q3/Q4') == "My Report Q3Q4.pdf"
    assert M.safe_filename("   ") == "document.pdf"
    assert M.safe_filename("Résumé") == "Rsum.pdf"
    assert M.safe_filename("../../etc/passwd") == "etcpasswd.pdf"
    assert len(M.safe_filename("x" * 500)) <= 124


# ── real render (needs Chrome or Playwright's Chromium) ───────────────────────

def _have_browser():
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return bool(shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser"))


@pytest.mark.skipif(not _have_browser(), reason="no Chrome/Chromium available")
def test_real_pdf_render():
    async def go():
        r = M.PdfRenderer()
        try:
            opts = _opts(page_size="Letter", landscape=True, footer="{page} / {pages}")
            body = "<h1>One</h1><p>a</p><div class='mdp-pagebreak' style='break-after:page'></div><h2>Two</h2><p>b</p>"
            doc = M.build_document(body, opts, "http://127.0.0.1:1", "orbit", 14, 1.6)
            return await r.render(doc, opts, "http://127.0.0.1:1")
        finally:
            await r.close()
    pdf = asyncio.run(go())
    assert pdf[:5] == b"%PDF-"
    assert b"/Outlines" in pdf            # bookmarks from headings
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type/Page") >= 1
