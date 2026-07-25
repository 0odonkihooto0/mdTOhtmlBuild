# -*- coding: utf-8 -*-
"""Тесты чистки глифов: python -m unittest discover sp-builder

Правила неочевидные и легко ломаются: один и тот же диапазон кодпоинтов
означает то кириллицу со сдвигом, то математический символ — разбор зависит
от контекста всего документа.
"""
import unittest

from cleanup import clean_lines, clean_text


class TestSymbolPua(unittest.TestCase):
    """Глифы шрифта Symbol из области частного использования (U+F000 + код)."""

    def test_plusminus(self):
        self.assertEqual(clean_text("(30  3) м"), "(30 ± 3) м")

    def test_greek_and_relations(self):
        self.assertEqual(clean_text("    "),
                         "α λ ≤ ≥ °")

    def test_layout_pieces_dropped(self):
        # обрезки многострочной скобки — вёрстка формулы, в тексте мусор
        self.assertEqual(clean_text("a  b"), "a  b")


class TestCp1251Shift(unittest.TestCase):
    """Кириллица глифами со сдвигом: кодпоинт = байт CP1251 + 0x17A."""

    MANGLED = ("ɂɡɞɚɧɢɟ ɨɮɢɰɢɚɥɶɧɨɟ Ɇɨɫɤɜɚ ɋɜɟɞɟɧɢɹ ɨ ɫɜɨɞɟ ɩɪɚɜɢɥ "
               "ɂɋɉɈɅɇɂɌȿɅɖ Ⱥɤɰɢɨɧɟɪɧɨɟ ɨɛɳɟɫɬɜɨ")

    def test_document_wide_shift_decoded(self):
        out = clean_text(self.MANGLED)
        self.assertIn("Издание официальное", out)
        self.assertIn("ИСПОЛНИТЕЛЬ", out)
        self.assertIn("Акционерное общество", out)

    def test_isolated_epsilon_not_decoded_as_cyrillic(self):
        # ɛ (U+025B) попадает в тот же диапазон, но здесь это ε, а не «б»:
        # правило сдвига должно сработать только для массово битого документа
        out = clean_text("ɛ vol - объемная деформация")
        self.assertEqual(out, "ε vol - объемная деформация")
        self.assertNotIn("б vol", out)


class TestMathAndMisc(unittest.TestCase):
    def test_math_italic_normalized(self):
        # 𝑏 (U+1D44F), 𝜆 (U+1D706) → базовые буквы, иначе выпадают из поиска
        self.assertEqual(clean_text("\U0001d44f и \U0001d706"), "b и λ")

    def test_units_superscript_preserved(self):
        # нормализация не должна трогать «м²»: глобальный NFKD сломал бы это
        self.assertEqual(clean_text("12 Вт/(м² ºС)"), "12 Вт/(м² °С)")

    def test_number_sign_preserved(self):
        self.assertEqual(clean_text("приказ № 861/пр"), "приказ № 861/пр")

    def test_spaced_heading_collapsed(self):
        self.assertEqual(clean_lines("Т а б л и ц а  5"), ["Таблица 5"])


if __name__ == "__main__":
    unittest.main()
