# -*- coding: utf-8 -*-
"""Гейт качества нового корпуса и промоут принятых документов.

Сравнивает build-report стейдж-сборки (из normative-md-new) с базлайном
(текущий sp-html) per-doc. Свежий Docling мог отрендерить часть документов
хуже — такие остаются на старом md (с плашками) и попадают в список
ручного разбора.

Критерии reject (документ НЕ промоутится):
  - status == fail в стейдже
  - lostLines_new > lostLines_old + 3          (просели строки источника)
  - sections_new  < sections_old - 1           (потерялись разделы)
  - glossary_new  < glossary_old * 0.5         (развалился глоссарий)

Запуск:
  python sp-builder/build.py --all -i normative-md-new -o sp-html-stage
  python tools/compare_and_promote.py --old sp-html/build-report.json \
      --new sp-html-stage/build-report.json
  python tools/compare_and_promote.py ... --apply   # промоут md + сайдкаров
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "normative-md"
STAGING = ROOT / "normative-md-new"


def load_docs(report_path: Path) -> dict[str, dict]:
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    return {d["slug"]: d for d in rep["docs"] if "slug" in d}


def verdict(old: dict | None, new: dict) -> tuple[bool, str]:
    if new.get("status") == "fail":
        return False, f"fail: {new.get('error', '?')[:60]}"
    if old is None:
        return True, "новый документ (нет базлайна)"
    if new.get("lostLines", 0) > old.get("lostLines", 0) + 3:
        return False, f"lostLines {old.get('lostLines', 0)}→{new.get('lostLines', 0)}"
    if new.get("sections", 0) < old.get("sections", 0) - 1:
        return False, f"sections {old.get('sections', 0)}→{new.get('sections', 0)}"
    if new.get("glossary", 0) < old.get("glossary", 0) * 0.5:
        return False, f"glossary {old.get('glossary', 0)}→{new.get('glossary', 0)}"
    return True, ""


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Гейт и промоут нового корпуса")
    ap.add_argument("--old", default="sp-html/build-report.json")
    ap.add_argument("--new", default="sp-html-stage/build-report.json")
    ap.add_argument("--apply", action="store_true",
                    help="скопировать принятые md и сайдкары в normative-md/")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    old_docs = load_docs(ROOT / args.old)
    new_docs = load_docs(ROOT / args.new)

    accepted: list[dict] = []
    rejected: list[tuple[dict, str]] = []
    for slug, new in sorted(new_docs.items()):
        ok, why = verdict(old_docs.get(slug), new)
        (accepted.append(new) if ok else rejected.append((new, why)))

    tot_f = sum(d.get("formulaStubs", 0) for d in new_docs.values())
    res_f = sum(d.get("formulasResolved", 0) for d in accepted)
    tot_i = sum(d.get("imageStubs", 0) for d in new_docs.values())
    res_i = sum(d.get("imagesResolved", 0) for d in accepted)

    print(f"Документов в стейдже: {len(new_docs)}")
    print(f"Принято: {len(accepted)} | Отклонено: {len(rejected)}")
    print(f"Формулы (принятые доки): {res_f} вырезок / {tot_f} стабов всего")
    print(f"Картинки (принятые доки): {res_i} / {tot_i}")

    if rejected:
        print("\nОтклонённые (остаются на старом корпусе, ручной разбор):")
        for d, why in rejected:
            print(f"  [x] {d['slug']}: {why}")

    if args.verbose:
        print("\nПринятые:")
        for d in accepted:
            old = old_docs.get(d["slug"]) or {}
            print(f"  [✓] {d['slug']}: формулы {d.get('formulasResolved', 0)}"
                  f"/{d.get('formulaStubs', 0)}, картинки {d.get('imagesResolved', 0)}"
                  f"/{d.get('imageStubs', 0)}, lostLines "
                  f"{old.get('lostLines', '?')}→{d.get('lostLines', 0)}")

    if not args.apply:
        print("\n(сухой прогон; для промоута добавьте --apply)")
        return

    crops_dst = CORPUS / "crops"
    crops_dst.mkdir(parents=True, exist_ok=True)
    moved = 0
    for d in accepted:
        fname = d["file"]
        src_md = STAGING / fname
        src_sc = STAGING / "crops" / (Path(fname).stem + ".json")
        if not src_md.exists():
            print(f"[!] нет md в стейдже: {fname}")
            continue
        shutil.copy2(src_md, CORPUS / fname)
        if src_sc.exists():
            shutil.copy2(src_sc, crops_dst / src_sc.name)
        moved += 1
    print(f"\n[✓] промоут: {moved} документов (md + сайдкары) → {CORPUS}")
    print("Дальше: git commit корпуса, затем полный ребилд:")
    print("  python sp-builder/build.py --all -i normative-md -o sp-html")


if __name__ == "__main__":
    main()
