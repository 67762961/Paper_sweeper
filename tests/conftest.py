# -*- coding: utf-8 -*-
"""pytest 公共夹具与路径设置。

项目源码放在仓库根下的 app/ 与 libs/ 包中（不是可安装的包），因此这里把根目录加入 sys.path，
让 tests/ 下的用例可以 `from app import main` / `from libs import Basic_Lib` 等。
"""

import os
import sys
from datetime import date, datetime, timedelta
from types import ModuleType, SimpleNamespace

import pytest

# 仓库根目录：tests/ 的上一级
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


FROZEN_NOW = datetime(2027, 1, 4, 12, 0, 0)  # ISO 2027-W01 周一 12:00


class FrozenDatetime(datetime):
    """把 now() 冻结在 FROZEN_NOW；测试代码只调用无时区 now()，tz 参数仅保留签名。"""

    @classmethod
    def now(cls, tz=None):
        return FROZEN_NOW if tz is None else FROZEN_NOW.replace(tzinfo=tz)


class FrozenDate(date):
    """把 today() 冻结在 FROZEN_NOW 的日期。"""

    @classmethod
    def today(cls):
        return FROZEN_NOW.date()


@pytest.fixture()
def frozen_clock(monkeypatch):
    """返回安装函数，把指定模块读到的「现在」冻结为 FROZEN_NOW。

    兼容两种导入方式：`from datetime import datetime` 的模块直接替换成
    FrozenDatetime；`import datetime` 的模块（如 app.main）替换成带
    .datetime/.date 的 facade。只改传入模块的引用，不碰全局 datetime。
    """

    def install(module):
        current = getattr(module, "datetime", None)
        if isinstance(current, ModuleType):
            monkeypatch.setattr(
                module,
                "datetime",
                SimpleNamespace(
                    datetime=FrozenDatetime,
                    date=FrozenDate,
                    timedelta=timedelta,
                ),
            )
        elif isinstance(current, type) and issubclass(current, datetime):
            monkeypatch.setattr(module, "datetime", FrozenDatetime)
        else:
            raise TypeError(f"{module.__name__} 没有可冻结的 datetime 引用")
        return FROZEN_NOW

    return install


@pytest.fixture()
def project_root():
    """仓库根目录的绝对路径"""
    return PROJECT_ROOT


@pytest.fixture()
def tmp_config_dir(tmp_path, monkeypatch):
    """把工作目录切到临时目录，避免用例碰到真实的 config/ 与 state/

    用例里所有相对路径（./config/xxx、./state/xxx）都会落到 tmp_path 下。
    两个目录都建好：config/ 放静态配置，state/ 放程序读写的状态文件。
    """
    monkeypatch.chdir(tmp_path)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    return config_dir


@pytest.fixture()
def tmp_state_dir(tmp_config_dir, tmp_path):
    """在 tmp_config_dir 基础上，额外返回 state/ 目录（需要同时造两份文件时用）"""
    return tmp_path / "state"
