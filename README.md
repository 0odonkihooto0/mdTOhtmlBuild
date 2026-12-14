# mdTOhtmlBuild — нормативные документы СП → интерактивные HTML

Лаборатория контент-воронки [komplid.ru](https://komplid.ru): превращаем корпус
строительных нормативов (СП) из markdown в интерактивные HTML-страницы и готовим
сетку строительных калькуляторов — для SEO/AEO/GEO-трафика маркетинг-сайта.

## Структура

| Папка | Что это |
|---|---|
| `docs/` | Стратегия и планы: [00 — стратегия SEO/AEO/GEO + blindspot-реестр](docs/00-STRATEGY-SEO-AEO-GEO.md) · [01 — СП-страницы](docs/01-SP-PAGES-PLAN.md) · [02 — калькуляторы](docs/02-CALCULATORS-PLAN.md) · **[03 — пайплайн корпуса и правила правок](docs/03-CORPUS-PIPELINE.md)** |
| `normative-md/` | Корпус: 349 СП в markdown + `crops/` — сайдкары с координатами формул и рисунков в исходных PDF |
| `sp-builder/` | **Генератор** md → самодостаточный интерактивный HTML (Python 3.11, stdlib). См. [sp-builder/README.md](sp-builder/README.md) |
| `tools/` | Сверка с реестром ФАУ ФЦС и докачка PDF (`fetch_faufcc.py`), перегон PDF через Docling (`docling_rescan.py`), гейт качества и промоут корпуса (`compare_and_promote.py`), публикация на сайт (`publish.py`) |
| `sp-html/` | **Весь корпус: 349 готовых интерактивных страниц** + картинки и вырезки формул + `build-report.json` с метриками качества. Эталон с ручным оверлеем: [СП 48.13330.2019 «Организация строительства»](sp-html/sp-48-13330-2019.html) |
| `downloads_faufcc/` | Исходные PDF (349 шт.) — источник вырезок формул и рисунков |
| `pdf-to-html/` | Ранний прототип конвертера (PDF-пайплайн, две темы). Дизайн-токены переехали в sp-builder |

## Быстрый старт

```bash
# один документ
python sp-builder/build.py "normative-md/SP_48.13330.2019_«СНиП 12-01-2004 Организация строительства».md"
# → sp-html/sp-48-13330-2019.html  (открыть в браузере)

# весь корпус одной командой (~100 с): все .md из папки → HTML в папку
python sp-builder/build.py --all -i normative-md -o sp-html
# → sp-html/*.html + img/<slug>/* + build-report.json (метрики по каждому документу)

# опубликовать корпус на маркетинг-сайт
python tools/publish.py --dest C:\komplid_marketing\komplid-marketing

# тесты чистки глифов (зависимостей не требуют)
cd sp-builder && python -m unittest test_cleanup

# для вырезок формул и картинок из PDF: pip install pymupdf
```

**Правки текста (глифы, мусор из PDF) не требуют перезапуска Docling** — правило
в `sp-builder/cleanup.py` плюс пересборка корпуса. Полный цикл перегона, гейт
качества и правила правок: [docs/03-CORPUS-PIPELINE.md](docs/03-CORPUS-PIPELINE.md).

## Связанные репозитории

- [komplid-marketing](https://github.com/0odonkihooto0/komplid-marketing) — маркетинг-сайт (Next.js), куда интегрируются страницы и калькуляторы
- [Komplid2](https://github.com/0odonkihooto0/Komplid2) — SaaS-приложение (app.komplid.ru)
- [plannotator/effective-html](https://github.com/plannotator/effective-html) — идейная база формата «один самодостаточный HTML»
