# 名画原图来源

全部取自维基共享资源（Wikimedia Commons）的 1280 像素宽缩略图，页面上的授权标注均为 **Public domain**（查询日期 2026-11-27，经 Commons API `extmetadata.LicenseShortName` 读取）。
原图放在 `tools/src/<id>.jpg`，只供流水线使用；游戏本身（index.html）里只有由它们生成的矢量数据。

| id | 作品 | 作者 / 年代 | Commons 标注的来源 | 原始分辨率 | 文件页 |
|---|---|---|---|---|---|
| starry | 星月夜 | 梵高，1889 | Google Arts & Culture（藏于 MoMA） | 44567 × 35291 | https://commons.wikimedia.org/wiki/File:Van_Gogh_-_Starry_Night_-_Google_Art_Project.jpg |
| wave | 神奈川冲浪里 | 葛饰北斋，约 1831 | 大都会艺术博物馆，藏品 JP1847 | 3859 × 2594 | https://commons.wikimedia.org/wiki/File:Tsunami_by_hokusai_19th_century.jpg |
| scream | 呐喊 | 蒙克，1893 | 挪威国家美术馆 | 3223 × 4000 | https://commons.wikimedia.org/wiki/File:Edvard_Munch,_1893,_The_Scream,_oil,_tempera_and_pastel_on_cardboard,_91_x_73_cm,_National_Gallery_of_Norway.jpg |
| redfuji | 凯风快晴（红富士） | 葛饰北斋，约 1831 | visipix（Commons 标注） | 4400 × 2937 | https://commons.wikimedia.org/wiki/File:Red_Fuji_southern_wind_clear_morning.jpg |
| cafe | 夜晚露天咖啡座 | 梵高，1888 | The Yorck Project（藏于库勒-穆勒博物馆） | 2348 × 2945 | https://commons.wikimedia.org/wiki/File:Vincent_Willem_van_Gogh_-_Cafe_Terrace_at_Night_(Yorck).jpg |
| pearl | 戴珍珠耳环的少女 | 维米尔，约 1665 | 莫瑞泰斯皇家美术馆 | 12285 × 14550 | https://commons.wikimedia.org/wiki/File:1665_Girl_with_a_Pearl_Earring.jpg |
| sunflowers | 向日葵（慕尼黑版） | 梵高，1888 | The Yorck Project（藏于新绘画陈列馆） | 2024 × 2531 | https://commons.wikimedia.org/wiki/File:Vincent_Willem_van_Gogh_128.jpg |

注意：这里核实的是 Commons 页面上的标注，没有逐一去各博物馆官网核对其自身的使用条款。商用发布前建议再确认一次。

## 重新生成

```
python3 -I tools/build_pics.py            # 生成全部七幅并注入 index.html
tools/shot.sh <序号> <完成度0~1> out.png   # 让游戏渲染一幅并导出
python3 -I tools/verify.py tools/out/<id>_ref.png 新版=tools/out/<id>_game.png
```
