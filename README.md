# 碎碎平安

敲碎架子上的玻璃瓶，碎片悄悄落在地上——时间到了镜头一低，才发现它们拼成了一幅彩色玻璃版的名画。单文件 HTML5 竖屏小游戏，无任何依赖。

## 怎么玩

用浏览器打开 `index.html`（竖屏）。点击瓶子把它敲碎，别碰鱼缸。一局 45 秒，结束时记得看地板。

## 机制

- 颜色和瓶子形状绑定：什么形状的瓶子，就出什么颜色的碎片。
- 稀有色的瓶子在连击时出现，要敲两下才碎。
- 混色的格子需要两种原料色才能填上。
- 最后 10 秒是没有鱼缸的终场冲刺。
- 进度保存在浏览器的 localStorage 里。

## 七幅画

| 作品 | 作者 |
|---|---|
| 星月夜 | 梵高 |
| 神奈川冲浪里 | 葛饰北斋 |
| 呐喊 | 蒙克 |
| 凯风快晴（红富士） | 葛饰北斋 |
| 夜晚露天咖啡座 | 梵高 |
| 戴珍珠耳环的少女 | 维米尔 |
| 向日葵（慕尼黑版） | 梵高 |

原图在维基共享资源（Wikimedia Commons）上均标注为 Public Domain，各文件页链接见 [tools/SOURCES.md](tools/SOURCES.md)。

## 重新生成画面数据

`tools/` 是把博物馆扫描图转成 `index.html` 内嵌矢量数据的离线流程。需要 Python（opencv-python、numpy、scikit-image、scikit-learn、Pillow），`shot.sh` 还需要 Google Chrome。

```
python3 -I tools/build_pics.py            # 生成画面数据并注入 index.html
tools/shot.sh <序号> <完成度0~1> out.png   # 让游戏渲染一幅并导出
python3 -I tools/verify.py tools/out/<id>_ref.png 新版=tools/out/<id>_game.png
```

## 致谢

敲碎玻璃的点子受 renee-du 的 [Still Life, Glass](https://renee-du.github.io/play/glass/) 启发；本仓库的全部代码均为原创。

## 已知限制

- 震动反馈在 iOS 浏览器上无效。
- 只用自动化脚本测试过，没有在真机上、也没有让真实玩家试玩过。
- 代码尚未选定开源许可证。
