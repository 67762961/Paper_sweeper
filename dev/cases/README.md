# dev/cases —— 本地实机测试用例

这里放只在本地运行、**不提交进版本库**的实机测试用例（`*.py` 已由 `.gitignore` 忽略）；
本说明文件入库。统一入口是 `tools/realtest.py`，每次运行都会生成自包含的运行包和 `index.md` 报告。

## 运行

```text
python tools/realtest.py template_probe
python tools/realtest.py dev/cases/template_probe.py --account master --debug-shots all
```

- 无路径、无后缀的参数解析为 `dev/cases/<name>.py`；带路径或带后缀的参数按显式 `.py` 路径处理。
- `--account` 只设置本次日志的 account 上下文，不改变任务配置。
- `--debug-shots off|miss|all`（默认 `off`）只影响本次自动匹配截图，**不写 `state/gui.json`**。
- `run.capture(...)` 不受该档位限制，始终手动截图。

## 用例契约

用例模块提供一个同步入口 `run(run)`，参数是本次 `RunSession`：

```python
from libs.Basic_Lib import find_match_in_window
from libs.Step_Lib import ensure_window


def run(run):
    hwnd = ensure_window("master")
    box, matches = find_match_in_window(hwnd, "./pic/guild/五星太鼓.png", 0.05, 1)
    run.check(
        "five_star_fish_visible",
        bool(box),
        detail=f"匹配结果={matches}",
        hwnd=hwnd,
    )
    run.capture("当前界面", hwnd=hwnd)
```

- `run.check(id, ok, detail="", *, hwnd=None) -> bool`：记录一条检查。检查 id 本次内唯一；
  `ok=False` 不抛异常、不改变业务控制流；提供有效 `hwnd` 时自动截一张 `check_fail` 图并回填 `shot`。
  `detail` 会进入 `run.json` 和报告。
- `run.capture(label, *, hwnd) -> int | None`：手动截图，返回图号；无论 debug 档位都会尝试保存。
- 本次任务上下文固定为 `实机测试`，account 来自 `--account`。日志统一走 `libs/Log_Lib.py`；
  没传 `--account` 时一级日志缺少 account，可用 `fallback_level0=True` 或直接依赖 `run.check` 的日志。
- 不要用 `print()` 汇报结果，不要 monkeypatch `pyautogui.screenshot`，也不要再写旧 `test_shot/` 目录；
  截图、日志和检查项都由运行会话统一记录。

## 运行包

每次运行在 `logs/YYYY-MM/YYYY-MM-DD/run_<时间>_script_<用例名>/` 下生成：

```text
run.log    本次运行日志（stdout 仍同步显示）
run.json   结果、检查项、错误等机器可读数据
index.tsv  图片索引（12 列）
index.md   人看的报告（没有图片也会生成；失败检查置顶）
*.jpg      自动匹配图、手动 capture、check_fail 截图
```

## 退出码

| 退出码 | 含义 |
|---|---|
| `0` | 正常结束且没有失败检查（`completed` / `passed`） |
| `1` | `failed` 或 `error`（会话启动后导入/执行抛异常也在这里） |
| `2` | 参数错误、找不到用例文件、不是 `.py` 或没有可调用的 `run(run)` 入口 |
| `130` | 被中断（`TaskStopped` / `KeyboardInterrupt`） |

失败时终端摘要会直接列出未通过的检查 id、`detail` 和截图图号；更多上下文看本次 `index.md`。
