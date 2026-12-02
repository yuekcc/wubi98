#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 98 版五笔词库 SQLite 数据库（dict.sqlite）。

步骤：
1. 读取 data/98五笔单字表-【单义】.txt（UTF-16），写入 wubi98_code 表。
2. 读取 data/wubi86_jidian.dict.txt（UTF-8），写入 wubi_dict 表：
   - 单字：按「同字 + 同编码长度」查 98 版编码；没有同长度编码时：
       有更长编码 -> 截取前 N 键；
       只有更短编码 -> 直接采用最长的那条，并更新 wubi98_code_length；
       完全没有编码 -> 列入人工处理清单。
   - 多字词：用各单字的 98 版全码按规则拼码：
       二字词：首字前两键 + 次字前两键
       三字词：首字首键 + 次字首键 + 末字前两键
       四字及以上词：首字首键 + 次字首键 + 三字首键 + 末字首键
     拼出的编码比 86 编码长时截取到 86 编码长度；比 86 短时直接采用并
     更新长度；缺单字编码的列入人工处理清单。
   wubi98_code_length 默认等于 wubi86_code_length，采用更短编码时会随之更新。

人工处理清单会打印到终端，并写入数据库同目录的 wubi98_manual.txt。

用法：
    python build_dict_db.py
    python build_dict_db.py --db other.sqlite --data-dir data

重跑脚本时会重建 wubi98_code / wubi_dict 两张表。
"""

from __future__ import annotations

import argparse
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BASE_DIR / "data"
DEFAULT_DB_PATH = BASE_DIR / "dict.sqlite"

CHARS_FILENAME = "98五笔单字表-【单义】.txt"
DICT_FILENAME = "wubi86_jidian.dict.txt"
MANUAL_FILENAME = "wubi98_manual.txt"

# 词库中个别行缺少权重列（如「蹒跚\tkhkh」），按 Rime 的默认权重处理。
DEFAULT_WEIGHT = 1

SCHEMA_SQL = """
DROP TABLE IF EXISTS wubi_dict;
DROP TABLE IF EXISTS wubi98_code;

CREATE TABLE wubi98_code (
    ID                 INTEGER PRIMARY KEY,
    word               TEXT    NOT NULL,
    wubi98_code        TEXT    NOT NULL,
    wubi98_code_length INTEGER NOT NULL
);

CREATE TABLE wubi_dict (
    ID                 INTEGER PRIMARY KEY,
    word               TEXT    NOT NULL,
    line_number        INTEGER NOT NULL,
    weight             INTEGER NOT NULL,
    wubi86_code        TEXT    NOT NULL,
    wubi86_code_length INTEGER NOT NULL,
    wubi98_code        TEXT,
    wubi98_code_length INTEGER
);

CREATE INDEX idx_wubi98_code_word_len
    ON wubi98_code (word, wubi98_code_length);
"""

# (类型, 行号, 字/词, 86 编码, 目标长度, 说明)
ManualItem = tuple[str, int, str, str, int, str]


def open_text(path: Path):
    """按 BOM 选择编码打开文本文件；默认 UTF-8。"""
    head = path.open("rb").read(4)
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        # "utf-16" 会自动识别字节序并去掉 BOM
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    return path.open("r", encoding=encoding, newline="")


def iter_data_lines(path: Path):
    """逐行产出 (物理行号, 去行尾后的非空行内容)。"""
    with open_text(path) as f:
        for line_number, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if line:
                yield line_number, line


def build_wubi98_code(conn: sqlite3.Connection, path: Path) -> None:
    """把单字表写入 wubi98_code 表：行号 -> ID，字 -> word，编码 -> code。"""
    rows = []
    skipped: list[tuple[int, str]] = []

    for line_number, line in iter_data_lines(path):
        fields = line.split("\t")
        if len(fields) != 2:
            skipped.append((line_number, line))
            continue
        word, code = fields[0], fields[1].strip()
        if not word or not code:
            skipped.append((line_number, line))
            continue
        # 行号 -> ID；编码长度 -> wubi98_code_length
        rows.append((line_number, word, code, len(code)))

    conn.executemany(
        "INSERT INTO wubi98_code (ID, word, wubi98_code, wubi98_code_length)"
        " VALUES (?, ?, ?, ?)",
        rows,
    )

    print(f"[1/3] 单字表：写入 {len(rows)} 行")
    if skipped:
        print(f"      跳过 {len(skipped)} 行格式异常（前 5 条）：")
        for line_number, line in skipped[:5]:
            print(f"        第 {line_number} 行: {line!r}")


def load_wubi98_index(conn: sqlite3.Connection) -> dict[str, dict[int, str]]:
    """从 wubi98_code 表读出 {字: {编码长度: 编码}}。"""
    index: dict[str, dict[int, str]] = defaultdict(dict)
    for word, code_length, code in conn.execute(
        "SELECT word, wubi98_code_length, wubi98_code FROM wubi98_code"
    ):
        index[word][code_length] = code
    return index


def word_parts(word: str) -> list[tuple[str, int]]:
    """按词长返回 [(参与拼码的单字, 取该字前几键), ...]。"""
    length = len(word)
    if length == 2:
        return [(word[0], 2), (word[1], 2)]
    if length == 3:
        return [(word[0], 1), (word[1], 1), (word[2], 2)]
    # 四字及以上
    return [(word[0], 1), (word[1], 1), (word[2], 1), (word[-1], 1)]


def make_word_code(
    index: dict[str, dict[int, str]], word: str
) -> tuple[str | None, str]:
    """按规则拼出多字词的 98 版编码，返回 (编码, 失败原因)。"""
    pieces = []
    for char, key_count in word_parts(word):
        codes = index.get(char)
        if not codes:
            return None, f"缺少单字「{char}」的 98 版编码"
        full_code = codes[max(codes)]  # 最长编码即该字的全码
        if len(full_code) < key_count:
            return None, f"单字「{char}」的全码不足 {key_count} 键：{full_code}"
        pieces.append(full_code[:key_count])
    return "".join(pieces), ""


def build_wubi_dict(conn: sqlite3.Connection, path: Path) -> list[ManualItem]:
    """把 86 版词库写入 wubi_dict 表，并按规则补充 98 版编码。"""
    index = load_wubi98_index(conn)
    rows = []
    skipped: list[tuple[int, str]] = []
    manual: list[ManualItem] = []
    stats: Counter[str] = Counter()

    for line_number, line in iter_data_lines(path):
        fields = line.split("\t")
        if len(fields) < 2:
            skipped.append((line_number, line))
            continue

        word = fields[0]
        wubi86_code = fields[1].strip()
        if not word or not wubi86_code:
            skipped.append((line_number, line))
            continue

        # 词库中部分行带第 4 列（Rime 的 stem），忽略；个别行缺权重列，用默认值。
        weight = DEFAULT_WEIGHT
        if len(fields) >= 3 and fields[2].strip():
            try:
                weight = int(fields[2])
            except ValueError:
                stats["weight_invalid"] += 1
        if len(fields) > 3:
            stats["stem_ignored"] += 1

        wubi86_code_length = len(wubi86_code)
        wubi98_code: str | None = None
        wubi98_code_length = wubi86_code_length

        if len(word) == 1:
            # 单字：同长度查表 > 截取更长编码 > 采用更短编码
            codes = index.get(word, {})
            wubi98_code = codes.get(wubi86_code_length)
            if wubi98_code is not None:
                stats["single_lookup"] += 1
            elif codes and max(codes) > wubi86_code_length:
                wubi98_code = codes[max(codes)][:wubi86_code_length]
                stats["single_truncated"] += 1
            elif codes:
                # 98 表里最长的那条（全码）更短，直接采用
                wubi98_code = codes[max(codes)]
                wubi98_code_length = len(wubi98_code)
                stats["single_shorter"] += 1
            else:
                hint = (
                    "、".join(
                        f"{code}({length})"
                        for length, code in sorted(codes.items())
                    )
                    or "无"
                )
                manual.append(
                    (
                        "单字",
                        line_number,
                        word,
                        wubi86_code,
                        wubi86_code_length,
                        f"98 已有编码：{hint}",
                    )
                )
                stats["manual_single"] += 1
        else:
            # 多字词：用各单字 98 版全码拼码
            word_code, reason = make_word_code(index, word)
            if word_code is None:
                manual.append(
                    (
                        "多字词",
                        line_number,
                        word,
                        wubi86_code,
                        wubi86_code_length,
                        reason,
                    )
                )
                stats["manual_multi"] += 1
            else:
                if len(word_code) > wubi86_code_length:
                    word_code = word_code[:wubi86_code_length]
                    stats["word_truncated"] += 1
                elif len(word_code) < wubi86_code_length:
                    # 拼出的编码更短，直接采用并更新长度
                    stats["word_shorter"] += 1
                wubi98_code = word_code
                wubi98_code_length = len(word_code)
                stats["word_generated"] += 1

        # 行号 -> ID / line_number；通常 wubi98_code_length = wubi86_code_length，
        # 采用更短的 98 编码时会更新为实际长度
        rows.append(
            (
                line_number,
                word,
                line_number,
                weight,
                wubi86_code,
                wubi86_code_length,
                wubi98_code,
                wubi98_code_length,
            )
        )

    conn.executemany(
        "INSERT INTO wubi_dict (ID, word, line_number, weight,"
        " wubi86_code, wubi86_code_length, wubi98_code, wubi98_code_length)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )

    print(f"[2/3] 词库：写入 {len(rows)} 行")
    print(
        f"      单字得到 98 编码 "
        f"{stats['single_lookup'] + stats['single_truncated'] + stats['single_shorter']} 行"
        f"（同长度查表 {stats['single_lookup']}，更长截取 {stats['single_truncated']}，"
        f"采用更短 {stats['single_shorter']}）"
    )
    print(
        f"      多字词拼出 98 编码 {stats['word_generated']} 行"
        f"（截取 {stats['word_truncated']}，采用更短 {stats['word_shorter']}）"
    )
    if stats["stem_ignored"]:
        print(f"      忽略附加的 stem 列 {stats['stem_ignored']} 行")
    if stats["weight_invalid"]:
        print(
            f"      权重列无法解析 {stats['weight_invalid']} 行，"
            f"使用默认权重 {DEFAULT_WEIGHT}"
        )
    if skipped:
        print(f"      跳过 {len(skipped)} 行格式异常（前 5 条）：")
        for line_number, line in skipped[:5]:
            print(f"        第 {line_number} 行: {line!r}")

    return manual


def write_manual_report(path: Path, manual: list[ManualItem]) -> None:
    lines = [
        "# 98 版五笔编码人工处理清单",
        "# 类型\t行号\t字/词\twubi86_code\twubi98_code_length\t说明",
    ]
    for kind, line_number, word, code86, target_length, note in manual:
        lines.append(
            f"{kind}\t{line_number}\t{word}\t{code86}\t{target_length}\t{note}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def print_manual(manual: list[ManualItem], report_path: Path) -> None:
    singles = [item for item in manual if item[0] == "单字"]
    words = [item for item in manual if item[0] == "多字词"]

    print(
        f"[3/3] 需人工处理 {len(manual)} 行"
        f"（单字 {len(singles)}，多字词 {len(words)}）"
    )
    print(f"      清单已写入：{report_path}")

    if singles:
        print("      单字（行号\t字\t86编码\t目标长度\t98已有编码）：")
        for _, line_number, word, code86, target_length, note in singles:
            print(f"        {line_number}\t{word}\t{code86}\t{target_length}\t{note}")
    if words:
        print("      多字词（行号\t词\t86编码\t目标长度\t原因）：")
        for _, line_number, word, code86, target_length, note in words:
            print(f"        {line_number}\t{word}\t{code86}\t{target_length}\t{note}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建 98 版五笔词库 SQLite 数据库")
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DB_PATH, help="输出数据库路径"
    )
    parser.add_argument(
        "--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="源数据目录"
    )
    args = parser.parse_args(argv)

    chars_path = args.data_dir / CHARS_FILENAME
    dict_path = args.data_dir / DICT_FILENAME
    for path in (chars_path, dict_path):
        if not path.is_file():
            parser.error(f"找不到输入文件: {path}")

    args.db.parent.mkdir(parents=True, exist_ok=True)
    report_path = args.db.with_name(MANUAL_FILENAME)
    conn = sqlite3.connect(args.db)
    try:
        with conn:  # 单事务，失败自动回滚
            conn.executescript(SCHEMA_SQL)
            build_wubi98_code(conn, chars_path)
            manual = build_wubi_dict(conn, dict_path)
    finally:
        conn.close()

    write_manual_report(report_path, manual)
    print_manual(manual, report_path)
    print(f"完成：{args.db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
