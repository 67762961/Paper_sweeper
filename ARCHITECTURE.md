# 项目架构与任务地图

> 本文档描述 Paper Sweeper（阴阳师纸人扫地工）当前版本的整体架构、任务编排、公共库职责与配置/日志机制。
> 修改任务流程、界面导航或 `libs/` 各层公共函数前，请先阅读本文档，确保变更不破坏 `GUI.py → app/main.py → app/Task_*` 的调用链。

## 1. 项目概述

本项目用于在 Windows + MuMu 模拟器环境下，自动化完成《阴阳师》双账号日常，主要支持：

- 按窗口标题定位账号窗口（`master` / `slaves`），未找到时尝试按 `Setting.yml` 启动命令拉起模拟器；
- OpenCV 模板匹配识别界面元素，Win32 / pyautogui / pydirectinput 完成点击与按键；
- 任务级冷却与时间窗门禁，结果写回 `Last_times.yml`；
- 每次运行生成统一运行包（`run.log` 双写控制台，含 `run.json` / `index.tsv` / `index.md`），GUI 实时展示；
- 当前任务域覆盖：签到收菜、结界养成、地域鬼王、寮三十与真蛇、结界突破、狩猎战/阴界、逢魔之时。

当前代码版本：GUI 标题标注 `v1.3.0`。

## 2. 顶层架构

```mermaid
flowchart LR
    GUI["GUI.py\nPyQt6 界面\n左侧 7 张任务卡片 + 右侧控制台"] --> WT["WorkerThread\nQThread"]
    WT -->|完整运行| FO["app.main.Full_operation\n按 TASK_REGISTRY 顺序编排"]
    WT -->|单击卡片| SO["app.main.Single_operation\n只跑指定任务"]
    WT -->|中断运行| STOP["Basic_Lib.request_stop\n置位停止请求"]
    STOP -.检查点抛 TaskStopped.-> FO
    STOP -.检查点抛 TaskStopped.-> SO
    REG["app.main.TASK_REGISTRY\n任务注册表（唯一事实源）"] --> GUI
    REG --> FO
    REG --> SO
    TM["dev/test_main.py\n开发调试入口（不入库）"] --> FO
    FO --> T1["MainTask_Signin"]
    FO --> T2["MainTask_Jiejieyangcheng"]
    FO --> T3["MainTask_Digui"]
    FO --> T4["FullTask_Thirty\n含真蛇"]
    FO --> T5["MainTask_JiejieFight"]
    FO --> T6["MainTask_Shouliezhan"]
    FO --> T7["MainTask_Fengmo"]
    SO --> T1 & T2 & T3 & T4 & T5 & T6 & T7
    T1 & T2 & T3 & T4 & T5 & T6 & T7 --> LIB["libs/ 六层\nLog / Basic / Device / Step / Task / Run\nrun_accounts_task 统一流程"]
    LIB --> CFG["config/Setting.yml\nstate/Last_times.yml"]
    LIB --> PIC["pic/**\n模板图片"]
    FO --> RS["RunSession(gui, full)"]
    SO --> SS["RunSession(gui, task_key)"]
    RS --> OUT["logs/.../run_* 运行包\nrun.log / run.json / index.tsv / index.md / 截图"]
    SS --> OUT
```

### 目录结构

```
<workspace>/
├── AGENTS.md                      项目要求与协作约定
├── ARCHITECTURE.md                架构与任务说明
├── README.md                      使用说明
├── requirements.txt               Python 依赖
├── .gitignore                     忽略虚拟环境/配置/日志/打包产物/调试脚本
├── GUI.py                         PyQt6 图形入口（环境变量/日志/异常钩子 + 转出 ui 组件）
├── GUI.spec                       PyInstaller 打包配置
├── build_exe.py                   本地打包脚本（调用 GUI.spec，产物输出到根目录）
├── GUI.exe                        打包产物（默认忽略）
├── ui/                            界面层（单向依赖 theme→icons→widgets→panels→window）
│   ├── theme.py                   设计 token：颜色/间距/圆角/字号
│   ├── theme_manager.py           Fluent 主题初始化与深浅色切换
│   ├── prefs.py                   界面偏好读写（state/gui.json）
│   ├── settings_dialog.py         设置弹窗（主题 / 日志偏好 / 日志目录 / 调试截图）
│   ├── after_run_dialog.py        完整运行设置弹窗（关闭模拟器 / 电源动作）
│   ├── thirty_settings.py         寮三十配置读写层（纯逻辑，不依赖 Qt）
│   ├── thirty_dialog.py           寮三十设置弹窗（副本 / 次数 / 主副账号）
│   ├── icons.py                   今日状态图标与齿轮/运行按钮（QPainter 绘制）
│   ├── widgets.py                 整跑开关、任务行
│   ├── panels.py                  左侧任务列表、右侧日志控制台
│   └── window.py                  主窗口与任务线程
├── paths.py                       配置/状态文件路径常量 + 旧布局迁移
├── app/                           应用编排层（任务注册表与 7 个 Task 模块）
│   ├── main.py                        任务注册表 + 完整/单任务运行编排（RunSession 会话）
│   ├── Task_SignIn.py             登录收菜：邮件/签到/福袋/纸人/礼包/友情点
│   ├── Task_Jiejieyangcheng.py    结界养成：工资/寄养/结界卡/育成/食盒酒壶
│   ├── Task_Digui.py              地域鬼王
│   ├── Task_Thirty.py             寮三十（御魂协作）与真蛇
│   ├── Task_JiejieFight.py        结界突破
│   ├── Task_Shouliezhan.py        狩猎战（麒麟）与阴界之门
│   └── Task_Fengmo.py             逢魔之时
├── libs/                          自动化底层库（L0–L5 六层，只允许上层 import 下层）
│   ├── __init__.py                包说明
│   ├── Log_Lib.py                 L0 日志（显示宽度/折行/时间戳/行格式/上下文）
│   ├── Basic_Lib.py               L1 基础原语（识别/点击/配置/电源/中断/调试截图）
│   ├── Device_Lib.py              L2 设备与窗口（等待/窗口/模拟器开关/收益读数）
│   ├── Step_Lib.py                L3 界面步骤（登录/庭院复位/各入口/队伍预设）
│   ├── Task_Lib.py                L4 任务编排（冷却/时间窗/账号/结界养成设置）
│   └── Run_Lib.py                 L5 统一运行会话（日志/检查/截图/报告）
├── dev/                            本地调试脚本（*.py 已忽略，不参与交付）
│   ├── test.py                     单点验证模板 / 界面动作
│   ├── test_main.py                单独跑某个 MainTask_* 入口
│   ├── cases/                      本地实机测试用例（*.py 已忽略）
│   │   └── README.md               realtest 用法、用例契约与退出码
│   └── README.md                   说明与注意事项
├── tools/                         开发辅助脚本（render_shots 随包，其余不参与打包）
│   ├── check_pics.py              模板图引用检查：失效引用 / 大小写不一致 / 死图
│   ├── check_test_counts.py       README / ARCHITECTURE 的 pytest 用例数校验与回填
│   ├── clean_logs.py              旧日志清理（按年月分层，默认预览）
│   ├── gen_pic_readme.py          生成 pic/README.md 索引
│   ├── realtest.py                本地实机测试入口（同步 run(run) 契约）
│   └── render_shots.py            运行包图文报告渲染器
├── config/                        静态配置（默认忽略）
│   └── Setting.yml                启动项、结界突破、寮三十副本表
├── state/                         运行期状态（默认忽略，删除即恢复初始状态）
│   ├── Last_times.yml             各账号各任务上次完成时间
│   ├── Gui_state.yml              GUI 任务开关（是否参与完整运行，缺失默认全开）
│   └── gui.json                   界面偏好（主题 / 日志 / 完成动作）
├── pic/                           界面模板图（目录英文、文件名中文，详见 pic/README.md）
│   ├── common/                    公用元素（确定/关闭/获得奖励/退出标志等）
│   ├── courtyard/                 庭院主界面与功能入口
│   ├── signin/                    登录收菜（邮件/签到/福袋/纸人/礼包/友情点）
│   ├── guild/                     结界养成（寮工资/寄养/结界卡/育成/食盒酒壶）
│   ├── breakthrough/              结界突破
│   ├── digui/                     地域鬼王
│   ├── fengmo/                    逢魔之时
│   ├── hunt/                      狩猎战（麒麟/阴界之门）
│   ├── thirty/                    寮三十与真蛇
│   └── team/                      编队预设（部分由 team_preset 动态拼接）
├── tests/                         pytest 用例（1098 个，纯逻辑不碰窗口）
├── logs/<YYYY-MM>/<YYYY-MM-DD>/run_<时间>_<kind>_<name>/   一次运行的统一运行包
│   ├── run.log                    日志（GUI 控制台仍同步显示）
│   ├── run.json                   结果、检查项、错误、图片数等机器可读数据
│   ├── index.tsv                  12 列图片索引（含类别、标签）
│   ├── index.md                   图文报告（无图也会生成）
│   └── *.jpg                      自动匹配图 / 手动 capture / check_fail 截图
├── logs/app_crash.log             崩溃日志（随 exe 目录）
└── __pycache__/ .venv/            环境产物
```

> 打包中间产物不再落在源码树：`build_exe.py` 用 `--workpath` 把它写到
> `.dsh-scratch/build-tmp/pyinstaller/`（已忽略，可随时整体删除）。

## 4. 数据 / 控制流向

主处理链路如下：

```
GUI.py 点击「完整运行」/ 单击左侧某张任务卡片
        ↓
runtime.stop_thread = False
        ↓
WorkerThread(task_key, shot_mode).run()   # task_key=None 表示完整运行
        ↓
task_key is None → app.main.Full_operation(console_signal, shot_mode=shot_mode)
否则            → app.main.Single_operation(task_key, console_signal, shot_mode=shot_mode)
        ↓
RunSession(kind="gui", name="full" 或 task_key) 进入：
  logs/YYYY-MM/YYYY-MM-DD/run_<stamp>_gui_<name>/ 运行包
  Tee 接管 stdout → 控制台 + run.log + GUI 信号；注册截图 sink
        ↓
依次调用 MainTask_* / FullTask_*（完整运行按 TASK_REGISTRY 顺序，单任务只调用一项）
        ↓
每个任务：
  1) 单账号任务用 read_accounts 遍历 Setting.yml.启动项；双账号任务用 resolve_shared_accounts 校验 Setting.yml.寮三十 的主副账号
  2) check_lasttime 判断冷却 / 时间窗 / 星期
  3) ensure_window(Account) 获取句柄，必要时 log_in 启动
  4) 状态机 + 模板匹配执行业务
  5) 成功则 write_config 更新 Last_times.yml
        ↓
RunSession 退出：恢复 stdout、关闭日志、原子写 run.json、自动生成 index.md
        ↓
GUI 对比运行前后的完成时间并刷新行内时间与今日状态
```

单账号任务按 `启动项` 的顺序遍历账号；寮三十与真蛇是一对双账号协作任务，主副账号统一取
`Setting.yml.寮三十.主账号/副账号` 并经 `resolve_shared_accounts` 校验（无效则跳过）。
`Last_times.yml` 只记录各账号的时间，不决定账号清单。

`Full_operation` 与 `Single_operation` 都通过 `libs.Run_Lib.RunSession` 建立统一运行包（`kind="gui"`，`name` 分别为 `full` 与任务 key），并传入本次 `shot_mode`；`run.log`、检查、截图与报告都在同一个运行目录里。

`Full_operation` 在开始时读取 `state/Gui_state.yml` 的任务开关，关闭的任务记录 0 级 `SKIP` 日志后跳过。

## 5. 入口函数说明

### 5.1 `GUI.py` 与 `ui/` 包

`GUI.py` 只作为入口：设置 Windows DPI（`QT_QPA_PLATFORM=windows:dpiawareness=1`）、安装全局异常钩子（写入 `logs/app_crash.log`）、创建 `QApplication` 并应用主题，最后转出 `ui/` 中的组件供脚本/测试使用。

> 崩溃日志的基目录按运行形态取：源码运行时是项目根，PyInstaller 打包后是 `GUI.exe` 所在目录
> （打包后 `__file__` 指向临时解压目录，进程退出即被清理，不能用来定位日志）。

界面实现位于 `ui/` 包，依赖方向固定为 `theme → icons → widgets → panels → window`，禁止反向引用：

| 模块 | 职责 |
| ---- | ---- |
| `ui/theme.py` | 设计 token：颜色、间距、圆角、字号；`COLOR_*` 为浅色取值、深色覆盖在 `_DARK_COLORS`，组件用 `theme.color()` / `light_color()` / `dark_color()` 取色 |
| `ui/icons.py` | `StatusIcon`（QPainter 绘制对勾/感叹号/播放三角）、`IconButton`（FluentIcon 图标按钮） |
| `ui/widgets.py` | `ToggleSwitch`（Fluent `SwitchButton` 包装）、`TaskRow`（Fluent `SimpleCardWidget`）、`CountdownDialog`（可取消的倒计时确认框） |
| `ui/panels.py` | `LeftPanel`（任务列表）、`RightPanel`（Fluent `TextEdit` 日志 + 进度条 + 「关闭模拟器 / 中断运行 / 完整运行 / 设置齿轮」按钮组） |
| `ui/theme_manager.py` | Fluent 主题初始化与深浅色切换（主题偏好存 `state/gui.json`） |
| `ui/prefs.py` | 界面偏好读写（`state/gui.json`：主题 / 日志自动滚动 / 日志字号 / 调试截图档位 / 两个完成动作开关） |
| `ui/settings_dialog.py` | 日志设置弹窗：主题、日志偏好、「打开日志目录」与调试截图档位下拉（日志区齿轮进入） |
| `ui/after_run_dialog.py` | 完整运行设置弹窗：只有「关闭模拟器」「让电脑睡眠」两个开关（按钮区齿轮进入） |
| `ui/thirty_settings.py` | 寮三十配置的**纯逻辑**读写：常量、7 项归一化、非法值回落、账号校验、YAML 保真写回。不依赖 Qt，可被 pytest 直接测 |
| `ui/thirty_dialog.py` | 「寮三十设置」弹窗：主副账号（单向约束，副账号自动跟随）+ 一周七天横排的副本/次数下拉（`thirty` 行齿轮进入） |
| `ui/jiejie_settings.py` | 结界养成配置的**纯逻辑**读写：按账号读 `优先结界卡` / `寄养优先级`、校验、YAML 保真写回；枚举与归一化复用 `Task_Lib.JIEJIE_*`。不依赖 Qt |
| `ui/jiejie_dialog.py` | 「结界养成设置」弹窗：每个账号一张卡片（1 个放置下拉 + 横排一行的四个优先级下拉，单向互斥）（`jiejieyangcheng` 行齿轮进入） |
| `ui/window.py` | `WorkerThread`、`MainWindow`（Fluent 外壳 + 组装 + 线程调度 + 中断入口 + 完成动作触发 + `InfoBar` 结果提示） |

窗口外壳：`MainWindow` 继承 `qfluentwidgets.MSFluentWindow`，把双栏内容作为唯一子界面
`mainPage` 加入后**隐藏左侧导航**，因此保留参考项目的 Fluent 观感与无边框窗口，
信息架构仍然是「左侧任务列表 + 右侧日志控制台」两栏。

主体职责：

- 左侧 7 行任务（由 `app.main.TASK_REGISTRY` 驱动，与完整运行同顺序），右侧控制台与「关闭模拟器 + 中断运行 + 完整运行」按钮组；
- `WorkerThread` 持有 `task_key`：`None` 时调用 `app.main.Full_operation`，否则调用 `app.main.Single_operation`；返回值里的 `stopped` 会带进 `task_finished` 的 payload；
- 运行期间所有行的交互控件与「完整运行」「关闭模拟器」按钮一起禁用（`MainWindow.busy` 互斥），仅「中断运行」可用，并显示不确定进度条；
- 点「中断运行」→ `request_stop()` + 按钮变「中断中…」→ 线程在检查点退出 → `on_job_finished` 按 `stopped` 走「已中断」收尾（不报错、不统计完成数），界面回到待机；
- 点「关闭模拟器」→ `Device_Lib.close_emulators()` 关闭受控模拟器窗口（详见 §5.6），控制台输出 `closed/missing/stuck` 摘要并用 `InfoBar` 提示；
- 结束后刷新行内「上次运行」时间与今日状态图标，并用 `InfoBar` 提示本次结果；
- 顶栏右侧提供深浅色主题快捷切换按钮，右侧日志区提供「清空 / 自动滚动 / 设置」工具条；
  主题写盘失败时提示「保存失败」并保持原主题；自动滚动开关写盘失败时回滚开关与内存态并提示「保存失败」；
- 设置弹窗可调整主题（浅色 / 深色 / 跟随系统）、日志自动滚动与字号、调试截图档位，并提供「打开日志目录」入口；
  保存时按差量应用：四项都未变则直接返回（不写盘、不刷新、不提示）；写盘失败弹「保存失败」并**不**应用改动
  （不切主题、不同步日志区），避免界面与磁盘状态对不上；写盘成功后只有主题确实变化才切换并提示「主题已切换」，
  仅其它项变化时提示「设置已保存」；主题应用不重复写盘；
- 界面偏好写入 `state/gui.json`（`ui/prefs.py` 自管），任务参数与任务开关仍分别写在 `config/Setting.yml` / `state/Gui_state.yml`；
- 深浅色主题各有独立配色：文字类控件用 Fluent 标签（浅色 / 深色两套文字色由库自动切换），
  自绘状态图标、日志行着色与轮廓按钮在切换后按当前主题重新取色；主强调色是比原 `#007BFF`
  深一档的蓝（浅色 `#0d6bc2`，深色 `#3d8bd6`），避免浅色下过艳、深色下发灰看不清；
  危险色（`COLOR_DANGER` 系列）浅色 `#c42b1c`、深色柔和浅红 `#ff8b82`，与 `COLOR_LOG_ERROR` 同取值。

单行结构（从左到右）：

| 区域 | 控件 | 说明 |
| ---- | ---- | ---- |
| 今日状态 | `StatusIcon` | 今日已完成 → 绿色对勾；今日未完成 → 橙色 `!`；运行中 → 蓝色播放三角（均为 QPainter 绘制，无底色圆圈；深色主题下自动换成更亮的绿 / 橙 / 蓝） |
| 任务信息 | 名称 + 「上次运行 MM-DD HH:MM」 | 时间取该任务所有启动项账号、所有状态键中的最新值 |
| 配置 | `IconButton(kind="gear")` | `FluentIcon.SETTING`；**按任务区分**：`thirty` 行打开「寮三十设置」弹窗（§5.8）、`jiejieyangcheng` 行打开「结界养成设置」弹窗（§5.9），其余 5 行仍是占位（弹「配置功能暂未开放」，不写盘）。提示语由 `ui/widgets.config_tooltip()` 按任务给出（映射表 `CONFIG_TOOLTIPS`） |
| 单跑 | `IconButton(kind="play")` | `FluentIcon.PLAY`；点击只运行该任务（等价于 `Single_operation`） |
| 开关 | `ToggleSwitch` | Fluent `SwitchButton`（不显示 On/Off 文案）；开 → 参与「完整运行」；关 → 完整运行时跳过、整行半透明，并写入 `state/Gui_state.yml` |

图标：齿轮与运行按钮使用 `FluentIcon`；今日状态（对勾/感叹号/播放三角）用 `QPainter` 绘制，保证任意 DPI 下清晰。右上「完整运行」为**主色**轮廓按钮（主色描边 + 主色文字，悬停同色系浅底），其左侧「中断运行」为**次要色**轮廓按钮（带 `FluentIcon.PAUSE`），再左侧「关闭模拟器」为**危险色**轮廓按钮（红色描边 + 红色文字，带 `FluentIcon.POWER_BUTTON`），都不使用实心主色块；轮廓按钮用 Fluent 的「浅色 / 深色两套自定义样式」注册，主题切换后不会退回默认实心按钮。

按钮区从左到右：**关闭模拟器 / 中断运行 / 完整运行 / 设置齿轮**。前三个按钮样式刻意拉开层次——完整运行是主色（主动作），关闭模拟器是危险色红（破坏性），中断运行是次要色灰（常规停止）。红色取值 `COLOR_DANGER` 浅色为 `#c42b1c`、深色为柔和浅红 `#ff8b82`，与 `COLOR_LOG_ERROR` 保持一致，避免深色下刺眼。末尾齿轮与日志区顶部那个同款（默认尺寸，不放大），但**走独立信号**：日志齿轮进「设置」（主题 / 日志），按钮区齿轮进「完整运行设置」（两个完成动作），两个弹窗不混放无关项，进错了页面一眼能看出。

交互约定：

| 操作 | 行为 |
| ---- | ---- |
| 点击行内 ▶ | 只运行该行对应的顶层任务（单账号任务遍历 `Setting.yml.启动项` 的账号；寮三十/真蛇用 `寮三十` 配置的主副账号），冷却与时间窗照旧生效 |
| 点击行内齿轮 | `thirty` 行打开「寮三十设置」（§5.8）、`jiejieyangcheng` 行打开「结界养成设置」（§5.9），保存后写 `config/Setting.yml` 并在控制台打 0 级 `TASK` 日志；其余 5 行弹占位提示，不写任何配置 |
| 拨动行内开关 | 写入 `state/Gui_state.yml`；关闭时该行灰化，且在「完整运行」中被跳过 |
| 点击「完整运行」 | 按 `TASK_REGISTRY` 顺序执行**开关开启**的任务 |
| 点击「中断运行」 | 立即置位停止请求；任务在下一个检查点抛 `TaskStopped` 退出，界面回到待机。**不做断点续跑**，下次运行即新的一轮 |
| 点击「关闭模拟器」 | 关闭 `Setting.yml.启动项` 里登记账号对应的模拟器窗口（详见 §5.6）。**不弹二次确认**，关闭后控制台输出摘要并用 `InfoBar` 提示 |
| 点击按钮区齿轮 | 打开「完整运行设置」：只有两个完成动作开关（详见 §5.7）。写盘失败会明确提示 |
| 点击日志区齿轮 | 打开「设置」：主题、日志自动滚动、日志字号、打开日志目录（与按钮区齿轮各管一摊） |
| 运行中再次点击 | 被 `busy` 互斥拒绝，不会启动第二个线程 |
| 运行中关闭窗口 | 弹确认框；确认后同样走 `request_stop()` 并等待线程收尾 |

「中断运行」按钮位于「完整运行」左侧，为次要色轮廓按钮，**仅运行中可点**；点击后按钮变「中断中…」并禁用，防止连点。中断不处理游戏内状态（不拉回庭院、不做收尾操作），任务停在哪就是哪。

「关闭模拟器」按钮位于「中断运行」左侧，为危险色轮廓按钮，**仅空闲时可点**（运行中禁用）——正在抢占键鼠时关窗口会让任务在半途失去目标，后续每一步都必然失败。它不复用 `ensure_window`（那个函数找不到窗口会去启动游戏），改用只读枚举，详见 §5.6。

注意：`ui/window.py` 与 `libs/Basic_Lib.py` 会在运行时 `import runtime`（`GUI.py` 本身不直接引入）。该文件属于运行期本地模块，**已被 `.gitignore` 忽略、不在版本库中**；本地运行前需在项目根目录自备，至少包含：

```python
stop_thread = False
```

### 5.2 `app/main.py`

调用形式：

```python
Full_operation(console_signal=None, *, shot_mode="off")              # 完整运行（按开关跳过已关闭任务）
Single_operation(task_key, console_signal=None, *, shot_mode="off")  # 单任务运行

# 返回值（PR5 起）
# Full_operation  → {"stopped": bool, "executed": int, "skipped": int}
# Single_operation → {"key": str, "ok": bool, "reason": str|None, "stopped": bool}
# 被中断时 stopped 为 True；单任务的 ok 随之为 False（这是正常收尾，不是异常）
```

职责：

- 维护 `TASK_REGISTRY`：`TaskEntry(key, title, desc, entry, lasttime_keys, today_keys)`，是「左侧行列表 / 完整运行顺序 / GUI 状态键」的唯一事实源；
- 两个入口都用 `RunSession("gui", "full" | task_key, text_callback=console_signal, shot_mode=shot_mode)` 包住一次运行：建立 `run_<时间>_gui_<name>/` 运行包、用 `Tee` 把 stdout 同时写到控制台 / `run.log` / GUI 信号、注册本次截图 sink；退出时自动写 `run.json` 并生成 `index.md`；
- 完整运行按注册表顺序编排并按任务开关跳过，单任务运行只调用一项且**不看开关**；
- 捕获 `TaskStopped` 统一收尾（`run.mark_stopped()`、记录 0 级 `QUIT` 与中断结束行），任务之间也会 `check_stop()`，因此上一步结束后按下的中断同样生效；其它异常继续上抛，由 `RunSession` 记成 `error`；
- `RunSession.__exit__` 先恢复 `sys.stdout`、关闭日志并渲染报告，再让异常按原样传播；无控制台环境（打包版 `GUI.exe` / `pythonw`）下会过滤 `None` 流，避免收尾异常。

中断相关名称从 `main` 重新导出（`TaskStopped` / `request_stop` / `reset_stop` / `stop_requested` / `check_stop`），GUI 层只依赖 `main`。

`Tee` 现在由 `libs/Run_Lib.py` 定义：按行缓冲，保证 GUI 控制台按完整行更新；`files` 会过滤空流，写入/冲刷失败不中断任务。`app/main.py` 不再定义日志流或 Tee。

辅助函数：

| 函数 | 职责 |
| ---- | ---- |
| `get_task(key)` | 按 key 查注册表条目，未登记返回 `None` |
| `read_completions()` | 一次性只读 `Last_times.yml`，返回 `{账号: {任务键: datetime}}`；根节点不是映射时返回空映射，不创建文件、不写盘、不生成备份 |
| `latest_completion(entry, completions=None)` | 取该任务在所有账号、所有状态键中的最新完成时间（行内「上次运行」） |
| `completion_snapshot(entries=None)` | 记录各任务当前完成时间快照 |
| `completion_advanced(before, after)` | 对比快照，返回 `{key: 是否推进}`，用于运行结果摘要 |
| `entry_done_today(entry, completions=None, today=None)` | 判定「今日已完成」：`check_keys` 中的每个键在所有账号上都要有今天的记录 |
| `read_task_switches()` | 读取 `state/Gui_state.yml` 的任务开关，缺失默认全开，只读不建文件 |
| `is_task_enabled(key, switches=None)` / `enabled_task_keys(switches=None)` | 判断/列出参与完整运行的任务 |
| `set_task_switch(key, enabled)` | 写入单个任务开关，成功返回 `True` |

### 5.3 任务模块入口

完整流程 `Full_operation` 当前顺序（即 `TASK_REGISTRY` 顺序；单任务运行复用同一入口）：

| 顺序 | 注册表 key | 行标题 | 入口 | 模块 | 今日判定键（`today_keys`） | 说明 |
| ---- | ---- | ---- | ---- | ---- | ---- | ---- |
| 1 | `signin` | 登录收菜 | `MainTask_Signin()` | `app/Task_SignIn.py` | 邮件领取 / 每日一签 / 福袋纸人 / 免费礼包 / 送友情点（全部） | 邮件、每日一签、福袋、纸人、免费礼包、友情点 |
| 2 | `jiejieyangcheng` | 结界养成 | `MainTask_Jiejieyangcheng()` | `app/Task_Jiejieyangcheng.py` | 结界养成 | 寮界面：工资/体力、寄养、结界卡、白达摩育成、食盒酒壶；放置顺序与寄养优先级**按账号**读 `Setting.yml`（§5.9） |
| 3 | `digui` | 地域鬼王 | `MainTask_Digui()` | `app/Task_Digui.py` | 地域鬼王 | 经探索→六道进入地鬼，时间窗 12:00–23:50，当日冷却 |
| 4 | `thirty` | 寮三十 / 真蛇 | `FullTask_Thirty()` | `app/Task_Thirty.py` | 寮三十（真蛇为周更，不参与今日判定） | 寮三十协作刷本 + 非周末真蛇（周冷却） |
| 5 | `jiejiefight` | 结界突破 | `MainTask_JiejieFight()` | `app/Task_JiejieFight.py` | 结界突破 | 结界突破，时间窗 7:00–23:00，1 小时冷却 |
| 6 | `shouliezhan` | 狩猎战 / 阴界 | `MainTask_Shouliezhan()` | `app/Task_Shouliezhan.py` | 狩猎战 | 周四–周日阴界之门；其余日麒麟狩猎战（当日冷却） |
| 7 | `fengmo` | 逢魔之时 | `MainTask_Fengmo()` | `app/Task_Fengmo.py` | 逢魔之时 | 逢魔之时，时间窗 17:00–21:50，当日冷却 |

`today_keys` 为空表示与 `lasttime_keys` 相同（`TaskEntry.check_keys` 负责回落）。

任务模块通用约定：

- `MainTask_*`：读配置 → 判冷却 → 遍历账号 → 调用业务函数 → 写回时间；
- `Work_*` / 无前缀业务函数：在单窗口上执行具体点击流程，返回 `1` 成功 / `0` 失败；
- 复杂界面用状态机字符串推进，异常统一 `itface_host` 回庭院后退出。

### 5.4 `libs/` 六层公共库（L0–L5）

原单文件 `libs/Lib.py` 已按依赖方向拆分；日志改造后新增只依赖标准库的 L0 `Log_Lib.py`，统一运行会话新增只依赖 L0/L1 的 L5 `Run_Lib.py`。**只允许上层 import 下层、下层不得反向 import**；**不设 `Lib.py` 门面、不做 re-export**（`from libs.Basic_Lib import X` 拿到的就是函数本体，模块属性赋值回不到真身）。调用方按职责直接 import 对应层。

| 层 | 模块 | 职责 | 允许依赖 |
| ---- | ---- | ---- | ---- |
| L0 | `libs/Log_Lib.py` | 日志显示宽度、折行、时间戳、行格式、TAG 与 task/account 上下文 | 标准库 |
| L1 | `libs/Basic_Lib.py` | 像素/模板匹配/截图、窗口句柄与键鼠、配置读写、电源动作、中断原语 | 标准库 + 第三方 + L0 |
| L2 | `libs/Device_Lib.py` | 模拟器窗口、等待与弹窗、启动/关闭模拟器、结界收益读数 | L0 / L1 |
| L3 | `libs/Step_Lib.py` | 界面状态机（庭院复位/退出/卷轴/阴阳寮/日常/探索）、登录、队伍预设 | L0 / L1 / L2 |
| L4 | `libs/Task_Lib.py` | 时间窗、冷却、账号与任务模板、结界养成设置 | L0 / L1 |
| L5 | `libs/Run_Lib.py` | 统一运行会话 `RunSession`：运行目录、stdout Tee、检查、截图分流、元数据与报告 | L0 / L1 |

#### L0 `libs/Log_Lib.py` —— 日志格式与上下文

- 显示宽度按东亚宽字符占 2 列计算；`format_lines()` 输出固定 85 列的新日志行，超长内容按显示宽度折行。
- `log(tag, text, *, level=1, score=None)` 默认 1 级，1 级必须能从上下文取得 `task` 与 `account`；缺失时抛 `LogContextError`。`level=0` 必须显式传入，无缩进、无 task/account 槽，行尾以 `-` 补满 85 列。
- `log_context(task=..., account=...)` 用 `contextvars` 设置当前上下文，嵌套退出自动恢复；`run_accounts_task` 负责 task 与每账号 account，`run_shared_task` 设 task 并让 `work(Pair)` 默认带主账号 account，业务内切账号要自行套 `log_context(account=...)`。
- 公共库的兜底分支（等待提示、窗口初始化等）传 `fallback_level0=True`：缺少 task 或 account 时降为 0 级输出，不再抛 `LogContextError`；任务业务日志仍默认严格，缺上下文照常抛错。
- `log_main` / `log_task` / `log_step` / `log_info` / `log_wait` / `log_skip` / `log_time` / `log_move` / `log_quit` / `log_shot` / `log_eror` / `log_acct` 为固定 TAG 的便捷入口。
- 1 级行前缀 44 列，正文宽 41 列（建议 ≤ 40），续行缩进 44 空格；0 级正文宽 57 列，续行缩进 28 空格；续行缩进后带零宽标记 `CONTINUATION_MARKER`。时间戳为 `MMDD-HH:MM:SS.hh`（16 列，百分之一秒）。
- 运行日志统一走本模块，**禁止 `print()` / `logging.*`**（运行时目录有 AST 测试扫零）；`RunSession` 用 `Tee` 把 stdout 双写到控制台、`run.log` 和 GUI 信号。
- `append_crash_log(text)` 把界面侧异常按 `YYYY-MM-DD HH:MM:SS - CRITICAL - text` 追加到 `CRASH_LOG_PATH`（默认 `logs/app_crash.log`，目录不可写返回 `False` 不抛）；`log_eror_persist(text, *, level=0, crash_text=None)` 先落盘再输出 0 级 `EROR`，只用于 `RunSession` 之外的界面侧异常。传 `crash_text` 时完整多行堆栈只落盘，控制台只输出 `text` 的单行摘要。

#### L1 `libs/Basic_Lib.py` —— 基础原语

| 类别 | 函数 | 职责 |
| ---- | ---- | ---- |
| 中断 | `TaskStopped` / `request_stop` / `reset_stop` / `stop_requested` / `check_stop` / `_sleep_with_stop` / `sleep_quietly` | 中断信号与检查点：`check_stop` 在已请求时抛 `TaskStopped`；`_sleep_with_stop` 按 0.2s 切片睡眠 |
| 配置 | `read_config` / `write_config` | YAML 读写；`Last_times.yml` 时间读取在 L4 `check_lasttime` |
| 电源 | `power_action` / `POWER_ACTIONS` | `logoff` / `sleep` / `shutdown` 三种动作，共用 `_enable_shutdown_privilege()` |
| 识别 | `read_image` / `write_image` / `match_model` / `screenshot_window` / `clear_template_cache` | 中文路径读写图（`write_image` 按后缀写 `.png` 无损或 `.jpg`/`.jpeg` JPEG，其他后缀返回 `False`）；`TM_SQDIFF_NORMED` 模板匹配（阈值越小越严）；模板缓存 |
| 识别 | `find_match_in_window` / `find_match_in_window_range` / `find_multiple_matches_in_window` | 窗口截图匹配 / 区域匹配 / 多目标匹配（匹配后涂黑避免重复） |
| 识别 | `match_models_in_image` / `match_models_in_image_all` / `match_models_rows` | 多模板匹配；`match_models_rows` 按行聚峰、行内比分数取最像的一张 |
| 识别 | `find_match_in_screen` / `find_and_click_screen` | 全屏匹配与点击（协作拒绝等） |
| 操作 | `move_to_range` / `click` / `find_and_click_window` / `scroll_wheel` | 识别框内随机落点点击；「找到则点」组合 API；滚轮 |
| 指纹 | `image_fingerprint` / `fingerprint_diff` / `fingerprint_same` | 画面指纹与差异比较（结界收益扫描判断界面是否变化） |
| 结界数字 | `JIEJIE_DIGIT_*`（含 10 张数字模板 `JIEJIE_DIGIT_PICS`）/ `clear_digit_cache` | 结界收益数字模板与字形原语；`JIEJIE_DIGIT_PICS` 必须写 10 个字面量，`tools/check_pics.py` 才能校验这 10 张图 |
| 调试截图 | `set_shot_sink` / `get_shot_sink` / `_report_shot` | 匹配事件上报边界：`RunSession` 进入时注册 sink、退出还原；四个匹配原语经 `_report_shot` 上报，无会话时为空操作。目录、档位、上限与写盘都在 L5，Basic 不反向 import Run_Lib |

#### L2 `libs/Device_Lib.py` —— 设备与窗口

| 类别 | 函数 | 职责 |
| ---- | ---- | ---- |
| 等待 | `wait_and_dismiss` / `_long_wait_and_dismiss` | 带日志的等待；长等待附带拒绝协作 |
| 窗口 | `find_window` | **只读**枚举可见窗口，找不到返回 `None`。**不启动游戏**，关闭模拟器只能用这个（会启动游戏的是 L3 `ensure_window`） |
| 系统动作 | `controlled_accounts` / `_launch_commands` | 受控账号 = `Setting.yml.启动项` 的 key；同时取出各账号的启动命令 |
| 系统动作 | `parse_instance_number` | 从启动命令解析 `-v N` 的实例号，解析失败返回 `None` |
| 系统动作 | `find_mumu_manager` | 定位 `MuMuManager.exe`：`模拟器.MuMuManager` 显式指定 → 从启动命令推导目录后探测「同目录 / 上一级 / `shell/`」→ 都没有返回 `None`。**不写死任何安装路径** |
| 系统动作 | `shutdown_via_manager` / `_run_manager` | 按实例号关机；两种 `control` 子命令顺序都试（`control -v N shutdown` / `control shutdown -v N`），解析 JSON 的 `errcode` 判断成功 |
| 系统动作 | `close_emulators` | 关闭受控模拟器：MuMuManager 关机 → 等待 → 复查 → 仍在的逐个 `WM_CLOSE`。返回 `{"closed", "missing", "stuck"}` 三分类 |
| 结界收益 | `jiejie_read_yield` / `JIEJIE_YIELD_BOX_X` / `JIEJIE_YIELD_BOX_Y` | 从收益框截图读数字；任一字认不出返回 `None`（不猜） |

#### L3 `libs/Step_Lib.py` —— 界面步骤

| 类别 | 函数 | 职责 |
| ---- | ---- | ---- |
| 登录 | `log_in` | 按 `Setting.yml.启动项` 拉起 MuMu，处理适龄提示 |
| 窗口 | `ensure_window` | 按标题子串枚举可见窗口；找不到则 `log_in` 启动后再找（**会启动游戏**） |
| 界面 | `itface_host` | 庭院兜底循环：每轮只截一帧，同帧按优先级判断主界面→一键返回庭院→拒绝协作→关闭→退出标志1→退出标志2；候选 `tried` 防重复，无未尝试候选才 Esc；`关闭` 阈值 `0.01 + 0.01 * round`，最多 30 轮，无递归 |
| 界面 | `itface_quit` / `itface_scroll` / `itface_guild` / `itface_daily` / `itface_explore` | 退出界面、卷轴、阴阳寮、日常外显入口、探索/六道；`itface_scroll` 成功返回 1；`itface_guild` 成功返回 1 时已确认看到结界入口（已到寮界面），失败返回 0 |
| 按键 | `press_esc` | 发送 Esc |
| 编队 | `team_preset` | 式神录→预设编组→队伍→应用御魂预设 |

#### L4 `libs/Task_Lib.py` —— 任务编排与业务设置

| 类别 | 函数 | 职责 |
| ---- | ---- | ---- |
| 冷却 | `check_lasttime` | `Last_times.yml` 时间读取、缺失初始化与旧标量节点规范化迁移 |
| 冷却 | `ready_daily` / `ready_weekly` / `ready_after(hours)` / `skip_text` | 准入策略：当日冷却 / 按 ISO 年+周去重的周冷却（要求 `last_time <= now`） / 距上次满 N 小时（只认正向 `now - last_time`）；周冷却与间隔冷却的未来时间不放行；按策略生成 SKIP 日志文案 |
| 编排 | `run_accounts_task` | **单账号任务固定流程**：分隔线 → 时间窗 → 遍历账号 → 取上次时间 → 准入判断 → 执行业务 → 写回时间。参数 `(name, ready, work, window=None, write_back=True)`；`ready=None` 表示硬跑（不读上次时间、不判断冷却与时间窗） |
| 编排 | `run_shared_task` | **双账号协作任务固定流程**：只取一次 `pair()`，校验后只用同一对配置主副账号一起判定（任一未完成即执行）、执行业务与写回；业务只执行一次，成功后主副账号双写。参数 `(name, pair, work, window=None)`；`work(Pair)` 默认带主账号 account 上下文，业务内切号后自动恢复 |
| 编排 | `write_task_time` / `write_task_time_pair` | 写回单个账号 / 双账号的完成时间，自动建立缺失的账号与任务节点 |
| 账号 | `read_accounts` | 读取 `Setting.yml.启动项` 的账号列表（保持配置顺序；`Last_times.yml` 不决定账号清单） |
| 账号 | `resolve_shared_accounts(pair)` | 校验 `pair()` 返回的主副账号映射：缺段、空值、重复或未在 `启动项` 登记时打印提示并返回 `None`，否则按 `0`/`1` 顺序返回主副账号 |
| 结界养成 | `load_jiejie_settings` / `normalize_jiejie_card` / `normalize_jiejie_priority` / `jiejie_card_order` / `jiejie_priority_cards` / `jiejie_yield_cap` / `jiejie_card_type` / `JIEJIE_*` | 按账号读配置、校验与归一化、页签顺序与寄养顺序、收益封顶表 |

#### L5 `libs/Run_Lib.py` —— 统一运行会话

- `RunSession(kind, name, *, text_callback=None, shot_mode="off", task=None, account=None, logs_root=None)`：进入时在 `logs/YYYY-MM/YYYY-MM-DD/run_<时间>_<kind>_<name>/` 建包，写 `run.log` / `run.json` / `index.tsv`，用 `Tee` 接管 stdout 并注册匹配截图 sink；退出先恢复 stdout、关闭日志，再原子写 `run.json` 并生成 `index.md`。同一进程只允许一个活动会话，嵌套会报错。
- 每次运行（包括 `shot_mode="off"` 且一张图都没存）都会生成 `run.json`、`index.tsv` 和 `index.md`。自动截图档位 `off/miss/all` 属于本次会话；GUI 每次启动线程时读取 `state/gui.json` 的 `debug_shots` 传入，`realtest --debug-shots` 只影响本次、不写回偏好。
- `run.check(check_id, ok, detail="", *, hwnd=None)` 记录布尔检查：id 本次内唯一；`ok=False` 不抛异常、不改变业务流，提供有效 `hwnd` 时自动截 `check_fail` 图并回填图号。`run.capture(label, *, hwnd)` 手动截图，返回图号或 `None`；不受 debug 档位和自动图 8000 张上限限制。
- 结果 `outcome`：`TaskStopped` → `stopped`，其它异常 → `error`；否则 `mark_stopped()` → `stopped`；有失败检查 → `failed`；有检查且全通过 → `passed`；无检查 → `completed`。`realtest` 按此映射退出码（0 / 1 / 130），详见 `dev/cases/README.md`。
- 依赖边界：只 import L0/L1；收尾延迟 import `tools.render_shots`，libs 不静态依赖 tools。底层通过 `Basic_Lib.set_shot_sink()` / `_report_shot()` 上报匹配事件，Basic_Lib 不 import Run_Lib。

#### 任务入口编写约定

单账号任务的入口只需声明「这个任务是什么」，不再手写控制流与日志：

```python
def MainTask_Fengmo():
    run_accounts_task(
        "逢魔之时", ready_daily,
        work=lambda Account: Task_Fengmo(ensure_window(Account), Account),
        window=(time(17, 0), time(21, 50)),
    )
```

- 任务名同时是 `Last_times.yml` 的任务键
- wrapper 负责设置 task/account 上下文，日志文案（开始/结束、读取上次时间、成功/失败/SKIP）由任务名与时间窗自动生成
- 需要「硬跑」（跳过冷却与时间窗）时传 `ready=None`
- 不写回时间的任务（如纸人奖励）传 `write_back=False`
- 双账号协作任务用 `run_shared_task`；真蛇与寮三十共用 `Task_Thirty._shared_pair`，经 `resolve_shared_accounts` 校验无效即跳过。真蛇的窗口初始化在 task 上下文内按实际账号包 account；寮三十 `work` 内两个窗口各自包 account
- 需要 0 级日志时显式传 `level=0`；1 级日志的 task/account 来自 `log_context(...)`，业务内切账号要自行套上下文
- 不再使用 84 字符分隔线或 `TASK_LINE_WIDTH`

### 5.5 中断机制（协作式）

GUI 的「中断运行」走**协作式中断**，不用 `QThread.terminate()`（会留下键鼠、焦点和半写配置文件的状态）：

1. `MainWindow.interrupt_job()` 调 `Basic_Lib.request_stop()`，同时置 `runtime.stop_thread = True`；
2. `Basic_Lib` 在公共原语的固定检查点调 `check_stop()`，已请求则抛 `TaskStopped`；
3. 异常一路上抛（**任务层禁止捕获 `TaskStopped`**），由 `app.main.Full_operation` / `app.main.Single_operation` 统一收尾；
4. 收尾记录 0 级 `QUIT` 与「完整运行被中断 / 单任务运行被中断」结束行，返回值带 `stopped=True`；
5. `WorkerThread` 把 `stopped` 带进 `task_finished` payload，GUI 按「已中断」复位到待机。

检查点分布（`libs/Basic_Lib.py` 与 `libs/Step_Lib.py` 内，因此 8 个 `Task_*.py` 无需改动）：

| 位置 | 作用 |
| ---- | ---- |
| `_sleep_with_stop` | 所有等待/点击后延时的睡眠改走它，最长每 0.2 s 一次检查，暂停响应上限约 0.2 s |
| `match_model` / `find_match_in_window` / `find_match_in_window_range` / `find_multiple_matches_in_window` / `find_match_in_screen` / `find_and_click_window` | 截图匹配前后检查，避免大图匹配期间不可中断 |
| `move_to_range`（点击前）/ `click` | 中断后不再多移动或多点一下 |
| `itface_host` 兜底循环 / `itface_quit` / `itface_scroll` / `itface_guild` / `itface_explore` / `team_preset` | 界面跳转循环每轮检查 |
| `log_in` | 25 s 启动等待与 100 轮适龄提示循环改走切片睡眠 |

约定：**`libs/` 各层内除 `_sleep_with_stop` 外不应再出现裸 `time.sleep`**；长等待一律走 `_sleep_with_stop`，否则会卡住中断响应。

中断**不做**断点续跑：下次「完整运行」就是新的一轮，已完成任务靠 `Last_times.yml` 冷却/时间窗自动跳过，被中断的任务会重跑。中断也不处理游戏内状态（不拉回庭院）。

模板匹配阈值约定：`match_model` 使用 `cv2.TM_SQDIFF_NORMED`，**数值越小越相似**；`min_val > Threshold` 视为未命中。任务代码中的阈值多在 `0.01～0.07`。

点击坐标约定：匹配框 `[(Left_up), (Right_down)]` 的中心 1/4～3/4 区域内随机点；全局坐标特例见 `itface_scroll`（卷轴约 `((1780, 970), (1910, 1120))`）。

### 5.6 关闭模拟器（破坏性动作）

GUI「关闭模拟器」按钮走 `Device_Lib.close_emulators()`，与任务流程**完全解耦**：不在任务线程里跑、不依赖中断机制、不参与 `Full_operation` 编排。

**受控范围**：只关 `config/Setting.yml` 里 `启动项` 登记账号（当前 `master` / `slaves`）对应标题的窗口。用户手动开的、标题不匹配任何账号的窗口**一律不碰**。这条边界是「受程序掌握」的唯一判定依据。

**为什么必须另写枚举**：`ensure_window` 找不到窗口时会调 `log_in` 启动游戏再递归重找。关闭场景一旦复用它，"关一个本来没开的模拟器" 就变成 "先启动、等 25 秒、再关闭"。因此新增 `find_window`——同样的标题子串匹配，但**只读**，找不到返回 `None`。

**关闭手段（两级降级）**：

| 级别 | 手段 | 条件 |
| ---- | ---- | ---- |
| ① | `MuMuManager.exe control -v <实例号> shutdown` | 能找到 `MuMuManager.exe` 且实例号可解析 |
| ② | `PostMessage(hwnd, WM_CLOSE, 0, 0)` | ①不可用或失败 |

**`MuMuManager.exe` 不写死路径**——它是第三方软件，装在哪、换盘符、升级换目录都可能变，而且 `Setting.yml.启动项` 里已经是权威来源，再存一份就是两个事实源。定位规则：

1. `Setting.yml` 的 `模拟器.MuMuManager`（**可选键**，用户想显式指定时的逃生口）；
2. 否则从启动命令里的 `.exe` 路径取所在目录，依次探测：**同目录** → 上一级 → `shell/` 子目录；
3. 都不存在 → 跳过 ①，直接走 ②（功能不失效）。

实例号取自同一条启动命令的 `-v N`。不同 MuMu 大版本的 `control` 子命令顺序不同，代码里**两种顺序都试**（`control -v N shutdown` / `control shutdown -v N`），看 `errcode` 判断，都失败才降级。

**流程**：关闭前先枚举记录哪些账号在跑 → MuMuManager 关机 → 等 2 秒 → 复查 → 仍在的逐个发 `WM_CLOSE` → 再复查分类。返回 `{"closed": [...], "missing": [...], "stuck": [...]}`，GUI 据此拼控制台摘要与 `InfoBar` 提示。

**约束**：

- 按钮**仅空闲时可点**，运行中禁用（正在抢占键鼠时关窗口会让任务在半途失去目标）；
- 点击**不弹二次确认**，直接执行（ToolTip 里写明「未保存的进度会丢失」）；
- 关闭过程中的等待走 `_sleep_with_stop`，不写裸 `time.sleep`；
- 关闭失败不抛异常到 GUI，返回分类结果由 `InfoBar` 提示。

### 5.7 完整运行完成后的动作

按钮区的设置齿轮打开 `ui/after_run_dialog.py` 的 `AfterRunDialog`，里面是一个开关 + 一个下拉框，都存在 `state/gui.json`：

| 键 | 默认 | 含义 |
| ---- | ---- | ---- |
| `after_run_close_emulator` | `False` | 完整运行结束后关闭受控模拟器窗口 |
| `after_run_sleep` | `False` | **是否启用**结束后的电源动作 |
| `after_run_power` | `"sleep"` | 启用时执行哪个：`logoff` / `sleep` / `shutdown` |

**为什么是两个键而不是一个**：开关表达「要不要」，下拉框表达「要哪个」。这样老配置（只有 `after_run_sleep`）升级后新键缺失回落 `"sleep"`，**行为零变化、无需迁移**；而且「不执行」这个状态由开关表达，`after_run_power` 就不必塞一个 `"none"`。

界面行为：开关关闭时下拉框 `setEnabled(False)` 灰化（`checkedChanged` 直接连 `setEnabled`），直观表达「这个动作不启用」。标签是「电源动作」而不是「让电脑睡眠」——后者在选到注销/关机时会自相矛盾。

**三种动作的差别**（决定了它们各自适合什么场景）：

| 动作 | 实现 | 程序状态 | 内核 | 远程接管 |
| ---- | ---- | ---- | ---- | ---- |
| 注销 `logoff` | `ExitWindowsEx(EWX_LOGOFF)` | 本进程结束 | **继续运行** | ✅ 可以 |
| 睡眠 `sleep` | `powrprof.SetSuspendState(False, ...)` | 保留在内存 | 挂起 | ❌ 不行 |
| 关机 `shutdown` | `ExitWindowsEx(EWX_POWEROFF)` | 全部结束 | 停止 | ❌ 不行 |

**注销为什么能远程接管**：注销只结束当前用户的会话（Session 1+），Session 0 的系统服务继续运行。远程控制软件（如 UU 远程的 `GameViewerService`）以服务形式常驻，所以注销后仍能接受连接，输入密码即可回到桌面。睡眠/关机时整个内核挂起或停止，服务自然不存在。

**触发条件（严格）**：`task_key is None` **且** `payload["ok"]` **且** `not payload["stopped"]`。即只有「完整运行 + 成功 + 未中断」才触发；**单跑、中断、异常一律不触发**。全部任务被冷却 SKIP 也算成功完成，**仍会触发**——语义是「完整运行这一轮走完了」，而不是「至少干成了一件事」。

**执行时机**：`QThread.finished` → `on_thread_finished()`，**不是** `task_finished`。因为 `task_finished` 在 `WorkerThread.run()` 内部就发出，此时 `RunSession.__exit__` 还没执行，日志未关、报告未生成；在那个时点睡眠会把最后几行日志截掉。

**执行顺序**：

```
on_job_finished（成功分支）→ 打 _pending_after_run 标记
  ↓
QThread.finished → on_thread_finished → _run_after_actions()
  ↓ 读 gui.json：after_run_close_emulator + after_run_sleep
  ↓ 开关关闭时 power 记为 "none"
  ├ 都关 → 直接返回，行为与没有该功能时完全一致
  └ 至少一个开 → CountdownDialog（10 秒，可取消）
        ↓ 取消 → 日志记「完成动作：已取消」
        ↓ 确认/倒计时归零 → processEvents() 让弹窗淡出动画走完
              ↓ 关模拟器（CloseEmulatorThread 后台跑，silent=True 不弹 InfoBar）
              ↓ 后台完成回调 → QTimer 3 秒
              ↓ 电源动作（Basic_Lib.power_action：logoff / sleep / shutdown）
```

3 秒间隔是给 MuMu 回收虚拟机的时间：它持有系统唤醒请求时系统睡不下去，所以顺序必须是**先关模拟器再睡眠**。关模拟器失败**不阻断**电源动作——用户要的是「跑完就睡」，失败只写日志。

**注销/关机前必须 `processEvents()`**：这两个动作会立刻结束本进程，如果日志行还堆在事件队列里没渲染，用户就永远看不到「完成动作：正在请求注销」这一行。

**关闭模拟器必须跑在后台线程**（`CloseEmulatorThread`）：`MuMuManager control ... shutdown` 会同步阻塞到虚拟机真正关机才返回，本机实测约 **4.1 秒**（对照：`info` 只要 0.1 秒，说明是 shutdown 本身在等）。放在主线程会引发两个可见问题：

1. 界面完全冻住，日志不刷新；
2. 倒计时弹窗留下**半透明虚影**——`MaskDialogBase.done()` 不是立即关闭，而是先跑 100ms 的透明度淡出动画、动画 `finished` 才调 `QDialog.done()`。弹窗刚淡出第一帧主线程就被 `subprocess.run` 占死，Qt 无法重绘，窗口停在约 0.9 透明度的中间帧；等 4 秒后线程解放，动画补完才真正消失。

因此 `dialog.exec()` 返回后要补一次 `QApplication.processEvents()` 让淡出动画走完，再启动后台线程。

> 信号名用 `close_finished` 而不是 `finished`：`QThread` 自己已有同名信号，重名会覆盖基类的线程结束通知，导致线程对象无法正确释放。

**电源动作实现**：三种动作统一走 `Basic_Lib.power_action(action)`，共用 `_enable_shutdown_privilege()`：

- `logoff` → `user32.ExitWindowsEx(EWX_LOGOFF, 0)`；
- `sleep` → `powrprof.SetSuspendState(False, False, False)`，第一个参数 `False` 表示**睡眠（S3）而非休眠（S4）**；
- `shutdown` → `user32.ExitWindowsEx(EWX_POWEROFF, 0)`。用 `EWX_POWEROFF` 而不是 `EWX_SHUTDOWN`：前者真正切断电源（配合 ATX 电源），后者只做到「可以安全断电」的状态。

- **不加 `EWX_FORCE` / `EWX_FORCEIFHUNG`**：强制标志会杀掉所有未保存的工作（包括用户开着的文档）。此时模拟器已关，正常不会有阻拦者；万一有程序阻拦，系统会弹确认框让用户自己决定；
- **不用** `rundll32 powrprof.dll,SetSuspendState 0,1,0`：第二个参数为 1 时，开了休眠的机器会变成休眠而不是睡眠，且返回值不可检测；
- 调用前必须 `Basic_Lib._enable_shutdown_privilege()` 启用 `SeShutdownPrivilege`，否则静默失败（返回 0 无异常）；
- **坑**：`GetCurrentProcess` / `OpenProcessToken` 必须显式声明 `restype` / `argtypes`，否则伪句柄 `-1` 被截断成 `0xFFFFFFFF`，`OpenProcessToken` 报错误 6（无效句柄）；
- `AdjustTokenPrivileges` 成功但未授予权限时只置 `ERROR_NOT_ALL_ASSIGNED`，必须单独检查；
- 动作失败时用 `InfoBar.error` 明确提示（按动作名区分「注销失败」/「睡眠失败」/「关机失败」），不静默什么都不发生。

**倒计时对话框**：`ui/widgets.py` 的 `CountdownDialog(MessageBoxBase)`，每秒刷新剩余秒数，归零自动 `accept()`。为什么不用 `InfoBar`：它没有「倒计时结束回调 + 可取消」的组合能力，关闭 InfoBar 也无法可靠地通知调用方。

### 5.8 寮三十配置弹窗（行内齿轮）

`thirty` 这一行的齿轮打开「寮三十设置」弹窗（另一个已接入配置界面的是 `jiejieyangcheng` 行，见 §5.9），其余 5 行仍是占位提示。入口链路：

```
TaskRow.config_button（ui/widgets.py）
  → config_clicked(str) → LeftPanel.task_config_clicked → MainWindow.on_task_config(task_key)
      → CONFIG_DIALOGS["thirty"] → ThirtySettingsDialog(self).exec()
```

`CONFIG_DIALOGS` 是 `ui/window.py` 里的一张两行小表，只登记「哪个任务有配置界面」，**不复制 `TASK_REGISTRY`**（任务列表仍然只有一个事实源）。

保存成功后主窗口写的那行控制台提示也**不再写死**：从弹窗类的 `SAVED_MESSAGE` 取（`getattr(dialog_class, "SAVED_MESSAGE", 兜底文案)`），否则接入第二个任务后仍会报「寮三十设置已保存」。

**只管一件事**：`config/Setting.yml` 的 `寮三十.主账号` / `副账号` / `副本` / `次数`。界面偏好（`state/gui.json`）与任务开关（`state/Gui_state.yml`）都不在这里，四个入口（行内齿轮 / 日志区齿轮 / 按钮区齿轮 / 行内开关）各管一摊。

| 维度 | 可选值 | 依据 |
| ---- | ---- | ---- |
| 副本 | `魂虚` / `魂王` / `魂海` / `日蚀` | `Task_Thirty.py` 的 `match Fuben` 只有这 4 个分支 |
| 次数 | `0` / `1` / `30` / `50` | `Times == 0` 提前返回；`match Times` 只认 1 / 30 / 50 |
| 主副账号 | `启动项` 的 key | `Step_Lib.log_in` 用 `config["启动项"][title]` 取启动命令，用不存在的名字会 KeyError |

**其它数字为什么不给**：`match Times` 没有默认分支，填 `7` 会静默跳过「小纸人计数」这一步，流程随后失效——所以只做枚举下拉，不做自由输入。

**布局**：主副账号一行（两个 `ComboBox` + 右侧角色提示）+ 表头周一～周日 7 列 + 「副本」「次数」两行各 7 个下拉。弹窗自然尺寸约 836×366（`widget.setMinimumWidth(800)`）。

**主副账号约束是单向的**：主账号可任意选，副账号只避开「主账号当前值」；撞车时**只让副账号**自动换成「列表里第一个不是主账号的账号」，主账号不动。副账号右侧有一句 `主账号作为打手，副账号作为司机`（`CaptionLabel` + 深浅两套文字色）——两个账号在游戏里分工确实不同：副账号开房（选副本 / 创建队伍 / 邀请），主账号进队开打（加入队伍 / 开加成 / 自动战斗），对着 `Task_Thirty.py` 的状态机核过。

> **为什么不能双向灰化**：双向是「每个下拉都禁用对方当前选中项」。只有两个账号时，主框只剩自己、副框只剩自己，两边都被锁死——**主副互换这个最常见的操作反而做不了**。早期版本就是这么写的，用例只守住了「不会撞车」，没守住「能互换」，所以漏了。现在 `tests/test_thirty_dialog.py` 里有 `test_主账号下拉全部可选` 和 `test_两个账号能互换主副` 两条直接守住它。

`_syncing` 标志防递归（程序化 `setCurrentText` 会再次触发 `currentIndexChanged`）。`启动项` 只有一个账号时无处可让，主副相同、弹窗照常可保存（`save_thirty_settings` 对单账号已放行）。

**落盘在 `validate()` 里**：`MessageBoxBase.__onYesButtonClicked` 是 `if self.validate(): self.accept()`，所以写盘失败只需返回 `False`，弹窗自然不关闭，用户可以重试或去修文件。

**读写层单独成模块**（`ui/thirty_settings.py`，不依赖 Qt）：`MessageBoxBase` 没有 parent 会崩（`parent.width()` AttributeError），纯逻辑留在弹窗里就没法脱离 GUI 测试。

**YAML 保真（三个坑，都必须绕开 `Basic_Lib.read_config` / `Basic_Lib.write_config`）**：

| 现象 | 真正的原因 | 对策 |
| ---- | ---- | ---- |
| `"master"` 的引号没了 | `Basic_Lib.read_config` 不设 `preserve_quotes`，**读**的时候就丢了 | 自建 `YAML()`，`preserve_quotes=True` |
| 长启动命令被折成两行 | `Basic_Lib.write_config` 不设 `width`（默认 80） | 自建 `YAML()`，`width=4096` |
| `副本: [...]` 变成每项一行 | **整体替换列表对象**（与哪个 writer 无关） | 写回时**原地切片** `sec["副本"][:] = [...]` |

新建 `寮三十` 段时没有可复用的列表对象，要显式 flow：`CommentedSeq(values)` + `.fa.set_flow_style()`，否则会写成块状多行。

**容错**：配置缺失 / 损坏 / 长度不是 7 / 单项取值非法 / 账号名不在 `启动项` 里，一律回落默认值并让弹窗照常打开，同时把回落原因用小字列在弹窗里（不静默改用户配置）。**配置解析失败时拒绝写入**——写回等于把用户原内容抹掉。

**一个已知的既有瑕疵（本次不改）**：某天次数设 `0` 时 `Task_Liao_30` 返回 `0`，`run_shared_task` 会判为失败、打印「执行过程中出现错误 中断任务」且不写回完成时间。日志看起来像报错，但行为本身是「当天不刷」，属于既有语义问题，单独议。

### 5.9 结界养成配置弹窗（行内齿轮）

`jiejieyangcheng` 行的齿轮打开「结界养成设置」。与 §5.8 同构（同样的 `CONFIG_DIALOGS` 登记、同样的「落盘在 `validate()` 里」、同样的读写层与 Qt 分离），差别只在于**配置是按账号分组的**，以及四级下拉的单向互斥。

**只管两件事**，都写在 `config/Setting.yml` 的 `结界养成.<账号>` 下：

| 键 | 取值 | 现状默认 |
| ---- | ---- | ---- |
| `优先结界卡` | `太鼓` / `斗鱼`（只有两项，**没有「不放置」第三态**） | `太鼓`（即改动前「优先太鼓、耗尽再斗鱼」） |
| `寄养优先级` | `六星太鼓` / `六星斗鱼` / `五星太鼓` / `五星斗鱼` 的排列，恰好 4 项，越左越优先 | `[六星太鼓, 六星斗鱼, 五星太鼓, 五星斗鱼]`（改动前写死的顺序） |

> 「高星」在代码里一直就是**五星**（模板图 `pic/guild/五星太鼓.png` / `五星斗鱼.png`），所以枚举里直接写 `五星`，不引入「高星」这个词，避免配置值与模板文件名对不上。

**为什么账号分组而不是主/副两个键**：`结界突破` 段早就是 `<账号> -> {参数}` 的形状（`Task_JiejieFight.py` 读 `config["结界突破"][Account]["退出次数"]`），结界养成照抄同一形状最省事；而「哪个账号是主、哪个是副」已经从 `寮三十.主账号/副账号` 知道了，再存一份就是第二个事实源。弹窗只在**标题**上把角色读出来做装饰（`master（主）`），不新增配置键、不参与落盘。

**运行时怎么取**：`MainTask_Jiejieyangcheng` 把 `Account` 传进业务层，`Jiejieyangcheng(current_state, Hwnd, Account)` 在入口用 `Task_Lib.load_jiejie_settings(Account)` 读一次，把 `card_order` 与 `priority_cards` 往下传给 `Jiejieka` / `Yucheng`。**不能各子函数各读一遍**——`Jiejieka` 与 `Yucheng` 在状态机里各被调用两次，各读一遍会在用户中途改配置时前后不一致。

| 改动点 | 改动前 | 改动后 |
| ---- | ---- | ---- |
| `Jiejieka(Hwnd, card_order)` | 太鼓分支写死在前，失败再走斗鱼 | 按 `Task_Lib.jiejie_card_order(优先结界卡)` 的顺序循环，页签路径取自 `Task_Lib.JIEJIE_CARD_LIST_PICS` |
| `Yucheng(current_state, Hwnd, priority_cards)` | `card_handlers` 字典的字面顺序 | 按 `Task_Lib.jiejie_priority_cards(寄养优先级)` 遍历，命中即 `break` |
| `Jiyang(current_state, Hwnd, priority_cards)` | 按优先级逐个调 `Jiyang`，每次重扫全表 | 一趟扫完，按档位记最优，再按优先级裁决（§5.9.1） |

**子任务结果语义**：`app/Task_Jiejieyangcheng.py` 顶部定义 `Outcome`（`DONE` / `SKIP` / `FAILED`）与 `Result(outcome, detail="")`，6 个直接子任务 `Jiyangjiangli`、`Jiejiekajiangli`、`Tilishihe`、`Jinyanjiuhu`、`Jiejieka`、`Yucheng` 统一返回 `Result`，`Yucheng` 调用的 `Jiyang` 也返回 `Result`（只有 `DONE` / `FAILED`，11 个原 `return 0` 都带具体失败原因，没有 `SKIP`）；`TaskStopped` 与真实异常继续向上抛，`0 / 1` 只留在最外层 `Jiejieyangcheng` 交给 `run_accounts_task`。调用点只看 `outcome`：`Yucheng` 仅在 `Jiyang.outcome is Outcome.DONE` 时走成功收尾，否则把 `jiyang_result.detail` 拼成 `寄养失败：<原因>` 返回 `FAILED`（空 detail 用「未知原因」）；`Jinyanjiuhu` 仅 `DONE` 时再跑一次 `Yucheng`；`Jiejieka` 的 `DONE` / `SKIP` 都正常结束、`FAILED` 才异常退出；其余子任务的结果暂不阻塞。`Jiejieka` 开头会重新匹配 `结界卡运行中.png`，仍在运行返回 `SKIP`（不进卡页），所以第 1 步领过奖励后第 7 步仍会放卡，且运行中不再误判为异常退出；跨步的 `flag_Jiejieka` / `flag_yucheng` / `Finish` 已删除。

**入口与收尾**：`itface_guild`（L3）负责庭院→寮界面的完整入口：打开卷轴、点阴阳寮，然后最多 10 轮等 `结界.png`（有弹窗就点关闭），成功返回 1 时已确认看到结界入口，失败返回 0；调用方不再重复轮询。任务层 `庭院界面` 只看它的返回值切 `寮界面` / `异常退出`；`寮界面` 先 `Work_Salary`，再点结界并最多 10 轮等 `式神育成.png` 作为到达标志。`异常退出` 只调一次 `itface_host` 并返回 0（其自身 30 轮兜底已包含退出按钮和 Esc）；`结束` 也返回 `itface_host` 的结果（成功 1，否则 0）。

#### 5.9.1 寄养选卡：模板只做候选探测，收益数字定胜负

模板匹配无法区分「六星太鼓 67」与「六星太鼓 76」——那是**同一张卡面**，列表小图上完全一样；同理五星与四星太鼓在整图匹配上差异极小，靠阈值分不开。所以选卡改成**两层**：

```
模板匹配  →  这一行是哪个档位的结界卡？（召回，可以宽松）
点开读数  →  是多少？（精确，数字说了算）
```

**收益表**（6 小时寄养，含 1.4 倍加成，实测）：

| 类型 | 星级 | 每小时 | 显示值 |
| ---- | ---- | ------ | ------ |
| 太鼓 | 六星 | 9 勾 | 76 |
| 太鼓 | 六星 | 8 勾 | 67 |
| 太鼓 | 五星 | 8 勾 | 67 |
| 太鼓 | 五星 | 7 勾 | 59 |
| 斗鱼 | 六星 | 18 体 | 151 |
| 斗鱼 | 六星 | 16 体 | 134 |
| 斗鱼 | 六星 | 14 体 | 118 |
| 斗鱼 | 五星 | 16 体 | 134 |
| 斗鱼 | 五星 | 15 体 | 126 |
| 斗鱼 | 五星 | 14 体 | 118 |
| 斗鱼 | 五星 | 13 体 | 109 |
| 斗鱼 | 五星 | 12 体 | 101 |

由此得到**每档的上限与下限**，这是后面所有提前停止判据的依据：

| 档位 | 上限 | 下限 |
| ---- | ---- | ---- |
| 六星太鼓 | 76 | 67 |
| 五星太鼓 | 67 | 59 |
| 六星斗鱼 | 151 | 118 |
| 五星斗鱼 | 134 | 101 |

**跨类型不互比**：勾玉与体力单位不同，无法比大小。所以 `寄养优先级` 的顺序是**唯一裁决者**——「六星太鼓 67」胜过「六星斗鱼 151」，因为前者排在前面，不是因为 151 更大。

**扫描策略是一趟，不是四趟**：四张模板可以吃同一帧截图，扫四趟等于把同样的滚动与截图做四遍。一屏内四档一起找、按 y 从上到下依次点开、读数、按档位记最优。

**一行只能出一个类型：用 `match_models_rows` 而不是逐张模板各找各的**。四张结界卡模板共用同一个金色托盘与同一排橙色星点（太鼓是橙鼓、斗鱼是蓝鱼，但托盘与星点完全同款），尺寸又各不相同（`六星太鼓` 108×102、`六星斗鱼` 120×126、`五星太鼓` 112×114、`五星斗鱼` 110×124），滑窗位置天然不对齐。早先按「每张模板各自跑一遍 `match_models_in_image_all`」收集候选，涂黑只在同一张模板自己的循环里生效，于是同一行可能被两张模板各报一次 → 点两次、记两次账。真机上暴露的后果是：点开的是五星斗鱼（收益 101 = 12 体/时 × 8.4），日志却写「五星太鼓 收益 101」，而 101 又大于太鼓封顶 76，误触发「已达封顶，本档剩余行跳过」。

`Basic_Lib.match_models_rows(Img, Models, Threshold, max_matches=8)` 的做法是：每张模板只跑一次 `matchTemplate` 得到全图分数图 → 各取若干峰 → 按纵向中心聚成行 → **行内比分数取最像的那一张**，胜出者仍超过阈值则整行不算命中。实测三张真实截图 8 行，行内比分数 8/8 全对，真实类型分数 0.0095~0.0254、次优 0.0584~0.1144，**余量 6~12 倍**。

**四张模板必须一起送进裁决**，哪怕本档已封顶或被更高档压制：少送一张，行内竞争就不公平，剩下的模板可能把这张卡认成别的类型。该不该点这一行由 `Jiyang_at_cap` / `Jiyang_outranked` 判断，与类型识别分开。

**三种提前停止，前两条只作用于「本档」，第三条作用于整表**：

| 停止条件 | 判据 | 作用范围 |
| ---- | ---- | ---- |
| 本档封顶 | `Jiyang_at_cap`：读到**本档上限**（六星太鼓 76 / 五星太鼓 67 / 六星斗鱼 151 / 五星斗鱼 134） | 本档剩余行不再点 |
| 同类型更高档压住 | `Jiyang_outranked`：沿优先级往前找同类型档位，其数值 **≥ 本档上限** 就压住本档 | 本档剩余行不再点 |
| 首选档位封顶 | `Jiyang_top_capped`：`priority_cards[0]` 读到本档上限 | 整表收工，不再往下翻 |

**判据要用「当前这一档的上限」，不是「类型的上限」，也不是「有没有数字」**。封顶表 `Task_Lib.JIEJIE_YIELD_CAP` 的键是**档位**（`六星太鼓` / `五星斗鱼`），取值用 `Task_Lib.jiejie_yield_cap(priority_name)`。早先按类型记（太鼓 76 / 斗鱼 151），后果是：

- 五星斗鱼读到 134 也够不到斗鱼的 151 → 这一档的剩余行继续点，白点；
- `Jiyang_outranked` 只要更高档读到数字就压住，而六星斗鱼最低那档只有 118 → 可能存在的 134 五星斗鱼被整片跳过。

第二条的边界因此按类型不同：斗鱼要 **≥ 134** 才压得住五星（六星最低 118 < 五星上限 134）；太鼓六星最低 67 正好等于五星上限 67，相接即压住，所以「有六星太鼓就不点五星太鼓」天然成立。**跨类型不压制**——勾玉与体力单位不同，六星太鼓有货不代表六星斗鱼不用看。

**点开一行连点两次**：`Jiyang_click_row(Hwnd, row)` 连点 `JIEJIE_CLICK_TIMES = 2` 次、间隔 `JIEJIE_CLICK_WAIT = 0.5` 秒。滚轮翻页后游戏重绘整列列表，重绘那一瞬点下去会被吞掉，而**落空不会报错**：左侧列表没选中任何行、右侧详情面板还停在上一张卡上，于是 `Jiyang_read_panel` 读到的是上一张卡的收益。复核类型只能兜住「类型变了」，兜不住「压根没点中」——这行刷新后若仍是同一类型，复核也会判「一致」。第二次点击时重绘已经结束，一定点得中。

间隔取 0.5 秒而不是原设计的 1 秒：重绘基本在 0.3~0.5 秒内结束，0.5 秒够第二次点中，又不至于白等。

**扫描与回滚必须走同一个 `Jiyang_click_row`**：`Jiyang_scan_list` 与 `Jiyang_goto` 都会落空，而回滚落空的后果更重——`Jiyang_goto` 返回 `True` 之后紧接着就是点「进入结界」，把上一张卡的数字误认成目标行就等于**寄养错卡**。回滚里某个候选行复核类型不符时是 `continue` 继续试下一个候选（`match_models_in_image_all` 可能定位出多行），不直接返回 `False`，否则会白触发一次「刷新 + 重扫」。

**首选档位封顶就整表收工**：上面两条只作用于本档，但首选档位（`priority_cards[0]`）拿到本档上限时还要再往下翻就是纯浪费——它排在所有档位最前面，后面扫出什么都不可能比它更优先。`Jiyang_top_capped` 只对首选成立：第二、三、四位读到封顶不能收工，因为首选档位可能还在后面的屏里没出现。判断放在**处理完本屏候选之后**，与到底判定同一位置。

**同收益记住后发现的**：`Best` 的更新条件用 `>=` 而不是 `>`，所以同一档里两个 67 会记住后面那个。扫完要往回翻到目标行，后发现的离列表底部更近，回滚步数更少。

**滚动步长 `JIEJIE_SCROLL_STEP = 6`**（`scroll_wheel` 的单位是滚轮格，一屏约 4 行）。取 6 而不是 3：3 格时相邻两屏重叠太多，同一行会被反复匹配、重复点开，既慢又浪费；6 格能保证每行都完整经过一次视窗，重叠又比 5 格少。

**日志要能一眼看出「这张卡有没有希望」**：每读到一个数字，紧跟一句同类型目前最高（`Jiyang_type_best`，只比同类型——勾玉与体力单位不同，混在一起报会让人误以为 76 落后于 151）。扫到列表末尾后紧接着报一次最终选择（`Jiyang_pick` 的返回值），收益读不出时明确写「收益读不出」而不是 `None`。

**滚动之后不等重绘，改成点开后原地复核类型**：滚轮翻页会让游戏重绘整列列表，**同一行的结界卡有可能被刷新成另一种（太鼓 ↔ 斗鱼）**。截到重绘中间帧时，那一行会一半像太鼓一半像斗鱼，行内比分数也可能判错类型——这是「点开是斗鱼却记成太鼓」的另一个成因，光靠 `match_models_rows` 的行内裁决解决不了。

做法分两步。滚动这边只等滚轮生效：`Jiyang_after_scroll` 等 `JIEJIE_SCROLL_WAIT = 0.2` 秒就截图，**不等重绘做完**——重绘慢的时候干等太拖时间，整趟下来要白等好几秒。正确性交给 `Jiyang_row_type`：点开一行之后、读右侧数字之前，**在原来那一行的位置上再认一次卡面类型**（按 `row` 外扩 `JIEJIE_RECHECK_MARGIN = 12` 像素裁切，四张模板一起送进 `match_models_rows` 做行内裁决，再把裁切偏移加回去按纵向中心取离原行最近的那条，偏离超过一行高就当认不出）。复核结果与原类型不一致时，把这一屏重新识别一遍（`Jiyang_scan_list` 里的 `while True` + `Redo`），最多 `JIEJIE_RECHECK_TRIES = 2` 次；次数用完仍不一致就按复核结果记账（认不出就跳过这一行），不能无限卡在同一屏。

裁得窄有两个理由：一是快，二是不会把右侧详情面板里那张放大卡面也当成列表里的一行。回滚（`Jiyang_goto`）也走同一套：点开后先认类型，对不上就不必再读数字。

**曾经试过的两种「猜落定」都不可靠**：① 等 0.3 秒后连拍两帧比对左侧列表指纹，一致就算落定——指纹是 32×18 灰度缩略图 + 容差 3.0，重绘途中经常连续两帧「看起来一样」，于是提前收工、仍截到半张卡；② 滚完硬等 0.5 秒——准了但太慢。**用整体统计量判断局部内容是否换完，方向就错了**：一张卡占画面不足 1/20，缩略统计天生抹掉「整列换图」的细节。

**正常流程不刷新列表，只有复核失败要重扫时才刷新**：整个流程只进一次寄养列表，进来时列表本来就是从顶部开始的。扫完停在底部，回滚次数 = 扫描总次数 − 目标那一屏的次数（`Selected["back"]`），回滚后必须重新定位并**复核类型与数字**。复核失败说明列表在扫描期间被好友改动过（撤卡 / 新加卡），而列表此刻停在底部——直接重扫等于从半中间开始。所以 `Jiyang_refresh` 先点「跨区」→「好友」：既刷新内容，也把列表带回顶部，重扫才有意义；这两步任何一步失败就放弃本次寄养，不硬重扫。

**读不出时的兜底**：任何一个字认不出，`Device_Lib.jiejie_read_yield` 返回 `None`（不猜）。若某档全部读不出，不能当作「本档没有卡」而返回 0——要回退成该档第一个模板命中的行，与改动前的行为一致。

**数字识别不用 OCR 库**：连通域切字 + 归一化画布（28×32，按字高等比缩放居中）+ 带位移容忍的像素距离（±2 横移 / ±1 纵移）。实测四张不同分辨率截图（1910×1121 / 1784×932 / 1632×854 / 1618×900）全部读对，同一数字跨图距离 0.000~0.055、不同数字最近 0.131，阈值取 0.10。数字区不依赖固定坐标：取右半边 0.55W、下半部 0.45H 的粗区域自动定位。

**模板与路径**：10 张数字模板 `pic/guild/收益数字0.png` ~ `收益数字9.png`，从四张真实截图切字形后按数字求平均得到。`Basic_Lib.JIEJIE_DIGIT_PICS` 必须写成 10 个字面量而不是 f-string——`tools/check_pics.py` 会把 f-string 目录整体豁免死图检查，写死才能让这 10 张图被真正校验。

**到底判定沿用原样**：`寄养列表末尾.png` + `0.001` 阈值 + 100 次兜底全部保留。那张模板是一块低方差米色面板（175×162，灰度均值 193.75、标准差 15.75），命中的正是「没有卡的空白格子」，与有卡行的得分差一个数量级（0.03~0.10 vs 0.37~0.47）。**注意它必须放在处理完本屏候选之后**：列表不满一屏时首页就露出空白格，若先判到底，第一屏的卡会被直接跳过。

**滚动前保证鼠标落在列表上，但只在必要时才去找列表位置**：`scroll_wheel` 只 `SetForegroundWindow` 后调 `pyautogui.scroll`，**不移动鼠标**，滚轮事件是发给鼠标当前位置的。早先版本曾用「连续两屏画面相同」判断列表到底，真机上出现过「滚了但画面没变」——原因是某屏一张卡都没匹配上时没有调用 `move_to_range`，鼠标还停在「好友」页签上，滚轮落在页签上，列表纹丝不动。

现在的做法是：**本屏点过卡就不管**（点卡时 `move_to_range` 已经把鼠标落在列表的某一行上，直接滚就行，省掉一屏一次的多余匹配）；**本屏一张卡都没点**（没有行，或行全被 `at_cap` / `outranked` 跳过）才 `move_to_range` 到 `寄养列表.png` 的匹配框（三张真实截图实测落点在左栏 0.28~0.33W，可靠）。回滚时归位只需做一次——滚动不移动鼠标，第一下落在列表上，后面几轮就都还在列表上。

**不要再用「画面是否变化」判断列表到底**——它既不是正确语义，在滚轮落空时还会给出误导性结论。

**`Jiejieka` 里两个容易写错的细节**（都是本次顺手修的）：

1. **切家族失败必须 `continue` 而不是 `break`**：原代码在第一张卡的页签点不到时直接跳出循环，结果「太鼓没库存 → 连斗鱼都不试」。改成 `continue` 才真的实现「耗尽再斗鱼」。
2. **`星级降序` 只点一次**（`sorted_once` 标志），不能绑在「第一轮」上：真机确认过切家族**不会**重置排序，而重复点击是切换型按钮，第二次会把降序翻回升序，拿到的是低星卡。

**弹窗布局**：一个账号一张 `HeaderCardWidget`，卡片内三行——`优先放置结界卡` + 1 个下拉、一句小字说明、四个优先级下拉**横排一行**（标签「第一优先级」…「第四优先级」在下拉框正上方，每格一个 `QVBoxLayout`）。下拉统一**固定宽度** `COMBO_WIDTH = 132`、不随窗口拉伸；4×132 + 3×12 间距 = 564px，卡片左右各 24px 内边距，`widget.setMinimumWidth(680)` 刚好装下。账号只有两个时一屏看完。

**下拉与标签的高度必须钉死**（`setFixedSize` / `setFixedHeight`，不能只靠 `sizeHint`）：Qt 的布局在空间不够时会**突破 `minimumSizeHint` 继续压缩**。实测父窗口 560px 高时，四个下拉被压成 6px 的细条、标签被压成 6px——这就是「下拉框糊掉」的成因。钉死 `COMBO_HEIGHT = 32` / `LABEL_HEIGHT = 20` 之后，父窗口只有 420px 也保持原尺寸（`tests/test_jiejie_dialog.py` 有对应用例）。

代价是弹窗总高固定，所以纵向留白比 `MessageBoxBase` 的默认值收紧一档：`viewLayout` 上下 24 → 16、间距 12 → 8、卡片表头 48 → 40、卡片内容区上下 24 → 14、`buttonGroup` 81 → 69（按钮本身高度不变，只削多余的白）。横向留白保持 24，与库的观感一致。收紧后 `sizeHint` 从 671 降到 569，600px 出头的窗口也能一屏放下两个账号。

> `_AccountCard` 用**组合**而非继承 `HeaderCardWidget`：那个类的 `__init__` 挂了 `@__init__.register` 重载分发，子类一改构造签名，`super().__init__(title, parent)` 就会被分派回子类自己的 `__init__(parent)`，直接 `TypeError: missing required positional arguments`。

**四级下拉的互斥是单向的**：第 N 级的可选项 = 枚举池去掉「第 1..N-1 级当前值」。

- 第 1 级 4 项全开、第 2 级 3 项、第 3 级 2 项、第 4 级**天然只剩 1 项**（语义就是「剩下的那个」）；
- 撞车（前级抢了后级的值，或后级主动选了前级的值）时走**同一个** `Task_Lib.normalize_jiejie_priority()`：先出现者保留，较后者让位给池中此刻唯一空闲的值。界面联动与落盘校验共用这一个函数，所以「界面能摆出来的」必然「运行时能接受」；
- 与 §5.8 的双向灰化**刻意不同**：那边只有 2 个选项，双向会各自只剩自己、把两个下拉锁死；这里单向，第 N 级永远还剩自己的值 + 后面各级的值，改得动；
- 每张卡片各自持有一份 `_syncing`（`setCurrentText` 会再次触发 `currentIndexChanged`），两个账号互不联动。

**容错**：段缺失 / 账号缺失 / 长度不是 4 / 取值非法 / 有重复项 → 一律回落默认值（= 改动前行为），弹窗照常打开并在底部列出回落原因；配置解析失败时**拒绝写入**。落盘只覆盖 `结界养成` 段，`启动项` / `结界突破` / `寮三十` 与注释逐字不变（YAML 保真的三个坑见 §5.8，对策完全相同）。

首次新建该段时还会补两处手写风格：段前留一个空行（`data.yaml_set_comment_before_after_key(SECTION, before="")`，**只在新建时**做——段已存在时再加一次会累积成两个空行）、账号名写成带引号的 `"master"`（`DoubleQuotedScalarString`，与 `启动项` 一致，加引号不影响读取）。

#### 5.9.2 育成/寄养素材列表选奉为达摩：脸模板找候选，角标与星级定合格

素材列表里每张奉为达摩的等级数字、右上花、经验条都不一样，整卡模板不稳；旧做法是整卡 `奉为达摩.png` 找最像的一张，**不看星级、也不管有没有「育」/「满」角标**（会点到已经在育成池里的卡，或者 4/5 星卡）。现在拆成两层：

1. `screenshot_window` 只取窗口**下部**（`DAMO_LIST_TOP = 0.66` 以下）——育成界面顶上的育成池 6 张卡也是奉为达摩、且没有「育」标，全窗口搜会点到池子里的卡。
2. 用只裁了脸部的 `pic/guild/奉为达摩_脸.png`（160×145，原 208×216 的 `[60:205, 25:185]`）跑 `match_models_in_image_all`（`DAMO_FACE_THRESHOLD = 0.15`，最多 16 个候选）——一帧拿到所有候选卡；结果按 (y, x) 排序，保证「从左往右第一张」。
3. `judge_damo_card(img, box)` 对每张候选取三个相对 ROI：
   - 满：左上角 `(0..62, 0..100)` 的金色像素 `(R>180)&(G>130)&(B<110)`，普通 0~2、满 104+ → `DAMO_GOLD_MIN = 50`；
   - 育：右中 `(70..190, 100..208)` 的青色像素 `min(G,B)-R>70`，普通 0、育 3840~3920 → `DAMO_CYAN_MIN = 500`；
   - 星级：卡底 6 个勾玉槽（x 从 36 起每槽 22 宽，y 242..268），槽内 `(B>120)&(B-R>40)` 占比 > `DAMO_STAR_MIN = 0.15` 算亮。
   `ok = stars in (2, 3) and gold <= 50 and cyan <= 500`（2 星和 3 星都收；1 星、4 星以上不收）。
4. `pick_damo_candidate(hwnd)` 返回第一张合格卡的**脸框**与判定 dict；`Yucheng` 的「育成界面」与 `Jiyang` 的「寄养结界」都用它替代原来的 `奉为达摩.png` 匹配，命中后照旧 `move_to_range` + `click(..., 1)`，没命中照旧滚轮 -3 翻页。
5. 奉为达摩翻 10 轮仍无合格卡 → `pick_ncard_fallback(hwnd)` 走 N 卡兜底：此时左下角筛选按钮显示「素材」（不是下拉里的 `素材.png`），先点它的模板 `pic/guild/素材按钮.png` 打开下拉 → 点 N 图标 `pic/guild/N卡.png`（`NCARD_ICON_THRESHOLD = 0.15`，实测 0.103）→ 在窗口下部用「最左两颗亮勾玉」模板 `pic/guild/N卡星级条.png`（62×24，只含勾玉那一排，不能裁到下一排卡片的星；`NCARD_BAR_THRESHOLD = 0.18`，最多 32 个候选）找锚点。N 卡脸各不相同不能当脸模板；卡叠着排只露前 4 槽，槽距 22。
   - `judge_ncard(img, box)` 按锚点相对坐标取 ROI：槽 1、2 亮、槽 3 暗，且**前一个槽是暗的**（`NCARD_STAR_MIN = 0.15`，实测亮槽 0.39~0.46）→ 正好 2 星。前槽这条不能省：6 星卡最后两个亮槽 + 后面一格暗槽也凑得出「亮亮暗」，真机截图里偏移锚点（1501,280）就骗过了前 3 槽判据。「育」右侧中部青色像素 `NCARD_CYAN_MIN = 500`（实测 4500+，普通 0~137）；「满」左上角金色像素 `NCARD_GOLD_MIN = 60`，ROI 为 `(−239..−205) × (−20..29)`（真机 N 卡列表实测：普通 20~23，满卡 272~279；ROI 不能放大，否则扫到卡框金光，普通 2 星卡也到 146 被误杀）。`ok = 2 星 and gold <= 60 and cyan <= 500`。
   - `pick_ncard_candidate(hwnd)` 取最左合格锚点框；`pick_ncard_fallback` 翻 10 轮（滚轮 -3）仍没有 → 原失败路径（育成与寄养都返回 `Result(Outcome.FAILED, "奉为达摩查找超时")`）；命中 → 与达摩同一条 `move_to_range` + `click(..., 1)`，寄养照旧 确定 → Esc×2 → 状态回到结界界面，由同一个 30 轮循环继续。
   - N 卡保护：`Yucheng` 第一次空位里奉为达摩 10 轮没合格就置 `Ncard_Mode`，之后**每次**检测到空位都直接找 N 卡，不再回头找奉为达摩。`Ncard_List` 记录筛选是否已切到 N 卡——切过之后左下角按钮显示「N」，`素材按钮.png` 找不到，所以只有第一次走 `pick_ncard_fallback`（点素材按钮 → 点 N 图标），后续空位直接 `scan_ncard_list(hwnd)` 扫当前 N 卡列表；它内部同样翻 10 轮（滚轮 -3）。所有素材列表翻页锚点统一用 `pic/guild/翻页锚点.png`（62×24，只保留列表底部六边形的上半部分——整块模板时随机落点到下半会失去翻页效果，`TM_SQDIFF_NORMED < 0.05`，实测列表态 0.004~0.017）。
   - N 卡保护跨任务透传：`Jiyang(current_state, Hwnd, priority_cards, Ncard_Mode=False)` 新增第 4 个参数，`Ncard_Mode=True` 时入口打一条 `log_info("N卡保护已开启 跳过奉为达摩直接找N卡")`（每次 Jiyang 调用只在入口打一次），`Yucheng` 调用时把自己的 `Ncard_Mode` 传进去。寄养结界里 `if Ncard_Mode:` 不再先点 `全部.png` 再点 `素材.png` 进素材列表，而是直接点筛选按钮 `全部.png`（全部态）打开下拉 → 点 `N卡.png` → 等 0.5 秒 → `scan_ncard_list`；筛选按钮没找到打 `未检测到筛选按钮 跳转异常退出界面` 并返回 `Result(Outcome.FAILED, "未检测到筛选按钮")`、N 卡图标没找到打 `未检测到N卡图标 跳转异常退出界面` 并返回 `Result(Outcome.FAILED, "未检测到N卡图标")`（不误报奉为达摩超时）；N 卡列表翻 10 轮没合格卡返回 `Result(Outcome.FAILED, "N卡列表查找超时")`。未开保护时保持原有「全部 → 素材 → 奉为达摩 10 轮 → 没找到再 `pick_ncard_fallback`」兜底。`Yucheng` 的「育成界面」对 `放入式神.png`、寄养结界对 `有寄养位.png` 都只用 `find_match_in_window` 检测、不点击也不等 1 秒，命中打 `log_info(…, score=…)`；前者没命中记「育成池已经放满」后转寄养任务，后者没命中按「结界已被占用」Esc 退出并把状态切回结界界面，继续同一个 30 轮循环；放置成功后也切回结界界面继续同一循环，`Ncard_Mode` 保留在本次调用的局部变量里，不再靠递归透传。整个寄养阶段共用入口的 `for step in range(30)`，回结界界面不重置轮次。

「寄」标卡（寄养中整卡变暗，右下角橙色「寄」）没单独做角标判断：它的脸模板分 0.242 过不了 0.15，自然落选。真机三张截图的判定结果见 `tests/test_jiejie_damo_pick.py` 的合成用例与 `.dsh-scratch/20261226-jiejie-l3-refine/` 下的原型标注图；N 卡锚点/槽占比/育标像素的量测脚本是 `.dsh-scratch/20261226-jiejie-l3-refine/session-logs/n_list_twolit_probe.py`、`n_list_roi_verify.py`。

## 6. 配置体系

### 6.0 目录划分：config/ 与 state/

按「谁写」把文件分成两个目录，路径常量集中在 `paths.py`（唯一事实源，其它模块不要自己拼字符串）：

| 目录 | 文件 | 谁写 | 用户是否手改 |
|---|---|---|---|
| `config/` | `Setting.yml` | 用户 | ✅ 会手改 |
| `state/` | `Last_times.yml` | 程序 | ❌ 只读或删掉重来 |
| `state/` | `Gui_state.yml` | 程序（GUI 开关） | ❌ |
| `state/` | `gui.json` | 程序（界面偏好） | ❌ |
| 项目根 | `runtime.py` | 程序（运行期开关模块） | 可手写，也可由打包脚本生成 |

**为什么要分开**：混在一起时，用户手改 `Setting.yml` 容易顺手改坏 `Last_times.yml`
（那里是冷却历史，改坏就要重跑一天）；备份/同步 `config/` 时也会把「机器状态」当成配置带走。

**旧布局迁移**：PR7 之前上述三个状态文件都在 `config/` 下。`paths.ensure_state_dir()`
会在首次读取时把它们搬到 `state/`（规则：目标不存在且源存在才搬，两边都有时不覆盖）。
触发点覆盖所有读取入口：`Task_Lib.check_lasttime`、`app.main.read_completions` /
`read_task_switches` / `set_task_switch`、`ui/prefs.load_prefs` / `save_prefs`。

删除 `state/` 目录即恢复初始状态（所有任务视为从未完成、开关全部开启、界面偏好回默认）。

### 6.1 `config/Setting.yml`（静态配置，用户手改）

| 键 | 含义 |
| ---- | ---- |
| `启动项.<账号>.启动命令` | MuMu 启动命令；账号名为窗口标题关键字；`启动项` 的 key 是单账号任务遍历的账号清单，也是双账号任务主副账号的登记候选池（主副账号必须在其中） |
| `结界突破.<账号>.退出次数` / `开打勋章` | 结界突破策略参数 |
| `结界养成.<账号>.优先结界卡` | 结界卡放置顺序：`太鼓` / `斗鱼`（哪个先耗尽再试另一个） |
| `结界养成.<账号>.寄养优先级` | 结界寄养的 4 张卡顺序，越左越优先；取值见 §5.9 |
| `寮三十.主账号` / `副账号` | 寮三十与真蛇共用的主副账号（`0` 主、`1` 副），取值必须是 `启动项` 里存在且互不相同的账号；无效时寮三十与真蛇均跳过 |
| `寮三十.副本` / `次数` | 按星期（一～日）配置的副本类型与次数，各 7 项 |
| `模拟器.MuMuManager`（可选） | 显式指定 `MuMuManager.exe`；不写则从启动命令推导（见 §5.6） |

寮三十这四项**已可在界面里改**：点左侧「寮三十 / 真蛇」行的齿轮，弹窗里选完保存即可（详见 §5.8），不必再手改本文件。手改也仍然有效，两种方式写的是同一份配置。

结界养成的两项同理：点「结界养成」行的齿轮，按账号各配一份（详见 §5.9）。**缺段或取值非法时一律回落默认值**，默认值就是本次改动前的写死行为，所以老配置不写这一段也能正常跑。

寮三十副本类型只支持 `魂虚`（虚无）、`魂王`（神罚）、`魂海`（永生之海）、`日蚀`（日轮之陨）四种；次数只支持 `0`（当日跳过）/ `1` / `30` / `50`。填其它值会让「小纸人计数」那一步静默跳过、流程失效。

### 6.2 `state/Last_times.yml`（运行期状态）

账号来源：单账号任务取 `Setting.yml.启动项` 的 key（保持配置顺序）；寮三十与真蛇只取 `Setting.yml.寮三十.主账号/副账号`。`Last_times.yml` 只存各账号的时间，不决定有哪些账号；`启动项` 中未配置为主副的账号即使有真蛇历史也不参与。GUI 的今日状态与上次运行时间只统计当前启动项账号，孤立账号的历史节点保留但不参与判定。

结构：`<账号> -> <任务名> -> ISO 时间字符串`。

**旧格式迁移**：若账号节点是单个时间字符串（如 `master: '2026-10-19 08:30:00'`），`check_lasttime` 会按本次任务键包装成 `{任务名: 旧时间}` 并立即写回，沿用原有 ruamel 配置保留引号与缩进；旧时间有效时照常返回，之后 `write_task_time` 可正常写回。

常见任务键与冷却策略：

| 任务键 | 冷却/门禁 |
| ---- | ---- |
| 邮件领取 | ≥ 1 小时 |
| 每日一签 / 福袋纸人 / 纸人奖励 | 按业务逻辑领取，部分不写时间 |
| 免费礼包 / 地域鬼王 / 逢魔之时 / 狩猎战 | 当日未完成才执行（`date` 比较） |
| 送友情点 | 业务内判断 |
| 结界养成 | ≥ 6 小时 |
| 结界突破 | ≥ 1 小时，且在 7:00–23:00 |
| 寮三十 | `寮三十` 配置的主副账号均已完成当日则跳过；限 9:00–23:00 |
| 真蛇 | 与寮三十共用同一对配置主副账号；按 ISO 年+周（`isocalendar()[:2]`，复用 `ready_weekly`），非周末执行 |

`check_lasttime` 在键缺失时初始化为 `2000-01-01 00:00:00`；`write_task_time` / `write_task_time_pair` 写回时会自动建立缺失的账号与任务节点（包括 `ready=None` 硬跑、不经过 `check_lasttime` 的场景）。

**损坏保护**：`check_lasttime`、`write_task_time`、`write_task_time_pair` 共用同一加载入口；YAML 语法损坏或根节点不是映射时，重置前先备份成 `Last_times.yml.corrupt-<时间戳>.bak`（与文件同目录），日志用 1 级 `WAIT` 说明备份位置，避免冷却历史被静默清空。空文件与文件缺失不视为损坏，不生成备份；正常写回保留引号、缩进与注释。

### 6.3 `state/Gui_state.yml`（任务开关）

结构：`任务开关 -> <注册表 key> -> true/false`，由 GUI 行内开关写入，决定该任务是否参与「完整运行」。

```yaml
任务开关:
  signin: true
  jiejieyangcheng: true
  digui: true
  thirty: true
  jiejiefight: true
  shouliezhan: true
  fengmo: true
```

约定：

- 文件不存在、或某个 key 缺失时**默认开启**（不破坏老用户配置）；
- 只有用户拨动开关才写盘；读取开关不会创建文件；
- 与 `Setting.yml`（任务参数）分离，避免 GUI 偏好混进用户手写配置；
- 单击行内 ▶ 不受该开关影响，只有「完整运行」会跳过关闭的任务。

### 6.4 `state/gui.json`（界面偏好）

由 `ui/prefs.py` 自管（普通 JSON，非 qconfig 配置文件），保存界面偏好：

```json
{
  "theme": "light",
  "log_auto_scroll": true,
  "log_font_size": 12,
  "after_run_close_emulator": false,
  "after_run_sleep": false,
  "after_run_power": "sleep"
}
```

| 键 | 含义 | 由哪个弹窗写 |
| ---- | ---- | ---- |
| `theme` | `light` / `dark` / `auto`（跟随系统） | `SettingsDialog`（日志区齿轮） |
| `log_auto_scroll` | 新日志是否自动滚动到底部 | `SettingsDialog`（日志区齿轮） |
| `log_font_size` | 日志字号，取值 11 / 12 / 13 / 14 | `SettingsDialog`（日志区齿轮） |
| `after_run_close_emulator` | 完整运行结束后关闭受控模拟器窗口（详见 §5.7） | `AfterRunDialog`（按钮区齿轮） |
| `after_run_sleep` | 完整运行结束后**是否启用**电源动作 | `AfterRunDialog`（按钮区齿轮） |
| `after_run_power` | 启用时执行哪个：`logoff` / `sleep` / `shutdown` | `AfterRunDialog`（按钮区齿轮） |

约定：

- 文件缺失或字段非法时回落默认值（浅色、自动滚动、12 pt、两个完成动作都关闭、电源动作为睡眠），不阻塞启动；
- 布尔类偏好（`log_auto_scroll` / `after_run_close_emulator` / `after_run_sleep`）统一按 `BOOL_PREF_KEYS` 校验：**只认真正的布尔值**，字符串 `"false"`、数字 `0`/`1`、`null` 一律回落默认。手改 `gui.json` 写出字符串是常见错误，不做类型校验会被当成真值而误触发睡眠；
- `after_run_power` 按 `VALID_POWER_ACTIONS` 校验，非法值回落 `"sleep"`。**注意它没有 `"none"`**：「不执行」由 `after_run_sleep` 开关表达，两个键职责不重叠；
- 三个完成动作键**由 `AfterRunDialog` 写**，`SettingsDialog` 完全不碰；反过来 `AfterRunDialog` 也不碰主题与日志偏好；
- `qconfig` 只负责运行时主题状态，不再托管配置文件，避免被覆写；
- 主题切换后日志区按新主题重新着色、自绘状态图标同步重绘，Fluent 控件由库自动换肤；
- 设置弹窗按差量保存：全未改不写盘、不刷新、不提示；只有主题变化才重新应用并提示「主题已切换」，仅其它项变化提示「设置已保存」；写盘失败不应用任何改动；
- 主题运行态应用 `theme_manager.apply_saved_theme()` 不写盘；顶栏快捷切换写盘失败不切换并提示「保存失败」；自动滚动开关写盘失败回滚控件与内存态并提示「保存失败」；
- 与 `Setting.yml`（任务参数）、`Gui_state.yml`（任务开关）互不干扰。

### 6.5 项目级 `runtime.py`（运行期开关模块）

- 用途：运行期开关，目前只有 `runtime.stop_thread`（中断请求的兼容通道）。
- 状态：**被 `.gitignore` 忽略，不在版本库中**；属于运行时必需的本地模块。
- 引用方：`ui/window.py`（GUI 中断入口置位）与 `libs/Basic_Lib.py`（`stop_requested()` 消费）；`GUI.py` 本身不直接导入。
- 最小内容：`stop_thread = False`。
- 中断语义：`stop_thread = True` 会被 `Basic_Lib.stop_requested()` 消费，与 `Basic_Lib.request_stop()` 等价；GUI 的「中断运行」与「运行中关闭窗口」两条路径都会置位。
- 生成方式：可手写，也可执行 `python build_exe.py` 时由脚本自动生成（已存在则不改动）。

> **为什么叫 runtime 而不是 config**：PR7 之前这个模块叫 `runtime.py`，与 `config/` 目录同名。
> `import config` 能工作，依赖的是「`config/` 里没有 `__init__.py`」这个隐含前提；
> 一旦有人往里加 `__init__.py`，导入就会变成包导入、`stop_thread` 静默失效，
> 表现为「中断按钮点了没反应且不报错」。改名后两者彻底解耦。
> 旧的 `runtime.py` 若仍存在，打包脚本会输出提示改名（不自动改用户文件）。

## 7. 关键模块与算法

### 7.1 模板匹配流水线

1. `win32gui.GetWindowRect` 取窗口矩形；
2. `pyautogui.screenshot(region=...)` 截取窗口；
3. `cv2.cvtColor` 转 BGR；
4. `cv2.matchTemplate(..., TM_SQDIFF_NORMED)`；
5. `minMaxLoc` 得最小值与位置，结合模板尺寸得到 `Left_up/Right_down`；
6. 阈值判定后返回区间与得分字符串。

中文路径通过 `read_image`（`np.frombuffer` + `cv2.imdecode`）读取。

`write_image` 同样走 `cv2.imencode` + `tofile` 支持中文路径，并按文件后缀选择编码器：`.png` 走无损 PNG（不传 JPEG `quality`），`.jpg` / `.jpeg` 走 JPEG（`quality` 只对 JPEG 生效），其他后缀或无后缀不写盘并返回 `False`。调试截图由 `_shot_name` 固定命名为 `.jpg`，仍走原 JPEG 路径。

`match_model` 在裁剪出搜索区域后先检查区域是否装得下模板：区域宽或高小于模板（包括搜索框在图外、搜索框坐标为负越出左上边界、起止写反而裁成空区域）时不调用 `cv2.matchTemplate`，而是按调试规则留一张无框 miss 截图并返回 `(None, 1.0)`。这里的 `1.0` 是“无有效区域、必然不命中”的占位分数，不是实际匹配得分；模板刚好与区域等大仍正常匹配，模板文件缺失仍报错。

#### 7.1.1 一帧多用（`screenshot_window` / `match_models_in_image`）

上面那条流水线是「识别一次就截一次图」。当同一个画面上要找多个东西时（寄养列表要先定位列表、再找卡、再找按钮），重复截图就成了大头——模板匹配本身只要几十毫秒，`pyautogui.screenshot` 才是瓶颈。

三个原语把这件事拆开：

| 函数 | 作用 |
| ---- | ---- |
| `screenshot_window(Hwnd)` | 只截窗口，返回 cv2 BGR 图像，不匹配、不点击 |
| `match_models_in_image(Img, models, Threshold, return_best=False)` | 在一张**已截好**的图上依次试多个模板，返回 `[(名字, [左上, 右下], 得分), ...]`，只含命中项、按得分升序；`return_best=True` 时返回 `(命中项列表, Best)`，`Best` 为未命中时最像的 `(得分, 名字, [左上, 右下])`，无可用模板时为 `None` |
| `_read_template_cached(path)` | 模板解码缓存，键带 `mtime_ns` + 文件大小，换图立刻失效 |

`match_models_in_image` 的阈值语义与 `match_model` 完全一致（`TM_SQDIFF_NORMED`，得分越小越像，`> Threshold` 判失败），所以两者可以互换；`tests/test_lib_match_multi.py` 有一条用例专门断言「拆开后的结果与原函数逐字段相同」。模板比待匹配图还大时直接跳过（否则 `cv2.matchTemplate` 会抛错），文件缺失则照旧抛 `ValueError` / `FileNotFoundError`。

`return_best=True` 用于「没认出来时还要知道差多少」的调用方（如 `itface_host` 主界面未命中日志）：即使 `Results` 为空，`Best` 仍保留最低分的候选；默认仍只返回命中项列表。

同一帧上找**同一种**卡的多行用 `match_models_in_image_all(Img, Model_path, Threshold, max_matches)`：蒙版法重复匹配，返回 `[[左上, 右下], ...]` 按 y 排序。

找**多种**卡（四张结界卡）时用 `match_models_rows(Img, Models, Threshold, max_matches)`，它多了「行内竞争」这一步，理由见 §5.9.1：每张模板各自独立搜索时，涂黑只在同一张模板自己的循环里生效，同一行会被两张模板各报一次，于是重复点击、收益记到错误的类型名下。`match_models_rows` 先把所有命中按纵向聚成行，再在行内比分数取最像的那一张。**选型口诀**：同一种卡找多行 → `_all`；多种卡一起找 → `_rows`。

#### 7.1.2 画面指纹（`image_fingerprint` / `fingerprint_diff` / `fingerprint_same`）

`image_fingerprint` 把画面缩到 32×18 的灰度小图；`fingerprint_diff` 给两张指纹的平均灰度差，`fingerprint_same` 用容差（默认 3.0）判「是不是同一画面」。缩小的作用是把压缩噪声与动画抖动平均掉：同一画面带噪声的差值约 1~2，真滚动则远超 10，中间有很宽的判别带。

**不要直接比指纹字节串**——同一画面带一点噪声时字节未必全等（早先版本量化后比字节，就栽在这里）。

用途是判断「画面是否稳定」（例如点开右侧面板后等它停止变化），**不要拿它当「列表是否到底」的判据**：列表到底的正确语义是「某一行有头像但没有结界卡图」，而画面不变只是「滚不动了」的间接现象，两者不等价。到底判定仍用 `寄养列表末尾.png`。

而且「滚不动」本身也不可靠：`pyautogui.scroll` 是把滚轮事件发给**鼠标当前位置**的。鼠标若停在页签、详情面板或窗口外，列表根本不会动，两帧当然一样。实测（三张真实截图，容差 3.0）左栏滚 6px 时整窗指纹差只有 1.7~2.1，本来就分不开小幅滚动。**任何「用画面是否变化来判断流程是否走完」的写法都要先确认滚轮真的作用在目标控件上**——寄养列表的做法是每轮滚动前先 `move_to_range` 到 `寄养列表.png` 的匹配框。

**同理也不要用它判断「重绘是否落定」**：寄养列表滚完要等游戏重绘，早先版本用「两帧指纹一致」当落定判据，实测在重绘途中经常连续两帧「看起来一样」，于是提前收工、仍截到半张卡。缩略指纹会抹掉整列卡片换图的细节（一张卡占画面不足 1/20），这类「局部内容变了但整体统计没变」的场景它天生分不出来。现在的做法是滚完只等 `JIEJIE_SCROLL_WAIT = 0.2` 秒让滚轮生效，重绘有没有做完交给「点开后原地复核类型」（`Jiyang_row_type`）兜。目前这三个原语只在测试里用，任务代码不再依赖。

### 7.2 界面状态机

典型模式：

```python
current_state = "庭院界面"
for step in range(30):
    match current_state:
        case "庭院界面":
            ...
            current_state = "寮界面"
        case "异常退出":
            itface_host(Hwnd)
            return 0
```

`itface_host` 是全局兜底：每轮只截一帧（`screenshot_window`），先判主界面，再在同一帧上按「一键返回庭院→拒绝协作→关闭→退出标志1→退出标志2」的顺序匹配候选（`match_models_in_image`，各用各的阈值，`关闭` 为 `0.01 + 0.01 * round`）。主界面未命中时用 `return_best=True` 取最像候选的分数，记录 1 级 `INFO` 日志「未检测到庭院界面」并带分数（没有可匹配模板时只写固定文案）。命中多个候选时按优先级只点第一个未在 `tried` 的候选；点击后进入下一轮重截，不重复点本尝试周期已试过的候选。没有可点候选才 `press_esc`（其内部 `itface_quit` 仍负责退出确认框检测和取消退出），Esc 后清空 `tried`、`round` 继续递增；最多 30 轮，成功返回 1，轮次耗尽返回 0。

等待循环必须写清耗尽出口：轮询匹配的 `for` 若用 `break` 表示成功，应在 `for ... else` 中记录日志并转 `异常退出` 或返回 0，不能把走满次数当作成功继续；外层状态机 `for step in range(30)` 耗尽后也要记录日志、清理回庭院（`itface_host`）并返回 0。子函数返回 0 交由调用方状态机统一收尾，不在子函数内直接 `itface_host`，以免调用方继续在错误界面上操作。点击型等待同样要有次数上限，并在点满后只读确认一次是否已经成功。

### 7.3 双账号协作（寮三十 / 真蛇）

- 主副账号只取 `Setting.yml.寮三十.主账号/副账号`，由 `resolve_shared_accounts` 校验后按配置顺序使用；缺段、空值、重复或未登记则提示并跳过，不读取 `Last_times.yml` 的 key 来凑账号；
- 寮三十（`MainTask_Thirty`）与真蛇（`MainTask_Real_Snake`）共用 `Task_Thirty._shared_pair` 这一份 `pair` 回调；真蛇按配置主副顺序取窗口并交替执行，不依赖历史文件里的账号顺序或数量；
- `team_preset` 切换对应副本编队；
- 两窗口交替进入组队/挑战流程；
- 真蛇额外处理「御魂装配」等前置状态，成功后写周时间；周判定复用 `Task_Lib.ready_weekly`（ISO 年+周，跨年同周号不会误判为已完成）。

### 7.4 日志协议

所有运行日志统一走 `libs/Log_Lib.py`，**禁止 `print()` / `logging.*`**（运行时目录有 AST 测试扫零）；`RunSession` 用 `Tee` 将 stdout 双写到控制台、`run.log` 和 GUI。

**行格式（总宽 85 显示列）**

- 时间戳为 `MMDD-HH:MM:SS.hh`（16 列，百分秒），随后 1 个空格、4 字母 TAG、1 个空格、5 列分数槽（`0.012` 这类三位小数或 `-----`）。
- **0 级**：顶格，无 task/account 槽，必须显式传 `level=0`；正文格 57 列，超长按显示宽度折行，续行缩进 28 空格后接零宽标记 `CONTINUATION_MARKER`；**每一行行尾用 `-` 补满 85 列**。正文以 `-` 结尾时，`format_lines` 在正文与补位之间插入零宽标记 `LEVEL0_PADDING_MARKER`，解析端据此只去掉补位。
- **1 级**：`log()` 默认级别。必须带 task 与 account：4 空格缩进、8 列 task 槽、2 列 account 槽，前缀共 44 列；正文硬上限 41 列（建议 ≤ 40），超长折行后续行缩进 44 空格后接 `CONTINUATION_MARKER`，行尾不补 `-`。
- task 槽放任务名（最多 8 显示列，不足用全角空格补齐）；account 槽放两位简称（`master→主`、`slaves→副`，其余按显示列截取）。业务内切账号用 `log_context(account=...)`；`ACCT` 行的文案仍写全名，如「切换到 master 账号」。
- 上下文由 `log_context(task=..., account=...)` 通过 `contextvars` 设置，退出（含异常）自动恢复；1 级日志缺少 task 或 account 会抛 `LogContextError`，不静默降级（公共库兜底分支显式传 `fallback_level0=True` 时降为 0 级）。`run_accounts_task` 负责 task 与每账号 account，`run_shared_task` 设 task 并让 `work(Pair)` 默认带主账号 account。
- 标签固定为四位大写，不再使用 `TAG-` 写法：

| TAG | 含义 |
| ---- | ---- |
| `MAIN` | 完整流程 / 单任务运行起止；被中断时结束行改为「被中断」 |
| `TASK` | 任务开始/结束、任务级提示 |
| `STEP` | 状态机跳转与界面步骤 |
| `INFO` | 识别结果与业务信息（可带匹配得分） |
| `WAIT` | 等待 |
| `SKIP` | 冷却未到或时间窗外跳过 |
| `TIME` | 上次/本次任务时间 |
| `MOVE` | 滚轮、移动、点击等操作 |
| `QUIT` | 退出/中断收尾 |
| `SHOT` | 调试截图：收尾汇总（分别记录汇总与图文对照路径）及写盘失败告警（见 §8.1） |
| `EROR` | 错误与异常（包括 GUI 未捕获异常） |
| `ACCT` | 双账号协作时切换当前账号 |

GUI 崩溃日志：`logs/app_crash.log` 由 `GUI.py` 的 `sys.excepthook` 通过 `Log_Lib.append_crash_log` 手动追加；运行时日志同样通过 `log_eror` 输出，不再使用 `logging`。`RunSession` 之外的界面侧异常（启动、空闲、线程收尾）走 `log_eror_persist`，保证不进当次 `run.log` 时仍落 `app_crash.log`。

右侧日志面板按**行首固定 TAG 字段**着色：`EROR` → 红，`SKIP` → 橙，`TASK` / `MAIN` → 蓝，其余使用正文色；续行继承上一条主行颜色，不再按整行关键字或旧 `TAG-` 子串着色。深浅色各有一套取值，切换主题后会重新着色已有日志；运行期间面板下方显示不确定进度条，结束后用 `InfoBar` 提示本次结果。

日志区顶部工具条提供「清空日志」按钮与「自动滚动」开关（关闭后新日志不再强制滚到底部）；日志字号可在设置弹窗中调整为 11～14 pt，偏好保存在 `state/gui.json`。自动滚动开关写盘失败会回滚到原状态并提示「保存失败」。

完整运行与单任务运行起止用 0 级 `MAIN` 日志，单任务行带任务标题；被「中断运行」中断时，先记录 0 级 `QUIT`，再记录 0 级 `MAIN` 中断结束行。

## 8. 输出与运行产物

```
<workspace>/
├── logs/<YYYY-MM>/<YYYY-MM-DD>/run_<时间>_<kind>_<name>/
│   ├── run.log                    本次运行日志（GUI 控制台仍同步显示）
│   ├── run.json                   结果、检查项、错误、图片数等机器可读数据
│   ├── index.tsv                  12 列图片索引（序号/时间/结果/来源/模板/得分/阈值/尺寸/裁剪偏移/文件/类别/标签）
│   ├── index.md                   图文报告（无图也会生成；失败检查置顶）
│   └── *.jpg                      自动匹配图、手动 capture、check_fail 截图（按需）
├── logs/<YYYY-MM>/<YYYY-MM-DD>/shots_<timestamp>/               旧版调试截图目录（仍可读）
├── logs/app_crash.log                                          未捕获异常
├── state/Last_times.yml                                       任务冷却状态（本地）
├── state/Gui_state.yml                                        任务开关（本地）
├── state/gui.json                                             界面偏好（本地）
├── .dsh-scratch/build-tmp/pyinstaller/                         PyInstaller 中间产物
├── GUI.exe                                                     打包产物（直接在根目录，默认忽略）
└── __pycache__/                                                字节码缓存
```

运行模式：

| 方式 | 命令/入口 | 说明 |
| ---- | ---- | ---- |
| GUI | `python GUI.py` | 单击左侧卡片跑单个任务；「完整运行」按注册表顺序跑全套；每次运行都生成统一运行包 |
| 脚本 | 调用 `app.main.Full_operation()` | 无 GUI，输出到控制台与 `run.log`，同样生成 `run.json` / `index.tsv` / `index.md` |
| 脚本 | 调用 `app.main.Single_operation("<key>")` | 单个任务，进入 `RunSession("gui", "<key>")` 运行包 |
| 调试 | `python tools/realtest.py <用例>` | 本地实机测试，`dev/cases/*.py` 不入库；见 §8.4 与 `dev/cases/README.md` |
| 调试 | `dev/test.py` / `dev/test_main.py` | 单点验证模板/任务，已 gitignore（见 `dev/README.md`） |
| 调试 | 设置弹窗选「调试截图」档位 | 每次 GUI 运行读取 `state/gui.json` 的 `debug_shots` 并传给 `RunSession`；`realtest --debug-shots` 只影响当次，不写偏好 |
| 检查 | `python tools/check_pics.py` | 模板图引用检查（见 §8.3） |
| 检查 | `python tools/check_test_counts.py` | 校验 README / ARCHITECTURE 的 pytest 用例数（`--fix` 回填） |
| 清理 | `python tools/clean_logs.py` | 旧日志清理（默认预览，`--apply` 才删；按日期目录整体删除，运行包与旧截图一并带走） |
| 打包 | `python build_exe.py` | 调用 `GUI.spec`，产物 `GUI.exe` 直接输出到项目根目录 |

### 8.1 统一运行包与调试截图

每次运行（GUI 完整运行 / 单任务、`tools/realtest.py`、脚本直接调用两个入口）都建立同一个结构：

```
logs/2026-12/2026-12-20/run_20261220-204500_gui_full/
├── run.log                          本次日志，同时回显控制台（GUI 另发文本信号）
├── run.json                         outcome、起止时间、错误、检查清单、图片数
├── index.tsv                        12 列：序号/时间/结果/来源/模板/得分/阈值/尺寸/裁剪偏移/文件/类别/标签
├── index.md                         运行报告，退出时自动生成
├── 000001_hit_确定_0.000.jpg        自动匹配图（match，仅 miss/all 档）
├── 000002_capture_当前界面.jpg      run.capture 手动截图（不受档位限制）
└── 000003_check_fail_检查id.jpg     run.check(ok=False) 的自动截图
```

**不管开不开截图，每次运行都会生成 `run.log`、`run.json`、`index.tsv` 和 `index.md`**；没有图片时 `index.md` 仍给结果与检查清单。清理日志时按日期目录整体删除，运行包与旧 `shots_*` 一并带走。

自动截图档位 `shot_mode` 只属于本次会话：

| 档位 | 存什么 | 用在哪 |
| ---- | ---- | ---- |
| `off` | 不存自动匹配图 | 默认；`run.capture` 与失败检查的截图仍然保存 |
| `miss` | 只存未命中 | **语义有坑，暂不建议用**：流程里有大量「点完看它还在不在」的反向探测，不匹配才是正常 |
| `all` | 每一次匹配判定都存 | 排查时用这个 |

档位来源：GUI 启动线程时读取 `state/gui.json` 的 `debug_shots` 并传入 `WorkerThread` / `RunSession`；`realtest --debug-shots` 只影响这一次，**不写回偏好**；脚本调用入口可显式传 `shot_mode=`。不再读取 `PAPER_SHOTS` 等环境变量，也不再有全局 `begin_shots/end_shots` 状态。

一次完整运行约 2000～6000 次判定，`all` 档约 640 MB（单张 JPEG 约 160 KB）；自动匹配图达到 `AUTO_SHOT_LIMIT = 8000` 张后停止保存。手动 `capture` 和失败检查截图**不计入这个上限**。单张写盘失败只记告警，不影响任务，也不占图号；自动截图接收器抛出的 `TaskStopped` 仍原样上抛。

**控制台不刷截图明细**：正常收尾在关闭日志前打一条 0 级 `SHOT` 摘要，包含本次截图总张数（0 张也写）和 `index.md` 路径，因此同一行会进入 `run.log`、控制台和 GUI 的 `text_callback`。摘要写入失败只记告警，不改变 outcome，也不跳过清理与报告生成。明细全在 `index.tsv` / `index.md`。要不要看图见 §8.2。

### 8.2 查看运行报告（`tools/render_shots.py`）

`index.tsv` 是给程序读的，人看的是同目录的 `index.md`：顶部给 outcome、失败检查（置顶并带截图链接）、完整检查清单和图片统计，下面按帧展示图片 + 落在它判定区间内的日志行。写 `index.tsv` 前会把每个字段里的连续空白（空格、制表符、回车、换行）折叠为一个空格，避免手动截图标签或检查 id 破坏 12 列结构；`run.json` 里检查 id 等原始值不变。

**运行结束就自动生成**：`RunSession` 在日志关闭后调用 `render_run()`，不依赖是否开启截图。报告生成失败不影响任务 outcome，可事后补渲染。新运行包读取 `run.json`、12 列 `index.tsv` 和同目录 `run.log`；旧 `shots_*` 目录仍按 10 列索引与同 stamp 的 `.log` 兼容读取。

```powershell
python tools/render_shots.py                    # 渲染 logs 下最近一次运行（run_* 或旧 shots_*）
python tools/render_shots.py --all              # 渲染 logs 下全部运行目录
python tools/render_shots.py --log logs/2026-12/2026-12-20/run_20261220-204500_gui_full
python tools/render_shots.py --log logs/2026-12/2026-12-20/run_20261220-204500_gui_full/run.log
python tools/render_shots.py --miss-only        # 只看未命中
python tools/render_shots.py --by-template      # 按模板归堆，看同一个模板在各场景的表现
python tools/render_shots.py --no-fold          # 连拍不折叠，全部展开
```

`--log` 可以给运行目录、`run.log`，也兼容旧 `shots_*` 目录或旧 `.log`（按文件名末 19 位时间戳反推旧截图目录）。

**区间怎么切**：新格式日志的得分从固定列解析（续行和正文里的数字不算），无有效分数的行不参与配对；旧格式没有时间戳，只认行首 `TAG-` 后的固定分数槽，正文里的 `0.xxx` 不算得分。新运行包按 `index.tsv` 的帧序与日志行号求 LCS（`align_run_rows`）；`capture` / `check_fail` 这类手动截图按时间锚点插入，不参与得分 LCS。手动锚点必须落在相邻已对齐 match 的位置之间（缺一侧只看另一侧），越界或与上一有效位置倒退就按未对齐处理，不能覆盖 LCS 位置；跨午夜的日偏移从日志首条锚点起算。第 N 张匹配帧配到得分行后，从该行之后到下一帧配对行之前的日志归它。新格式时间戳只到百分秒且同分频繁，所以**不按时间戳切区间**。

**对齐是求最长公共子序列，不是「往后找第一处同分行」**：同一个得分在一次运行里会反复出现
（实测一次 379 帧的运行里 `0.011` 出现 19 次、`0.012` 出现 15 次），贪心会先把后面才对得上的
行消耗掉，越走越偏——同一份数据贪心只对上 18 帧，求 LCS 能对上 192 帧（= 日志里含得分的行数，
即理论上限）。实现见 `tools/render_shots.py` 的 `align_run_rows` / 旧目录的 `align_rows`（Hunt-Szymanski + 二分）。

`1.000` 不算得分：那是未命中时调用方写的兜底值，日志里没有对应行，认了会把帧配给不相干的日志。

**对齐不到就如实标注**：命中之后是否打印得分由调用方决定，有些判定日志里没有对应行，这类帧
标成「未对齐」并只显示图片，**不编造上下文**。汇总里会写清有几张。

**连拍折叠**：轮询场景会出现几十张几乎一样的帧。同模板 + 同结果的连续段达到 4 张时，只展开
第一张，其余折进 `<details>`（`--no-fold` 关掉）。折叠只合并「同模板同结果」，不同模板交替
出现时一段都不折。

`index.md` 用 LF 行尾写盘（markdown 不跟仓库的 CRLF）；它落在 `logs/` 下，随日志一起被
`tools/clean_logs.py` 整月清理带走，不入库。

### 8.3 模板图引用检查（`tools/check_pics.py`）

改动 `pic/` 或任务代码里的模板路径后运行，可自动发现三类问题：

```powershell
python tools/check_pics.py            # 完整报告
python tools/check_pics.py --quiet    # 只输出错误（适合接 CI / pre-commit）
```

| 级别 | 检查项 | 说明 |
| ---- | ---- | ---- |
| **错误** | 引用了不存在的图片 | 运行到该步骤必然失败，必须修 |
| **错误** | 路径大小写与磁盘不一致 | Windows 不敏感，但 Linux / 打包工具 / 大小写敏感文件系统会失败 |
| 提示 | 未被任何源码引用的图片 | 可能是保留素材，需人工确认后再删 |
| 信息 | 动态拼接的路径（f-string） | 无法静态校验，需人工确认 |

**注意**：`team/` 目录下的编队图由 `team_preset()` 动态拼接（`f"./pic/team/{Preset_name}.png"`），
工具会跳过该目录的死图判定，只列出动态拼接位置。

退出码：`0` = 无错误（提示项不阻断），`1` = 发现错误，`2` = 找不到 `pic/` 目录。

### 8.4 本地实机测试（`tools/realtest.py`）

本地实机测试用例放在 `dev/cases/*.py`（已 gitignore，不入库），只有 `dev/cases/README.md` 说明入库。统一入口：

```powershell
python tools/realtest.py template_probe
python tools/realtest.py dev/cases/template_probe.py --account master --debug-shots all
```

用例模块提供同步入口 `run(run)`，参数是本次 `RunSession`：用 `run.check(id, ok, detail=..., hwnd=...)` 记录检查（失败不抛异常、不改变业务流，带有效 `hwnd` 时自动截图），用 `run.capture(label, *, hwnd)` 手动留图。本次任务上下文固定为 `实机测试`，account 来自 `--account`；`--debug-shots` 只影响本次自动匹配图，不写 `state/gui.json`。不要用 `print()` 汇报、不要 monkeypatch 截图、也不要再写旧 `test_shot/`。

每次运行同样进入 `RunSession("script", <用例名>)` 运行包并自动生成 `index.md`。退出码：`0` = 正常结束且无失败检查（`passed` / `completed`）；`1` = `failed` / `error`；`2` = 参数或入口契约错误；`130` = `TaskStopped` / `KeyboardInterrupt`。完整契约、示例与失败摘要见 [dev/cases/README.md](./dev/cases/README.md)。

## 9. 实施约束

1. 新增任务时，必须同时更新：
   - `Task_*.py` 业务模块；
   - `app.main.TASK_REGISTRY`（key / 行标题 / 说明 / 入口 / `lasttime_keys` / `today_keys`），左侧行列表与完整运行顺序都由它驱动；
   - `Last_times.yml` 任务键与冷却策略；
   - `ARCHITECTURE.md` / `README.md` 中的功能与目录说明。
2. 新增模板图必须放进对应 `pic/<业务>/`，路径使用 `./pic/...` 相对当前工作目录。
3. 识别阈值、点击等待写在调用处，修改后需用真实窗口回归；调试可临时 `Flag_show=1` 弹出标注框。
4. 时间窗、星期分支写在 `MainTask_*` 入口层，不要埋进底层 `Basic_Lib` 点击函数。
5. 冷却成功写回、失败不写回；`Setting.yml` 只放用户可改的静态配置，GUI 偏好分别写 `Gui_state.yml`（任务开关）与 `gui.json`（主题），三者不要混用。
6. 给某个任务接入配置界面时，必须同时更新：
   - 新增弹窗模块（参考 `ui/thirty_dialog.py` / `ui/jiejie_dialog.py`）与纯逻辑读写层（参考 `ui/thirty_settings.py` / `ui/jiejie_settings.py`，不依赖 Qt 才可测）；
   - `ui/window.CONFIG_DIALOGS` 登记 key → 弹窗类（**不要**另立任务列表）；
   - `ui/widgets.CONFIG_READY_KEYS` 加上该 key、`ui/widgets.CONFIG_TOOLTIPS` 加上该任务自己的提示语（两者键集合必须一致），让齿轮 tooltip 不再写「暂未开放」；
   - 弹窗类给一个 `SAVED_MESSAGE` 类属性，否则保存后控制台仍会报上一个任务的文案；
   - 涉及写 `Setting.yml` 时按 §5.8 的「三个坑」自己读写，不要直接复用 `Basic_Lib.read_config` / `Basic_Lib.write_config`。
7. `config/`、`logs/`、`.dsh-scratch/`、`GUI.exe`、`dev/` 下的调试脚本默认不入库；需要跟踪的新源码与文档请在 `.gitignore` 中显式排除忽略。根目录只允许放源码、子目录与工程配置（见 `AGENTS.md` 的「根目录白名单」）。
7. 修改 `libs/` 各层公共匹配/点击/界面函数前，确认所有 `Task_*` 调用方语义不变，尤其是返回值 `1/0` 与 `Range/Matchs` 约定。
8. 新增界面依赖（如 Fluent 组件库）时，必须同步 `requirements.txt` 与 `GUI.spec` 的 `hiddenimports`，并用 `python build_exe.py` 验证打包产物可启动。
9. 本项目通过公开 UI 自动化交互，不修改游戏文件；文档与注释避免暗示注入、外挂或协议破解能力。
10. GUI 行内图标（✓ / ! / ▶ / 齿轮）统一用 `QPainter` 矢量绘制，不依赖字体字形，也不往 `pic/` 塞 UI 素材。
