# -*- coding: utf-8 -*-
"""Публикация корпуса СП на маркетинговый сайт komplid-marketing.

Копирует:
  sp-html/<slug>.html        → <dest>/public/normativ/<slug>.html
  sp-html/img/**             → <dest>/public/normativ/img/**  (зеркало)
  sp-builder/registry.json   → <dest>/content/normativ/registry.json
                               (+ published по факту наличия HTML, + publishedAt)

Запуск:
  python tools/publish.py --dest C:\\komplid_marketing\\komplid-marketing --dry-run
  python tools/publish.py --dest C:\\komplid_marketing\\komplid-marketing
  python tools/publish.py --dest ... --only-registry   # только реестр (для разработки сайта)
  python tools/publish.py --dest ... --keep-dates      # смена оформления: даты правки не трогать

--keep-dates — для выката, в котором текст документов не менялся (шапка, стили,
шрифты, разметка страницы). HTML копируется как обычно, но изменившиеся страницы
не получают modifiedAt «сегодня»: дата правки уходит в sitemap как lastmod, и смена
оформления у всех 349 страниц разом выглядела бы для поисковика как правка текста
всего корпуса. Если в том же выкате есть и правка текста — флаг не ставить.

Зеркалирование img/ удаляет осиротевшие файлы ТОЛЬКО внутри
<dest>/public/normativ/img/ — остальной public не трогается.
"""
from __future__ import annotations

import argparse
import filecmp
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_HTML = ROOT / "sp-html"
REGISTRY = ROOT / "sp-builder" / "registry.json"


def changed_slugs(dest_dir: Path) -> set[str]:
    """Слаги страниц, HTML которых отличается от уже опубликованного."""
    out: set[str] = set()
    for f in SRC_HTML.glob("*.html"):
        dst = dest_dir / f.name
        if dst.exists() and not filecmp.cmp(f, dst, shallow=True):
            out.add(f.stem)
    return out


def export_registry(dest: Path, dry: bool, changed: set[str] | None = None) -> dict:
    """Реестр для сайта: published по факту наличия HTML, publishedAt стабилен.

    modifiedAt — день, когда изменился сам HTML страницы (changed): по нему сайт
    ставит lastmod в sitemap, и поисковик узнаёт, что страницу стоит обойти заново.
    Страница, которая не менялась, дату не получает: lastmod «сегодня» у всего
    корпуса на каждой публикации обесценивает даты целиком.
    """
    changed = changed or set()
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    out_path = dest / "content" / "normativ" / "registry.json"
    old: dict = {}
    if out_path.exists():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass

    today = time.strftime("%Y-%m-%d")
    published = 0
    for designation, entry in registry.items():
        has_html = (SRC_HTML / f"{entry['slug']}.html").exists()
        entry["published"] = has_html
        if has_html:
            published += 1
            prev = old.get(designation) or {}
            # дата публикации не должна прыгать при каждом синке (lastModified в sitemap)
            entry["publishedAt"] = prev.get("publishedAt") or today
            if prev.get("publishedAt") and entry["slug"] in changed:
                entry["modifiedAt"] = today
            elif prev.get("modifiedAt"):
                entry["modifiedAt"] = prev["modifiedAt"]
    print(f"[i] реестр: {len(registry)} документов, published={published}")
    if not dry:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(registry, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        print(f"[✓] {out_path}")
    return registry


def sync_html(dest_dir: Path, dry: bool) -> int:
    htmls = sorted(SRC_HTML.glob("*.html"))
    no_canonical = []
    for f in htmls:
        head = f.read_text(encoding="utf-8", errors="replace")[:4000]
        if 'rel="canonical"' not in head:
            no_canonical.append(f.name)
    if no_canonical:
        print(f"[!] без canonical: {len(no_canonical)} файлов "
              f"(например {no_canonical[0]}) — пересоберите корпус")
    copied = 0
    for f in htmls:
        dst = dest_dir / f.name
        if dst.exists() and filecmp.cmp(f, dst, shallow=True):
            continue
        copied += 1
        if not dry:
            shutil.copy2(f, dst)
    print(f"[i] HTML: всего {len(htmls)}, скопировано {copied}")
    return len(htmls)


def mirror_img(dest_img: Path, dry: bool) -> None:
    src_img = SRC_HTML / "img"
    if not src_img.is_dir():
        print("[!] sp-html/img не найден — картинки не синкаются")
        return
    src_files = {p.relative_to(src_img).as_posix(): p
                 for p in src_img.rglob("*") if p.is_file()}
    dst_files = {p.relative_to(dest_img).as_posix(): p
                 for p in dest_img.rglob("*") if p.is_file()} if dest_img.is_dir() else {}

    to_copy = [rel for rel, p in src_files.items()
               if rel not in dst_files
               or not filecmp.cmp(p, dst_files[rel], shallow=True)]
    orphans = [rel for rel in dst_files if rel not in src_files]
    print(f"[i] img: всего {len(src_files)}, копировать {len(to_copy)}, "
          f"удалить осиротевших {len(orphans)}")
    if dry:
        return
    for rel in to_copy:
        dst = dest_img / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_files[rel], dst)
    for rel in orphans:
        dst_files[rel].unlink()
    # подчистить опустевшие папки слагов
    for d in sorted((p for p in dest_img.rglob("*") if p.is_dir()), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Публикация СП-корпуса на сайт")
    ap.add_argument("--dest", required=True,
                    help="корень репозитория komplid-marketing")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only-registry", action="store_true",
                    help="обновить только content/normativ/registry.json")
    ap.add_argument("--keep-dates", action="store_true",
                    help="не ставить modifiedAt изменившимся страницам — для выката, "
                         "где менялось только оформление (шапка, стили, шрифты), "
                         "а текст документов прежний. Даты в реестре сайта и lastmod "
                         "в sitemap остаются как были. Новые документы publishedAt "
                         "получают как обычно")
    args = ap.parse_args()

    dest = Path(args.dest)
    if not (dest / "package.json").exists():
        sys.exit(f"[x] {dest} не похож на репозиторий сайта (нет package.json)")

    dest_dir = dest / "public" / "normativ"
    # что изменилось, смотрим до копирования; при --only-registry HTML не трогаем,
    # поэтому и даты правки не ставим
    changed = set() if args.only_registry else changed_slugs(dest_dir)
    # --keep-dates: страницы копируются, но дату правки не получают — изменилось
    # оформление, а не текст документа
    registry = export_registry(dest, args.dry_run,
                               set() if args.keep_dates else changed)
    if args.only_registry:
        return
    note = " (даты правки не ставятся: --keep-dates)" if args.keep_dates else ""
    print(f"[i] изменившихся страниц: {len(changed)}{note}")
    if not args.dry_run:
        dest_dir.mkdir(parents=True, exist_ok=True)
    n_html = sync_html(dest_dir, args.dry_run)
    mirror_img(dest_dir / "img", args.dry_run)

    n_published = sum(1 for e in registry.values() if e.get("published"))
    if n_html != n_published:
        print(f"[!] РАСХОЖДЕНИЕ: html={n_html}, published в реестре={n_published}")
    else:
        print(f"[✓] синк согласован: {n_html} документов")


if __name__ == "__main__":
    main()
