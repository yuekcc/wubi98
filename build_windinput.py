#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 windinput 输入法方案包。

步骤：
1. 复制 template/wubi98-jidian-for-windinput-2.0 到
   dist/wubi98-jidian-for-windinput-2.0（先清空目标目录）。
2. 从 wubi98.tsv 读出词条，生成 `<字>\\t<编码>\\t<权重>` 行，替换
   dist/wubi98-jidian-for-windinput-2.0/wubi98_jidian/wubi98_jidian.dict.yaml
   中的 {{dict}} 占位。
   TSV 列：word / wubi98_code / weight / wanxiang_weight / fixed。
   输出权重 = weight * 10 + fixed。

用法：
    python build_windinput.py
    python build_windinput.py --dict other.tsv --dist other_dir
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DICT_PATH = BASE_DIR / "wubi98.tsv"
DEFAULT_TEMPLATE_DIR = BASE_DIR / "template" / "wubi98-jidian-for-windinput-2.0"
DEFAULT_DIST_DIR = BASE_DIR / "dist" / "wubi98-jidian-for-windinput-2.0"

DICT_RELATIVE_PATH = Path("wubi98_jidian") / "wubi98_jidian.dict.yaml"
DICT_PLACEHOLDER = "{{dict}}"


def iter_dict_rows(dict_path: Path):
    """从 TSV 产出 (字/词, 98 版编码, 权重)。

    输出权重 = weight * 10 + fixed（fixed 为同 98 编码下的名次：简码首选字在前，
    再按万象权重排序）。"""
    lines = dict_path.read_text(encoding="utf-8").splitlines()
    for line in lines[1:]:  # 跳过表头
        word, code, weight, _wanxiang_weight, fixed = line.split("\t")
        yield word, code, int(weight) * 10 + int(fixed)


def render_dict(dict_path: Path) -> tuple[str, int]:
    """生成词库正文，返回 (正文, 写入行数)。"""
    lines = [f"{word}\t{code}\t{weight}" for word, code, weight in iter_dict_rows(dict_path)]
    return "\n".join(lines), len(lines)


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
        "--dict", type=Path, default=DEFAULT_DICT_PATH, help="词库 TSV 路径"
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

    if not args.dict.is_file():
        parser.error(f"找不到词库 TSV 文件: {args.dict}")
    if not args.template.is_dir():
        parser.error(f"找不到模板目录: {args.template}")

    dict_path = args.dist / DICT_RELATIVE_PATH
    args.dist.parent.mkdir(parents=True, exist_ok=True)
    file_count = copy_template(args.template, args.dist)
    print(f"[1/2] 复制模板：{file_count} 个文件 -> {args.dist}")

    content, written = render_dict(args.dict)

    replace_placeholder(dict_path, content)
    print(f"[2/2] 生成词库：写入 {written} 行 -> {dict_path}")
    print(f"完成：{args.dist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
