# -*- coding: utf-8 -*-
"""Тесты страницы: python -m unittest test_renderer (из папки sp-builder)

Фиксируют решения владельца по оформлению от 28.12.2026: на странице ровно два
призыва (кнопка в шапке и блок в конце), шапка сайта с открытыми разделами,
шрифты только со своего домена. И то, что от оформления зависеть не должно:
id, за которые держится скрипт страницы, и якоря пунктов.
"""
import re
import tempfile
import unittest
from pathlib import Path

from parser import parse_file
from renderer import FONT_PRELOAD, Renderer

MD = ("## 1 Область применения\n\n"
      "1.1 Настоящий свод правил распространяется на тестовые работы.\n\n"
      "## 2 Нормативные ссылки\n\n"
      "2.1 В настоящем своде правил использованы ссылки.\n\n"
      "## 3 Правила производства работ\n\n"
      "3.1 Работы выполняют по проекту.\n\n"
      "3.2 Скрытые работы предъявляют до закрытия.\n\n")

# вставка из оверлея — как у СП 48; с 28.12.2026 в текст не выводится
OVERLAY = {"cta": [{"afterAnchor": "sec-3", "text": "Вставка посреди текста",
                    "href": "https://komplid.ru/pto", "label": "Подробнее →"}]}


def render(overlay: dict | None = None) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "SP_999.1325800.2099_«Тестовый свод правил».md"
        path.write_text(MD, encoding="utf-8")
        doc = parse_file(path)
    return Renderer(doc, overlay).render()


class TestPage(unittest.TestCase):
    def test_two_calls_to_action_only(self):
        html = render(OVERLAY)
        self.assertEqual(html.count('<aside class="cta">'), 1)
        self.assertNotIn("Вставка посреди текста", html)
        self.assertEqual(html.count('class="topcta"'), 1)
        self.assertIn("utm_content=topbar", html)
        self.assertIn("utm_content=footer", html)

    def test_site_header(self):
        html = render()
        bar = re.search(r'<header class="topbar">(.*?)</header>', html, re.S).group(1)
        for path in ("/normativ", "/kalkulyator", "/shablony", "/blog"):
            self.assertIn(f'href="https://komplid.ru{path}"', bar)
        self.assertIn('class="brand" href="https://komplid.ru/"', bar)
        self.assertNotIn('class="crumbs"', bar)
        # скрипт страницы ищет элементы по этим id
        for el_id in ("tocToggle", "themeBtn", "curSec"):
            self.assertIn(f'id="{el_id}"', bar)
        self.assertIn('id="search"', html)
        self.assertIn('<a class="back" href="https://komplid.ru/normativ">', html)

    def test_fonts_from_own_domain(self):
        html = render()
        urls = re.findall(r"url\(([^)]+)\)", html)
        self.assertEqual(len(urls), 12)
        self.assertTrue(all(u.startswith("/fonts/") and u.endswith(".woff2") for u in urls))
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("fonts.gstatic", html)
        self.assertEqual(html.count("font-display:swap"), 12)
        for name in FONT_PRELOAD:
            self.assertIn(f'<link rel="preload" href="/fonts/{name}.woff2" as="font" '
                          f'type="font/woff2" crossorigin>', html)

    def test_launched_calls_lead_to_signup(self):
        # флаг --launched: регистрация открыта, слов про ранний доступ на странице нет
        Renderer.launched = True
        try:
            html = render()
        finally:
            Renderer.launched = False
        # в стилях слова остаются в комментарии — смотрим только разметку страницы
        body = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
        self.assertNotIn("анний доступ", body)
        self.assertNotIn("#ranniy-dostup", html)
        for place in ("topbar", "footer"):
            self.assertIn("https://app.komplid.ru/signup?utm_source=normativ&amp;utm_medium=organic"
                          f"&amp;utm_campaign=sp-999-1325800-2099&amp;utm_content={place}", html)
        self.assertIn(">Попробовать</a>", html)
        self.assertEqual(html.count('<aside class="cta">'), 1)
        # без флага — по-прежнему форма раннего доступа на главной сайта
        html = render()
        self.assertIn("#ranniy-dostup", html)
        self.assertNotIn("app.komplid.ru/signup", html)

    def test_anchors_do_not_depend_on_design(self):
        html = render(OVERLAY)
        for anchor in ("sec-1", "sec-3", "p-3-1", "p-3-2"):
            self.assertIn(f'id="{anchor}"', html)


if __name__ == "__main__":
    unittest.main()
