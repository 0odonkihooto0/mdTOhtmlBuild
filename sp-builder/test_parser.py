# -*- coding: utf-8 -*-
"""Тесты разбора структуры: python -m unittest test_parser (из папки sp-builder)

Каждое правило здесь выросло из дефекта корпуса: Docling отдаёт заголовок
абзацем, пункт — заголовком, а номер — с пробелом внутри. Тесты фиксируют и то,
что должно распознаться, и то, что распознаваться НЕ должно.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import parser
from parser import looks_like_clause, name_from_stem, parse_file

HEAD = ("## Содержание\n\n"
        "- 1 Область применения………… 1\n"
        "- 2 Нормативные ссылки………… 1\n"
        "- 3 Правила производства работ………… 2\n"
        "- 4 Контроль………… 3\n\n"
        "## 1 Область применения\n\n"
        "1.1 Настоящий свод правил распространяется на тестовые работы.\n\n"
        "## 2 Нормативные ссылки\n\n"
        "2.1 В настоящем своде правил использованы ссылки.\n\n")


def parse(body: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "SP_999.1325800.2099_«Тестовый свод правил».md"
        path.write_text(HEAD + body, encoding="utf-8")
        return parse_file(path)


def clauses(doc: dict, sec_num: str) -> list[str]:
    sec = next(s for s in doc["sections"] if s["num"] == sec_num)
    out = [b["num"] for b in sec["blocks"] if b["t"] == "clause"]
    for sub in sec["subs"]:
        out += [b["num"] for b in sub["blocks"] if b["t"] == "clause"]
    return out


class TestLostSectionHeading(unittest.TestCase):
    """Заголовок раздела, который Docling отдал абзацем или пунктом списка."""

    LONG = ("3 Геодезический контроль точности геометрических параметров возводимых "
            "конструкций. Виды, методы и объекты контроля по стадиям производства")

    def test_long_heading_before_first_clause(self):
        doc = parse(f"- {self.LONG}\n- 3.1 Контроль точности заключается в проверке.\n\n"
                    "3.2 Контроль должен обеспечивать точность.\n")
        self.assertEqual([s["num"] for s in doc["sections"]], ["1", "2", "3"])
        self.assertEqual(doc["sections"][2]["title"], self.LONG[2:])
        self.assertEqual(clauses(doc, "3"), ["3.1", "3.2"])

    def test_numbered_list_item_is_not_heading(self):
        # «3 Рассчитывают …» — пункт перечня внутри раздела 2: за ним нет пункта 3.1
        doc = parse("3 Рассчитывают приведенное сопротивление теплопередаче по формуле\n\n"
                    "2.2 Следующий пункт раздела 2.\n")
        self.assertEqual([s["num"] for s in doc["sections"]], ["1", "2"])
        self.assertEqual(clauses(doc, "2"), ["2.1", "2.2"])

    def test_heading_glued_with_first_clause(self):
        doc = parse("- 3 Правила производства работ 3.1 Восстановление трубопроводов "
                    "следует выполнять по проекту.\n")
        self.assertEqual(doc["sections"][2]["title"], "Правила производства работ")
        self.assertEqual(clauses(doc, "3"), ["3.1"])

    def test_title_from_contents_when_heading_lost(self):
        # заголовка «3 …» нет вовсе — название берётся из «Содержания»
        doc = parse("3.1 Работы следует выполнять по проекту производства работ.\n")
        self.assertEqual(doc["sections"][2]["title"], "Правила производства работ")
        self.assertEqual(clauses(doc, "3"), ["3.1"])

    def test_preface_items_are_not_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SP_998.1325800.2099_«Тест».md"
            path.write_text("## Сведения о своде правил\n\n## 1 ИСПОЛНИТЕЛИ\n\nАО «Тест»\n\n"
                            "## 6 ВВЕДЕН ВПЕРВЫЕ\n\n" + HEAD, encoding="utf-8")
            doc = parse_file(path)
        self.assertEqual([s["title"] for s in doc["sections"]],
                         ["Область применения", "Нормативные ссылки"])


class TestTwoPartDocument(unittest.TestCase):
    """Вторая часть документа повторяет титул, предисловие и содержание (СП 308)."""

    def test_second_contents_does_not_stop_body(self):
        doc = parse("## 3 Правила производства работ\n\n"
                    "3.1 Работы выполняют по проекту.\n\n"
                    "## Часть II\n\n## Предисловие\n\n"
                    "1 ИСПОЛНИТЕЛИ - АО «Тест»\n\n"
                    "## Содержание\n\n- 4 Контроль………… 3\n\n"
                    "## 4 Контроль\n\n"
                    "4.1 Контроль ведут по журналу.\n\n"
                    "| Помещение | Площадь |\n|---|---|\n| Кладовая | 16 |\n")
        self.assertEqual([s["num"] for s in doc["sections"]], ["1", "2", "3", "4"])
        self.assertEqual(clauses(doc, "4"), ["4.1"])
        # таблица второй части на месте, предисловие в текст раздела 3 не попало
        self.assertTrue(any(b["t"] == "table" for b in doc["sections"][3]["blocks"]))
        self.assertEqual(clauses(doc, "3"), ["3.1"])
        self.assertFalse(any("ИСПОЛНИТЕЛИ" in b.get("text", "")
                             for b in doc["sections"][2]["blocks"]))


class TestClauseNumbers(unittest.TestCase):
    def test_clause_glued_to_previous_paragraph(self):
        doc = parse("## 3 Правила производства работ\n\n"
                    "3.1 К устройству фундаментов следует приступить\n\n"
                    "без промедления после приемки основания. 3.2 Мероприятия по "
                    "сохранению грунтов включают защиту котлована.\n")
        self.assertEqual(clauses(doc, "3"), ["3.1", "3.2"])

    def test_reference_inside_text_is_not_split(self):
        # «согласно 3.7. Затем…»: 3.7 не продолжает нумерацию после 3.1 — это ссылка
        doc = parse("## 3 Правила производства работ\n\n"
                    "3.1 Работы выполняют согласно 3.7. Затем составляют акт.\n")
        self.assertEqual(clauses(doc, "3"), ["3.1"])

    def test_spaced_number(self):
        doc = parse("## 3 Правила производства работ\n\n"
                    "3. 1 Транспортные сооружения проектируют по заданию.\n\n"
                    "3 . 2 Для отливок следует применять сталь.\n")
        self.assertEqual(clauses(doc, "3"), ["3.1", "3.2"])

    def test_list_numbering_is_not_clause(self):
        # «2. 5 лет …» в разделе 3 — перечень: номер раздела не совпадает
        doc = parse("## 3 Правила производства работ\n\n"
                    "3.1 Сроки хранения документов:\n\n"
                    "2. 5 лет после ввода объекта в эксплуатацию.\n")
        self.assertEqual(clauses(doc, "3"), ["3.1"])

    def test_split_digits_follow_sequence(self):
        body = "## 3 Правила производства работ\n\n" + "".join(
            f"3.{i} Пункт номер {i} раздела.\n\n" for i in range(1, 24))
        doc = parse(body + "3. 2 4 Модуль упругости кладки должен приниматься равным.\n")
        self.assertEqual(clauses(doc, "3")[-2:], ["3.23", "3.24"])


class TestClauseAsHeading(unittest.TestCase):
    """«## 5.8 Уклон маршей следует принимать:» — пункт, а не подраздел."""

    def test_sentence_heading_becomes_clause_with_old_anchor(self):
        doc = parse("## 3 Правила производства работ\n\n"
                    "## 3.1 Уклон маршей следует принимать:\n\n"
                    "- для лестниц в надземных этажах 1:2;\n")
        sec = doc["sections"][2]
        self.assertEqual(sec["subs"], [])
        clause = sec["blocks"][0]
        self.assertEqual((clause["t"], clause["id"]), ("clause", "p-3-1"))
        # прежний якорь «подраздела» остаётся вторым id: ссылки извне не ломаются
        self.assertEqual(clause["alias"], "sec-3-1")

    def test_subsection_title_stays_subsection(self):
        doc = parse("## 3 Правила производства работ\n\n## 3.1 Общие требования\n\n"
                    "3.1.1 Работы выполняют по проекту.\n")
        self.assertEqual([s["num"] for s in doc["sections"][2]["subs"]], ["3.1"])

    def test_looks_like_clause(self):
        self.assertTrue(looks_like_clause("Уклон маршей следует принимать:"))
        self.assertTrue(looks_like_clause(
            "Ориентировочная площадь и помещения даны в таблице 6."))
        # название подраздела с точкой на конце, но без глагола — название
        self.assertFalse(looks_like_clause("Расчет влияния нового строительства."))
        self.assertFalse(looks_like_clause("Общие положения"))
        # обрывок пояснения к формуле со строчной буквы — не пункт
        self.assertFalse(looks_like_clause("для λ h при упругой характеристике кладки,"))


class TestFullName(unittest.TestCase):
    STEM = "SP_435.1325800.2018_«Конструкции бетонные и железобетонные монолитные. Правила п"
    FULL = ("СП 435.1325800.2018 «Конструкции бетонные и железобетонные монолитные. "
            "Правила производства и приемки работ»")

    def _use_metadata(self, items: list[dict]) -> None:
        """Подменяет metadata.json временным файлом.

        Тест не должен зависеть от папки downloads_faufcc: в CI клон разреженный,
        в нём только sp-builder, и на настоящем файле тест падал.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "metadata.json"
        path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        patcher = mock.patch.object(parser, "METADATA_PATH", path)
        patcher.start()
        self.addCleanup(patcher.stop)
        parser._full_names.cache_clear()
        # после теста кеш сбрасывается, чтобы подменённые названия не утекли дальше
        self.addCleanup(parser._full_names.cache_clear)

    def test_truncated_filename_gets_full_title(self):
        # имя файла обрезано на «Правила п» — полное название берётся из metadata.json
        self._use_metadata([{"title": self.FULL, "filename": self.STEM + ".pdf"}])
        name = name_from_stem(self.STEM)
        self.assertEqual(name["designation"], "СП 435.1325800.2018")
        self.assertEqual(name["title"], "Конструкции бетонные и железобетонные монолитные. "
                                        "Правила производства и приемки работ")

    def test_filename_title_when_metadata_has_no_entry(self):
        # документа нет в metadata.json — остаётся название из имени файла, без кавычки
        self._use_metadata([])
        name = name_from_stem("SP_999.1325800.2099_«Тестовый свод правил»")
        self.assertEqual(name["title"], "Тестовый свод правил")

    @unittest.skipUnless(parser.METADATA_PATH.exists(),
                         "нет downloads_faufcc/metadata.json (разреженный клон в CI)")
    def test_real_metadata_is_readable(self):
        # формат настоящего файла: если загрузчик его поменяет, названия молча
        # снова станут обрывками — этот тест упадёт на машине с корпусом
        parser._full_names.cache_clear()
        self.addCleanup(parser._full_names.cache_clear)
        name = name_from_stem(self.STEM)
        self.assertTrue(name["title"].endswith("Правила производства и приемки работ"))

    def test_snip_is_split_off(self):
        name = name_from_stem("SP_48.13330.2019_«СНиП 12-01-2004 Организация строительства»")
        self.assertEqual(name["snip"], "СНиП 12-01-2004")
        self.assertEqual(name["title"], "Организация строительства")


if __name__ == "__main__":
    unittest.main()
