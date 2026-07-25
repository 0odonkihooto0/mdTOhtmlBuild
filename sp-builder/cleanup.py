# -*- coding: utf-8 -*-
"""Чистка Docling-артефактов в markdown-текстах СП.

Правила: исправляем только форму (глифы, разрядку, переносы, мусорные строки),
никогда не трогаем числовые значения и формулировки норм.
"""
from __future__ import annotations

import re
import unicodedata

# Docling мапит математические курсивные буквы в хангыль-кодпоинты.
# Таблица перенесена из pdf-to-html/pdf_extract.py.
HANGUL = {
    "푏": "b", "퐿": "L", "푧": "z", "푇": "T", "퐵": "B", "푉": "V", "푚": "m",
    "푓": "f", "푑": "d", "ℎ": "h", "퐷": "D", "퐶": "C", "퐴": "A", "푟": "r",
    "푘": "k", "푛": "n", "푙": "l", "푁": "N", "푥": "x", "푦": "y", "푠": "s",
    "푝": "p", "휉": "ξ", "휓": "ψ", "푞": "q", "푢": "u", "푡": "t",
}

# ── Глифы шрифта Symbol ──────────────────────────────────────────────────────
# PDF-производители кладут глифы шрифта Adobe Symbol в область частного
# использования Unicode: кодпоинт = 0xF000 + код глифа. Docling переносит их
# в markdown как есть — получается «(30 <?> 3) м» вместо «(30 ± 3) м».
_SYMBOL_GLYPHS: dict[int, str] = {
    0x22: "∀", 0x24: "∃", 0x27: "∋", 0x2A: "∗", 0x2D: "−", 0x40: "≅",
    # прописные греческие
    0x41: "Α", 0x42: "Β", 0x43: "Χ", 0x44: "Δ", 0x45: "Ε", 0x46: "Φ",
    0x47: "Γ", 0x48: "Η", 0x49: "Ι", 0x4A: "ϑ", 0x4B: "Κ", 0x4C: "Λ",
    0x4D: "Μ", 0x4E: "Ν", 0x4F: "Ο", 0x50: "Π", 0x51: "Θ", 0x52: "Ρ",
    0x53: "Σ", 0x54: "Τ", 0x55: "Υ", 0x56: "ς", 0x57: "Ω", 0x58: "Ξ",
    0x59: "Ψ", 0x5A: "Ζ", 0x5C: "∴", 0x5E: "⊥",
    # строчные греческие
    0x61: "α", 0x62: "β", 0x63: "χ", 0x64: "δ", 0x65: "ε", 0x66: "φ",
    0x67: "γ", 0x68: "η", 0x69: "ι", 0x6A: "ϕ", 0x6B: "κ", 0x6C: "λ",
    0x6D: "μ", 0x6E: "ν", 0x6F: "ο", 0x70: "π", 0x71: "θ", 0x72: "ρ",
    0x73: "σ", 0x74: "τ", 0x75: "υ", 0x76: "ϖ", 0x77: "ω", 0x78: "ξ",
    0x79: "ψ", 0x7A: "ζ", 0x7E: "∼",
    # математика и типографика
    0xA0: "€", 0xA1: "ϒ", 0xA2: "′", 0xA3: "≤", 0xA4: "⁄", 0xA5: "∞",
    0xA6: "ƒ", 0xA7: "♣", 0xA8: "♦", 0xA9: "♥", 0xAA: "♠", 0xAB: "↔",
    0xAC: "←", 0xAD: "↑", 0xAE: "→", 0xAF: "↓", 0xB0: "°", 0xB1: "±",
    0xB2: "″", 0xB3: "≥", 0xB4: "×", 0xB5: "∝", 0xB6: "∂", 0xB7: "•",
    0xB8: "÷", 0xB9: "≠", 0xBA: "≡", 0xBB: "≈", 0xBC: "…", 0xBF: "↵",
    0xC0: "ℵ", 0xC1: "ℑ", 0xC2: "ℜ", 0xC3: "℘", 0xC4: "⊗", 0xC5: "⊕",
    0xC6: "∅", 0xC7: "∩", 0xC8: "∪", 0xC9: "⊃", 0xCA: "⊇", 0xCB: "⊄",
    0xCC: "⊂", 0xCD: "⊆", 0xCE: "∈", 0xCF: "∉", 0xD0: "∠", 0xD1: "∇",
    0xD2: "®", 0xD3: "©", 0xD4: "™", 0xD5: "∏", 0xD6: "√", 0xD7: "·",
    0xD8: "¬", 0xD9: "∧", 0xDA: "∨", 0xDB: "⇔", 0xDC: "⇐", 0xDD: "⇑",
    0xDE: "⇒", 0xDF: "⇓", 0xE0: "◊", 0xE1: "⟨", 0xE2: "®", 0xE3: "©",
    0xE4: "™", 0xE5: "∑", 0xF1: "⟩", 0xF2: "∫",
}
# ASCII-коды в Symbol совпадают с обычными знаками
for _ch in " !#%&()+,./0123456789:;<=>?[]_{|}":
    _SYMBOL_GLYPHS.setdefault(ord(_ch), _ch)

# Обрезки многострочных скобок, интегралов, корней — чистая вёрстка формулы:
# в тексте это мусор, сами формулы приходят картинками (formula_crops.py)
_SYMBOL_LAYOUT = ({0x60, 0xBD, 0xBE} | set(range(0xE6, 0xF0))
                  | set(range(0xF3, 0xFF))
                  # 0x81/0x82 в кодировке Symbol не определены: в корпусе это
                  # маркеры легенды рисунка, сам рисунок восстановлен картинкой
                  | {0x81, 0x82})

_PUA_TABLE: dict[int, str] = {0xF000 + code: repl
                              for code, repl in _SYMBOL_GLYPHS.items()}
_PUA_TABLE.update({0xF000 + code: "" for code in _SYMBOL_LAYOUT})
# расширенный блок Symbol (обрезки скобок + знаки без засечек)
_PUA_TABLE.update({cp: "" for cp in range(0xF8E5, 0xF8FF)})
_PUA_TABLE.update({0xF8E8: "®", 0xF8E9: "©", 0xF8EA: "™"})

# ── Кириллица со сдвигом кодпоинтов ──────────────────────────────────────────
# Часть PDF отдаёт кириллицу глифами со сдвигом: кодпоинт = байт CP1251 + 0x17A
# («Издание официальное» → «ɂɡɞɚɧɢɟ ɨɮɢɰɢɚɥɶɧɨɟ»). Так пришёл весь СП 54.13330.
_CP1251_SHIFT = 0x17A
_CP1251_TABLE: dict[int, str] = {}
for _b in range(0x80, 0x100):
    try:
        _CP1251_TABLE[_b + _CP1251_SHIFT] = bytes([_b]).decode("cp1251")
    except UnicodeDecodeError:
        pass  # байт не определён в CP1251 — оставляем символ как есть
_SHIFTED_CYRILLIC = range(0xC0 + _CP1251_SHIFT, 0x100 + _CP1251_SHIFT)

# Одиночные глифы МФА вместо греческих букв: «ɛ vol» → «ε vol».
# Порядковый индикатор вместо знака градуса: «минус 8 ºС» → «минус 8 °С»
# (в русском техническом тексте º не встречается по назначению).
# Микро-знак → греческая мю, псевдографика вместо тире → тире.
_IPA_TABLE = {ord("ɛ"): "ε", ord("º"): "°", ord("µ"): "μ", ord("─"): "—"}

# Математические курсивы Unicode (𝑏, 𝜆, 𝑅) — формально корректны, но выпадают
# из шрифта страницы и не находятся поиском по документу. NFKD возвращает
# базовую букву; применяем ТОЛЬКО к этому блоку — глобальный NFKD сломал бы
# «м²» → «м2» и «№» → «No».
_MATH_TABLE: dict[int, str] = {}
for _cp in range(0x1D400, 0x1D800):
    _plain = unicodedata.normalize("NFKD", chr(_cp))
    if _plain and _plain != chr(_cp):
        _MATH_TABLE[_cp] = _plain

# Разряженные ключевые слова из PDF-вёрстки: «Т а б л и ц а» → «Таблица»
_SPACED_WORDS = ["Таблица", "Примечание", "Примечания", "СВОД ПРАВИЛ"]

# Отдельно стоящие номера страниц и римские цифры колонтитулов
_PAGE_NUM_RE = re.compile(r"^\s*(?:\d{1,3}|[IVXLC]{1,5})\s*$")

# Docling экранирует спецсимволы markdown: «R\_bt» вместо «R_bt».
# Экранирование в тексте не рендерится, а протекает в вывод как есть.
_MD_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])")

# Типографские разделители из PDF: черта над сноской, линия для подписи,
# точки-лидеры оглавления. Содержания не несут.
_RULE_LINE_RE = re.compile(r"^[\s_.]{3,}\d{0,4}\s*$")

# Английский перевод названия с титульного листа («Landing sites. Design rules»):
# в русскоязычном документе он лишний. Отбрасываем в титульной части и в любом
# заголовке — целиком латинский заголовок в русском СП всегда перевод названия.
# В обычных строках тела латиницу не трогаем: там формулы и обозначения
# (FATO, IFC, R sw), а граница титульной части ненадёжна — в преамбуле
# встречаются нумерованные пункты вида «## 6 ВВЕДЕН ВПЕРВЫЕ».
_LATIN_TITLE_RE = re.compile(r"[A-Za-z][A-Za-z0-9 ,.\-()'’:;/&]{9,128}$")
_SECTION_START_RE = re.compile(r"##\s+\d+\s")

# Плоские степени единиц: «м 3 /с» → «м³/с». Только после самих единиц измерения —
# иначе портится обычный текст («Часть 2.» ≠ «Часть²»).
_SUPERSCRIPT_RE = re.compile(r"(?<![а-яёa-z])(мм|см|дм|км|м)\s([23])(?![0-9.,]?\d)")
_SUP_MAP = {"2": "²", "3": "³"}


def _unspace_word(word: str) -> re.Pattern:
    # «Т а б л и ц а» — буквы через одиночные пробелы
    pattern = r"\s?".join(re.escape(ch) for ch in word.replace(" ", ""))
    return re.compile(pattern)


def _fix_cp1251_shift(text: str) -> str:
    """Кириллица со сдвигом кодпоинтов → нормальный текст.

    Правим только документы, где такого текста массово: одиночный символ из
    того же диапазона — это математика (ɛ = ε), и сдвиг его бы испортил.
    """
    distinct = {c for c in text if ord(c) in _SHIFTED_CYRILLIC}
    if len(distinct) < 10:
        return text
    return text.translate(_CP1251_TABLE)


def clean_text(text: str) -> str:
    """Чистка всего исходного текста до разбиения на строки."""
    text = _fix_cp1251_shift(text)
    text = text.translate(_PUA_TABLE)   # глифы Symbol из области частного использования
    text = text.translate(_MATH_TABLE)
    text = text.translate(_IPA_TABLE)
    for k in sorted(HANGUL, key=len, reverse=True):
        text = text.replace(k, HANGUL[k])
    # маркер нераспознанного глифа: по определению не несёт информации,
    # а рендерится чёрным ромбом посреди текста
    text = text.replace("�", "")
    # экранирование markdown из Docling: «\_\_\_», «R\_bt», «\[1\]»
    text = _MD_ESCAPE_RE.sub(r"\1", text)
    # каноническая композиция: «и» + бреве → «й» (PDF отдаёт разложенную форму)
    return unicodedata.normalize("NFC", text)


def clean_line(line: str) -> str | None:
    """Чистка одной строки. None — строку нужно выбросить."""
    line = line.rstrip()
    if _PAGE_NUM_RE.match(line):
        return None
    if _RULE_LINE_RE.match(line):
        return None
    # неразрывные и двойные пробелы схлопываем ДО поиска разрядки
    # (markdown-таблицы не трогаем)
    line = line.replace(" ", " ")
    if not line.lstrip().startswith("|"):
        line = re.sub(r"[ \t]{2,}", " ", line)
    # разрядка ключевых слов: «Т а б л и ц а» → «Таблица»
    if " " in line:
        for word in _SPACED_WORDS:
            spaced = " ".join(word.replace(" ", ""))
            if spaced in line:
                line = line.replace(spaced, word)
    # степени единиц: «м 3 /с» → «м³/с» (только после единиц измерения)
    line = _SUPERSCRIPT_RE.sub(lambda m: m.group(1) + _SUP_MAP[m.group(2)], line)
    return line


def clean_lines(text: str) -> list[str]:
    text = clean_text(text)
    lines = text.split("\n")
    # граница титульной части: до неё выбрасываем англоязычный перевод названия
    head_end = next((i for i, ln in enumerate(lines)
                     if _SECTION_START_RE.match(ln)), len(lines))
    out: list[str] = []
    for i, raw in enumerate(lines):
        stripped = raw.strip()
        if ((i < head_end or stripped.startswith("#"))
                and _LATIN_TITLE_RE.fullmatch(stripped.lstrip("#").strip())):
            continue
        line = clean_line(raw)
        if line is None:
            continue
        out.append(line)
    return out
