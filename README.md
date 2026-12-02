# wubi98

自用 98 版五笔词库，基于[极点词库](https://github.com/sxjudya/rime-wubi86-jidian) + [万象词库](https://github.com/amzxyz/rime-wanxiang-data) + [98 五笔单字表](https://github.com/yanhuacuo/98wubi-tables)合成。

## 构建

手工准备：构建需要手工下载万象词库到 data/wanxiang-dict/ 目录。

1. 执行 build_dict_db.py 构建出数据库
2. 执行 build_windinput.py 和 build_rime.py 构建输入法方案。

目前支持：

- [Weasel (RIME for Windows)](https://github.com/rime/weasel)
- [清风输入法](https://github.com/huanfeng/WindInput)