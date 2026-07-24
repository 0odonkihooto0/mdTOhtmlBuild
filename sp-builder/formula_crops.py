# -*- coding: utf-8 -*-
"""Вырезки формул и рисунков из исходного PDF по координатам сайдкара.

Сайдкар (normative-md*/crops/<stem>.json) создаёт tools/docling_rescan.py:
для каждого стаба `<!-- formula-not-decoded -->` и `<!-- image -->` там
записаны страница и bbox (top-left origin, координаты страницы PDF).
Здесь области рендерятся в картинки через PyMuPDF — билд НЕ требует docling.

Формулы → img/<slug>/formula-N.png (grayscale: штриховая типографика).
Рисунки → img/<slug>/pic-N.jpg (в т.ч. векторные схемы, которые
извлечение растров по xref в pdf_images.py не видит).

Именование pic-N намеренно отличается от fig-N легаси-пайплайна
(pdf_images.extract_images кэширует fig-*); при активном сайдкаре
легаси-файлы fig-* удаляются, чтобы не уезжали осиротевшими на сайт.
"""
from __future__ import annotations

import json
from pathlib import Path

FORMULA_ZOOM = 2.5      # ~180 DPI — чёткие индексы и греческие буквы
PICTURE_ZOOM = 2.0
PADDING_PT = 4.0        # воздух вокруг bbox, в пунктах PDF
MAX_OUT_WIDTH = 1400    # бюджет ширины растра (как в pdf_images)
JPEG_QUALITY = 82
MIN_DIM_PT = 3.0        # вырожденные bbox пропускаем → честная плашка


def load_sidecar(md_path: Path) -> dict | None:
    """Сайдкар лежит рядом с md: <папка md>/crops/<stem>.json."""
    sc_path = md_path.parent / "crops" / f"{md_path.stem}.json"
    if not sc_path.exists():
        return None
    try:
        return json.loads(sc_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"[!] сайдкар не читается ({sc_path.name}: {e}) — fallback на плашки")
        return None


def _usable(sidecar: dict, kind: str, stub_count: int) -> bool:
    """Доверяем сопоставлению по порядку только при точном совпадении числа
    стабов в md с числом элементов сайдкара и отсутствии предупреждений
    конвертации этого типа — иначе вырезка №5 может встать на место №6."""
    items = sidecar.get(kind) or []
    md_key = "formulaStubsMd" if kind == "formulas" else "imageStubsMd"
    warn_key = "formula" if kind == "formulas" else "image"
    if len(items) != stub_count:
        print(f"[!] сайдкар/{kind}: элементов {len(items)}, стабов в md {stub_count} "
              f"— тип уходит в плашки")
        return False
    if sidecar.get("counts", {}).get(md_key, len(items)) != stub_count:
        print(f"[!] сайдкар/{kind}: md изменился после генерации сайдкара "
              f"— тип уходит в плашки")
        return False
    for w in sidecar.get("warnings") or []:
        if warn_key in w:
            print(f"[!] сайдкар/{kind}: предупреждение конвертации ({w}) "
                  f"— тип уходит в плашки")
            return False
    return True


def _mappable(items: list[dict]) -> list[dict]:
    return [rec for rec in items if rec.get("page") and rec.get("bbox")]


def resolve_crops(md_path: Path, pdf_dir: Path | None, out_dir: Path,
                  slug: str, formula_stubs: int, image_stubs: int,
                  sidecar: dict) -> tuple[dict[int, str], dict[int, str]]:
    """Стаб №n → относительный путь вырезки. Пустой dict — деградация в плашки."""
    f_ok = formula_stubs > 0 and _usable(sidecar, "formulas", formula_stubs)
    p_ok = image_stubs > 0 and _usable(sidecar, "pictures", image_stubs)
    if not f_ok and not p_ok:
        return {}, {}

    if pdf_dir is None:
        print("[!] нет папки PDF — вырезки невозможны, останутся плашки")
        return {}, {}
    pdf = pdf_dir / (md_path.stem + ".pdf")
    if not pdf.exists():
        print(f"[!] PDF не найден: {pdf.name} — останутся плашки")
        return {}, {}
    try:
        import fitz  # PyMuPDF
    except ImportError:
        print("[!] pymupdf не установлен (pip install pymupdf) — останутся плашки")
        return {}, {}

    img_dir = out_dir / "img" / slug
    f_items = _mappable(sidecar["formulas"]) if f_ok else []
    p_items = _mappable(sidecar["pictures"]) if p_ok else []

    # легаси-файлы xref-пайплайна не должны уехать осиротевшими на сайт
    if img_dir.is_dir():
        for legacy in img_dir.glob("fig-*"):
            legacy.unlink(missing_ok=True)

    def rel(name: str) -> str:
        return f"img/{slug}/{name}"

    # кэш: PDF и сайдкар не меняются между сборками — переиспользуем готовое
    f_map = {rec["n"]: rel(f"formula-{rec['n']}.png") for rec in f_items}
    p_map = {rec["n"]: rel(f"pic-{rec['n']}.jpg") for rec in p_items}
    if all((out_dir / p).exists() for p in list(f_map.values()) + list(p_map.values())):
        return f_map, p_map

    pages_meta = sidecar.get("pages") or {}
    doc = fitz.open(str(pdf))
    rendered_f: dict[int, str] = {}
    rendered_p: dict[int, str] = {}
    errors = 0
    try:
        img_dir.mkdir(parents=True, exist_ok=True)
        for kind, items, zoom0, mapping in (
                ("formula", f_items, FORMULA_ZOOM, rendered_f),
                ("pic", p_items, PICTURE_ZOOM, rendered_p)):
            for rec in items:
                n, page_no = rec["n"], rec["page"]
                if not (1 <= page_no <= doc.page_count):
                    continue
                try:
                    page = doc[page_no - 1]
                    meta = pages_meta.get(str(page_no)) or {}
                    sc_h = float(meta.get("height") or 0)
                    scale = (page.rect.height / sc_h) if sc_h > 0 else 1.0
                    l, t, r, b = (v * scale for v in rec["bbox"])
                    pad = PADDING_PT * scale
                    clip = fitz.Rect(
                        max(page.rect.x0, l - pad), max(page.rect.y0, t - pad),
                        min(page.rect.x1, r + pad), min(page.rect.y1, b + pad))
                    if clip.width < MIN_DIM_PT or clip.height < MIN_DIM_PT:
                        continue
                    zoom = zoom0
                    if clip.width * zoom > MAX_OUT_WIDTH:
                        zoom = max(1.0, MAX_OUT_WIDTH / clip.width)
                    cs = fitz.csGRAY if kind == "formula" else fitz.csRGB
                    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom),
                                          clip=clip, colorspace=cs, alpha=False)
                    if kind == "formula":
                        name = f"formula-{n}.png"
                        pix.save(str(img_dir / name))
                    else:
                        name = f"pic-{n}.jpg"
                        pix.save(str(img_dir / name), jpg_quality=JPEG_QUALITY)
                    mapping[n] = rel(name)
                except Exception as e:
                    errors += 1
                    if errors <= 3:
                        print(f"[!] вырезка {kind}-{n} (стр. {page_no}): {e}")
    finally:
        doc.close()
    if errors:
        print(f"[!] вырезки: {errors} ошибок рендера — эти места останутся плашками")
    return rendered_f, rendered_p
