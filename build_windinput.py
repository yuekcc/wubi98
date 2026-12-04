#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 windinput 输入法方案包。

步骤：
1. 复制 template/wubi98-jidian-for-windinput-2.0 到
   dist/wubi98-jidian-for-windinput-2.0（先清空目标目录）。
2. 从 dict.sqlite 的 wubi_dict 表按 line_number 升序读出词条，
   生成 `<字>\\t<编码>\\t<权重>` 行，替换
   dist/wubi98-jidian-for-windinput-2.0/wubi98_jidian/wubi98_jidian.dict.yaml
   中的 {{dict}} 占位。
   wubi98_code 为空的词条（构建词库时列入人工处理清单）会跳过。

用法：
    python build_windinput.py
    python build_windinput.py --db other.sqlite --dist other_dir
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "dict.sqlite"
DEFAULT_TEMPLATE_DIR = BASE_DIR / "template" / "wubi98-jidian-for-windinput-2.0"
DEFAULT_DIST_DIR = BASE_DIR / "dist" / "wubi98-jidian-for-windinput-2.0"

DICT_RELATIVE_PATH = Path("wubi98_jidian") / "wubi98_jidian.dict.yaml"
DICT_PLACEHOLDER = "{{dict}}"


def iter_dict_rows(conn: sqlite3.Connection):
    """按 line_number 升序产出 (字/词, 98 版编码, 权重)，跳过无编码的词条。

    输出权重 = weight * 10 + fixed（fixed 为同 98 编码下的名次：简码首选字在前，
    再按万象权重排序）。"""
    rows = conn.execute(
        "SELECT word, wubi98_code, weight * 10 + COALESCE(fixed, 0)"
        " FROM wubi_dict"
        " WHERE wubi98_code IS NOT NULL AND wubi98_code <> ''"
        " ORDER BY line_number, ID"
    )
    for word, code, weight in rows:
        yield word, code, weight


def render_dict(conn: sqlite3.Connection) -> tuple[str, int, int]:
    """生成词库正文，返回 (正文, 写入行数, 跳过的无编码行数)。"""
    total = conn.execute("SELECT COUNT(*) FROM wubi_dict").fetchone()[0]
    lines = []
    for word, code, weight in iter_dict_rows(conn):
        lines.append(f"{word}\t{code}\t{weight}")
    return "\n".join(lines), len(lines), total - len(lines)


def copy_template(template_dir: Path, dist_dir: Path) -> int:
    """清空并复制模板目录，返回复制的文件数。"""
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    shutil.copytree(template_dir, dist_dir)
    return sum(1 for path in dist_dir.rglob("*") if path.is_file())


def replace_placeholder(path: Path, content: str) -> None:
    """用生成的词库正文替换文件中的 {{dict}} 占位。"""
    text = path.read_text(encoding="utf-8")
    count = text.count(DICT_PLACEHOLDER)
    if count != 1:
        raise SystemExit(
            f"错误：{path} 中 " + DICT_PLACEHOLDER + f" 占位应出现 1 次，实际出现 {count} 次"
        )
    path.write_text(
        text.replace(DICT_PLACEHOLDER, content),
        encoding="utf-8",
        newline="\n",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建 windinput 输入法方案包")
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DB_PATH, help="词库数据库路径"
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=DEFAULT_TEMPLATE_DIR,
        help="模板目录",
    )
    parser.add_argument(
        "--dist",
        type=Path,
        default=DEFAULT_DIST_DIR,
        help="输出目录",
    )
    args = parser.parse_args(argv)

    if not args.db.is_file():
        parser.error(f"找不到数据库文件: {args.db}")
    if not args.template.is_dir():
        parser.error(f"找不到模板目录: {args.template}")

    dict_path = args.dist / DICT_RELATIVE_PATH
    args.dist.parent.mkdir(parents=True, exist_ok=True)
    file_count = copy_template(args.template, args.dist)
    print(f"[1/2] 复制模板：{file_count} 个文件 -> {args.dist}")

    conn = sqlite3.connect(args.db)
    try:
        content, written, skipped = render_dict(conn)
    finally:
        conn.close()

    replace_placeholder(dict_path, content)
    print(f"[2/2] 生成词库：写入 {written} 行 -> {dict_path}")
    if skipped:
        print(f"      已忽略 {skipped} 条无 98 版编码的词条")
    print(f"完成：{args.dist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
