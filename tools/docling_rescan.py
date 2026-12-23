# -*- coding: utf-8 -*-
"""Перегон PDF → markdown + сайдкар координат формул и картинок (Docling).

Зачем: первый прогон (C:\\BazaSnipMD\\docling-server\\direct_batch.py) сохранял
только markdown — формулы превратились в стабы `<!-- formula-not-decoded -->`
без координат. Этот скрипт повторяет конвертацию с ТОЙ ЖЕ конфигурацией
пайплайна, но дополнительно обходит структуру DoclingDocument и пишет
сайдкар с bbox каждой формулы/картинки. По этим координатам sp-builder
вырезает области из исходного PDF (formula_crops.py) — без повторного
запуска Docling.

Выход (staging, старый корпус не трогаем до гейта качества):
  normative-md-new/<stem>.md          — свежий markdown
  normative-md-new/crops/<stem>.json  — сайдкар координат

Запуск:
  python tools/docling_rescan.py --report sp-html/build-report.json --threads 4
  python tools/docling_rescan.py --file "SP_106" --threads 4
  python tools/docling_rescan.py --limit 5 --small-first
  python tools/docling_rescan.py --new --threads 8      # только докачанные PDF

Прогресс в normative-md-new/.progress.json — прерванный прогон продолжается
с места остановки (ключ — md5 исходного PDF, как в direct_batch.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "downloads_faufcc"
OUT_DIR = ROOT / "normative-md-new"
CROPS_DIR = OUT_DIR / "crops"
TMP_DIR = ROOT / "tmp_chunks"
PROGRESS_FILE = OUT_DIR / ".progress.json"

# как в первом прогоне: >40 стр. режем pikepdf'ом (иначе std::bad_alloc)
CHUNK_PAGES = 40

FORMULA_STUB = "<!-- formula-not-decoded -->"
IMAGE_STUB = "<!-- image -->"


# ── Docling: конвертер и обход структуры ─────────────────────────────────────

def make_converter(threads: int):
    """Та же конфигурация, что у первого прогона (direct_batch.py) —
    иначе разметка/порядок элементов поплывут относительно ожиданий."""
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.datamodel.accelerator_options import AcceleratorOptions

    opts = PdfPipelineOptions()
    opts.do_ocr = False
    opts.do_table_structure = True
    opts.table_structure_options.do_cell_matching = True
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    opts.accelerator_options = AcceleratorOptions(num_threads=threads, device="cpu")
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


def _bbox_top_left(prov, doc):
    """bbox прова в top-left координатах + размер страницы (внутри чанка)."""
    page = doc.pages.get(prov.page_no)
    if page is None:
        return None, None
    size = page.size
    bb = prov.bbox
    try:
        bb = bb.to_top_left_origin(size.height)  # no-op если уже top-left
    except Exception:
        pass
    return [round(bb.l, 2), round(bb.t, 2), round(bb.r, 2), round(bb.b, 2)], size


def collect_items(doc) -> tuple[list[dict], list[dict], dict[int, dict]]:
    """Формулы-стабы и картинки чанка в порядке чтения.

    Контракт сериализатора (docling_core/transforms/serializer/markdown.py,
    ветка FormulaItem): стаб `<!-- formula-not-decoded -->` эмитится только
    при пустом text И НЕпустом orig; пустые text+orig не дают в md ничего.
    Возвращает (formulas, pictures, pages) с страницами ВНУТРИ чанка.
    """
    from docling_core.types.doc import DocItemLabel

    formulas: list[dict] = []
    pictures: list[dict] = []
    pages: dict[int, dict] = {}

    for item, _level in doc.iterate_items():
        label = getattr(item, "label", None)
        if label == DocItemLabel.FORMULA:
            if (getattr(item, "text", "") or "").strip():
                continue  # декодированная формула ушла в md текстом, стаба нет
            if not getattr(item, "orig", ""):
                continue  # пустые text+orig: сериализатор не оставляет стаба
            kind_list = formulas
        elif label == DocItemLabel.PICTURE:
            kind_list = pictures
        else:
            continue

        provs = list(getattr(item, "prov", None) or [])
        if not provs:
            # элемент без координат: в md стаб есть, кропнуть нечем —
            # запись сохраняем ради сквозной нумерации
            kind_list.append({"page": None, "bbox": None})
            continue

        # мульти-prov на одной странице → объединяем; на разных → первый
        prov = provs[0]
        bbox, size = _bbox_top_left(prov, doc)
        if bbox is not None and len(provs) > 1:
            for p2 in provs[1:]:
                if p2.page_no != prov.page_no:
                    continue
                b2, _ = _bbox_top_left(p2, doc)
                if b2:
                    bbox = [min(bbox[0], b2[0]), min(bbox[1], b2[1]),
                            max(bbox[2], b2[2]), max(bbox[3], b2[3])]
        if bbox is None:
            kind_list.append({"page": None, "bbox": None})
            continue
        pages[prov.page_no] = {"width": round(size.width, 2),
                               "height": round(size.height, 2)}
        kind_list.append({"page": prov.page_no, "bbox": bbox})

    return formulas, pictures, pages


# ── Конвертация одного PDF (с чанкингом) ─────────────────────────────────────

def convert_pdf(converter, pdf_path: Path) -> dict:
    import pikepdf

    t0 = time.time()
    src = pikepdf.open(str(pdf_path))
    total_pages = len(src.pages)

    chunks: list[tuple[int, Path, bool]] = []  # (start_0based, path, is_tmp)
    if total_pages <= CHUNK_PAGES:
        chunks.append((0, pdf_path, False))
    else:
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        for start in range(0, total_pages, CHUNK_PAGES):
            end = min(start + CHUNK_PAGES, total_pages)
            dst = pikepdf.new()
            for i in range(start, end):
                dst.pages.append(src.pages[i])
            cp = TMP_DIR / f"{pdf_path.stem}_p{start + 1}-{end}.pdf"
            dst.save(str(cp))
            dst.close()
            chunks.append((start, cp, True))
    src.close()

    md_parts: list[str] = []
    formulas: list[dict] = []
    pictures: list[dict] = []
    pages: dict[str, dict] = {}
    warnings: list[str] = []

    try:
        for start, cpath, _is_tmp in chunks:
            result = converter.convert(str(cpath))
            doc = result.document
            md = doc.export_to_markdown()
            md_parts.append(md)

            f_items, p_items, ch_pages = collect_items(doc)
            # валидация консистентности: стабы в md чанка == элементы структуры
            f_stubs = md.count(FORMULA_STUB)
            i_stubs = md.count(IMAGE_STUB)
            if f_stubs != len(f_items):
                warnings.append(f"chunk@p{start + 1}: formula stubs md={f_stubs} "
                                f"items={len(f_items)}")
            if i_stubs != len(p_items):
                warnings.append(f"chunk@p{start + 1}: image stubs md={i_stubs} "
                                f"items={len(p_items)}")
            # страницы чанка → абсолютные (1-based) страницы PDF
            for rec in f_items:
                if rec["page"] is not None:
                    rec["page"] = start + rec["page"]
                formulas.append(rec)
            for rec in p_items:
                if rec["page"] is not None:
                    rec["page"] = start + rec["page"]
                pictures.append(rec)
            for pno, size in ch_pages.items():
                pages[str(start + pno)] = size
    finally:
        for _start, cpath, is_tmp in chunks:
            if is_tmp:
                try:
                    os.unlink(cpath)
                except OSError:
                    pass

    markdown = "\n\n".join(md_parts)
    for n, rec in enumerate(formulas, 1):
        rec_n = {"n": n}
        rec_n.update(rec)
        formulas[n - 1] = rec_n
    for n, rec in enumerate(pictures, 1):
        rec_n = {"n": n}
        rec_n.update(rec)
        pictures[n - 1] = rec_n

    # финальная сверка по всему документу
    total_f = markdown.count(FORMULA_STUB)
    total_i = markdown.count(IMAGE_STUB)
    if total_f != len(formulas):
        warnings.append(f"doc: formula stubs md={total_f} items={len(formulas)}")
    if total_i != len(pictures):
        warnings.append(f"doc: image stubs md={total_i} items={len(pictures)}")

    return {
        "markdown": markdown,
        "sidecar": {
            "sourcePdf": pdf_path.name,
            "doclingVersion": _docling_version(),
            "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "totalPages": total_pages,
            "pages": pages,
            "formulas": formulas,
            "pictures": pictures,
            "counts": {"formulaStubsMd": total_f, "imageStubsMd": total_i},
            "warnings": warnings,
        },
        "num_pages": total_pages,
        "chunks": len(chunks),
        "time_s": round(time.time() - t0, 1),
    }


def _docling_version() -> str:
    try:
        from importlib.metadata import version
        return version("docling")
    except Exception:
        return "unknown"


# ── Отбор документов ─────────────────────────────────────────────────────────

def select_pdfs(args) -> list[Path]:
    if args.new:
        # докачанные PDF (tools/fetch_faufcc.py): есть файл, но нет markdown в корпусе
        corpus = ROOT / "normative-md"
        pdfs = [p for p in PDF_DIR.glob("*.pdf")
                if not (corpus / f"{p.stem}.md").exists()]
        if not pdfs:
            sys.exit("[i] новых PDF нет: у каждого есть markdown в normative-md/")
        return sorted(pdfs, key=lambda p: p.stat().st_size) if args.small_first \
            else sorted(pdfs, key=lambda p: p.name)

    if args.file:
        matches = sorted(PDF_DIR.glob(f"*{args.file}*.pdf"))
        if not matches:
            sys.exit(f"[x] нет PDF по маске '{args.file}' в {PDF_DIR}")
        return matches

    if args.report:
        rep = json.loads(Path(args.report).read_text(encoding="utf-8"))
        stems = []
        for d in rep.get("docs", []):
            unresolved = d.get("imageStubs", 0) - d.get("imagesResolved", 0)
            if d.get("formulaStubs", 0) > 0 or unresolved > 0:
                stems.append(Path(d["file"]).stem)
        pdfs, missing = [], []
        for stem in stems:
            p = PDF_DIR / f"{stem}.pdf"
            (pdfs if p.exists() else missing).append(p if p.exists() else stem)
        if missing:
            print(f"[!] нет PDF для {len(missing)} доков из отчёта — пропущены")
        return sorted(pdfs, key=lambda p: p.stat().st_size) if args.small_first \
            else sorted(pdfs, key=lambda p: p.name)

    pdfs = list(PDF_DIR.glob("*.pdf"))
    return sorted(pdfs, key=lambda p: p.stat().st_size) if args.small_first \
        else sorted(pdfs, key=lambda p: p.name)


# ── Прогресс ─────────────────────────────────────────────────────────────────

def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {}


def save_progress(progress: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(
        json.dumps(progress, ensure_ascii=False, indent=1), encoding="utf-8")


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    global CHUNK_PAGES
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="Перегон PDF → md + сайдкар координат")
    ap.add_argument("--report", help="build-report.json: перегнать только доки "
                                     "с потерянными формулами/картинками")
    ap.add_argument("--file", help="маска имени PDF (подстрока)")
    ap.add_argument("--new", action="store_true",
                    help="только PDF, которых ещё нет в normative-md/")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="перезаписать готовое")
    ap.add_argument("--small-first", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--chunk-pages", type=int, default=CHUNK_PAGES,
                    help="страниц на чанк (меньше — меньше памяти, "
                         "спасает от std::bad_alloc на тяжёлых страницах)")
    args = ap.parse_args()
    CHUNK_PAGES = args.chunk_pages

    pdfs = select_pdfs(args)
    if args.skip:
        pdfs = pdfs[args.skip:]
    if args.limit:
        pdfs = pdfs[:args.limit]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CROPS_DIR.mkdir(parents=True, exist_ok=True)
    progress = load_progress()

    total = len(pdfs)
    print(f"PDF: {total} | threads={args.threads} | chunk={CHUNK_PAGES}p")
    print(f"Выход: {OUT_DIR}")
    print(f"Старт: {time.strftime('%H:%M:%S')}", flush=True)

    converter = make_converter(args.threads)

    stats = {"ok": 0, "failed": 0, "skipped": 0, "formulas": 0, "pictures": 0,
             "warn_docs": 0}
    t_start = time.time()

    for i, pdf_path in enumerate(pdfs, 1):
        name = pdf_path.stem
        out_md = OUT_DIR / f"{name}.md"
        out_sc = CROPS_DIR / f"{name}.json"
        file_hash = hashlib.md5(pdf_path.read_bytes()).hexdigest()

        entry = progress.get(file_hash)
        if (not args.force and entry and "error" not in entry
                and out_md.exists() and out_sc.exists()):
            stats["skipped"] += 1
            continue

        size_kb = pdf_path.stat().st_size // 1024
        print(f"[{i}/{total}] {name[:60]} ({size_kb}KB) ", end="", flush=True)
        try:
            result = convert_pdf(converter, pdf_path)
            out_md.write_text(result["markdown"], encoding="utf-8")
            sc = result["sidecar"]
            out_sc.write_text(json.dumps(sc, ensure_ascii=False, indent=1),
                              encoding="utf-8")
            nf, np_ = len(sc["formulas"]), len(sc["pictures"])
            stats["ok"] += 1
            stats["formulas"] += nf
            stats["pictures"] += np_
            warn = ""
            if sc["warnings"]:
                stats["warn_docs"] += 1
                warn = f" WARN×{len(sc['warnings'])}"
            progress[file_hash] = {
                "name": name, "pages": result["num_pages"],
                "chunks": result["chunks"], "formulas": nf, "pictures": np_,
                "warnings": len(sc["warnings"]), "time_s": result["time_s"],
            }
            save_progress(progress)
            print(f"-> {result['num_pages']}p f={nf} pic={np_} "
                  f"{result['time_s']:.0f}s{warn}", flush=True)
        except Exception as e:
            stats["failed"] += 1
            progress[file_hash] = {"name": name, "error": str(e)[:300]}
            save_progress(progress)
            print(f"FAIL: {str(e)[:120]}", flush=True)

        if i % 5 == 0:
            done = stats["ok"] + stats["failed"]
            elapsed = time.time() - t_start
            rate = done / elapsed * 60 if elapsed > 0 and done else 0
            eta = (total - i) / rate if rate > 0 else 0
            print(f"  [{time.strftime('%H:%M:%S')}] {i}/{total} | "
                  f"ok={stats['ok']} fail={stats['failed']} "
                  f"skip={stats['skipped']} | {rate:.2f}/мин | ETA {eta:.0f} мин",
                  flush=True)

    elapsed = time.time() - t_start
    print("\n" + "=" * 60)
    print(f"ГОТОВО. ok={stats['ok']} fail={stats['failed']} skip={stats['skipped']} "
          f"warn-docs={stats['warn_docs']}")
    print(f"Формул: {stats['formulas']} | Картинок: {stats['pictures']}")
    print(f"Время: {elapsed / 60:.1f} мин ({elapsed / 3600:.2f} ч)")
    print(f"Выход: {OUT_DIR}")


if __name__ == "__main__":
    main()
