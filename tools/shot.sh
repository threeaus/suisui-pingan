#!/bin/sh
# 用法：tools/shot.sh <画的序号> <fill 0~1> <输出.png>   —— 让游戏自己把这幅画渲染出来并导出
DIR="$(cd "$(dirname "$0")/.." && pwd)"
URL="file://$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$DIR/index.html")?shot=$1&fill=$2"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --force-device-scale-factor=2 --window-size=600,1300 --virtual-time-budget=1500 --dump-dom "$URL" 2>/dev/null \
 | python3 -c "
import sys,re,base64
m=re.search(r'<pre id=\"shot\">data:image/png;base64,([^<]+)</pre>',sys.stdin.read())
if not m: sys.exit('导出失败：页面里没有找到图')
open(sys.argv[1],'wb').write(base64.b64decode(m.group(1)))" "$3"
