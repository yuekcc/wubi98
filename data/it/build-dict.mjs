/**
 * 由 THUOCL 计算机领域词表生成 Rime 候选词表 words.txt
 *
 * 原流程由两个脚本串行完成（make-dict.mjs → cut.mjs），这里合并为一次运行：
 *
 *   1. 读取原始语料 THUOCL_IT.txt；
 *   2. 从中筛出「纯中文、长度恰好为 2」的词，作为自定义词典 dict.txt（中间产物，便于检查）；
 *   3. 把自定义词典按「词 词频」格式拼接到 jieba 内置词典之前，得到合并词典；
 *      词频取序号（从 1 开始递增）。jieba 只要求词频为正数才认这个词，
 *      因此这里的序号只是「把词喂进词典」的占位值，不参与实际权重比较；
 *   4. 用合并后的词典对原始语料分词；
 *   5. 仅保留长度为 2~3 的中文词，按长度升序排序、去重后写入 words.txt。
 *
 * 说明：length 按 UTF-16 码元计数，中文常用字均为单码元，可直接用于判断词长。
 *
 * 用法：node build-dict.mjs
 */
import fs from 'node:fs/promises'
import { Jieba } from '@node-rs/jieba'
import { dict } from '@node-rs/jieba/dict.js'

/* ------------------------------ 配置 ------------------------------ */

/** 原始语料：THUOCL 计算机领域词表，每行一个词 */
const SOURCE_FILE = 'THUOCL_IT.txt'
/** 中间产物：喂给 jieba 的自定义词典（已加入 .gitignore） */
const CUSTOM_DICT_FILE = 'dict.txt'
/** 最终产物：分词结果词表 */
const OUTPUT_FILE = 'words.txt'

/* ---------------------------- 工具函数 ---------------------------- */

/**
 * 判断一个词条是否是我们想要的「纯中文词」。
 * 含字母、数字、加号、减号的词条（如 "C++"、"3D"、"IPv6"）一律不要，
 * 因为输入法词库只收汉字词。
 */
function isChineseWord(text) {
  return !/[a-zA-Z0-9+-]+/.test(text)
}

/**
 * 从整篇语料中挑出干净的中文词条（去掉空白行、含 ASCII 的条目）。
 * 注意：分词时仍然喂原文，保留英文/数字词的上下文，避免影响切分结果。
 */
function pickChineseWords(context) {
  return context
    .split('\n')
    .map(it => it.trim())
    .filter(Boolean)
    .filter(isChineseWord)
}

/**
 * 构造 jieba 词典：自定义词典在前，内置词典在后。
 * 自定义词典格式为「词 词频」，词频用行号（从 1 开始）。
 * 注意：这里返回 Buffer，交给 Jieba.withDict 直接解析，无需落盘。
 */
function buildJiebaDict(customWords) {
  const customDict = customWords
    .map((word, index) => `${word} ${index + 1}`)
    .join('\n')

  return Buffer.concat([
    Buffer.from(customDict, 'utf-8'),
    Buffer.from('\n', 'utf-8'),
    dict, // @node-rs/jieba 自带的通用词典
  ])
}

/* ------------------------------ 主流程 ------------------------------ */

// 1. 读取原始语料
const context = await fs.readFile(SOURCE_FILE, 'utf-8')
const sourceWords = pickChineseWords(context)

// 2. 二字词 → 自定义词典（中间产物，方便人工核对筛选结果）
const twoCharWords = sourceWords.filter(it => it.length === 2)
await fs.writeFile(CUSTOM_DICT_FILE, twoCharWords.join('\n'))

// 3. 合并词典，建立分词器
const mergedDict = buildJiebaDict(twoCharWords)
const jieba = Jieba.withDict(mergedDict)

// 4. 对原始语料分词（用原文，保持与英文/数字词相邻的上下文）
const segmented = jieba
  .cut(context, false)
  .map(it => it.trim())
  .filter(Boolean)
  .filter(isChineseWord)

// 5. 取 2~3 字词，按长度升序（同长度保持语料中出现顺序）后去重
const result = segmented
  .filter(it => it.length > 1 && it.length <= 3)
  .sort((a, b) => a.length - b.length)

await fs.writeFile(OUTPUT_FILE, [...new Set(result)].join('\n'))

console.log(`自定义词典 ${twoCharWords.length} 词 → ${CUSTOM_DICT_FILE}`)
console.log(`分词结果 ${result.length} 条（去重后 ${new Set(result).size} 条）→ ${OUTPUT_FILE}`)
