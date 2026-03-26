from __future__ import annotations

import html
import json
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import fitz


ROOT = Path(__file__).resolve().parent
PDF_PATH = ROOT / "占有部分(OCR).pdf"
SITE_DIR = ROOT / "docs"
ASSETS_DIR = SITE_DIR / "assets"
PAGES_DIR = ASSETS_DIR / "pages"
ORIGINAL_PDF = ASSETS_DIR / "original.pdf"


SECTION_PATTERNS = [
    (r"PROBLEMATICA\s+GERAL", "Problematica Geral"),
    (r"DIREITO\s+ROMANO", "Direito Romano"),
    (r"DIREITO\s+INTERMEDIO", "Direito Intermedio"),
    (r"OSISTEMA\s+FRANCES|O\s+SISTEMA\s+FRANCES", "Sistema Frances"),
    (r"OSISTEMAALEMAO|O\s+SISTEMA\s+ALEMAO", "Sistema Alemao"),
    (r"PRE-CODIFICACAOECODIGODESEABRA|PRE-CODIFICACAO", "Pre-codificacao e Codigo de Seabra"),
    (r"OC6D1GOCIVILDE1966|O\s*CODIGO\s+CIVIL\s+DE\s+1966", "Codigo Civil de 1966"),
    (r"OS\s+CODIGOS\s+CIVIS\s+BRASILEIROS", "Codigos Civis Brasileiros"),
    (r"AS\s+COORDENADAS\s+GERAIS\s+DA\s+POSSE", "Coordenadas Gerais da Posse"),
    (r"POSSEE\s+DETENCAO|POSSE\s+E\s+DETENCAO", "Posse e Detencao"),
    (r"CLASSIFICACOES\s+DA\s+POSSE", "Classificacoes da Posse"),
    (r"AEXTENSAO\s+DAPOSSE|A\s+EXTENSAO\s+DA\s+POSSE", "A Extensao da Posse"),
    (r"AS\s+VICISSITUDES\s+DA\s+POSSE", "As Vicissitudes da Posse"),
    (r"ACONSTITUICAODA\s+POSSE|A\s+CONSTITUICAO\s+DA\s+POSSE", "A Constituicao da Posse"),
    (r"OS\s+EFEITOS\s+DA\s+POSSE", "Os Efeitos da Posse"),
    (r"PUBLICIDADE,FRUTOS,RISCOEBENFETTORIAS|PUBLICIDADE", "Publicidade, Frutos, Risco e Benfeitorias"),
    (r"AUSUCAPIAO|ASCAPIDO|ASUCAPIAO", "A Usucapiao"),
]


@dataclass
class Section:
    page: int
    title: str


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower())
    return cleaned.strip("-") or "section"


def normalize_text(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def compact_text(text: str, limit: int = 260) -> str:
    text = normalize_text(text).replace("\n", " ")
    text = re.sub(r"\s+", " ", text)
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


def discover_sections(doc: fitz.Document) -> list[Section]:
    found: list[Section] = []
    seen: set[str] = set()
    for page_index in range(doc.page_count):
        text = normalize_text(doc[page_index].get_text())
        if not text:
            continue
        probe = text[:3500]
        for pattern, title in SECTION_PATTERNS:
            if title in seen:
                continue
            if re.search(pattern, probe, re.IGNORECASE):
                found.append(Section(page=page_index + 1, title=title))
                seen.add(title)
    return sorted(found, key=lambda item: item.page)


def nearest_section(page_number: int, sections: list[Section]) -> str:
    active = "Leitura Integral"
    for section in sections:
        if section.page <= page_number:
            active = section.title
        else:
            break
    return active


def render_page_image(page: fitz.Page, output_path: Path) -> None:
    matrix = fitz.Matrix(1.35, 1.35)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    pix.pil_save(output_path, format="JPEG", quality=76, optimize=True, progressive=True)


def build_site() -> None:
    SITE_DIR.mkdir(exist_ok=True)
    ASSETS_DIR.mkdir(exist_ok=True)
    PAGES_DIR.mkdir(exist_ok=True)

    doc = fitz.open(PDF_PATH)
    sections = discover_sections(doc)

    page_records = []
    for page_number in range(1, doc.page_count + 1):
        page = doc[page_number - 1]
        image_name = f"page-{page_number:03d}.jpg"
        image_path = PAGES_DIR / image_name
        if not image_path.exists():
            render_page_image(page, image_path)

        text = normalize_text(page.get_text())
        page_records.append(
            {
                "page": page_number,
                "image": f"assets/pages/{image_name}",
                "text": text,
                "snippet": compact_text(text),
                "section": nearest_section(page_number, sections),
            }
        )

    shutil.copyfile(PDF_PATH, ORIGINAL_PDF)

    meta = {
        "title": "A Posse",
        "subtitle": "PDF 转为可公网访问的 HTML5 学术阅读站",
        "pageCount": doc.page_count,
        "pdfSizeMB": round(PDF_PATH.stat().st_size / (1024 * 1024), 1),
        "sections": [{"page": s.page, "title": s.title, "slug": slugify(s.title)} for s in sections],
    }

    html_output = render_html(meta, page_records)
    (SITE_DIR / "index.html").write_text(html_output, encoding="utf-8")


def render_html(meta: dict, page_records: list[dict]) -> str:
    sections = meta["sections"]
    section_lookup = {item["page"]: item for item in sections}

    nav_items = "\n".join(
        f'<a href="#section-{item["slug"]}"><span>{item["title"]}</span><strong>p.{item["page"]}</strong></a>'
        for item in sections
    )

    page_cards = []
    for record in page_records:
        markers = []
        if record["page"] in section_lookup:
            item = section_lookup[record["page"]]
            markers.append(
                f"""
                <section class="section-marker" id="section-{item['slug']}">
                  <div class="section-chip">Section</div>
                  <h2>{html.escape(item['title'])}</h2>
                  <p>从这里开始进入 <strong>{html.escape(item['title'])}</strong> 相关内容，保留原始页式排版，并附带 OCR 文本层。</p>
                </section>
                """
            )

        escaped_text = html.escape(record["text"])
        page_cards.append(
            f"""
            {''.join(markers)}
            <article class="folio" id="page-{record['page']:03d}" data-search="{html.escape((record['section'] + ' ' + record['text']).lower())}">
              <header class="folio-head">
                <div>
                  <p class="eyebrow">{html.escape(record['section'])}</p>
                  <h3>Page {record['page']:03d}</h3>
                </div>
                <a class="jump-link" href="#page-{record['page']:03d}">#{record['page']:03d}</a>
              </header>
              <p class="snippet">{html.escape(record['snippet'] or '原页图像与 OCR 文本。')}</p>
              <figure class="page-figure">
                <button class="page-zoom" type="button" data-image="{record['image']}" data-page="{record['page']:03d}">
                  <img loading="lazy" src="{record['image']}" alt="Page {record['page']:03d}" />
                </button>
                <figcaption>点击页面可放大查看。为保证公网可读性，正文主视图保留原页式排版。</figcaption>
              </figure>
              <details class="ocr-panel">
                <summary>查看 OCR 文本</summary>
                <pre>{escaped_text}</pre>
              </details>
            </article>
            """
        )

    data_json = json.dumps(
        {
            "pageCount": meta["pageCount"],
            "sections": sections,
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(meta['title'])}</title>
  <meta name="description" content="将学术 PDF 转为可公网访问的 HTML5 长文阅读站，保留原始版面与 OCR 文本。" />
  <style>
    :root {{
      --bg: #f6f0e4;
      --paper: rgba(255, 250, 242, 0.9);
      --paper-strong: #fffdf8;
      --ink: #201814;
      --muted: #66594f;
      --line: rgba(32, 24, 20, 0.12);
      --accent: #a0492c;
      --accent-soft: rgba(160, 73, 44, 0.12);
      --shadow: 0 24px 80px rgba(67, 41, 20, 0.14);
      --radius: 24px;
      --sidebar: 320px;
    }}
    * {{
      box-sizing: border-box;
    }}
    html {{
      scroll-behavior: smooth;
    }}
    body {{
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(202, 124, 73, 0.22), transparent 28%),
        radial-gradient(circle at right 20%, rgba(115, 89, 58, 0.18), transparent 20%),
        linear-gradient(180deg, #f8f2e7 0%, #efe5d4 48%, #eadfce 100%);
      font-family: "Palatino Linotype", "Book Antiqua", "Source Serif 4", Georgia, serif;
      line-height: 1.6;
    }}
    body::before {{
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image:
        linear-gradient(rgba(32, 24, 20, 0.015) 1px, transparent 1px),
        linear-gradient(90deg, rgba(32, 24, 20, 0.015) 1px, transparent 1px);
      background-size: 36px 36px;
      mask-image: linear-gradient(180deg, rgba(0,0,0,.65), transparent 85%);
    }}
    .progress {{
      position: fixed;
      inset: 0 0 auto;
      width: 100%;
      height: 6px;
      z-index: 40;
      appearance: none;
      border: 0;
      background: transparent;
    }}
    .progress::-webkit-progress-bar {{
      background: transparent;
    }}
    .progress::-webkit-progress-value {{
      background: linear-gradient(90deg, #b7532f, #e2a14c);
    }}
    .layout {{
      display: grid;
      grid-template-columns: minmax(260px, var(--sidebar)) minmax(0, 1fr);
      gap: 28px;
      max-width: 1680px;
      margin: 0 auto;
      padding: 28px;
    }}
    .sidebar {{
      position: sticky;
      top: 20px;
      align-self: start;
      max-height: calc(100vh - 40px);
      overflow: auto;
      padding: 26px 22px;
      border: 1px solid var(--line);
      border-radius: 28px;
      background: rgba(255, 249, 240, 0.82);
      backdrop-filter: blur(18px);
      box-shadow: var(--shadow);
    }}
    .brand {{
      margin-bottom: 22px;
    }}
    .brand p {{
      margin: 0;
      color: var(--muted);
      font-size: 0.94rem;
    }}
    .brand h1 {{
      margin: 8px 0 12px;
      font-size: clamp(2rem, 3vw, 3rem);
      line-height: 0.95;
      letter-spacing: -0.04em;
    }}
    .badge-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 16px 0 20px;
    }}
    .badge {{
      padding: 8px 12px;
      border: 1px solid rgba(160, 73, 44, 0.16);
      border-radius: 999px;
      background: var(--accent-soft);
      font-size: 0.88rem;
    }}
    .lead {{
      margin: 0 0 20px;
      color: #3d3028;
    }}
    .sidebar-actions {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-bottom: 20px;
    }}
    .button {{
      display: inline-flex;
      justify-content: center;
      align-items: center;
      gap: 8px;
      min-height: 44px;
      padding: 10px 14px;
      border-radius: 14px;
      border: 1px solid var(--line);
      color: var(--ink);
      text-decoration: none;
      background: var(--paper-strong);
    }}
    .button.primary {{
      border-color: rgba(160, 73, 44, 0.28);
      background: linear-gradient(135deg, #b7532f, #d98a44);
      color: white;
    }}
    .search {{
      width: 100%;
      min-height: 48px;
      margin: 0 0 18px;
      padding: 0 14px;
      border: 1px solid var(--line);
      border-radius: 14px;
      background: rgba(255,255,255,0.7);
      font: inherit;
    }}
    .toc {{
      display: grid;
      gap: 8px;
    }}
    .toc a {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 14px;
      border-radius: 16px;
      color: inherit;
      text-decoration: none;
      background: rgba(255,255,255,0.42);
      border: 1px solid transparent;
    }}
    .toc a:hover,
    .toc a:focus-visible {{
      border-color: rgba(160, 73, 44, 0.18);
      background: rgba(255,255,255,0.88);
      outline: none;
    }}
    .toc span {{
      font-size: 0.95rem;
    }}
    .toc strong {{
      color: var(--muted);
      font-size: 0.88rem;
      white-space: nowrap;
    }}
    .content {{
      min-width: 0;
    }}
    .hero {{
      position: relative;
      overflow: hidden;
      margin-bottom: 22px;
      padding: 34px;
      border: 1px solid var(--line);
      border-radius: 32px;
      background:
        linear-gradient(135deg, rgba(255,255,255,.94), rgba(251,241,228,.86)),
        radial-gradient(circle at top right, rgba(160,73,44,.18), transparent 25%);
      box-shadow: var(--shadow);
    }}
    .hero::after {{
      content: "A POSSE";
      position: absolute;
      right: -12px;
      top: -24px;
      font-size: clamp(3rem, 11vw, 10rem);
      line-height: 1;
      letter-spacing: 0.04em;
      color: rgba(160, 73, 44, 0.08);
      pointer-events: none;
    }}
    .hero h2 {{
      margin: 0 0 12px;
      font-size: clamp(2.2rem, 5vw, 4.6rem);
      line-height: 0.95;
      letter-spacing: -0.05em;
      max-width: 10ch;
    }}
    .hero p {{
      max-width: 72ch;
      margin: 0;
      color: #493930;
    }}
    .stream {{
      display: grid;
      gap: 20px;
    }}
    .section-marker,
    .folio {{
      border: 1px solid var(--line);
      border-radius: var(--radius);
      background: var(--paper);
      backdrop-filter: blur(12px);
      box-shadow: var(--shadow);
    }}
    .section-marker {{
      padding: 26px 28px;
      scroll-margin-top: 18px;
    }}
    .section-chip {{
      display: inline-block;
      margin-bottom: 10px;
      padding: 6px 10px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 0.76rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }}
    .section-marker h2 {{
      margin: 0 0 10px;
      font-size: clamp(1.8rem, 4vw, 2.8rem);
      line-height: 1;
      letter-spacing: -0.04em;
    }}
    .section-marker p {{
      margin: 0;
      color: var(--muted);
      max-width: 70ch;
    }}
    .folio {{
      padding: 20px;
      scroll-margin-top: 18px;
    }}
    .folio-head {{
      display: flex;
      justify-content: space-between;
      gap: 16px;
      align-items: start;
      margin-bottom: 10px;
    }}
    .eyebrow {{
      margin: 0;
      color: var(--accent);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-size: 0.76rem;
    }}
    .folio h3 {{
      margin: 4px 0 0;
      font-size: clamp(1.4rem, 3vw, 2rem);
      line-height: 1;
    }}
    .jump-link {{
      color: var(--muted);
      text-decoration: none;
    }}
    .snippet {{
      margin: 0 0 16px;
      color: #44362d;
    }}
    .page-figure {{
      margin: 0;
    }}
    .page-zoom {{
      width: 100%;
      padding: 0;
      border: 0;
      background: transparent;
      cursor: zoom-in;
    }}
    .page-figure img {{
      display: block;
      width: 100%;
      height: auto;
      border-radius: 18px;
      border: 1px solid rgba(0,0,0,0.08);
      background: #f2ece5;
    }}
    .page-figure figcaption {{
      margin-top: 10px;
      color: var(--muted);
      font-size: 0.92rem;
    }}
    .ocr-panel {{
      margin-top: 16px;
      padding: 0 0 4px;
      border-top: 1px solid var(--line);
    }}
    .ocr-panel summary {{
      cursor: pointer;
      padding: 14px 0 10px;
      color: var(--accent);
      font-weight: 700;
    }}
    .ocr-panel pre {{
      margin: 0;
      padding: 16px;
      overflow: auto;
      border-radius: 16px;
      background: rgba(248, 244, 238, 0.92);
      color: #322924;
      white-space: pre-wrap;
      word-break: break-word;
      font-family: "Iowan Old Style", "Source Serif 4", Georgia, serif;
    }}
    .empty-state {{
      display: none;
      padding: 24px;
      border: 1px dashed rgba(160, 73, 44, 0.3);
      border-radius: 24px;
      background: rgba(255,255,255,0.52);
      color: var(--muted);
      text-align: center;
    }}
    dialog {{
      width: min(1200px, calc(100vw - 24px));
      padding: 0;
      border: 0;
      border-radius: 24px;
      background: rgba(24, 17, 13, 0.92);
      color: white;
    }}
    dialog::backdrop {{
      background: rgba(16, 11, 9, 0.72);
      backdrop-filter: blur(10px);
    }}
    .lightbox {{
      padding: 18px;
    }}
    .lightbox-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }}
    .lightbox button {{
      min-width: 44px;
      min-height: 44px;
      border: 1px solid rgba(255,255,255,0.18);
      border-radius: 12px;
      color: white;
      background: rgba(255,255,255,0.06);
      font: inherit;
      cursor: pointer;
    }}
    .lightbox img {{
      display: block;
      max-width: 100%;
      max-height: calc(100vh - 140px);
      margin: 0 auto;
      border-radius: 16px;
      background: white;
    }}
    @media (max-width: 1080px) {{
      .layout {{
        grid-template-columns: 1fr;
      }}
      .sidebar {{
        position: static;
        max-height: none;
      }}
    }}
    @media (max-width: 720px) {{
      .layout {{
        padding: 16px;
      }}
      .hero,
      .section-marker,
      .folio,
      .sidebar {{
        border-radius: 22px;
      }}
      .sidebar-actions {{
        grid-template-columns: 1fr;
      }}
      .folio {{
        padding: 16px;
      }}
      .hero {{
        padding: 24px;
      }}
    }}
  </style>
</head>
<body>
  <progress class="progress" max="100" value="0" aria-label="Reading progress"></progress>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <p>{html.escape(meta['subtitle'])}</p>
        <h1>{html.escape(meta['title'])}</h1>
      </div>
      <div class="badge-row">
        <span class="badge">{meta['pageCount']} pages</span>
        <span class="badge">{meta['pdfSizeMB']} MB PDF</span>
        <span class="badge">HTML5 reader</span>
      </div>
      <p class="lead">这个页面保留原始页式排版，适合长篇学术文本的公网阅读；同时提供 OCR 文本层、目录跳转、站内搜索和原 PDF 下载。</p>
      <div class="sidebar-actions">
        <a class="button primary" href="{ORIGINAL_PDF.relative_to(SITE_DIR).as_posix()}" target="_blank" rel="noreferrer">下载 PDF</a>
        <a class="button" href="#page-001">开始阅读</a>
      </div>
      <input id="search" class="search" type="search" placeholder="搜索页码或 OCR 文本..." aria-label="搜索页面" />
      <nav class="toc" aria-label="Table of contents">
        {nav_items}
      </nav>
    </aside>
    <main class="content">
      <section class="hero">
        <h2>把 PDF 变成可公网访问的长文阅读站</h2>
        <p>版面主视图直接来自原始 PDF 页面渲染，避免复杂学术排版在重流式 HTML 中失真；目录和 OCR 文本层则提供更强的导航、复制和检索能力。这种组合比简单嵌入 PDF 更适合 GitHub Pages 上的公开阅读。</p>
      </section>
      <section class="stream" id="stream">
        {''.join(page_cards)}
      </section>
      <p class="empty-state" id="empty-state">没有匹配结果。可以尝试更短的关键词，或直接通过左侧目录跳到对应章节。</p>
    </main>
  </div>
  <dialog id="lightbox">
    <div class="lightbox">
      <div class="lightbox-head">
        <strong id="lightbox-title">Page</strong>
        <button type="button" id="lightbox-close" aria-label="Close">Close</button>
      </div>
      <img id="lightbox-image" alt="" />
    </div>
  </dialog>
  <script>
    const meta = {data_json};
    const cards = [...document.querySelectorAll('.folio')];
    const searchInput = document.getElementById('search');
    const emptyState = document.getElementById('empty-state');
    const progress = document.querySelector('.progress');
    const lightbox = document.getElementById('lightbox');
    const lightboxImage = document.getElementById('lightbox-image');
    const lightboxTitle = document.getElementById('lightbox-title');
    const closeButton = document.getElementById('lightbox-close');

    const updateProgress = () => {{
      const total = document.documentElement.scrollHeight - window.innerHeight;
      const current = Math.max(window.scrollY, 0);
      const value = total > 0 ? Math.min(100, (current / total) * 100) : 0;
      progress.value = value;
    }};

    const filterCards = () => {{
      const query = searchInput.value.trim().toLowerCase();
      let visible = 0;
      cards.forEach((card) => {{
        const match = !query || card.dataset.search.includes(query) || card.id.includes(query);
        card.style.display = match ? '' : 'none';
        if (match) visible += 1;
      }});
      emptyState.style.display = visible ? 'none' : 'block';
    }};

    document.querySelectorAll('.page-zoom').forEach((button) => {{
      button.addEventListener('click', () => {{
        lightboxImage.src = button.dataset.image;
        lightboxImage.alt = 'Page ' + button.dataset.page;
        lightboxTitle.textContent = 'Page ' + button.dataset.page;
        lightbox.showModal();
      }});
    }});

    closeButton.addEventListener('click', () => lightbox.close());
    lightbox.addEventListener('click', (event) => {{
      const bounds = lightbox.getBoundingClientRect();
      const inDialog =
        event.clientX >= bounds.left &&
        event.clientX <= bounds.right &&
        event.clientY >= bounds.top &&
        event.clientY <= bounds.bottom;
      if (!inDialog) lightbox.close();
    }});

    searchInput.addEventListener('input', filterCards);
    window.addEventListener('scroll', updateProgress, {{ passive: true }});
    window.addEventListener('load', updateProgress);
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    build_site()
