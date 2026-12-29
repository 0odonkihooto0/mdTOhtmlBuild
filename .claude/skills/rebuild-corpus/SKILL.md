---
name: rebuild-corpus
description: Пересобрать корпус СП в HTML и опубликовать на маркетинг-сайт komplid.ru с проверкой качества. Использовать после правок cleanup.py, parser.py, renderer.py или обновления корпуса.
---

## Состояние сейчас

Отчёт прошлой сборки: !`python -c "import json;r=json.load(open('sp-html/build-report.json',encoding='utf-8'));d=r['docs'];print(r['counts'],'| формулы',sum(x.get('formulasResolved',0) for x in d),'/',sum(x.get('formulaStubs',0) for x in d),'| картинки',sum(x.get('imagesResolved',0) for x in d),'/',sum(x.get('imageStubs',0) for x in d),'| lostLines',sum(x.get('lostLines',0) for x in d))"`

## Шаги

1. Тесты: `cd sp-builder && python -m unittest test_cleanup test_parser test_renderer`
2. Пересборка (~100 с): `python sp-builder/build.py --all -i normative-md -o sp-html`
3. **Сверка с прежним отчётом** — обязательна:
   - `fail` остался нулём;
   - суммарный `lostLines` не вырос;
   - число вырезанных формул и картинок не уменьшилось;
   - если что-то ухудшилось — разобраться до публикации, а не после.
4. Визуальная проверка 3 документов: `sp-48-13330-2019` (эталон с оверлеем),
   `sp-63-13330-2018` (344 формулы), `sp-54-13330-2022` (был битым целиком).
5. Публикация: `python tools/publish.py --dest C:\komplid_marketing\komplid-marketing`
   (сначала `--dry-run`, если правка рискованная). Если менялось **только оформление**
   (`renderer.py`: шапка, стили, шрифты), а текст норм тот же — добавить `--keep-dates`:
   иначе все 349 страниц получат `modifiedAt` сегодня и сдвинут `lastmod` в sitemap.
   После такого выката `git diff --stat content/normativ/registry.json` на сайте пуст.
6. Коммит: в этом репозитории — корпус и код одним коммитом; **в репозитории сайта
   ассеты отдельным коммитом от кода** (~358 МБ).

## Если менялся состав корпуса

Дополнительно: `python sp-builder/build.py --scan` (обновить `registry.json`)
и на сайте `npx next build` — хаб и sitemap читают реестр на этапе сборки.
