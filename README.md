# wubi98

自用 98 版五笔词库，基于[极点词库](https://github.com/sxjudya/rime-wubi86-jidian) + [万象词库](https://github.com/amzxyz/rime-wanxiang-data) + [98 五笔单字表](https://github.com/yanhuacuo/98wubi-tables)合成。

## 构建

1. 手工下载万象词库到 data/wanxiang-dict/ 目录
2. 执行 build_dict_db.py 构建出数据库
3. 执行 build_windinput.py 和 build_rime.py 构建输入法方案。

目前支持：

- [Weasel (RIME for Windows)](https://github.com/rime/weasel)
- [清风输入法](https://github.com/huanfeng/WindInput)

## 词库组织思路

1. 用极点词库作为基础词库
2. 极点词库本身是基于 86 版五笔方案的词库，通过 98 五笔单字表的数据，转换为 98 版方案
3. 对于同编码情况，再利用万象词库重排序，使得常用词权重更重。万象词库是基于语料进行统计得出的词库，常用词权重更重
