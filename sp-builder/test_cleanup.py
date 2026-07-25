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


class TestDoclingArtifacts(unittest.TestCase):
    def test_markdown_escapes_removed(self):
        self.assertEqual(clean_text(r"R\_bt и \[10\]"), "R_bt и [10]")

    def test_rule_lines_dropped(self):
        # черта над сноской и точки-лидеры оглавления
        self.assertEqual(clean_lines("текст\n" + r"\_" * 15 + "\n....... 7\nещё"),
                         ["текст", "ещё"])

    def test_english_title_dropped_only_in_head(self):
        doc = ("## ЗДАНИЯ ЖИЛЫЕ\n"
               "Landing sites. Design rules\n"
               "## 1 Область применения\n"
               "значение R sw, определяемое по FATO\n")
        out = clean_lines(doc)
        self.assertNotIn("Landing sites. Design rules", out)
        # латиница в теле документа — это обозначения, её трогать нельзя
        self.assertIn("значение R sw, определяемое по FATO", out)

    def test_english_heading_dropped_after_preamble_item(self):
        # «## 6 ВВЕДЕН ВПЕРВЫЕ» — пункт преамбулы, а не начало разделов:
        # граница титульной части по нему определяется неверно, поэтому
        # латинский заголовок отбрасывается независимо от позиции
        doc = ("## 6 ВВЕДЕН ВПЕРВЫЕ\n"
               "## КАМЕННЫЕ КОНСТРУКЦИИ Методы усиления\n"
               "## Masonry and reinforced masonry structures Methods of strengthening\n")
        out = clean_lines(doc)
        self.assertNotIn("## Masonry and reinforced masonry structures "
                         "Methods of strengthening", out)
        self.assertIn("## КАМЕННЫЕ КОНСТРУКЦИИ Методы усиления", out)


if __name__ == "__main__":
    unittest.main()
