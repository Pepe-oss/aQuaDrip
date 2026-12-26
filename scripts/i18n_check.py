#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i18n_check — 列出插件源码里有、翻译文件 .ts 里缺(或未译)的 UI 字符串。

QGIS 自带 Python 的 pylupdate 只认字面量 QApplication.translate("Ctx", "…");
各模块经 `_tr("…")` 包装的字符串它看不到,这个脚本用 AST 两种都收。

用法:
    python scripts/i18n_check.py              # 只报告
    python scripts/i18n_check.py --insert     # 把缺的条目按 .ts 现有排版补进去(type="unfinished")
补完后填英文、去掉 unfinished 标记,再编译 .qm(scripts/compile_qm.py 或 lrelease)。
"""
import argparse
import ast
import os
import re
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "aquadrip-plugin")
TS = os.path.join(PLUGIN, "i18n", "aquadrip_en_US.ts")
SKIP_DIRS = {"tests", "i18n", "__pycache__", "scripts", "help"}


def collect(plugin: str):
    """→ [(context, source, 相对路径, 行号)]"""
    out = []
    for root, dirs, files in os.walk(plugin):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            path = os.path.join(root, fn)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            # 模块级 _tr() 用的上下文名:_tr(msg) 里调 QApplication.translate("Ctx", msg)
            ctx_of = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and len(node.args.args) == 1:
                    for call in ast.walk(node):
                        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                                and call.func.attr == "translate" and len(call.args) >= 2
                                and isinstance(call.args[0], ast.Constant)
                                and isinstance(call.args[1], ast.Name)
                                and call.args[1].id == node.args.args[0].arg):
                            ctx_of[node.name] = call.args[0].value
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                a0 = node.args[0]
                if (isinstance(node.func, ast.Attribute) and node.func.attr == "translate"
                        and len(node.args) >= 2 and isinstance(a0, ast.Constant)
                        and isinstance(node.args[1], ast.Constant)):
                    ctx, src = a0.value, node.args[1].value
                elif isinstance(node.func, ast.Name) and node.func.id in ctx_of \
                        and isinstance(a0, ast.Constant):
                    ctx, src = ctx_of[node.func.id], a0.value
                else:
                    continue
                if isinstance(src, str) and src:
                    out.append((ctx, src, os.path.relpath(path, plugin), node.lineno))
    return out


def translated(ts_path: str):
    """.ts 里已有非空译文的 (context, source)"""
    have = set()
    for c in ET.parse(ts_path).getroot().findall("context"):
        name = c.findtext("name") or ""
        for m in c.findall("message"):
            tr = m.find("translation")
            if tr is not None and tr.get("type") not in ("unfinished", "obsolete", "vanished") \
                    and (tr.text or "").strip():
                have.add((name, m.findtext("source") or ""))
    return have


def insert(ts_path: str, items) -> int:
    """把缺的条目按文件现有排版插入;返回插入条数"""
    with open(ts_path, encoding="utf-8") as fh:
        text = fh.read()
    first = {}
    for ctx, src, f, ln in items:
        first.setdefault((ctx, src), (f, ln))
    by_ctx = {}
    for (ctx, src), (f, ln) in sorted(first.items()):
        by_ctx.setdefault(ctx, []).append((src, f, ln))
    n = 0
    for ctx, rows in by_ctx.items():
        block = ""
        for src, f, ln in rows:
            block += ("        <message>\n"
                      f'            <location filename="../{f}" line="{ln}" />\n'
                      f"            <source>{escape(src)}</source>\n"
                      '            <translation type="unfinished"></translation>\n'
                      "        </message>\n")
            n += 1
        marker = f"<name>{ctx}</name>"
        pos = text.find(marker)
        if pos >= 0:
            close = text.find("    </context>", pos)
            text = text[:close] + block + text[close:]
        else:
            end = text.rfind("</TS>")
            text = text[:end] + "    <context>\n        " + marker + "\n" + block + "    </context>\n" + text[end:]
    with open(ts_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--insert", action="store_true", help="把缺的条目补进 .ts(unfinished)")
    args = ap.parse_args()
    have = translated(TS)
    missing = sorted({(c, s): (f, ln) for c, s, f, ln in collect(PLUGIN)
                      if (c, s) not in have}.items())
    print(f"{TS}: {len(have)} 条已译,{len(missing)} 条缺译")
    cur = None
    for (ctx, src), (f, ln) in missing:
        if ctx != cur:
            print(f"== {ctx} ==")
            cur = ctx
        print(f"  [{f}:{ln}] {src!r}")
    if args.insert and missing:
        print(f"已插入 {insert(TS, [(c, s, f, ln) for (c, s), (f, ln) in missing])} 条(unfinished)")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
