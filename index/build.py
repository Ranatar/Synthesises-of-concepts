#!/usr/bin/env python3
"""Собирает README.md в корне из index/catalog.json.

Запуск из любого места:  python index/build.py   (Python 3.8+, без пакетов)

- Каждая запись — файл или папка (путь с «/» на конце). У папки состав
  разворачивается автоматически по заголовкам файлов (кроме "nolist").
- Даты — первого коммита файла, в том числе под прежним именем
  (index/moves.json — карта переезда 2026-12-08).
- Проверка: каждый файл репозитория (кроме README.md, LICENSE, index/)
  покрыт записью каталога, и каждая запись ведёт на существующий путь.
  Иначе сборка перечисляет расхождения и завершается с кодом 1.
"""
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIP_TOP = {".git", "index", "README.md", "LICENSE", ".github"}
MONTHS = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def load_moves():
    p = os.path.join(HERE, "moves.json")
    if not os.path.isfile(p):
        return {}, {}
    with open(p, encoding="utf-8") as f:
        m = json.load(f)
    back = {}
    for o, n in m.get("files", {}).items():
        back.setdefault(n, []).append(o)
    return back, m.get("folders", {})


BACK, FOLDERS = load_moves()


def old_paths(path):
    """Все прежние пути файла: и переименования, и переезды папок, цепочкой."""
    seen, todo = set(), [path]
    while todo:
        p = todo.pop()
        for o in BACK.get(p, []):
            if o not in seen:
                seen.add(o); todo.append(o)
        for o, n in FOLDERS.items():
            if p.startswith(n + "/"):
                q = o + p[len(n):]
                if q not in seen:
                    seen.add(q); todo.append(q)
    return sorted(seen)


def first_date(paths):
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "--format=%ad", "--date=short", "--"] + paths,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             universal_newlines=True, encoding="utf-8").stdout.split()
    except OSError:
        out = []
    return out[-1] if out else ""


def human_date(iso):
    if not iso:
        return ""
    y, m, d = iso.split("-")
    return "{} {} {}".format(int(d), MONTHS[int(m) - 1], y)


def all_files():
    out = []
    for dp, dn, fn in os.walk(ROOT):
        rel = os.path.relpath(dp, ROOT)
        top = rel.split(os.sep)[0]
        if top in SKIP_TOP:
            dn[:] = []
            continue
        dn[:] = [d for d in dn if d not in (".git", "node_modules")]
        for f in fn:
            r = os.path.normpath(os.path.join(rel, f)).replace(os.sep, "/")
            if r in SKIP_TOP:
                continue
            out.append(r)
    return sorted(out)


def heading(path):
    full = os.path.join(ROOT, path)
    if not path.endswith(".md"):
        return ""
    with open(full, encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = re.match(r"^#{1,3}\s+(.+?)\s*#*\s*$", line)
            if m:
                return re.sub(r"[*_`]", "", m.group(1)).strip()
    return ""


def link(path, text):
    return "[{}]({})".format(text.replace("[", "\\[").replace("]", "\\]"), quote(path))


def main():
    with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as f:
        cat = json.load(f)
    files = all_files()
    covered, problems = set(), []
    for sec in cat["sections"]:
        for it in sec["items"]:
            p = it["path"]
            full = os.path.join(ROOT, p)
            if p.endswith("/"):
                if not os.path.isdir(full):
                    problems.append("нет папки: " + p)
                it["files"] = [x for x in files if x.startswith(p)]
                covered.update(it["files"])
            else:
                if not os.path.isfile(full):
                    problems.append("нет файла: " + p)
                covered.add(p)
    for x in files:
        if x not in covered:
            problems.append("нет в каталоге: " + x)
    if problems:
        print("Каталог не сходится с репозиторием:")
        for p in problems:
            print("  - " + p)
        sys.exit(1)

    out = ["# " + cat["title"], "", cat["subtitle"], ""]
    out.append(" · ".join("[{}](#{})".format(s["title"], s["id"]) for s in cat["sections"]))
    out.append("")
    n_files = len(files)
    for sec in cat["sections"]:
        out += ['<a id="{}"></a>'.format(sec["id"]), "", "## " + sec["title"], ""]
        if sec.get("intro"):
            out += ["*" + sec["intro"] + "*", ""]
        for it in sec["items"]:
            p = it["path"]
            if p.endswith("/"):
                fs = it["files"]
                dates = [first_date([x] + old_paths(x)) for x in fs]
                dates = [d for d in dates if d]
                when = human_date(min(dates)) if dates else ""
                meta = " <sub>папка · {} файлов{}</sub>".format(len(fs), (" · с " + when) if when else "")
                out.append("- **{}**{} — {}".format(link(p, it["title"]), meta, it["desc"]))
                if not it.get("nolist"):
                    out.append("  <details><summary>состав</summary>")
                    out.append("")
                    for x in fs:
                        h = heading(x)
                        name = x[len(p):]
                        out.append("  - " + link(x, name) + ((" — " + h) if h else ""))
                    out.append("")
                    out.append("  </details>")
            else:
                when = human_date(first_date([p] + old_paths(p)))
                size = os.path.getsize(os.path.join(ROOT, p))
                kb = "{} КБ".format(max(1, round(size / 1024)))
                out.append("- **{}** <sub>{}{}</sub> — {}".format(
                    link(p, it["title"]), (when + " · ") if when else "", kb, it["desc"]))
        out.append("")
    out += ["---", "",
            "**Как устроено.** Тексты разложены по тематическим папкам — тем же разделам, что выше. "
            "Это оглавление собирается из `index/catalog.json` командой `python index/build.py`: "
            "чтобы добавить текст, положите файл в подходящую папку, допишите запись в каталог и пересоберите. "
            "Сборщик откажется работать, если какой-то файл не попал в каталог. "
            "Раскладка по папкам — 8 декабря 2026 года; прежние пути записаны в `index/moves.json`.",
            "", "Всего файлов: {}.".format(n_files), ""]
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print("README.md собран: {} файлов, {} записей".format(n_files, sum(len(s["items"]) for s in cat["sections"])))


if __name__ == "__main__":
    main()
