# -*- coding: utf-8 -*-
"""Сверка корпуса с реестром сводов правил ФАУ ФЦС и докачка недостающих PDF.

Зачем: исходные 323 PDF были скачаны разовым скриптом, которого в репозитории
нет, — остались только downloads_faufcc/metadata.json и .tracker.json. Реестр
при этом живой: в нём появляются новые своды правил и новые редакции. Этот
скрипт повторяет ту загрузку воспроизводимо и показывает, чего в корпусе нет.

Источник — открытое API сайта faufcc.ru (страница «Деятельность → Нормирование
и стандартизация → Реестр сводов правил»), только чтение, без авторизации:
  /api/registries/categories?registry=<id>[&parent=<id>]   — дерево категорий
  /api/registries/entries?filters={"registry","category"}&include=asset
  /api/assets/<id>/download                                — сам PDF

Запуск:
  python tools/fetch_faufcc.py                 # сверка, ничего не качает
  python tools/fetch_faufcc.py --download      # скачать всё недостающее
  python tools/fetch_faufcc.py --download --only "СП 37.13330"

Что пишет:
  downloads_faufcc/registry-snapshot.json — снимок реестра (номер, название,
      статус, дата введения, категория, есть ли файл). Полные названия отсюда
      берёт build.py: имена файлов обрезаны до 60 знаков названия.
  downloads_faufcc/metadata.json, .tracker.json — дополняются скачанным.

У части записей реестра файла нет вовсе (СП 70, СП 50, СП 29 и др.) — их
скрипт перечисляет отдельно: такие документы нужно брать из другого источника
и класть в downloads_faufcc/ вручную, с записью в metadata.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "downloads_faufcc"
METADATA = PDF_DIR / "metadata.json"
TRACKER = PDF_DIR / ".tracker.json"
SNAPSHOT = PDF_DIR / "registry-snapshot.json"

API = "https://api.faufcc.ru/api/"
# идентификатор реестра сводов правил: поле registry.id страницы
# /deiatelnost/normirovanie-i-standartizatsiia/reestr-svodov-pravil
REGISTRY_ID = "c5020d9a-a239-4806-a793-ac66cb36c71a"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
PAUSE = 0.2          # пауза между запросами: реестр — чужой сервер
NAME_PART_LEN = 60   # так обрезал название исходный загрузчик — менять нельзя:
#                      от имени PDF зависят имена markdown, сайдкаров и слаги

DESIGNATION_RE = re.compile(r"СП\s+(\d+\.\d+\.\d{4})")


def api_get(path: str, **params) -> dict | None:
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read().decode("utf-8")
    time.sleep(PAUSE)
    return json.loads(raw) if raw.strip() else None


def all_pages(path: str, **params) -> list[dict]:
    out: list[dict] = []
    page = 1
    while True:
        res = api_get(path, page=page, **params) or {}
        data = res.get("data") or []
        out += data
        total = res.get("meta", {}).get("pagination", {}).get("totalPages", 1)
        if not data or page >= total:
            return out
        page += 1


def walk_categories(parent: str | None = None, trail: tuple = ()):
    params = {"registry": REGISTRY_ID}
    if parent:
        params["parent"] = parent
    for cat in all_pages("registries/categories", **params):
        path = trail + (cat["name"],)
        yield cat["id"], path
        yield from walk_categories(cat["id"], path)


def crawl_registry() -> list[dict]:
    """Все записи реестра сводов правил с категорией и файлом."""
    entries: list[dict] = []
    seen: set[str] = set()
    for cat_id, path in walk_categories():
        filters = json.dumps({"registry": REGISTRY_ID, "category": cat_id})
        for e in all_pages("registries/entries", include="asset", filters=filters):
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            asset = (e.get("asset") or {}).get("data") or None
            entries.append({
                "number": re.sub(r"\s+", " ", e["number"]).strip(),
                "name": re.sub(r"\s+", " ", e["name"]).strip(),
                "state": (e.get("state") or {}).get("name"),
                "stateTitle": (e.get("state") or {}).get("title"),
                "activeSince": (e.get("activeSince") or "")[:10] or None,
                "activeTill": (e.get("activeTill") or "")[:10] or None,
                "cancelledAt": (e.get("cancelledAt") or "")[:10] or None,
                "category": " / ".join(path),
                "entryId": e["id"],
                "assetId": asset["id"] if asset else None,
            })
        print(f"  {' / '.join(path)[:100]}", file=sys.stderr)
    return entries


def designation(text: str) -> str | None:
    m = DESIGNATION_RE.search(text or "")
    return m.group(1) if m else None


def sort_key(entry: dict) -> list[int]:
    d = designation(entry["number"])
    return [int(p) for p in d.split(".")] if d else [10 ** 6]


def pdf_filename(number: str, name: str) -> str:
    """Имя файла по правилу исходного загрузчика:
    SP_<обозначение>_ + («название»), обрезанное до 60 знаков."""
    d = designation(number)
    part = re.sub(r'[\\/:*?"<>|]', "_", f"«{name}»")[:NAME_PART_LEN]
    return f"SP_{d}_{part}.pdf"


def download(asset_id: str, dest: Path) -> int:
    url = f"{API}assets/{asset_id}/download"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = resp.read()
    time.sleep(PAUSE)
    # сервер на ошибку может ответить HTML-страницей с кодом 200
    if not data.startswith(b"%PDF") or len(data) < 20_000:
        raise ValueError(f"не похоже на PDF ({len(data)} байт)")
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def main() -> int:
    # консоль Windows по умолчанию в cp1251 — без этого вывод падает на «→» и «»
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Сверка корпуса с реестром ФАУ ФЦС")
    ap.add_argument("--download", action="store_true",
                    help="скачать PDF, которых нет в downloads_faufcc/")
    ap.add_argument("--only", help="подстрока обозначения: «СП 37.13330»")
    ap.add_argument("--snapshot", action="store_true",
                    help="не ходить в сеть: работать по сохранённому снимку")
    args = ap.parse_args()

    if args.snapshot and SNAPSHOT.exists():
        entries = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["entries"]
    else:
        print("Обход реестра…", file=sys.stderr)
        entries = sorted(crawl_registry(), key=sort_key)
        SNAPSHOT.write_text(json.dumps(
            {"source": "https://faufcc.ru/deiatelnost/normirovanie-i-standartizatsiia/"
                       "reestr-svodov-pravil",
             "fetchedAt": time.strftime("%Y-%m-%d"),
             "entries": entries}, ensure_ascii=False, indent=1), encoding="utf-8")

    metadata: list[dict] = json.loads(METADATA.read_text(encoding="utf-8"))
    tracker: dict = json.loads(TRACKER.read_text(encoding="utf-8"))
    have = {designation(x["title"]) for x in metadata}
    have_assets = {x["asset_id"] for x in metadata}

    missing = [e for e in entries if designation(e["number"]) not in have]
    if args.only:
        missing = [e for e in missing if args.only in e["number"]]
    with_file = [e for e in missing if e["assetId"]]
    no_file = [e for e in missing if not e["assetId"]]
    replaced = [e for e in entries if designation(e["number"]) in have
                and e["assetId"] and e["assetId"] not in have_assets]
    inactive = [e for e in entries if e["state"] != "active"
                and designation(e["number"]) in have]

    print(f"В реестре {len(entries)} записей, в корпусе {len(metadata)} PDF.")
    print(f"Нет в корпусе: {len(missing)} — с файлом {len(with_file)}, "
          f"без файла {len(no_file)}.")
    if replaced:
        print(f"Файл в реестре заменён ({len(replaced)}) — возможна новая редакция:")
        for e in replaced:
            print(f"  {e['number']} — {e['name'][:80]}")
    if inactive:
        print(f"В корпусе, но в реестре не «действует» ({len(inactive)}):")
        for e in inactive:
            print(f"  {e['number']} — {e['stateTitle']}")
    if no_file:
        print("\nБез файла в реестре (брать из другого источника):")
        for e in no_file:
            print(f"  {e['number']} — {e['name'][:90]}")

    if not args.download:
        if with_file:
            print("\nМожно скачать (--download):")
            for e in with_file:
                print(f"  {e['number']} — {e['name'][:90]}")
        return 0

    done = failed = 0
    for e in with_file:
        fname = pdf_filename(e["number"], e["name"])
        dest = PDF_DIR / fname
        url = f"{API}assets/{e['assetId']}/download"
        try:
            size = dest.stat().st_size if dest.exists() else download(e["assetId"], dest)
        except Exception as exc:  # сеть, не-PDF: идём дальше, итог покажет
            failed += 1
            print(f"  ОШИБКА {e['number']}: {exc}")
            continue
        title = f"{e['number']} «{e['name']}»"
        metadata.append({"title": title, "asset_id": e["assetId"],
                         "download_url": url, "filename": fname, "context": title})
        tracker[url] = fname
        done += 1
        # запись после каждого файла: прерванный прогон не теряет уже скачанное
        METADATA.write_text(json.dumps(metadata, ensure_ascii=False, indent=2),
                            encoding="utf-8")
        TRACKER.write_text(json.dumps(tracker, ensure_ascii=False, indent=2),
                           encoding="utf-8")
        print(f"  {e['number']}: {size // 1024} КБ → {fname}")
    print(f"\nСкачано {done}, ошибок {failed}. Дальше — перегон: "
          f"python tools/docling_rescan.py --file <маска>")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
