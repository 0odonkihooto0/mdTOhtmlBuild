# -*- coding: utf-8 -*-
"""Рендерер: модель документа + оверлей → самодостаточный HTML (тема Komplid oklch).

Ни одного стороннего запроса: весь CSS/JS инлайном (см. docs/00-STRATEGY-SEO-AEO-GEO.md,
blindspot D-4). Шрифты с 28.12.2026 — со своего домена, из /fonts/ сайта komplid.ru
(решение владельца; см. FONT_CSS ниже). Открытая с диска страница их не найдёт
и покажется системным шрифтом — это ожидаемо.
"""
from __future__ import annotations

import html as H
import json
import re

# ── CSS (токены Komplid oklch — из pdf-to-html/html_gen.py ≡ design-эталона) ──

CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --font-ui:'Inter',system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  --font-mono:'JetBrains Mono',ui-monospace,Menlo,Monaco,monospace;
  --r-2:6px;--r-3:8px;--r-4:12px;
  --bg:oklch(0.985 0.002 85);--ink:oklch(0.28 0.02 255);
  --card:#fff;--border:oklch(0.90 0.004 255);
  --muted:oklch(0.55 0.01 255);--inset:oklch(0.95 0.003 85);
  --accent:oklch(0.72 0.14 65);--accent-soft:oklch(0.72 0.14 65 / 0.14);
  --accent-ink:oklch(0.45 0.10 65);--ok:oklch(0.62 0.14 145);
  --warn:oklch(0.72 0.14 75);--err:oklch(0.58 0.18 25);--info:oklch(0.55 0.14 250);
  --shadow-1:0 1px 3px oklch(0.20 0.01 255/0.06);--shadow-2:0 4px 12px oklch(0.20 0.01 255/0.08);
}
html[data-theme="dark"]{
  --bg:oklch(0.17 0.01 255);--ink:oklch(0.94 0.004 255);
  --card:oklch(0.22 0.01 255);--border:oklch(0.32 0.01 255);
  --muted:oklch(0.62 0.01 255);--inset:oklch(0.20 0.01 255);
  --accent:oklch(0.75 0.13 65);--accent-soft:oklch(0.75 0.13 65/0.18);
  --accent-ink:oklch(0.82 0.10 65);
  --shadow-1:0 1px 3px oklch(0 0 0/0.3);--shadow-2:0 4px 12px oklch(0 0 0/0.4);
}
html{scroll-behavior:smooth}
body{font-family:var(--font-ui);background:var(--bg);color:var(--ink);line-height:1.6;
  font-size:15px;-webkit-font-smoothing:antialiased}
a{color:var(--accent-ink);text-decoration:none}
a:hover{text-decoration:underline}
#progress{position:fixed;top:0;left:0;height:3px;width:0;background:var(--accent);z-index:60}
.topbar{position:sticky;top:0;z-index:50;display:flex;align-items:center;gap:14px;
  padding:10px 20px;background:color-mix(in oklch,var(--bg) 88%,transparent);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--border)}
.topbar .crumbs{font-size:12.5px;color:var(--muted);white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.topbar .crumbs a{color:var(--muted)}
.topbar .spacer{flex:1}
.topcta{flex:none;font-size:12.5px;font-weight:600;white-space:nowrap;padding:7px 12px;
  border-radius:var(--r-2);background:var(--accent);color:oklch(0.2 0.03 65)}
.topcta:hover{text-decoration:none;filter:brightness(1.06)}
.iconbtn{width:34px;height:34px;border-radius:var(--r-2);border:1px solid var(--border);
  background:var(--card);color:var(--ink);cursor:pointer;display:grid;place-items:center;
  font-size:15px;flex:none}
.iconbtn:hover{background:var(--accent-soft)}
#tocToggle{display:none}
.layout{display:grid;grid-template-columns:290px minmax(0,1fr);max-width:1280px;margin:0 auto}
.toc{position:sticky;top:55px;align-self:start;max-height:calc(100vh - 55px);overflow-y:auto;
  padding:28px 20px 48px 28px;border-right:1px solid var(--border);font-size:13px}
.toc h3{font-family:var(--font-mono);font-size:10.5px;text-transform:uppercase;
  letter-spacing:.12em;color:var(--muted);margin:18px 0 10px;font-weight:600}
.toc ul{list-style:none}
.toc li{margin:1px 0}
.toc .trow{display:flex;align-items:flex-start}
.toc .tw{flex:none;width:17px;height:20px;margin-top:3px;border:none;background:none;
  color:var(--muted);cursor:pointer;font-size:9px;padding:0;transition:transform .15s}
.toc .tw::before{content:"▸"}
.toc .tw.open{transform:rotate(90deg);color:var(--accent-ink)}
.toc .tw-sp{flex:none;width:17px}
.toc a{flex:1;min-width:0;color:var(--ink);display:block;padding:4px 8px 4px 2px;
  border-radius:var(--r-2);font-size:12.8px;line-height:1.35}
.toc a:hover{background:var(--accent-soft);color:var(--accent-ink);text-decoration:none}
.toc a.active{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.toc ul.sub{margin-left:15px;border-left:1px solid var(--border);padding-left:2px}
.toc ul.sub a{font-size:12.2px;color:var(--muted)}
.toc ul.sub ul.sub a{font-size:11.8px}
.toc .num{font-family:var(--font-mono);font-size:10.5px;color:var(--accent);margin-right:6px}
#search{width:100%;padding:8px 11px;border:1px solid var(--border);border-radius:var(--r-2);
  background:var(--card);color:var(--ink);font:inherit;font-size:13px}
#search:focus{outline:2px solid var(--accent-soft);border-color:var(--accent)}
#sres{margin-top:8px}
#sres .hit{display:block;padding:7px 9px;border:1px solid var(--border);border-radius:var(--r-2);
  margin-bottom:6px;background:var(--card);cursor:pointer;font-size:12px;line-height:1.4}
#sres .hit:hover{border-color:var(--accent)}
#sres .hit .n{font-family:var(--font-mono);color:var(--accent);font-size:10.5px;font-weight:600}
#sres mark{background:var(--accent-soft);color:var(--accent-ink);border-radius:2px;padding:0 1px}
#sres .more{font-size:11.5px;color:var(--muted);padding:4px 9px}
.main{padding:36px 52px 120px;max-width:860px;min-width:0;overflow-wrap:break-word}
.doc-head{margin-bottom:40px;padding-bottom:26px;border-bottom:1px solid var(--border)}
.eyebrow{font-family:var(--font-mono);font-size:11px;text-transform:uppercase;
  letter-spacing:.12em;color:var(--accent-ink);margin-bottom:10px;font-weight:600}
h1{font-weight:650;font-size:30px;line-height:1.22;letter-spacing:-.02em;margin-bottom:14px}
.badges{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.badge{display:inline-flex;align-items:center;gap:6px;font-family:var(--font-mono);
  font-size:11px;padding:4px 10px;border-radius:999px;border:1px solid var(--border);
  background:var(--card);color:var(--muted)}
.badge b{color:var(--ink);font-weight:600}
.badge.st-active{border-color:color-mix(in oklch,var(--ok) 40%,transparent);color:var(--ok)}
.badge.st-active b{color:var(--ok)}
.badge.st-superseded{border-color:color-mix(in oklch,var(--warn) 60%,transparent);color:var(--accent-ink)}
.badge.st-superseded b{color:var(--accent-ink)}
.superseded{margin:14px 0;padding:12px 16px;border:1px solid color-mix(in oklch,var(--warn) 60%,transparent);
  border-left-width:4px;border-radius:8px;background:color-mix(in oklch,var(--warn) 10%,transparent);
  font-size:14.5px;line-height:1.55;color:var(--ink)}
.disclaimer{font-size:12.5px;color:var(--muted);background:var(--inset);
  border:1px solid var(--border);border-radius:var(--r-3);padding:10px 14px;margin:14px 0}
.tldr{background:var(--card);border:1px solid var(--border);border-left:3px solid var(--accent);
  border-radius:var(--r-3);padding:18px 22px;font-size:14.5px;box-shadow:var(--shadow-1);margin:18px 0}
.tldr .lbl{font-family:var(--font-mono);font-size:10px;text-transform:uppercase;
  letter-spacing:.11em;color:var(--accent-ink);font-weight:600;display:block;margin-bottom:7px}
.hl-chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.hl-chips a{font-size:12.5px;border:1px solid var(--border);border-radius:999px;
  padding:5px 12px;background:var(--card);color:var(--ink)}
.hl-chips a:hover{border-color:var(--accent);color:var(--accent-ink);text-decoration:none}
.sec{margin-bottom:52px;scroll-margin-top:70px}
.sec>h2{font-size:22px;font-weight:650;letter-spacing:-.01em;margin-bottom:18px;
  padding-bottom:8px;border-bottom:1px solid var(--border);scroll-margin-top:70px}
.sec>h2 .num,.subsec>h3 .num{display:inline-flex;align-items:center;justify-content:center;
  min-width:26px;height:24px;padding:0 8px;background:var(--accent-soft);color:var(--accent-ink);
  font-family:var(--font-mono);font-size:11px;font-weight:600;border-radius:var(--r-2);
  margin-right:10px;vertical-align:2px}
.subsec{margin:26px 0;scroll-margin-top:70px}
.subsec>h3{font-size:17px;font-weight:650;margin-bottom:12px;scroll-margin-top:70px}
h4.subhead{font-size:14.5px;font-weight:650;margin:20px 0 10px;color:var(--accent-ink)}
.clause{position:relative;margin:0 0 12px;padding-left:66px;font-size:14.5px;
  scroll-margin-top:70px;border-radius:var(--r-2)}
.clause .cnum{position:absolute;left:0;top:2px;font-family:var(--font-mono);font-size:11.5px;
  font-weight:600;letter-spacing:.02em}
.clause .cnum a{color:var(--accent)}
.clause .cnum a:hover{text-decoration:none;color:var(--accent-ink)}
.acopy,.aquote{position:absolute;left:-26px;top:0;width:22px;height:22px;border:none;cursor:pointer;
  background:transparent;color:var(--muted);font-size:13px;opacity:0;border-radius:var(--r-2)}
.aquote{top:24px;font-size:11px}
.clause:hover .acopy,.clause:hover .aquote{opacity:1}
.acopy:hover,.aquote:hover{color:var(--accent-ink);background:var(--accent-soft)}
.clause.flash{background:var(--accent-soft);transition:background 1.2s}
p.bp{margin:0 0 12px;font-size:14.5px}
ul.cl{margin:2px 0 14px 84px;font-size:14.2px}
ul.cl li{margin:0 0 7px;padding-left:2px}
figure.fig{margin:20px 0;border:1px solid var(--border);border-radius:var(--r-3);
  overflow:hidden;box-shadow:var(--shadow-1);background:#fff}
figure.fig img{display:block;max-width:100%;height:auto;margin:0 auto}
figure.formula{margin:14px 0;border:1px solid var(--border);border-radius:var(--r-3);
  background:#fff;padding:10px 16px;overflow-x:auto}
figure.formula img{display:block;max-width:100%;height:auto}
.img-missing{background:var(--inset);border:1px dashed var(--border);border-radius:var(--r-3);
  padding:14px 18px;margin:16px 0;font-size:13px;color:var(--muted)}
figure.tbl{margin:20px 0;overflow-x:auto;border:1px solid var(--border);
  border-radius:var(--r-3);box-shadow:var(--shadow-1)}
figure.tbl table{border-collapse:collapse;width:100%;font-size:13.5px;background:var(--card)}
figure.tbl th{font-family:var(--font-mono);font-size:11px;text-transform:uppercase;
  letter-spacing:.06em;text-align:left;color:var(--muted);padding:10px 14px;
  border-bottom:2px solid var(--border);background:var(--inset)}
figure.tbl td{padding:9px 14px;border-bottom:1px solid var(--border);vertical-align:top}
figure.tbl tr:last-child td{border-bottom:none}
figure.tbl tr:hover td{background:var(--accent-soft)}
dl.glossary dt{font-weight:650;font-size:14.5px;padding:13px 0 3px;border-top:1px solid var(--border);
  scroll-margin-top:70px}
dl.glossary dt .num{font-family:var(--font-mono);font-size:11px;color:var(--accent);margin-right:8px}
dl.glossary dd{font-size:14px;color:var(--ink);padding:0 0 12px;margin:0}
dl.glossary .src{display:block;font-family:var(--font-mono);font-size:11px;color:var(--muted);margin-top:4px}
.std{font-family:var(--font-mono);font-size:12.5px;color:var(--ok);white-space:nowrap}
a.std:hover{text-decoration:underline}
a.bibref{font-family:var(--font-mono);font-size:12px}
ol.biblio{margin:14px 0 0;font-size:13.5px;list-style:none}
ol.biblio li{margin-bottom:10px;scroll-margin-top:70px;padding-left:44px;position:relative}
ol.biblio .bibn{position:absolute;left:0;font-family:var(--font-mono);font-size:12px;
  color:var(--accent);font-weight:600}
.cta{display:flex;gap:14px;align-items:center;background:var(--accent-soft);
  border:1px solid color-mix(in oklch,var(--accent) 35%,transparent);
  border-radius:var(--r-3);padding:16px 20px;margin:22px 0;font-size:14px}
.cta a{font-weight:600;white-space:nowrap}
.faq details{border:1px solid var(--border);border-radius:var(--r-3);background:var(--card);
  margin-bottom:10px;box-shadow:var(--shadow-1)}
.faq summary{cursor:pointer;padding:14px 18px;font-weight:600;font-size:14.5px;list-style:none;
  display:flex;gap:10px;align-items:center}
.faq summary::before{content:"▸";font-family:var(--font-mono);color:var(--accent);
  transition:transform .2s;font-size:12px}
.faq details[open] summary::before{transform:rotate(90deg)}
.faq .a{padding:0 18px 16px 40px;font-size:14px;color:var(--ink)}
.related{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;margin-top:14px}
.related a{display:block;border:1px solid var(--border);border-radius:var(--r-3);
  background:var(--card);padding:14px 16px;font-size:13.5px;box-shadow:var(--shadow-1)}
.related a:hover{border-color:var(--accent);text-decoration:none}
.related .k{font-family:var(--font-mono);font-size:10px;text-transform:uppercase;
  letter-spacing:.1em;color:var(--muted);display:block;margin-bottom:5px}
footer.doc-foot{margin-top:64px;padding-top:22px;border-top:1px solid var(--border);
  font-size:12.5px;color:var(--muted)}
details.docinfo{margin:16px 0;font-size:13px}
details.docinfo summary{cursor:pointer;color:var(--muted);font-size:13px}
details.docinfo .body{padding:12px 0 0;color:var(--muted)}
details.docinfo .body p{margin-bottom:8px}
.cursec{font-family:var(--font-mono);font-size:11.5px;color:var(--accent-ink);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:32vw;flex:none}
#totop{position:fixed;right:18px;bottom:18px;z-index:52;width:38px;height:38px;
  border-radius:50%;border:1px solid var(--border);background:var(--card);color:var(--ink);
  cursor:pointer;box-shadow:var(--shadow-2);display:none;font-size:16px;line-height:1}
#totop.show{display:block}
#totop:hover{background:var(--accent-soft);color:var(--accent-ink)}
#lightbox{position:fixed;inset:0;z-index:70;background:rgba(0,0,0,.78);display:none;
  align-items:center;justify-content:center;padding:24px;cursor:zoom-out}
#lightbox.open{display:flex}
#lightbox img{max-width:96vw;max-height:92vh;background:#fff;border-radius:8px;padding:12px}
figure.fig img,figure.formula img{cursor:zoom-in}
@media (max-width:960px){
  .layout{grid-template-columns:1fr}
  .toc{position:fixed;left:0;top:55px;bottom:0;width:min(320px,86vw);background:var(--bg);
    z-index:55;transform:translateX(-102%);transition:transform .2s;border-right:1px solid var(--border);
    box-shadow:var(--shadow-2);max-height:none}
  .toc.open{transform:none}
  #tocToggle{display:grid}
  .main{padding:28px 20px 90px}
  .clause{padding-left:0;padding-top:20px}
  .clause .cnum{top:0}
  .acopy{left:auto;right:0;opacity:.5}
  .aquote{left:auto;right:26px;top:0;opacity:.5}
  .cursec{display:none}
  .topbar{gap:10px;padding:10px 14px}
  .topcta{padding:7px 10px;font-size:12px}
  ul.cl{margin-left:22px}
}
@media print{
  .topbar,.toc,#progress,.acopy,.aquote,#search,#sres,.cta,.related,#totop,#lightbox,.topcta{display:none!important}
  .layout{display:block}
  .main{max-width:none;padding:0}
  body{font-size:11.5pt;background:#fff;color:#000}
  .sec{break-inside:avoid-page}
  a{color:#000}
}
"""

# ── Шрифты сайта со своего домена (решение владельца 28.12.2026) ──────────────
# Те же три семейства, что на komplid.ru: Geologica — заголовки и слово «Комплид»,
# Onest — текст, JetBrains Mono — номера пунктов и метки. Файлы лежат на сайте
# в public/fonts/ (там же README: лицензия OFL, откуда взяты, как обновить).
# Адрес — абсолютный от корня сайта: страница отдаётся с komplid.ru, сторонних
# запросов нет. Каждый файл — вариативный woff2 на одно подмножество Google Fonts;
# unicode-range оттуда же, поэтому браузер качает только файлы тех алфавитов,
# символы которых есть на странице (обычно — кириллица и латиница).
_FONT_SUBSETS = {
    "cyrillic-ext": "U+0460-052F, U+1C80-1C8A, U+20B4, U+2DE0-2DFF, U+A640-A69F, U+FE2E-FE2F",
    "cyrillic": "U+0301, U+0400-045F, U+0490-0491, U+04B0-04B1, U+2116",
    "latin-ext": ("U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, "
                  "U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, "
                  "U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF"),
    "latin": ("U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, "
              "U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, "
              "U+FEFF, U+FFFD"),
}
# (семейство в CSS, префикс файла, диапазон начертаний вариативного файла)
_FONTS = (
    ("Geologica", "geologica", "500 700"),
    ("Onest", "onest", "400 600"),
    ("JetBrains Mono", "jetbrains-mono", "500 600"),
)
FONT_URL = "/fonts/{}.woff2"
# Предзагрузка — только того, что нужно первому экрану на любой странице:
# кириллица текста и заголовка. Остальное браузер подтянет по unicode-range.
FONT_PRELOAD = ("onest-cyrillic", "geologica-cyrillic")


def _font_faces() -> str:
    rules = []
    for family, prefix, weight in _FONTS:
        for subset, urange in _FONT_SUBSETS.items():
            rules.append(
                f"@font-face{{font-family:'{family}';font-style:normal;font-weight:{weight};"
                f"font-display:swap;src:url({FONT_URL.format(prefix + '-' + subset)}) "
                f"format('woff2');unicode-range:{urange}}}")
    return "\n" + "\n".join(rules) + "\n"


FONT_CSS = _font_faces()

# ── Оформление сайта, декабрь 2026 ───────────────────────────────────────────
# Слой поверх базовой строки CSS: те же цвета, шрифты и размеры, что на главной
# komplid.ru, и шапка сайта вместо строки-«хлебных крошек». Утверждён владельцем
# 28.12.2026 по образцу на СП 48 и СП 20 (светлая и тёмная тема, 1440 и 390 px).
# Базовые правила выше сознательно не переписаны: слой проверен именно поверх них,
# поэтому правку оформления вносить сюда, а не в CSS. Разметка документа, якоря
# пунктов и скрипты от слоя не зависят.
CSS_SITE = FONT_CSS + r"""
:root{
  --font-ui:'Onest',system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  --font-display:'Geologica','Onest',system-ui,sans-serif;
  --font-mono:'JetBrains Mono',ui-monospace,Menlo,Monaco,monospace;
  --ink:oklch(0.2 0.008 255);--border:oklch(0.89 0.004 255);--muted:oklch(0.44 0.008 255);
  --inset:oklch(0.96 0.003 85);--accent:oklch(0.72 0.16 62);--accent-soft:oklch(0.72 0.16 62/0.16);
  --accent-ink:oklch(0.46 0.12 56);--mark:oklch(0.66 0.17 58);--top:66px;
}
html[data-theme="dark"]{
  --bg:oklch(0.17 0.008 255);--ink:oklch(0.97 0.004 255);--card:oklch(0.2 0.008 255);
  --border:oklch(0.28 0.008 255);--muted:oklch(0.74 0.007 255);--inset:oklch(0.16 0.008 255);
  --accent:oklch(0.72 0.16 62);--accent-soft:oklch(0.72 0.16 62/0.18);--accent-ink:oklch(0.8 0.13 66);
  --mark:oklch(0.76 0.16 66);
}
body{font-size:16.5px;line-height:1.65}

/* Шапка — как на сайте: знак, открытые разделы, ранний доступ */
.topbar{height:var(--top);gap:22px;padding:0 clamp(14px,3.3vw,48px)}
.brand{flex:none;display:flex;align-items:center;gap:11px;color:var(--ink)}
.brand:hover{text-decoration:none}
.brand svg{display:block;fill:var(--mark)}
.brand span{font:700 19px var(--font-display);letter-spacing:.005em;text-transform:uppercase}
.sitenav{display:flex;gap:20px;font-size:14px;font-weight:500;white-space:nowrap}
.sitenav a{padding:6px 0;color:var(--ink)}
.sitenav a:hover{color:var(--accent-ink);text-decoration:none}
.sitenav a[aria-current]{box-shadow:inset 0 -2px var(--accent)}
.cursec{font-size:12.5px;color:var(--muted)}
.iconbtn{width:36px;height:36px;border-radius:8px}
.topcta{display:inline-flex;align-items:center;height:36px;padding:0 17px;border-radius:8px;
  font-size:13.5px;color:#1a0f00}

/* Оглавление и поиск */
.layout{grid-template-columns:320px minmax(0,1fr);max-width:1360px}
.toc{top:var(--top);max-height:calc(100vh - var(--top));padding:30px 22px 48px 32px;font-size:14px}
.toc h3{font-size:12px;margin:20px 0 10px}
.toc a{font-size:14px;padding:5px 9px 5px 3px}
.toc ul.sub a{font-size:13.5px}
.toc ul.sub ul.sub a{font-size:13px}
.toc .num{font-size:12px}
#search{height:44px;padding:0 13px;border-radius:9px;background:var(--inset);font-size:15px}
#sres .hit{border-radius:8px;font-size:13.5px}
#sres .hit .n{font-size:12px}
#sres .more{font-size:13px}

/* Заголовок документа */
.main{padding:44px 60px 120px;max-width:900px}
.back{display:inline-block;margin-bottom:18px;font-size:14px;color:var(--muted)}
.eyebrow{font-size:12px}
h1{margin-bottom:18px;font-family:var(--font-display);font-weight:600;
  font-size:clamp(30px,3.3vw,46px);line-height:1.08;letter-spacing:-.03em;text-wrap:balance}
.badge{padding:5px 11px;font-size:12.5px}
.disclaimer{padding:12px 16px;border-radius:10px;font-size:14px}
.tldr{padding:20px 24px;border-radius:12px;font-size:16px;box-shadow:none}
.tldr .lbl{font-size:12px}
.hl-chips a{padding:6px 13px;font-size:14px}
details.docinfo,details.docinfo summary{font-size:14.5px}

/* Текст документа */
.sec,.sec>h2,.subsec,.subsec>h3,.clause,dl.glossary dt,ol.biblio li{scroll-margin-top:calc(var(--top) + 16px)}
.sec>h2{font-family:var(--font-display);font-weight:600;font-size:clamp(24px,2.2vw,30px);
  line-height:1.15;letter-spacing:-.025em}
.sec>h2 .num,.subsec>h3 .num{height:26px;font-size:12.5px}
.subsec>h3{font-family:var(--font-display);font-weight:600;font-size:20px;letter-spacing:-.015em}
h4.subhead{font-size:16px}
.clause{padding-left:76px;font-size:16px}
.clause .cnum{top:4px;font-size:12.5px}
p.bp{font-size:16px}
ul.cl{margin-left:96px;font-size:15.5px}
figure.tbl table{font-size:14.5px}
figure.tbl th{font-size:12px}
dl.glossary dt{font-size:16px}
dl.glossary dd{font-size:15.5px}
dl.glossary dt .num,dl.glossary .src{font-size:12.5px}
.std{font-size:13.5px}
a.bibref{font-size:13px}
ol.biblio{font-size:15px}
ol.biblio .bibn{font-size:13px}

/* Призыв — амбровый блок, как «Записали один раз, увидели все» на главной */
.cta{gap:22px;padding:22px 26px;border:0;border-radius:14px;background:oklch(0.79 0.155 70);
  color:#1a0f00;font-size:16.5px;font-weight:500;line-height:1.45}
.cta a{flex:none;display:inline-flex;align-items:center;min-height:46px;padding:0 20px;
  border-radius:9px;background:#1a0f00;color:#fff}
.cta a:hover{background:oklch(0.32 0.05 60);text-decoration:none}
.faq details{border-radius:12px;box-shadow:none}
.faq summary{padding:16px 20px;font-size:16.5px}
.faq .a{padding:0 20px 18px 42px;font-size:15.5px}
.related a{padding:16px 18px;border-radius:12px;font-size:15px;box-shadow:none}
.related .k{font-size:12px}
footer.doc-foot{font-size:14px}

@media (max-width:1100px){.cursec{display:none}}
@media (max-width:960px){
  .sitenav{display:none}
  .topbar{gap:12px}
  .toc{top:var(--top)}
  .main{padding:28px 18px 90px}
  .clause{padding-left:0}
  ul.cl{margin-left:22px}
  .cta{flex-direction:column;align-items:flex-start}
}
@media (max-width:480px){
  .brand span{display:none}
  /* длинная плашка на узком экране переносится как текст, а не колонками */
  .badge{display:inline-block;border-radius:10px}
}
@media print{.brand,.sitenav,.back{display:none!important}}
"""

# ── JS ────────────────────────────────────────────────────────────────────────

JS = r"""
(function(){
  // Тема
  var tbtn=document.getElementById('themeBtn');
  tbtn.addEventListener('click',function(){
    var cur=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',cur);
    try{localStorage.setItem('komplid_theme',cur)}catch(e){}
  });
  // Прогресс чтения
  var bar=document.getElementById('progress');
  addEventListener('scroll',function(){
    var h=document.documentElement,max=h.scrollHeight-h.clientHeight;
    bar.style.width=(max>0?(h.scrollTop/max*100):0)+'%';
  },{passive:true});
  // Мобильное оглавление
  var toc=document.getElementById('toc'),tt=document.getElementById('tocToggle');
  tt.addEventListener('click',function(){toc.classList.toggle('open')});
  toc.addEventListener('click',function(e){if(e.target.tagName==='A')toc.classList.remove('open')});
  // Сворачиваемое оглавление: шевроны
  toc.querySelectorAll('.tw').forEach(function(b){
    b.addEventListener('click',function(e){
      e.stopPropagation();
      var li=b.closest('li'),ul=li&&li.querySelector(':scope > ul.sub');
      if(!ul)return;
      ul.hidden=!ul.hidden;
      b.classList.toggle('open',!ul.hidden);
      if(!ul.hidden){ul.dataset.manual='1'}else{delete ul.dataset.manual}
    });
  });
  function twOf(ul){
    var li=ul.parentElement;
    return li&&li.querySelector(':scope > .trow > .tw');
  }
  function expandBranch(a){
    var p=a.parentElement;
    while(p&&p!==toc){
      if(p.classList&&p.classList.contains('sub')&&p.hidden){
        p.hidden=false;
        var tw=twOf(p);if(tw)tw.classList.add('open');
      }
      p=p.parentElement;
    }
  }
  // Scroll-spy: подсветка активного раздела + авто-раскрытие его ветки
  // (ветки, раскрытые вручную, не сворачиваем)
  var links={},heads=document.querySelectorAll('.sec[id],.subsec[id]');
  toc.querySelectorAll('a[href^="#"]').forEach(function(a){links[a.getAttribute('href').slice(1)]=a});
  var cursec=document.getElementById('curSec');
  var active=null;
  function setActive(a){
    if(active===a)return;
    if(active)active.classList.remove('active');
    a.classList.add('active');active=a;
    if(cursec){
      // textContent склеивает «8Название» — вернуть пробел после номера
      var nn=a.querySelector('.num');
      cursec.textContent=nn
        ?nn.textContent+' '+a.textContent.slice(nn.textContent.length)
        :a.textContent;
    }
    toc.querySelectorAll('ul.sub:not([hidden])').forEach(function(u){
      if(u.dataset.manual==='1')return;
      if(u.contains(a))return;
      u.hidden=true;
      var tw=twOf(u);if(tw)tw.classList.remove('open');
    });
    expandBranch(a);
  }
  var io=new IntersectionObserver(function(es){
    es.forEach(function(en){
      if(en.isIntersecting){
        var a=links[en.target.id];
        if(a)setActive(a);
      }
    });
  },{rootMargin:'0px 0px -75% 0px'});
  heads.forEach(function(s){io.observe(s)});
  // при заходе по прямой ссылке — раскрыть ветку цели
  if(location.hash){
    var t0=toc.querySelector('a[href="'+location.hash+'"]');
    if(t0)expandBranch(t0);
  }
  // Копирование якорной ссылки
  document.querySelectorAll('.acopy').forEach(function(b){
    b.addEventListener('click',function(){
      var url=location.origin+location.pathname+'#'+b.getAttribute('data-id');
      (navigator.clipboard?navigator.clipboard.writeText(url):Promise.reject())
        .catch(function(){var i=document.createElement('input');i.value=url;
          document.body.appendChild(i);i.select();document.execCommand('copy');i.remove();})
        .finally(function(){b.textContent='✓';setTimeout(function(){b.textContent='⧉'},1200)});
    });
  });
  // Подсветка цели перехода
  function flash(){
    var el=location.hash&&document.getElementById(location.hash.slice(1));
    if(el&&el.classList.contains('clause')){el.classList.add('flash');
      setTimeout(function(){el.classList.remove('flash')},1600)}
  }
  addEventListener('hashchange',flash);flash();
  // Поиск по документу (DOM-индекс, без внешних запросов).
  // Морфология по-простому: слова длиннее 5 символов усекаются на 2 символа
  // окончания — «скрытые работы» находит «скрытых работ».
  var input=document.getElementById('search'),res=document.getElementById('sres');
  var items=[].map.call(document.querySelectorAll('[data-s][id]'),function(el){
    var t,ct=el.querySelector('.ctext');
    if(ct){t=ct.textContent}
    else if(el.tagName==='DT'){
      var dd=el.nextElementSibling,ns=el.querySelector('.num');
      t=el.textContent+(dd&&dd.tagName==='DD'?' — '+dd.textContent:'');
      if(ns)t=t.replace(ns.textContent,'').trim();
    } else {t=el.textContent}
    return {el:el,id:el.id,num:el.getAttribute('data-n')||'',
            text:t.replace(/\s+/g,' ').trim()};
  });
  function norm(s){return s.toLowerCase().replace(/ё/g,'е')}
  function stems(q){
    return norm(q).split(/[^a-zа-я0-9.\-]+/).filter(function(w){return w.length>=2})
      .map(function(w){return w.length>5?w.slice(0,-2):w});
  }
  var t=null;
  input.addEventListener('input',function(){
    clearTimeout(t);t=setTimeout(run,120);
  });
  function run(){
    var q=input.value.trim();res.innerHTML='';
    if(q.length<3)return;
    var st=stems(q);if(!st.length)return;
    var hits=[],i,it,txt,pos,ok,j;
    for(i=0;i<items.length&&hits.length<80;i++){
      it=items[i];txt=norm(it.text);ok=true;pos=-1;
      for(j=0;j<st.length;j++){
        var p=txt.indexOf(st[j]);
        if(p<0){ok=false;break}
        if(pos<0||p<pos)pos=p;
      }
      if(ok)hits.push({it:it,pos:pos,len:st[0].length});
    }
    var frag=document.createDocumentFragment();
    hits.slice(0,25).forEach(function(h){
      var d=document.createElement('div');d.className='hit';
      var mlen=Math.max(h.len,3);
      var s=Math.max(0,h.pos-38),snip=h.it.text.slice(s,h.pos),
          match=h.it.text.slice(h.pos,h.pos+mlen),
          tail=h.it.text.slice(h.pos+mlen,h.pos+mlen+60);
      d.innerHTML=(h.it.num?'<span class="n">'+h.it.num+'</span> ':'')+
        (s>0?'…':'')+esc(snip)+'<mark>'+esc(match)+'</mark>'+esc(tail)+'…';
      d.addEventListener('click',function(){
        location.hash=h.it.id;h.it.el.scrollIntoView({behavior:'smooth',block:'center'});
        h.it.el.classList.add('flash');setTimeout(function(){h.it.el.classList.remove('flash')},1600);
        toc.classList.remove('open');
      });
      frag.appendChild(d);
    });
    if(hits.length>25){var m=document.createElement('div');m.className='more';
      m.textContent='Показаны 25 из '+hits.length+' совпадений — уточните запрос';frag.appendChild(m)}
    if(!hits.length){var z=document.createElement('div');z.className='more';
      z.textContent='Ничего не найдено';frag.appendChild(z)}
    res.appendChild(frag);
  }
  function esc(s){var d=document.createElement('div');d.textContent=s;return d.innerHTML}
  // Цитата пункта: «СП …, п. N: текст» + ссылка — для писем и предписаний
  var DES=(document.querySelector('.doc-head')||document.body).getAttribute('data-n')||'';
  function toClipboard(s,b,orig){
    (navigator.clipboard?navigator.clipboard.writeText(s):Promise.reject())
      .catch(function(){var i=document.createElement('textarea');i.value=s;
        document.body.appendChild(i);i.select();document.execCommand('copy');i.remove();})
      .finally(function(){b.textContent='✓';setTimeout(function(){b.textContent=orig},1200)});
  }
  document.querySelectorAll('.aquote').forEach(function(b){
    b.addEventListener('click',function(){
      var cl=b.closest('.clause'),ct=cl&&cl.querySelector('.ctext');
      var txt=(ct?ct.textContent:'').replace(/\s+/g,' ').trim();
      var url=location.origin+location.pathname+'#'+b.getAttribute('data-id');
      toClipboard(DES+', п. '+b.getAttribute('data-n')+': «'+txt+'»\n'+url,b,'❝');
    });
  });
  // Лайтбокс: клик по рисунку или формуле — увеличение
  var lb=document.createElement('div');lb.id='lightbox';
  var lbi=document.createElement('img');lbi.alt='';lb.appendChild(lbi);
  document.body.appendChild(lb);
  document.addEventListener('click',function(e){
    if(lb.classList.contains('open')){lb.classList.remove('open');return}
    var im=e.target.closest&&e.target.closest('figure.fig img,figure.formula img');
    if(im){lbi.src=im.getAttribute('src');lb.classList.add('open')}
  });
  // Кнопка «Наверх»
  var totop=document.createElement('button');
  totop.id='totop';totop.title='Наверх';totop.textContent='↑';
  document.body.appendChild(totop);
  totop.addEventListener('click',function(){scrollTo({top:0,behavior:'smooth'})});
  addEventListener('scroll',function(){
    totop.classList.toggle('show',document.documentElement.scrollTop>600);
  },{passive:true});
  // Хоткеи: «/» — поиск, Esc — закрыть лайтбокс/оглавление
  addEventListener('keydown',function(e){
    var tag=(document.activeElement||{}).tagName||'';
    if(e.key==='/'&&!/INPUT|TEXTAREA|SELECT/.test(tag)){
      e.preventDefault();
      if(innerWidth<=960)toc.classList.add('open');
      input.focus();
    }else if(e.key==='Escape'){
      lb.classList.remove('open');toc.classList.remove('open');
      if(document.activeElement===input)input.blur();
    }
  });
})();
"""

# Тема: авто по системной (и следим за её сменой), пока пользователь не выбрал
# сам. Ключ komplid_theme — общий с маркетинг-сайтом (src/lib/theme.ts):
# выбор темы синхронизируется между сайтом и страницами СП.
THEME_BOOT = (
    "(function(){try{"
    "var mq=matchMedia('(prefers-color-scheme: dark)');"
    "function sys(){return mq.matches?'dark':'light'}"
    "var saved=localStorage.getItem('komplid_theme');"
    "document.documentElement.setAttribute('data-theme',saved||sys());"
    "if(mq.addEventListener)mq.addEventListener('change',function(){"
    "if(!localStorage.getItem('komplid_theme'))"
    "document.documentElement.setAttribute('data-theme',sys())});"
    "}catch(e){}})();"
)

# базовый URL публикации: кросс-ссылки и canonical указывают на komplid.ru
# с первого дня (публичный контракт из docs/01-SP-PAGES-PLAN.md §3, §7)
SITE_BASE = "https://komplid.ru"

# Название продукта на сайте пишется кириллицей (решение владельца 17.08.2026);
# латиница остаётся только в адресах.
BRAND = "Комплид"

# Картинка для ссылок — общая для раздела, её отдаёт сайт (src/app/normativ/opengraph-image.tsx).
# Это адрес в мета-теге, а не ресурс страницы: сама страница по-прежнему ничего не грузит извне.
OG_IMAGE = f"{SITE_BASE}/normativ/opengraph-image"

# Призыв по умолчанию — на каждой странице корпуса. Раньше путь к продукту был только
# у СП 48 (через оверлей), у остальных 322 документов — одна ссылка «Komplid» в подвале.
# Заявление сверено с кодом приложения 11.12.2026; регистрация закрыта, поэтому
# зовём в ранний доступ, а не «попробовать бесплатно».
# С 28.12.2026 на странице ровно два призыва: кнопка в шапке и этот блок в конце
# (решение владельца); вставки внутри текста не выводятся — см. render_sections.
DEFAULT_CTA_TEXT = ("Ведёте исполнительную документацию? В «Комплид» акт скрытых работ "
                    "создаётся из записи общего журнала, а XML выгружается по схемам Минстроя.")
DEFAULT_CTA_LABEL = "Получить ранний доступ →"
TOP_CTA_LABEL = "Ранний доступ"

# Шапка сайта (с 28.12.2026, вместо строки-«хлебных крошек»): знак со словом —
# ссылка на главную, открытые без регистрации разделы, тема и ранний доступ.
# Знак — тот же контур, что в шапке komplid.ru (design/landing-reference.html сайта);
# цвет задаёт CSS (--mark), поэтому в тёмной теме он светлее, как на сайте.
BRAND_MARK_PATH = ("M4.2 49.8A11 11 0 0 1 19.8 34.2L51 65.4Q76 40 107.2 9.2A4 4 0 0 1 "
                   "112.8 14.8Q80 53 54.5 84.5Q41 86.6 38.2 83.8Z")
# Разделы — как в шапке сайта; «Нормативы» отмечен текущим, страница документа — в нём.
SITE_NAV = (
    ("Нормативы", "/normativ"),
    ("Калькуляторы", "/kalkulyator"),
    ("Шаблоны", "/shablony"),
    ("Блог", "/blog"),
)


def waitlist_href(slug: str, place: str) -> str:
    """Ссылка на форму раннего доступа с меткой документа и места на странице."""
    return (f"{SITE_BASE}/?utm_source=normativ&utm_medium=organic"
            f"&utm_campaign={slug}&utm_content={place}#ranniy-dostup")


# День запуска (сборка с флагом build.py --launched). Регистрация открыта — кнопки зовут
# не в ранний доступ, а попробовать, и ведут в приложение. Подписи и метки — как у кнопок
# сайта после запуска (signupHref в src/lib/waitlist.ts репозитория сайта). По умолчанию
# выключено: пока регистрация закрыта, ссылка в приложение вела бы в тупик.
SIGNUP_BASE = "https://app.komplid.ru/signup"
LAUNCHED_CTA_LABEL = "Попробовать бесплатно →"
LAUNCHED_TOP_CTA_LABEL = "Попробовать"


def signup_href(slug: str, place: str) -> str:
    """Ссылка на регистрацию с меткой документа и места на странице (после запуска)."""
    return (f"{SIGNUP_BASE}?utm_source=normativ&utm_medium=organic"
            f"&utm_campaign={slug}&utm_content={place}")


def metrika_snippet(counter_id: str) -> str:
    """Счётчик Яндекс.Метрики. Включается ТОЛЬКО флагом сборки --metrika-id.

    По умолчанию страницы не грузят ничего внешнего (правило §3.9 CLAUDE.md), и счётчик
    это правило нарушает осознанно: без него 323 страницы из 427 не видны в статистике
    сайта вовсе. Решение включать его — за владельцем, поэтому флаг, а не константа.
    Параметры те же, что у счётчика на остальных страницах сайта.
    """
    cid = "".join(ch for ch in str(counter_id) if ch.isdigit())
    if not cid:
        return ""
    return (
        '<script>(function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};'
        'm[i].l=1*new Date();k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,'
        'a.parentNode.insertBefore(k,a)})(window,document,"script",'
        f'"https://mc.yandex.ru/metrika/tag.js?id={cid}","ym");'
        f'ym({cid},"init",{{ssr:true,webvisor:true,clickmap:true,referrer:document.referrer,'
        'url:location.href,accurateTrackBounce:true,trackLinks:true});</script>'
        f'<noscript><div><img src="https://mc.yandex.ru/watch/{cid}" '
        'style="position:absolute;left:-9999px" alt=""></div></noscript>'
    )

# обозначения бывают составными через слэш: «СанПиН 2.3/2.4.3590-20»
STD_RE = re.compile(
    r"(СП|ГОСТ Р|ГОСТ|СНиП|СанПиН)\s?(\d[\d.]*(?:/\d[\d.]*)*(?:[-–][\d.]+)*)")
BIBREF_RE = re.compile(r"\[(\d{1,2})\]")
APPENDIX_MENTION_RE = re.compile(r"(приложени[еиюя][хм]?\s+)([А-Я])(?![а-яА-Я])")
SECTION_MENTION_RE = re.compile(r"(раздел[еауом]{0,2}\s+)(\d{1,2})(?![.\d])")


class Renderer:
    # Счётчик выключен, пока сборке явно не передан номер (см. metrika_snippet)
    metrika_id: str = ""
    # Приложение запущено: кнопки ведут на регистрацию (см. signup_href). Флаг --launched.
    launched: bool = False

    def __init__(self, doc: dict, overlay: dict | None = None,
                 registry: dict | None = None,
                 images: dict[int, str] | None = None,
                 formulas: dict[int, str] | None = None):
        self.doc = doc
        self.ov = overlay or {}
        self.registry = registry or {}
        self.images = images or {}
        self.formulas = formulas or {}
        meta = doc["meta"]
        self.designation = meta.get("designation", "")
        self.slug = meta.get("slug", "")
        # Номер счётчика Метрики; пусто — счётчика на странице нет (значение по умолчанию).
        # Выставляется атрибутом класса из build.py по флагу --metrika-id.
        self.metrika_id = type(self).metrika_id
        self.launched = type(self).launched
        self.appendix_letters = {a["letter"]: a["id"] for a in doc["appendices"]}
        self.section_nums = {s["num"]: s["id"] for s in doc["sections"]}
        self.biblio_ns = {b["n"] for b in doc["biblio"]}
        # в текстах СП обычно упоминаются без года («СП 126.13330») —
        # индекс по базовому обозначению для кросс-ссылок
        self._by_base: dict[str, dict] = {}
        ambiguous: set[str] = set()
        for key, entry in self.registry.items():
            base = re.sub(r"\.(19|20)\d{2}$", "", key)
            if base == key:
                continue
            if base in self._by_base:
                ambiguous.add(base)
            else:
                self._by_base[base] = entry
        for base in ambiguous:
            self._by_base.pop(base, None)

    def _registry_lookup(self, designation: str) -> dict | None:
        entry = self.registry.get(designation)
        if entry:
            return entry
        # с явным (несовпавшим) годом не линкуем — это другая редакция
        if re.search(r"\.(19|20)\d{2}$", designation):
            return None
        return self._by_base.get(designation)

    # ── инлайн-обогащение ────────────────────────────────────────────────────
    def enrich(self, text: str) -> str:
        esc = H.escape(text)

        def bib(m):
            n = int(m.group(1))
            if n in self.biblio_ns:
                return f'<a class="bibref" href="#bib-{n}">[{n}]</a>'
            return m.group(0)
        esc = BIBREF_RE.sub(bib, esc)

        def std(m):
            label = f"{m.group(1)} {m.group(2).rstrip('.,;')}"
            trail = m.group(2)[len(m.group(2).rstrip('.,;')):]
            full = H.unescape(label)
            if full.startswith("СП ") and not full.startswith(self.designation):
                entry = self._registry_lookup(full.split(",")[0])
                if entry and entry.get("published") and entry.get("slug") != self.slug:
                    return (f'<a class="std" href="/normativ/{entry["slug"]}">{label}</a>' + trail)
            return f'<span class="std">{label}</span>{trail}'
        esc = STD_RE.sub(std, esc)

        def app(m):
            aid = self.appendix_letters.get(m.group(2))
            if aid:
                return f'{m.group(1)}<a href="#{aid}">{m.group(2)}</a>'
            return m.group(0)
        esc = APPENDIX_MENTION_RE.sub(app, esc)

        def sec(m):
            sid = self.section_nums.get(m.group(2))
            if sid:
                return f'{m.group(1)}<a href="#{sid}">{m.group(2)}</a>'
            return m.group(0)
        esc = SECTION_MENTION_RE.sub(sec, esc)
        return esc

    # ── блоки контента ───────────────────────────────────────────────────────
    def render_blocks(self, blocks: list) -> str:
        out: list[str] = []
        for b in blocks:
            t = b["t"]
            if t == "clause":
                out.append(self._clause(b))
            elif t == "list":
                items = "".join(f"<li>{self.enrich(i)}</li>" for i in b["items"])
                out.append(f'<ul class="cl">{items}</ul>')
            elif t == "para":
                out.append(f'<p class="bp">{self.enrich(b["text"])}</p>')
            elif t == "subhead":
                out.append(f'<h4 class="subhead">{H.escape(b["text"])}</h4>')
            elif t == "table":
                out.append(self._table(b))
            elif t == "image":
                out.append(self._image(b))
            elif t == "formula":
                out.append(self._formula(b))
        return "\n".join(out)

    def _formula(self, b: dict) -> str:
        src = self.formulas.get(b["n"])
        if src:
            # номер формулы «(N.M)» входит в вырезку — bbox покрывает всю строку
            return (f'<figure class="formula"><img src="{H.escape(src)}" loading="lazy" '
                    f'alt="Формула из оригинального издания '
                    f'{H.escape(self.designation)}"></figure>')
        return ('<div class="img-missing">Формула из оригинального документа '
                'не распознана при конвертации. Сверьтесь с '
                '<a href="https://minstroyrf.gov.ru/" rel="noopener">официальным '
                'изданием</a>.</div>')

    def _image(self, b: dict) -> str:
        src = self.images.get(b["n"])
        if src:
            return (f'<figure class="fig"><img src="{H.escape(src)}" loading="lazy" '
                    f'alt="Рисунок {b["n"]} из оригинального издания '
                    f'{H.escape(self.designation)}"></figure>')
        return ('<div class="img-missing">Здесь в оригинальном документе — рисунок или '
                'форма, не распознанные при конвертации. Сверьтесь с '
                '<a href="https://minstroyrf.gov.ru/" rel="noopener">официальным изданием</a>.</div>')

    def _clause(self, b: dict) -> str:
        cid, num = b["id"], b["num"]
        # прежний якорь пункта, который раньше ошибочно был «подразделом»
        alias = f'<a id="{b["alias"]}"></a>' if b.get("alias") else ""
        return (
            f'{alias}<div class="clause" id="{cid}" data-s data-n="{num}">'
            f'<button class="acopy" data-id="{cid}" title="Скопировать ссылку на пункт {num}">⧉</button>'
            f'<button class="aquote" data-id="{cid}" data-n="{num}" '
            f'title="Скопировать текст пункта {num} с ссылкой">❝</button>'
            f'<span class="cnum"><a href="#{cid}" title="Пункт {num}">{num}</a></span>'
            f'<div class="ctext">{self.enrich(b["text"])}</div></div>'
        )

    def _table(self, b: dict) -> str:
        head = ""
        if b["header"]:
            cells = "".join(f"<th>{self.enrich(c)}</th>" for c in b["header"])
            head = f"<thead><tr>{cells}</tr></thead>"
        rows = []
        for r in b["body"]:
            cells = "".join(f"<td>{self.enrich(c)}</td>" for c in r)
            rows.append(f"<tr>{cells}</tr>")
        return (f'<figure class="tbl"><table>{head}<tbody>{"".join(rows)}</tbody>'
                f"</table></figure>")

    # ── крупные части страницы ───────────────────────────────────────────────
    def _toc_li(self, href: str, num: str, label: str,
                children: list[str]) -> str:
        n = f'<span class="num">{num}</span>' if num else ""
        link = f'<a href="#{href}">{n}{H.escape(label)}</a>'
        if children:
            return (f'<li><div class="trow">'
                    f'<button class="tw" aria-label="Развернуть"></button>{link}</div>'
                    f'<ul class="sub" hidden>{"".join(children)}</ul></li>')
        return f'<li><div class="trow"><span class="tw-sp"></span>{link}</div></li>'

    def _toc_clauses(self, blocks: list) -> list[str]:
        out: list[str] = []
        for b in blocks:
            if b["t"] == "clause":
                out.append(self._toc_li(b["id"], b["num"],
                                        _shorten(b["text"], 40), []))
        return out

    def render_toc(self) -> str:
        li: list[str] = []
        if self.doc["intro"]:
            li.append(self._toc_li("vvedenie", "", "Введение", []))
        for s in self.doc["sections"]:
            kids: list[str] = []
            if "термины" in s["title"].lower() and self.doc["glossary"]:
                kids = [self._toc_li(f"term-{g['num'].replace('.', '-')}",
                                     g["num"], _shorten(g["term"], 40), [])
                        for g in self.doc["glossary"] if g["num"] and g["term"]]
            else:
                kids = self._toc_clauses(s["blocks"])
                for sub in s["subs"]:
                    kids.append(self._toc_li(sub["id"], sub["num"], sub["title"],
                                             self._toc_clauses(sub["blocks"])))
            li.append(self._toc_li(s["id"], s["num"], s["title"], kids))
        for a in self.doc["appendices"]:
            kids = [self._toc_li(sub["id"], sub["num"], _shorten(sub["title"], 40), [])
                    for sub in a["subs"]]
            li.append(self._toc_li(a["id"], a["letter"],
                                   _shorten(a["title"], 60), kids))
        if self.doc["biblio"]:
            li.append(self._toc_li("biblio", "", "Библиография", []))
        if self.ov.get("faq"):
            li.append(self._toc_li("faq", "", "Частые вопросы", []))
        return "".join(li)

    def render_sections(self) -> str:
        # Призывы внутри текста (поле cta оверлея, вставка после раздела afterAnchor)
        # не выводятся с 28.12.2026. Причина — решение владельца при переходе
        # на оформление сайта: на странице остаётся один призыв в шапке («Ранний
        # доступ») и один внизу (блок после документа), вставки посреди нормы
        # их дублировали. Данные в оверлеях (сейчас — только у СП 48) сохранены:
        # вернуть вставки — восстановить cta_map и два вызова _cta() здесь
        # (см. историю git этого файла).
        out: list[str] = []
        if self.doc["intro"]:
            out.append(f'<section class="sec" id="vvedenie" data-s data-n="Введение">'
                       f"<h2>Введение</h2>{self.render_blocks(self.doc['intro'])}</section>")
        for s in self.doc["sections"]:
            body = [f'<section class="sec" id="{s["id"]}">'
                    f'<h2><span class="num">{s["num"]}</span>{H.escape(s["title"])}</h2>']
            if "термины" in s["title"].lower() and self.doc["glossary"]:
                body.append(self._glossary())
            else:
                body.append(self.render_blocks(s["blocks"]))
                for sub in s["subs"]:
                    body.append(
                        f'<div class="subsec" id="{sub["id"]}">'
                        f'<h3><span class="num">{sub["num"]}</span>{H.escape(sub["title"])}</h3>'
                        f'{self.render_blocks(sub["blocks"])}</div>')
            body.append("</section>")
            out.append("".join(body))
        return "\n".join(out)

    def _glossary(self) -> str:
        items: list[str] = []
        intro = self.doc.get("glossaryIntro")
        prefix = f'<p class="bp">{H.escape(intro)}</p>' if intro else ""
        for g in self.doc["glossary"]:
            if not g["term"] and not g["def"]:
                continue
            tid = f"term-{g['num'].replace('.', '-')}" if g["num"] else ""
            num = f'<span class="num">{g["num"]}</span>' if g["num"] else ""
            src = (f'<span class="src">Источник: {H.escape(g["source"])}</span>'
                   if g.get("source") else "")
            attr = f' id="{tid}"' if tid else ""
            items.append(f'<dt{attr} data-s data-n="{g["num"]}">{num}'
                         f'{H.escape(g["term"])}</dt>'
                         f"<dd>{self.enrich(g['def'])}{src}</dd>")
        return f'{prefix}<dl class="glossary">{"".join(items)}</dl>'

    def render_appendices(self) -> str:
        out: list[str] = []
        for a in self.doc["appendices"]:
            grif = f' <small style="font-weight:400;color:var(--muted)">({H.escape(a["grif"])})</small>' \
                if a.get("grif") else ""
            out.append(f'<section class="sec" id="{a["id"]}">'
                       f'<h2><span class="num">{a["letter"]}</span>'
                       f'Приложение {a["letter"]}{grif}. {H.escape(a["title"])}</h2>')
            out.append(self.render_blocks(a["blocks"]))
            for sub in a["subs"]:
                sid = sub["id"]
                out.append(f'<div class="subsec" id="{sid}">'
                           f'<h3><span class="num">{sub["num"]}</span>'
                           f'{H.escape(sub["title"])}</h3>'
                           f'{self.render_blocks(sub["blocks"])}</div>')
            out.append("</section>")
        return "\n".join(out)

    def render_biblio(self) -> str:
        if not self.doc["biblio"]:
            return ""
        # номер [N] — видимым текстом: устойчиво к копированию и цитированию
        items = "".join(
            f'<li id="bib-{b["n"]}" data-s data-n="[{b["n"]}]">'
            f'<span class="bibn">[{b["n"]}]</span> {H.escape(b["text"])}</li>'
            for b in self.doc["biblio"])
        return (f'<section class="sec" id="biblio"><h2>Библиография</h2>'
                f'<ol class="biblio">{items}</ol></section>')

    def render_faq(self) -> str:
        faq = self.ov.get("faq") or []
        if not faq:
            return ""
        items = "".join(
            f"<details{' open' if i == 0 else ''}><summary>{H.escape(f['q'])}</summary>"
            f'<div class="a">{self.enrich(f["a"])}</div></details>'
            for i, f in enumerate(faq))
        return (f'<section class="sec faq" id="faq"><h2>Частые вопросы</h2>{items}</section>')

    def render_related(self) -> str:
        rel = self.ov.get("related") or []
        if not rel:
            return ""
        cards = "".join(
            f'<a href="{H.escape(r["href"])}"><span class="k">{H.escape(r["kind"])}</span>'
            f'{H.escape(r["title"])}</a>' for r in rel)
        return (f'<section class="sec" id="related"><h2>Связанные материалы</h2>'
                f'<div class="related">{cards}</div></section>')

    def _cta(self, c: dict) -> str:
        return (f'<aside class="cta"><span>{H.escape(c["text"])}</span>'
                f'<a href="{H.escape(c["href"])}" rel="nofollow">{H.escape(c.get("label", "Подробнее →"))}</a></aside>')

    # ── head: SEO/JSON-LD ─────────────────────────────────────────────────────
    def _canonical(self) -> str:
        """Канонический URL: оверлей может переопределить, иначе — контрактный."""
        return (self.ov.get("seo", {}).get("canonical")
                or f"{SITE_BASE}/normativ/{self.slug}")

    def json_ld(self) -> str:
        meta = self.doc["meta"]
        seo = self.ov.get("seo", {})
        canonical = self._canonical()
        approval = meta.get("approval") or {}
        scripts = []
        full_name = f"{self.designation} «{meta.get('title', '')}»"
        # Legislation, а не TechArticle: свод правил — нормативный документ, и у типа
        # есть для этого свои поля (обозначение, вид акта, кем принят, юрисдикция).
        # Поисковику и ассистентам так понятнее, что страница — сам документ, а не статья о нём.
        article = {
            "@context": "https://schema.org", "@type": "Legislation",
            "name": full_name,
            "headline": full_name,
            "legislationIdentifier": self.designation,
            "legislationType": "Свод правил",
            "legislationJurisdiction": "RU",
            "legislationDate": approval.get("date"),
            "legislationPassedBy": {"@type": "GovernmentOrganization", "name": "Минстрой России"},
            "inLanguage": "ru",
            "about": "Свод правил (строительные нормы Российской Федерации)",
            "isBasedOn": "https://minstroyrf.gov.ru/",
            "datePublished": approval.get("date"),
            "dateModified": (self.ov.get("status") or {}).get("checkedAt"),
            "publisher": {"@type": "Organization", "name": BRAND, "alternateName": "Komplid",
                          "url": "https://komplid.ru"},
        }
        article = {k: v for k, v in article.items() if v is not None}
        if canonical:
            article["mainEntityOfPage"] = canonical
        scripts.append(article)
        crumbs = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Главная",
                 "item": "https://komplid.ru/"},
                {"@type": "ListItem", "position": 2, "name": "Нормативные документы",
                 "item": "https://komplid.ru/normativ"},
                {"@type": "ListItem", "position": 3,
                 "name": self.designation, "item": canonical or None},
            ],
        }
        scripts.append(crumbs)
        if self.ov.get("faq"):
            scripts.append({
                "@context": "https://schema.org", "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f["q"],
                     "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                    for f in self.ov["faq"]],
            })
        out = []
        for s in scripts:
            payload = json.dumps(s, ensure_ascii=False)
            payload = payload.replace("</", "<\\/")  # защита от </script>
            out.append(f'<script type="application/ld+json">{payload}</script>')
        return "\n".join(out)

    def _default_description(self) -> str:
        """Описание для поисковика, когда оверлея нет (322 документа из 323).

        Без него <meta name="description"> на странице не было вовсе. Собирается
        из того, что известно о документе наверняка: обозначение, название и
        счётчики структуры. Ничего о статусе и редакции — этого генератор не знает.
        """
        meta = self.doc["meta"]
        name = _shorten(meta.get("title", ""), 90)
        parts = [_count(len(self.doc["sections"]), "раздел", "раздела", "разделов")]
        if self.doc["appendices"]:
            parts.append(_count(len(self.doc["appendices"]),
                                "приложение", "приложения", "приложений"))
        if self.doc["glossary"]:
            parts.append(_count(len(self.doc["glossary"]), "термин", "термина", "терминов"))
        snip = f" (взамен {meta['snip']})" if meta.get("snip") else ""
        return (f"{self.designation} «{name}»{snip}: текст свода правил с оглавлением, "
                f"поиском и ссылкой на каждый пункт — {', '.join(parts)}.")

    # ── сборка страницы ───────────────────────────────────────────────────────
    def _cta_href(self, place: str) -> str:
        """Куда ведёт призыв: до запуска — форма раннего доступа на главной, после — регистрация."""
        return signup_href(self.slug, place) if self.launched else waitlist_href(self.slug, place)

    def _topbar(self) -> str:
        """Шапка сайта. Скрипт страницы держится за id tocToggle, curSec и themeBtn."""
        # aria-current="true", а не "page": текущая страница — документ, а не сам хаб
        current = ' aria-current="true"'
        nav = "".join(
            f'<a href="{SITE_BASE}{path}"{current if path == "/normativ" else ""}>{label}</a>'
            for label, path in SITE_NAV)
        return f"""<header class="topbar">
  <button class="iconbtn" id="tocToggle" aria-label="Оглавление">☰</button>
  <a class="brand" href="{SITE_BASE}/" aria-label="{BRAND} — на главную"><svg viewBox="0 0 120 100" width="31" height="26" aria-hidden="true"><path d="{BRAND_MARK_PATH}"/></svg><span>{BRAND}</span></a>
  <nav class="sitenav" aria-label="Открытые разделы">{nav}</nav>
  <span class="spacer"></span>
  <span class="cursec" id="curSec"></span>
  <button class="iconbtn" id="themeBtn" aria-label="Сменить тему">◐</button>
  <a class="topcta" href="{H.escape(self._cta_href('topbar'))}">{LAUNCHED_TOP_CTA_LABEL if self.launched else TOP_CTA_LABEL}</a>
</header>"""

    def render(self) -> str:
        meta = self.doc["meta"]
        ov = self.ov
        seo = ov.get("seo", {})
        status = ov.get("status", {})
        approval = meta.get("approval") or {}
        full_name = f"{self.designation} «{meta.get('title', '')}»"
        # Хвост «— текст с навигацией и поиском» дописываем только короткому названию:
        # у длинного он уезжает за обрезку в выдаче и лишь удлиняет заголовок
        title = seo.get("title") or (
            f"{full_name} — текст с навигацией и поиском" if len(full_name) <= 80
            else full_name)
        description = seo.get("description") or self._default_description()
        canonical = self._canonical()

        badges = []
        state = status.get("state")
        if state:
            label = {"active": "Действует", "amended": "Действует (с изменениями)",
                     "superseded": "Заменён"}.get(state, state)
            badges.append(f'<span class="badge st-{state}">● <b>{label}</b></span>')
        if approval.get("order"):
            badges.append(f'<span class="badge">Приказ Минстроя <b>{approval["order"]}</b>'
                          f'{" от " + _iso_to_ru(approval.get("date")) if approval.get("date") else ""}</span>')
        if approval.get("effective"):
            badges.append(f'<span class="badge">Введён <b>{_iso_to_ru(approval["effective"])}</b></span>')
        if status.get("checkedAt"):
            badges.append(f'<span class="badge">Сверено <b>{_iso_to_ru(status["checkedAt"])}</b></span>')
        if meta.get("snip"):
            badges.append(f'<span class="badge">Взамен <b>{H.escape(status.get("supersedes") or meta["snip"])}</b></span>')

        tldr = ""
        if ov.get("tldr"):
            chips = ""
            if ov.get("keyHighlights"):
                chips = '<div class="hl-chips">' + "".join(
                    f'<a href="#{h["anchor"]}">{H.escape(h["label"])}</a>'
                    for h in ov["keyHighlights"]) + "</div>"
            tldr = (f'<div class="tldr"><span class="lbl">Главное</span>'
                    f'{H.escape(ov["tldr"])}{chips}</div>')

        status_note = ""
        if status.get("note") and state == "superseded":
            # заменённый документ: предупреждение должно читаться раньше текста нормы
            status_note = f'<p class="superseded" role="note">{H.escape(status["note"])}</p>'
        elif status.get("note"):
            status_note = f'<p class="bp" style="color:var(--muted);font-size:13px">{H.escape(status["note"])}</p>'

        docinfo = ""
        if self.doc.get("preamble") or self.doc.get("trailing"):
            paras = "".join(f"<p>{H.escape(re.sub(chr(10), ' ', p))}</p>"
                            for p in self.doc.get("preamble", []))
            tail = self.render_blocks(self.doc.get("trailing", []))
            kw = ""
            if self.doc.get("keywords") and "ключевые слова" not in tail.lower():
                kw = f'<p><b>Ключевые слова:</b> {H.escape(self.doc["keywords"])}</p>'
            docinfo = (f'<details class="docinfo"><summary>О документе: разработчики, '
                       f'утверждение, регистрация, ключевые слова</summary>'
                       f'<div class="body">{paras}{tail}{kw}</div></details>')

        head_meta = [
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>{H.escape(title)}</title>",
        ]
        if description:
            head_meta.append(f'<meta name="description" content="{H.escape(description)}">')
        if canonical:
            head_meta.append(f'<link rel="canonical" href="{H.escape(canonical)}">')
        head_meta.append(f'<meta property="og:title" content="{H.escape(title)}">')
        if description:
            head_meta.append(f'<meta property="og:description" content="{H.escape(description)}">')
        head_meta.append('<meta property="og:type" content="article">')
        head_meta.append('<meta property="og:locale" content="ru_RU">')
        head_meta.append(f'<meta property="og:url" content="{H.escape(canonical)}">')
        head_meta.append(f'<meta property="og:site_name" content="{BRAND}">')
        head_meta.append(f'<meta property="og:image" content="{OG_IMAGE}">')
        head_meta.append('<meta property="og:image:width" content="1200">')
        head_meta.append('<meta property="og:image:height" content="630">')

        # шрифты первого экрана — до стилей, чтобы запрос ушёл раньше разбора CSS
        head_meta.extend(
            f'<link rel="preload" href="{FONT_URL.format(name)}" as="font" '
            f'type="font/woff2" crossorigin>' for name in FONT_PRELOAD)

        return f"""<!doctype html>
<html lang="ru" data-theme="light">
<head>
{chr(10).join(head_meta)}
<script>{THEME_BOOT}</script>
{self.json_ld()}
<style>{CSS}{CSS_SITE}</style>
</head>
<body>
<div id="progress"></div>
{self._topbar()}
<div class="layout">
<nav class="toc" id="toc">
  <h3>Поиск по документу</h3>
  <input id="search" type="search" placeholder="Например: скрытые работы" autocomplete="off">
  <div id="sres"></div>
  <h3>Содержание</h3>
  <ul>{self.render_toc()}</ul>
</nav>
<main class="main">
<header class="doc-head" data-s data-n="{H.escape(self.designation)}">
  <a class="back" href="{SITE_BASE}/normativ">← Все своды правил</a>
  <div class="eyebrow">Свод правил{(" · " + H.escape(meta["snip"])) if meta.get("snip") else ""}</div>
  <h1>{H.escape(self.designation)} «{H.escape(meta.get('title', ''))}»</h1>
  <div class="badges">{''.join(badges)}</div>
  {status_note}
  <div class="disclaimer">Справочная интерактивная копия для удобной работы с документом.
  Не является официальным опубликованием. Официальный источник —
  <a href="https://minstroyrf.gov.ru/" rel="noopener">Минстрой России</a>.
  Перед применением проверяйте актуальность редакции и перечень обязательных требований.</div>
  {tldr}
  {docinfo}
</header>
{self.render_sections()}
{self.render_appendices()}
{self.render_biblio()}
{self.render_faq()}
{self.render_related()}
{self._cta({"text": DEFAULT_CTA_TEXT, "href": self._cta_href("footer"), "label": LAUNCHED_CTA_LABEL if self.launched else DEFAULT_CTA_LABEL})}
<footer class="doc-foot">
  <p>Текст свода правил — © Минстрой России. Интерактивная вёрстка, навигация и справочные
  материалы — <a href="https://komplid.ru/">{BRAND}</a>, система для строительной документации.</p>
  <p>Нашли неточность распознавания? Напишите на hello@komplid.ru — исправим.</p>
</footer>
</main>
</div>
<script>{JS}</script>
{metrika_snippet(self.metrika_id) if self.metrika_id else ""}
</body>
</html>
"""


def _shorten(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _count(n: int, one: str, few: str, many: str) -> str:
    """«1 раздел», «3 раздела», «12 разделов»."""
    if n % 10 == 1 and n % 100 != 11:
        word = one
    elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        word = few
    else:
        word = many
    return f"{n} {word}"


def _iso_to_ru(iso: str | None) -> str:
    if not iso:
        return ""
    parts = iso.split("-")
    if len(parts) != 3:
        return iso
    return f"{parts[2]}.{parts[1]}.{parts[0]}"
