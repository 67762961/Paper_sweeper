# -*- coding: utf-8 -*-
"""自动化底层库。

分四层（迁移期先只有 ``Lib`` 一个模块，后续按批次拆出）：

- L1 ``Basic_Lib``：像素、窗口句柄、文件、时间、键鼠
- L2 ``Device_Lib``：模拟器窗口 + 单个游戏界面元素
- L3 ``Step_Lib``：界面跳转步骤
- L4 ``Task_Lib``：时间窗、冷却、账号、任务模板

注意：本包**不做 re-export**。需要哪个模块就显式 ``from libs.Lib import X``，
因为 ``tests`` 里有大量 ``Lib._SHOT_MODE = ...`` 这类赋值，re-export 只是快照，
赋值回不到真身。
"""
