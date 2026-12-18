---
tags: [tkinter-app-kit]
max_turns: 100
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

viewer.py 是我們組裡在用的小工具，有三個問題一直被抱怨：
1. 開檔之後左邊整欄會變寬、下面的表格會往下跳（檔名很長、或有讀不進去的列的時候最明顯）
2. 右邊的圖 legend 會蓋住右上角的點，x 軸的數字擠在一起，視窗放大字也跟著變大
3. 開大一點的檔（幾萬列）整個視窗會卡住好幾秒

請幫我修好，只能用 tkinter 和標準函式庫（numpy、Pillow 有裝可以用），Python 3.8。我在這台電腦上還要繼續做事，測試的時候不要跳視窗出來。修完告訴我你怎麼確認真的不會再跳動。

Input files: viewer.py
