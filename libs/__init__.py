# -*- coding: utf-8 -*-
"""自动化底层库。

按依赖方向分四层，上层可以 import 下层，下层不得反向 import 上层：

- L1 ``Basic_Lib``：像素、窗口句柄、文件、时间、键鼠
- L2 ``Device_Lib``：模拟器窗口 + 单个游戏界面元素（只依赖 Basic_Lib）
- L3 ``Step_Lib``：界面跳转步骤（只依赖 Basic_Lib / Device_Lib）
- L4 ``Task_Lib``：时间窗、冷却、账号、任务模板（只依赖 Basic_Lib）

注意：本包**不做 re-export**。需要哪个模块就显式 ``from libs.Step_Lib import X``，
因为 ``tests`` 里有大量对模块属性赋值（如 ``_SHOT_MODE``）的写法，re-export 只是快照，
赋值回不到真身。
"""
