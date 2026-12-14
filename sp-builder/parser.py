# -*- coding: utf-8 -*-
"""Парсер Docling-markdown СП → структурная модель документа.

Модель (dict, JSON-совместимая) — контракт для рендереров (standalone HTML
сейчас, Next.js-роут в komplid-marketing потом), см. docs/01-SP-PAGES-PLAN.md §2.2.
"""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from cleanup import clean_lines

# ── Регулярные выражения структуры ──────────────────────────────────────────

HEADING_RE = re.compile(r"^##\s+(.*)$")
# «## 8 Производство…», «## 8.2 Исполнительная документация», «## 3.53»
NUM_HEADING_RE = re.compile(r"^(\d{1,2})(?:\.(\d{1,2}))?(?:\.(\d{1,2}))?\s*(.*)$")
APPENDIX_RE = re.compile(r"^Приложение\s+([А-Я])\b\s*(.*)$")
APPENDIX_SUB_RE = re.compile(r"^([А-Я])\.(\d{1,2})\s+(.+)$")
# пункт: «4.1 Текст», «- 4.1 Текст», «8.2.3 Текст»
CLAUSE_RE = re.compile(r"^(?:-\s*)?(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\s+(\S.*)$", re.S)
BARE_NUM_RE = re.compile(r"^(?:-\s*)?(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)$")
# буллет: «- текст» и «-текст» (Docling теряет пробел)
BULLET_RE = re.compile(r"^-\s*(\S.*)$")
BIB_ITEM_RE = re.compile(r"^\[(\d+)\]\s*(.+)$", re.S)
TERM_RE = re.compile(r"^(?:(\d{1,2}\.\d{1,2})\s+)?(.+?)\s*:\s*(.+)$", re.S)
SOURCE_REF_RE = re.compile(r"^\[[^\]]+\]$")
# блок начинается с номера пункта или подраздела: «6.1 …», «- 6.1 …», «6.1.2»
LEAD_NUM_RE = re.compile(r"^(?:-\s*)?(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)(?:\s|$)")
# длинный заголовок раздела, ставший абзацем: «8 Геодезический контроль точности …»
LONG_HEADING_RE = re.compile(r"^(?:-\s*)?(\d{1,2})\s+([А-ЯЁ].{3,400})$")
# номер пункта посреди абзаца, после конца предложения: «…грунтов. 11.33 Мероприятия…»
INLINE_CLAUSE_RE = re.compile(
    r"(?<=[.;»)])\s+(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\s+(?=[А-ЯЁ])")
# строка оглавления: «- 3 Термины и определения…………… 7»
TOC_LINE_RE = re.compile(r"^(?:-\s*)?(\d{1,2})\s+([А-ЯЁ].*?)[\s.…]*\d*\s*$")
# заголовок раздела и первый пункт (подраздел) одной строкой:
# «5 Правила применения … 5.1 Восстановление поврежденных …»
GLUED_HEADING_RE = re.compile(
    r"^(?:-\s*)?(\d{1,2})\s+([А-ЯЁ].{3,300}?)\s+(\1\.1)\s+(?=[А-ЯЁ])")
# номер пункта с пробелом у точки: «7. 2 Транспортные…», «5 . 4 Для отливок»,
# «- 3 .1 каменная кладка» (199 строк в 13 документах; у СП 16 — 75)
SPACED_NUM_RE = re.compile(
    r"^((?:-\s*)?)(\d{1,2})\s?\.\s?(\d{1,2})(?:\s?\.\s?(\d{1,2}))?(?=\s+[А-ЯЁа-яё«(])")
# цифры номера разорваны пробелом: «6. 2 4 Модуль упругости…» — это пункт 6.24
SPLIT_DIGITS_RE = re.compile(r"^((?:-\s*)?)(\d{1,2})\s?\.\s?(\d)\s(\d)(?=\s+[А-ЯЁ])")
# заголовок «## 5.8 …», который на деле пункт: в названии подраздела нет глагола нормы
NORM_VERB_RE = re.compile(
    r"\b(?:следует|должн[аоы]?|допускается|необходимо|принима(?:ют|ть|ется)|"
    r"определя(?:ют|ется)|приведен[аоы]?|даны|включа(?:ет|ют)|"
    r"устанавлива(?:ют|ется)|рекомендуется)\b")
# названия первых разделов любого свода правил
OPENING_TITLE_RE = re.compile(
    r"^(?:Область применения|Нормативные ссылки|Термины|Общие положения)", re.I)
# пункты предисловия: «1 ИСПОЛНИТЕЛИ – …», «6 ВВЕДЕН ВПЕРВЫЕ» — не разделы документа
PREFACE_ITEM_RE = re.compile(
    r"^(?:ИСПОЛНИТЕЛ|РАЗРАБОТАН|ВНЕСЕН|ПОДГОТОВЛЕН|УТВЕРЖДЕН|ЗАРЕГИСТРИРОВАН|"
    r"ВВЕДЕН|ВЗАМЕН|ПЕРЕСМОТР|ИЗДАНИЕ)")

DESIGNATION_RE = re.compile(r"СП\s+(\d+\.\d+(?:\.\d+)?\.(\d{4}))")
APPROVAL_RE = re.compile(
    r"УТВЕРЖДЕН\s+приказом\s+(.+?)\s+от\s+(\d+\s+\w+\s+\d{4})\s*г\.?\s*№?\s*([\d/]+\S*)"
    r"(?:\s+и\s+введен\s+в\s+действие\s+с\s+(\d+\s+\w+\s+\d{4}))?",
    re.S,
)

MONTHS = {
    "января": "01", "февраля": "02", "марта": "03", "апреля": "04",
    "мая": "05", "июня": "06", "июля": "07", "августа": "08",
    "сентября": "09", "октября": "10", "ноября": "11", "декабря": "12",
}


def ru_date_iso(s: str) -> str | None:
    m = re.match(r"(\d+)\s+(\w+)\s+(\d{4})", s.strip())
    if not m or m.group(2).lower() not in MONTHS:
        return None
    return f"{m.group(3)}-{MONTHS[m.group(2).lower()]}-{int(m.group(1)):02d}"


# имя файла: «SP_48.13330.2019_«СНиП 12-01-2004 Организация строительства»»
STEM_RE = re.compile(r"SP_([\d.]+)_«(.+?)»?$")
METADATA_PATH = Path(__file__).resolve().parent.parent / "downloads_faufcc" / "metadata.json"


@functools.lru_cache(maxsize=1)
def _full_names() -> dict[str, str]:
    """Полное название документа по имени файла без расширения.

    Загрузчик обрезает название в имени файла до 60 знаков, и у 219 документов
    из 323 оно оборвано на полуслове («…монолитные. Правила п»). До 14.12.2026
    этот обрывок стоял в <title>, <h1> и реестре сайта. Полное название лежит
    в downloads_faufcc/metadata.json — оно взято из реестра ФАУ ФЦС.
    """
    if not METADATA_PATH.exists():
        return {}
    out: dict[str, str] = {}
    for item in json.loads(METADATA_PATH.read_text(encoding="utf-8")):
        m = re.match(r"^СП\s+[\d.]+\s+«(.+)»\s*$", item.get("title", ""), re.S)
        if m:
            out[Path(item["filename"]).stem] = re.sub(r"\s+", " ", m.group(1)).strip()
    return out


def name_from_stem(stem: str) -> dict:
    """Имя файла → {designation, title, snip?}. Пусто, если имя не по шаблону."""
    m = STEM_RE.match(stem)
    if not m:
        return {}
    inner = _full_names().get(stem) or m.group(2).rstrip("»").strip()
    out: dict = {"designation": "СП " + m.group(1)}
    # «Название» (СНиП 30-02-97* Старое название)» — у СП 53: СНиП стоит в хвосте
    tail = re.match(r"^(.+?)»\s*\((СНиП\s+\S+)\s.*\)$", inner)
    head = re.match(r"^(СНиП\s+\S+)\s+(.*)$", inner)
    if tail:
        out["title"], out["snip"] = tail.group(1).strip(), tail.group(2)
    elif head:
        out["snip"], out["title"] = head.group(1), head.group(2).strip()
    else:
        out["title"] = inner
    return out


def looks_like_clause(text: str) -> bool:
    """Текст после номера в заголовке «## N.M …» — предложение, а не название.

    Docling оформляет заголовком 92 пункта корпуса («## 5.8 Уклон маршей следует
    принимать:»). Парсер заводил для них подраздел: пункт оставался без якоря
    p-5-8, а следующие пункты попадали «внутрь» него. Название подраздела —
    именная группа без точки на конце; «Расчет влияния нового строительства.»
    с точкой, но без глагола остаётся названием.
    """
    t = text.strip()
    if not re.match(r"[А-ЯЁ«(]", t):
        return False   # «## 7.1 для λ h или λ i при…» — обрывок пояснения к формуле
    if t[-1] in ":;," or len(t) > 160 or NORM_VERB_RE.search(t):
        return True
    return t[-1] == "." and len(t.split()) >= 8


def designation_to_slug(designation: str) -> str:
    """«СП 48.13330.2019» → «sp-48-13330-2019» — публичный контракт, не менять."""
    return "sp-" + re.sub(r"[^\d]+", "-", designation).strip("-")


def anchor_for_clause(num: str) -> str:
    """«8.2.3» → «p-8-2-3» — публичный контракт, не менять."""
    return "p-" + num.replace(".", "-")


# ── Блочная сегментация ──────────────────────────────────────────────────────

def split_blocks(lines: list[str]) -> list[dict]:
    """Строки → блоки: heading | table | para. Списки остаются строками в para."""
    blocks: list[dict] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = HEADING_RE.match(line)
        if m:
            blocks.append({"t": "heading", "text": m.group(1).strip()})
            i += 1
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            blocks.append({"t": "table", "rows": rows})
            continue
        # параграф: до пустой строки / заголовка / таблицы / нового пункта списка.
        # Docling часто НЕ отделяет соседние пункты списка пустой строкой —
        # поэтому строка, начинающаяся с «- », всегда открывает новый блок.
        def is_list_start(s: str) -> bool:
            return bool(re.match(r"^-\s*\S", s))

        para: list[str] = [lines[i].strip()]
        i += 1
        while i < n and lines[i].strip() and not HEADING_RE.match(lines[i]) \
                and not lines[i].lstrip().startswith("|") \
                and not is_list_start(lines[i]):
            para.append(lines[i].strip())
            i += 1
        blocks.append({"t": "para", "text": "\n".join(para)})
    return blocks


def parse_table(rows: list[str]) -> dict | None:
    """GFM-таблица → {header: [...], body: [[...]]}. None — мусор (TOC с точками)."""
    def cells(row: str) -> list[str]:
        return [c.strip() for c in row.strip().strip("|").split("|")]

    parsed = [cells(r) for r in rows]
    # выбрасываем разделительную строку |---|---|
    body = [r for r in parsed if not all(re.fullmatch(r":?-{2,}:?", c or "-") for c in r)]
    if not body:
        return None
    # вырожденная TOC-таблица: одна колонка, точки-лидеры
    joined = " ".join(c for r in body for c in r)
    if "……" in joined or joined.count(".....") > 2:
        return None
    header, data = body[0], body[1:]
    if not data:  # таблица из одной строки — рендерим без шапки
        return {"header": [], "body": [header]}
    return {"header": header, "body": data}


# ── Основной парсер ──────────────────────────────────────────────────────────

class SpParser:
    def __init__(self, md_path: Path, registry: dict | None = None):
        self.path = Path(md_path)
        self.registry = registry or {}
        self.warnings: list[str] = []

    # -- метаданные ------------------------------------------------------------
    def _meta_from_filename(self) -> dict:
        # SP_48.13330.2019_«СНиП 12-01-2004 Организация строительства».md
        return name_from_stem(self.path.stem)

    def _meta_from_preamble(self, text: str, meta: dict) -> None:
        if "designation" not in meta:
            dm = DESIGNATION_RE.search(text)
            if dm:
                meta["designation"] = "СП " + dm.group(1)
        am = APPROVAL_RE.search(text)
        if am:
            meta["approval"] = {
                "authority": re.sub(r"\s+", " ", am.group(1)).strip(),
                "date": ru_date_iso(am.group(2)),
                "order": "№ " + am.group(3).rstrip(".,"),
                "effective": ru_date_iso(am.group(4)) if am.group(4) else None,
            }

    # -- разбор ------------------------------------------------------------------
    def parse(self) -> dict:
        raw = self.path.read_text(encoding="utf-8")
        lines = clean_lines(raw)
        blocks = split_blocks(lines)

        meta = self._meta_from_filename()
        doc: dict = {
            "meta": meta,
            "intro": [],          # блоки «Введения»
            "sections": [],       # дерево разделов
            "glossary": [],       # термины §3
            "glossaryIntro": "",  # вводная фраза раздела терминов
            "appendices": [],
            "biblio": [],
            "trailing": [],       # хвост: УДК, ОКС, таблица «Исполнитель»
            "keywords": "",
            "quality": {"formulaStubs": raw.count("formula-not-decoded"),
                         "imageStubs": raw.count("<!-- image -->"),
                         "warnings": self.warnings},
        }

        designation = meta.get("designation", "")
        # Колонтитулы: «## СП 48.13330.2019» и заголовки-повторы названия
        title_upper = meta.get("title", "").upper()

        state = "preamble"
        preamble_text: list[str] = []
        cur_section: dict | None = None     # текущий topлевел-раздел
        cur_sub: dict | None = None         # текущий подраздел
        cur_appendix: dict | None = None
        expected_section = 1
        pending_num: str | None = None      # «3.53» из вырожденного заголовка
        toc_titles: dict[str, str] = {}     # названия разделов из «Содержания»
        title_tail = False                  # следующий абзац может продолжать заголовок
        self._last_clause = None            # номер последнего пункта раздела
        img_counter = 0                     # сквозная нумерация image-стабов
        fml_counter = 0                     # сквозная нумерация formula-стабов

        def content_target() -> list:
            """Куда класть контент-блоки в текущем состоянии."""
            if state == "appendix":
                return (cur_appendix.get("_cur_sub") or cur_appendix)["blocks"]
            if cur_sub is not None:
                return cur_sub["blocks"]
            if cur_section is not None:
                return cur_section["blocks"]
            return doc["intro"]

        def close_section() -> None:
            nonlocal cur_section, cur_sub
            cur_sub = None
            cur_section = None

        is_terms = False  # находимся в разделе «Термины и определения»

        def open_section(n1: str, title: str) -> None:
            nonlocal cur_section, cur_sub, expected_section, state, is_terms
            state = "body"
            expected_section = int(n1) + 1
            # «## 2. Нормативные ссылки» — точка после номера; «## 8» — название
            # осталось только в оглавлении
            title = title.strip().lstrip(".").strip() or toc_titles.get(n1, "")
            cur_section = {"num": n1, "title": title, "id": f"sec-{n1}",
                           "blocks": [], "subs": [], "clauses": []}
            cur_sub = None
            doc["sections"].append(cur_section)
            is_terms = "термины" in title.lower()
            self._last_clause = None

        def first_number_after(bi: int, limit: int = 12) -> str | None:
            """Номер, с которого начинается ближайший блок после bi: «6.1» у пункта
            или подраздела, «6» у настоящего заголовка раздела. Таблицы пропускаются."""
            for nxt in blocks[bi + 1: bi + 1 + limit]:
                if nxt["t"] == "table":
                    continue
                txt = nxt["text"].strip()
                lm = LEAD_NUM_RE.match(txt)
                if lm:
                    return lm.group(1)
                if nxt["t"] == "heading" and re.match(r"^\d{1,2}\s", txt):
                    return txt.split()[0]
            return None

        def norm_key(s: str) -> str:
            return re.sub(r"[^0-9а-яё]+", "", s.lower())

        for bi, blk in enumerate(blocks):
            t = blk["t"]
            tail_ok, title_tail = title_tail, False

            # номер с пробелами внутри: «7. 2 Транспортные…», «6. 2 4 Модуль…»
            if state == "body" and cur_section is not None and t in ("heading", "para"):
                fixed = self._fix_lead_number(blk["text"], cur_section["num"])
                if fixed != blk["text"]:
                    blk = {**blk, "text": fixed}

            # пункт, оформленный заголовком, разбираем как обычный абзац
            alias: str | None = None
            if t == "heading" and state == "body":
                cm = re.match(r"^(\d{1,2})\.(\d{1,2})(\.\d{1,2})?\s+(.+)$",
                              re.sub(r"\s+", " ", blk["text"].strip()))
                if cm and looks_like_clause(cm.group(4)):
                    t = "para"
                    if cur_section is not None and cm.group(1) == cur_section["num"] \
                            and not cm.group(3):
                        # раньше здесь был «подраздел» с якорем sec-N-M — он остаётся
                        # вторым id пункта: якоря — публичный контракт
                        alias = f"sec-{cm.group(1)}-{cm.group(2)}"

            # ── ЗАГОЛОВКИ ──────────────────────────────────────────────
            if t == "heading":
                text = blk["text"].strip()
                bare = re.sub(r"\s+", " ", text)
                bare = re.sub(r"^[.·•]\s*(?=\d)", "", bare)  # «## . 4 Общие положения»

                # колонтитулы и повторы названия — везде мусор
                if designation and bare.startswith(designation):
                    continue
                # Документ в двух частях (СП 308) повторяет посреди текста титул,
                # предисловие и содержание. Это служебные страницы: пропускаем их
                # до следующего заголовка раздела, иначе вторая часть терялась целиком
                if state == "body" and (bare in ("Предисловие", "Сведения о своде правил")
                                        or re.fullmatch(r"Часть\s+[IVX\d]+", bare)):
                    state = "toc"
                    continue
                if bare.startswith("СВОД ПРАВИЛ") or bare in (
                        "Предисловие", "Сведения о своде правил", "Содержание",
                        "Актуализированная редакция", "Издание официальное"):
                    if bare == "Содержание":
                        state = "toc"
                    continue
                if title_upper and bare.upper() == title_upper:
                    continue
                # повтор названия капсом, разбитый на несколько заголовков
                # (титульный лист повторяется в середине документа)
                cyr = re.sub(r"[^а-яА-ЯёЁ ]+", "", bare).strip()
                if cyr and cyr == cyr.upper():
                    key = norm_key(bare)[:18]
                    if len(key) >= 10 and key in norm_key(meta.get("title", "")):
                        continue
                if bare.startswith("СНиП ") or bare.startswith("МИНИСТЕРСТВО "):
                    continue
                if bare == "Введение":
                    state = "intro"
                    continue
                if bare == "Библиография":
                    state = "biblio"
                    close_section()
                    continue
                if bare.startswith("УДК"):
                    state = "trailing"
                    doc["trailing"].append({"t": "para", "text": bare})
                    continue
                if bare == "Исполнитель":
                    state = "trailing"
                    doc["trailing"].append({"t": "subhead", "text": bare})
                    continue
                if state == "trailing":
                    doc["trailing"].append({"t": "subhead", "text": bare})
                    continue

                am = APPENDIX_RE.match(bare)
                if am:
                    state = "appendix"
                    close_section()
                    title = am.group(2).strip()
                    grif = ""
                    gm = re.fullmatch(r"\(([^)]+)\)", title)
                    if gm:  # «Приложение А (рекомендуемое)» — гриф, не название
                        grif = gm.group(1)
                        title = ""
                    cur_appendix = {"letter": am.group(1), "title": title,
                                    "grif": grif,
                                    "id": f"pril-{_translit_letter(am.group(1))}",
                                    "subs": [], "blocks": [], "_cur_sub": None}
                    doc["appendices"].append(cur_appendix)
                    continue

                if state == "appendix" and cur_appendix is not None:
                    # первый заголовок после «Приложение X» без своего названия — это название
                    if not cur_appendix["title"] and not NUM_HEADING_RE.match(bare):
                        cur_appendix["title"] = bare
                        continue
                    sm = APPENDIX_SUB_RE.match(bare)
                    if sm and sm.group(1) == cur_appendix["letter"]:
                        sub = {"num": f"{sm.group(1)}.{sm.group(2)}",
                               "title": sm.group(3).strip(),
                               "id": f"{cur_appendix['id']}-{sm.group(2)}",
                               "blocks": []}
                        cur_appendix["subs"].append(sub)
                        cur_appendix["_cur_sub"] = sub
                        continue
                    # повторяющаяся шапка таблиц приложения Б
                    if bare == "Наименование исполнительной документации":
                        continue
                    # промоутнутые элементы: «## 9 Исполнительные…» → пункт списка,
                    # «## Система водоотведения» → под-заголовок группы
                    if re.match(r"^\d", bare):
                        target = content_target()
                        if target and target[-1]["t"] == "list":
                            target[-1]["items"].append(bare)
                        else:
                            target.append({"t": "list", "items": [bare]})
                    else:
                        content_target().append({"t": "subhead", "text": bare})
                    continue

                nm = NUM_HEADING_RE.match(bare)
                if nm and state in ("preamble", "toc", "intro", "body"):
                    n1, n2, n3, title = nm.group(1), nm.group(2), nm.group(3), nm.group(4)
                    if not title.strip() and n2 is not None:
                        # вырожденный «## 3.53» — номер термина/пункта
                        pending_num = f"{n1}.{n2}" + (f".{n3}" if n3 else "")
                        continue
                    if n2 is None:
                        num = int(n1)
                        if PREFACE_ITEM_RE.match(title.strip()):
                            # «## 1 ИСПОЛНИТЕЛИ – …» открывало «раздел 1», и настоящие
                            # разделы документа после этого не узнавались (СП 250)
                            if state in ("preamble", "toc"):
                                preamble_text.append(bare)
                            continue
                        # окно допуска: Docling иногда теряет заголовок раздела —
                        # следующий номер может «перепрыгнуть» на 1-3
                        # «Содержание» второй части не обрывает тело документа: раздел
                        # с ожидаемым номером продолжает его
                        resumed = state == "toc" and bool(doc["sections"])
                        in_window = ((state == "body" or resumed)
                                     and expected_section <= num <= expected_section + 3)
                        # Первые разделы без заголовков (СП 250: «Область применения» и
                        # «Нормативные ссылки» идут сплошным текстом после «Введения»):
                        # тело документа начинаем с первого заголовка, который совпал
                        # с оглавлением, — иначе не откроется ни один раздел
                        late_start = (
                            state == "intro" and num <= 4 and title.strip(". ")
                            and (norm_key(toc_titles.get(n1, "")) == norm_key(title)
                                 or OPENING_TITLE_RE.match(title.strip(". "))))
                        if in_window or (state != "body" and num == 1) or late_start:
                            gm = GLUED_HEADING_RE.match(bare)
                            if gm:  # «## 6 Расчетные характеристики 6.1 Расчетные сопротивления»
                                open_section(n1, gm.group(2))
                                cur_sub = {"num": f"{n1}.1",
                                           "title": bare[gm.end():].strip(),
                                           "id": f"sec-{n1}-1", "blocks": []}
                                cur_section["subs"].append(cur_sub)
                                continue
                            open_section(n1, title)
                            continue
                        # число вне последовательности — промоутнутый мусор
                        content_target().append({"t": "para", "text": bare})
                        continue
                    # «## 7.1 …» при потерянном заголовке раздела 7: раздел открываем
                    # сами, название берём из оглавления (иначе подраздел и все его
                    # пункты уйдут абзацами в раздел 6 и останутся без якорей)
                    if state == "body" and n3 is None and int(n1) == expected_section \
                            and (n2 == "1" or n1 in toc_titles):
                        open_section(n1, toc_titles.get(n1, ""))
                    # подраздел N.M
                    if cur_section is not None and n1 == cur_section["num"] and n3 is None:
                        cur_sub = {"num": f"{n1}.{n2}", "title": title.strip(),
                                   "id": f"sec-{n1}-{n2}", "blocks": []}
                        cur_section["subs"].append(cur_sub)
                        continue
                    content_target().append({"t": "para", "text": bare})
                    continue

                # заголовок без числа в теле — под-заголовок
                if state in ("intro", "body"):
                    content_target().append({"t": "subhead", "text": bare})
                continue

            # ── ТАБЛИЦЫ ────────────────────────────────────────────────
            if t == "table":
                if state == "toc":
                    # оглавление таблицей: строка «| 7 Название раздела ......... |».
                    # Берём только ячейки с точками-лидерами — в них название целое;
                    # без лидеров оно разорвано по ячейкам («| 1 Область | применения… |»)
                    for row in blk["rows"]:
                        cell = row.strip().strip("|").split("|")[0].strip()
                        if not re.search(r"\.{3}|…", cell):
                            continue
                        tm = TOC_LINE_RE.match(cell)
                        if tm and len(tm.group(2)) > 3:
                            toc_titles.setdefault(tm.group(1), tm.group(2).strip())
                if state in ("preamble", "toc"):
                    continue
                parsed = parse_table(blk["rows"])
                if parsed:
                    dest = doc["trailing"] if state == "trailing" else content_target()
                    dest.append({"t": "table", **parsed})
                continue

            # ── ПАРАГРАФЫ ──────────────────────────────────────────────
            text = blk["text"].strip()
            if not text:
                continue
            # стаб потерянной Docling'ом картинки → image-блок (позиция сохраняется).
            # Счётчик сквозной по ВСЕМ стабам md (включая преамбулу/оглавление) —
            # это контракт нумерации с сайдкаром вырезок (formula_crops.py)
            if "<!-- image -->" in text:
                text = text.replace("<!-- image -->", "").strip()
                img_counter += 1
                if state not in ("preamble", "toc", "trailing"):
                    content_target().append({"t": "image", "n": img_counter})
                if not text:
                    continue
            # стаб нераспознанной формулы → formula-блок: вырезка из PDF по
            # сайдкару, при её отсутствии рендерер ставит честную плашку
            if "<!-- formula-not-decoded -->" in text:
                text = text.replace("<!-- formula-not-decoded -->", "").strip()
                fml_counter += 1
                if state not in ("preamble", "toc", "trailing"):
                    content_target().append({"t": "formula", "n": fml_counter})
                if not text:
                    continue
            if state in ("preamble", "toc"):
                if state == "toc":
                    for ln in text.split("\n"):
                        tm = TOC_LINE_RE.match(ln.strip())
                        if tm and len(tm.group(2)) > 3 \
                                and not PREFACE_ITEM_RE.match(tm.group(2)):
                            toc_titles.setdefault(tm.group(1), tm.group(2).strip())
                preamble_text.append(text)
                continue
            # «УДК: … ОКС …» бывает абзацем, а не заголовком — переключаем хвост
            if state in ("body", "biblio", "appendix") and re.match(r"^УДК\b", text):
                state = "trailing"
            if state == "trailing":
                text = re.sub(r"\s*\n\s*", " ", text)
                if text.lower().startswith("ключевые слова"):
                    doc["keywords"] = re.sub(r"^ключевые слова:\s*", "", text,
                                             flags=re.I).strip()
                doc["trailing"].append({"t": "para", "text": text})
                continue
            if state == "biblio":
                # позиции библиографии бывают пунктами списка: «- [1] …»
                t2 = re.sub(r"^-\s*", "", re.sub(r"\s*\n\s*", " ", text)).strip()
                bm = BIB_ITEM_RE.match(t2)
                if bm:
                    doc["biblio"].append({"n": int(bm.group(1)),
                                          "text": bm.group(2).strip()})
                elif doc["biblio"]:
                    doc["biblio"][-1]["text"] += " " + t2
                else:
                    doc["trailing"].append({"t": "para", "text": t2})
                continue

            if pending_num:
                text = f"{pending_num} {text}"
                pending_num = None


            # заголовок приложения, не ставший markdown-заголовком (Приложение И)
            if state == "appendix" and cur_appendix is not None \
                    and not cur_appendix["title"] and len(text) < 200 \
                    and not re.match(r"^[-\d]", text):
                cur_appendix["title"] = re.sub(r"\s*\n\s*", " ", text)
                continue

            # заголовок раздела, не ставший markdown-заголовком (Docling теряет ##):
            # строка «4 Общие положения» с ожидаемым номером — может быть склеена
            # в один блок со следующим абзацем, поэтому отделяем первую строку
            if state == "body":
                first, _, rest = text.partition("\n")
                hm = re.match(r"^(?:-\s*)?(\d{1,2})\s+([А-ЯЁ][^.:]{3,70})$", first.strip())
                # Если раздел с этим номером есть в оглавлении, строка обязана начинаться
                # как его название: иначе «3 Рассчитывают сопротивление по формуле» из
                # нумерованного перечня открывает «раздел 3»
                toc_ok = True
                if hm and hm.group(1) in toc_titles:
                    want = norm_key(toc_titles[hm.group(1)])[:12]
                    toc_ok = norm_key(hm.group(2)).startswith(want)
                if hm and toc_ok \
                        and expected_section <= int(hm.group(1)) <= expected_section + 2 \
                        and not PREFACE_ITEM_RE.match(hm.group(2)):
                    open_section(hm.group(1), hm.group(2))
                    text = rest.strip()
                    if not text:
                        continue
                else:
                    flat = re.sub(r"\s*\n\s*", " ", text)
                    gm = GLUED_HEADING_RE.match(flat)
                    lm = LONG_HEADING_RE.match(flat)
                    if gm and expected_section <= int(gm.group(1)) <= expected_section + 2:
                        # «5 Правила … 5.1 Восстановление …» одной строкой
                        open_section(gm.group(1), gm.group(2))
                        text = flat[gm.start(3):].strip()
                    elif lm and expected_section <= int(lm.group(1)) <= expected_section + 2 \
                            and not PREFACE_ITEM_RE.match(lm.group(2)):
                        # Длинный заголовок (больше 70 знаков или с точкой внутри) Docling
                        # отдаёт абзацем или пунктом списка. Отличить его от пункта
                        # нумерованного перечня можно только по соседу: сразу за
                        # заголовком раздела N идёт пункт или подраздел N.1.
                        n1, title = lm.group(1), lm.group(2).strip()
                        if not title.endswith((".", ";", ":")) \
                                and first_number_after(bi) in (f"{n1}.1", f"{n1}.1.1"):
                            open_section(n1, title)
                            title_tail = True
                            continue
                    elif tail_ok and cur_section is not None and flat[:1].islower() \
                            and not cur_section["blocks"] and len(flat) < 200:
                        # заголовок перенесён на вторую строку отдельным абзацем
                        cur_section["title"] += " " + flat
                        title_tail = True
                        continue
                    # заголовок раздела потерян целиком, а его первый пункт на месте
                    fm = CLAUSE_RE.match(flat)
                    lost_title = toc_titles.get(str(expected_section))
                    if fm and lost_title and fm.group(1) in (
                            f"{expected_section}.1", f"{expected_section}.1.1") \
                            and (re.match(r"[А-ЯЁ«(]", fm.group(2))
                                 or "термин" in lost_title.lower()):  # термин — со строчной
                        open_section(str(expected_section), lost_title)

            if re.match(r"^Дата введения\b", text):
                em = re.search(r"(\d{4}-\d{2}-\d{2})", text)
                if em and meta.get("approval") is None:
                    meta["approval"] = {"effective": em.group(1)}
                preamble_text.append(re.sub(r"\s*\n\s*", " ", text))
                continue

            if is_terms:
                plain = re.sub(r"\s*\n\s*", " ", text).lstrip("- ").strip()
                if not doc["glossary"] and plain.lower().startswith(
                        ("в настоящем", "в данном")):
                    doc["glossaryIntro"] = plain
                    content_target().append({"t": "para", "text": plain})
                    continue
                self._feed_term(doc["glossary"], text)
                continue

            target = content_target()
            self._feed_content(target, text, cur_section)
            if alias and target and target[-1]["t"] == "clause" \
                    and target[-1]["id"] != alias:
                target[-1]["alias"] = alias

        self._meta_from_preamble("\n".join(preamble_text), meta)
        meta["slug"] = designation_to_slug(meta.get("designation", self.path.stem))
        doc["preamble"] = preamble_text
        return doc

    # -- термины -----------------------------------------------------------------
    def _feed_term(self, glossary: list, text: str) -> None:
        text = re.sub(r"\s*\n\s*", " ", text)
        text = re.sub(r"^-\s*", "", text)  # термин может быть пунктом списка
        if SOURCE_REF_RE.match(text):
            if glossary:
                glossary[-1]["source"] = text.strip("[]")
            return
        bm = BARE_NUM_RE.match(text)
        if bm:
            glossary.append({"num": bm.group(1), "term": "", "def": ""})
            return
        tm = TERM_RE.match(text)
        if tm and (tm.group(1) or (glossary and not glossary[-1]["term"])
                   or len(tm.group(2)) < 90):
            num, term, definition = tm.group(1), tm.group(2), tm.group(3)
            term = term.lstrip("- ").strip()
            if not num and glossary and not glossary[-1]["term"]:
                glossary[-1]["term"] = term
                glossary[-1]["def"] = definition.strip()
                return
            glossary.append({"num": num or "", "term": term,
                             "def": definition.strip()})
            return
        # продолжение определения
        if glossary:
            glossary[-1]["def"] = (glossary[-1]["def"] + " " + text).strip()

    # -- номер пункта, разорванный пробелами --------------------------------------
    def _fix_lead_number(self, text: str, section_num: str) -> str:
        """«7. 2 Транспортные…» → «7.2 Транспортные…», «6. 2 4 Модуль…» → «6.24 Модуль…».

        Правим только номер, который принадлежит текущему разделу: так перечень
        («2. 5 лет после…») и число в тексте остаются как есть. Склейку цифр
        («2 4» → «24») разрешает только порядок: после 6.23 идёт 6.24.
        """
        m = SPACED_NUM_RE.match(text)
        if m and m.group(2) == section_num:
            joined = m.group(1) + ".".join(g for g in m.groups()[1:] if g)
            if joined != m.group(0):
                text = joined + text[m.end():]
        d = SPLIT_DIGITS_RE.match(text)
        last = self._last_clause
        if d and d.group(2) == section_num and last is not None and len(last) == 2 \
                and (int(section_num), int(d.group(3) + d.group(4))) == (last[0], last[1] + 1):
            text = f"{d.group(1)}{section_num}.{d.group(3)}{d.group(4)}{text[d.end():]}"
        return text

    # -- пункт, приклеенный к концу предыдущего абзаца ----------------------------
    def _split_inline_clauses(self, text: str, section_num: str) -> list[str]:
        """«…грунтов. 11.33 Мероприятия…» → [«…грунтов.», «11.33 Мероприятия…»].

        Docling иногда не отрывает номер пункта от предыдущего абзаца — пункт
        остаётся без якоря, а в оглавлении раздела появляется дыра. Режем только
        там, где номер продолжает нумерацию: сразу за последним пунктом раздела.
        Ссылка в тексте («согласно 11.20. Затем…») под это условие не подходит.
        """
        lead = CLAUSE_RE.match(text)
        last = self._last_clause
        if lead and lead.group(1).split(".")[0] == section_num:
            last = _num_key(lead.group(1))
        cuts: list[int] = []
        for m in INLINE_CLAUSE_RE.finditer(text):
            cand = _num_key(m.group(1))
            if str(cand[0]) == section_num and _is_next_clause(last, cand):
                cuts.append(m.start())
                last = cand
        if not cuts:
            return [text]
        parts, prev = [], 0
        for pos in cuts:
            parts.append(text[prev:pos].strip())
            prev = pos
        parts.append(text[prev:].strip())
        return [p for p in parts if p]

    # -- контент разделов ----------------------------------------------------------
    def _feed_content(self, target: list, text: str, cur_section: dict | None) -> None:
        # многострочный параграф может содержать пункт + продолжение
        text = re.sub(r"\s*\n\s*", " ", text)
        if cur_section is not None:
            parts = self._split_inline_clauses(text, cur_section["num"])
            if len(parts) > 1:
                for part in parts:
                    self._feed_content(target, part, cur_section)
                return
        cm = CLAUSE_RE.match(text)
        if cm and cur_section is not None \
                and cm.group(1).split(".")[0] == cur_section["num"]:
            num, body = cm.group(1), cm.group(2)
            target.append({"t": "clause", "num": num,
                           "id": anchor_for_clause(num), "text": body.strip()})
            self._last_clause = _num_key(num)
            return
        bm = BARE_NUM_RE.match(text)
        if bm and cur_section is not None \
                and bm.group(1).split(".")[0] == cur_section["num"]:
            target.append({"t": "clause", "num": bm.group(1),
                           "id": anchor_for_clause(bm.group(1)), "text": ""})
            self._last_clause = _num_key(bm.group(1))
            return
        lm = BULLET_RE.match(text)
        if lm or text.startswith("-"):
            item = text.lstrip("- ").lstrip("-")
            # прикрепляем к предыдущему пункту как подсписок
            if target and target[-1]["t"] in ("clause", "list"):
                if target[-1]["t"] == "clause":
                    target.append({"t": "list", "items": [item]})
                else:
                    target[-1]["items"].append(item)
                return
            target.append({"t": "list", "items": [item]})
            return
        # продолжение предыдущего пункта или обычный абзац
        if target and target[-1]["t"] == "clause" and not target[-1]["text"]:
            target[-1]["text"] = text
            return
        # Docling рвёт строки посреди предложения: абзац с маленькой буквы —
        # продолжение предыдущего пункта списка или пункта раздела
        if target and text and text[0].islower():
            last = target[-1]
            if last["t"] == "list":
                last["items"][-1] += " " + text
                return
            if last["t"] == "clause":
                last["text"] += " " + text
                return
            if last["t"] == "para":
                last["text"] += " " + text
                return
        target.append({"t": "para", "text": text})


def _num_key(num: str) -> tuple[int, ...]:
    return tuple(int(x) for x in num.split("."))


def _is_next_clause(last: tuple[int, ...] | None, cand: tuple[int, ...]) -> bool:
    """Продолжает ли номер cand нумерацию после пункта last (None — пунктов ещё не было)."""
    if last is None:
        return cand[1:] in ((1,), (1, 1))
    if cand[0] != last[0]:
        return False
    a, b = last[0], last[1]
    nexts = {(a, b + 1), (a, b + 1, 1)}
    nexts.add((a, b, last[2] + 1) if len(last) == 3 else (a, b, 1))
    return cand in nexts


_LETTER_TRANSLIT = {
    "А": "a", "Б": "b", "В": "v", "Г": "g", "Д": "d", "Е": "e", "Ж": "zh",
    "И": "i", "К": "k", "Л": "l", "М": "m", "Н": "n", "П": "p", "Р": "r",
    "С": "s", "Т": "t", "У": "u", "Ф": "f", "Х": "h", "Ц": "c", "Ш": "sh",
    "Щ": "shch", "Э": "e2", "Ю": "yu", "Я": "ya",
}


def _translit_letter(letter: str) -> str:
    return _LETTER_TRANSLIT.get(letter, letter.lower())


def parse_file(md_path: str | Path, registry: dict | None = None) -> dict:
    return SpParser(Path(md_path), registry).parse()
