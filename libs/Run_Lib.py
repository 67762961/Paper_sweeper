"""统一运行会话（L5）：目录、日志双写、运行元数据、检查、截图与报告。

RunSession 只依赖 Log_Lib 与 Basic_Lib；报告渲染在收尾时延迟 import
tools.render_shots，libs 不静态依赖 tools。
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime

from PyQt6.QtCore import QObject, pyqtSignal

from libs import Basic_Lib
from libs.Basic_Lib import TaskStopped
from libs.Log_Lib import log_context, log_eror, log_info, log_main, log_quit, log_shot


SCHEMA = 1
AUTO_SHOT_LIMIT = 8000
RUN_LOG_NAME = "run.log"
RUN_META_NAME = "run.json"
RUN_INDEX_NAME = "index.tsv"
RUN_REPORT_NAME = "index.md"
INDEX_HEADER = "序号\t时间\t结果\t来源\t模板\t得分\t阈值\t尺寸\t裁剪偏移\t文件\t类别\t标签\n"

_SESSION_LOCK = threading.RLock()
_ACTIVE_SESSION = None
_SHOT_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_TSV_WHITESPACE = re.compile(r"[ \t\r\n]+")


class Tee(QObject):
    """同时写原控制台与运行日志，并按行把文本发给 GUI 信号。"""

    text_written = pyqtSignal(str)

    def __init__(self, *files, text_signal=None):
        super().__init__()
        # 打包版 GUI.exe（console=False 或 pythonw）下 sys.stdout 可能为 None
        self.files = tuple(file for file in files if file is not None)
        self.text_signal = text_signal
        self.buffer = ""

    def write(self, text):
        for file in self.files:
            try:
                file.write(text)
                file.flush()
            except Exception:
                # 单个流写失败（如控制台已关闭）不应中断任务
                pass

        if self.text_signal:
            self.buffer += text
            lines = self.buffer.split("\n")
            if text.endswith("\n"):
                for line in lines[:-1]:
                    if line:
                        self._send_text(line + "\n")
                self.buffer = ""
            else:
                for line in lines[:-1]:
                    if line:
                        self._send_text(line + "\n")
                self.buffer = lines[-1]

    def _send_text(self, text):
        """兼容 Qt 信号（有 .emit）与普通回调（text_callback 约定为可调用）。"""
        try:
            emit = getattr(self.text_signal, "emit", None)
            if callable(emit):
                emit(text)
            elif callable(self.text_signal):
                self.text_signal(text)
        except Exception:
            # 界面回调异常不能反向打断日志与任务。
            pass

    def flush(self):
        if self.buffer and self.text_signal:
            self._send_text(self.buffer + "\n")
            self.buffer = ""
        for file in self.files:
            try:
                file.flush()
            except Exception:
                pass


def _clean_slug(value, *, limit=40, fallback="unnamed"):
    """目录名片段只保留字母数字（含中文）、下划线与连字符。"""
    text = str(value or "").strip()
    pieces = [ch if (ch.isalnum() or ch in "-_") else "_" for ch in text]
    cleaned = re.sub(r"_+", "_", "".join(pieces)).strip("_-")
    cleaned = cleaned[:limit].rstrip("_-")
    return cleaned or fallback


def _filename_part(value, fallback):
    """文件名片段清理 Windows 非法字符，保留可读的模板名/标签。"""
    text = _SHOT_BAD_CHARS.sub("_", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip(" .")
    text = text[:40].rstrip(" .")
    return text or fallback


def _tsv_field(value):
    """TSV 字段把制表符、回车和换行折叠为空格，避免破坏列结构。"""
    return _TSV_WHITESPACE.sub(" ", str(value))


def _score_text(score):
    try:
        return "{0:.3f}".format(float(score))
    except (TypeError, ValueError):
        return str(score)


def _iso(moment, *, milliseconds=False):
    if moment is None:
        return None
    return moment.isoformat(timespec="milliseconds" if milliseconds else "seconds")


def _write_json_atomic(path, payload):
    """先写同目录临时文件，再 os.replace，目录里不留下半截 run.json。"""
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except OSError:
            pass


class RunSession:
    """一次运行的自包含运行包，既是上下文管理器也是实机用例的 run 对象。

    同一进程同时只允许一个活动会话。进入时接管 stdout 并注册匹配截图 sink，
    退出时先恢复 stdout 和日志，再原子写 run.json 并生成 index.md。
    """

    def __init__(self, kind, name, *, text_callback=None, shot_mode="off",
                 task=None, account=None, logs_root=None):
        self.kind = _clean_slug(str(kind or "script").strip().lower(), limit=16, fallback="script")
        self.name = str(name).strip() if name is not None else ""
        self.name = self.name or "unnamed"
        self._slug = _clean_slug(name)
        self._text_callback = text_callback
        mode = str(shot_mode or "off").strip().lower()
        self.shot_mode = mode if mode in ("off", "miss", "all") else "off"
        self._task = task
        self._account = account
        self._logs_root = logs_root

        self.run_id = None
        self.run_dir = None
        self.log_path = None
        self.meta_path = None
        self.index_path = None
        self.report_path = None
        self._started_dt = None
        self._ended_dt = None
        self._duration_ms = None
        self._outcome = None
        self._error = None
        self._stopped = False
        self._checks = []
        self._check_ids = set()
        self._shot_count = 0
        self._auto_saved = 0
        self._next_seq = 1
        self._io_lock = threading.RLock()

        self._entered = False
        self._open = False
        self._index_handle = None
        self._log_handle = None
        self._tee = None
        self._original_stdout = None
        self._stdout_installed = False
        self._previous_sink = None
        self._sink_installed = False
        self._context_cm = None
        self._context_entered = False

    @property
    def outcome(self):
        return self._outcome

    @property
    def checks(self):
        return list(self._checks)

    @property
    def shot_count(self):
        return self._shot_count

    def _release_active(self):
        global _ACTIVE_SESSION
        with _SESSION_LOCK:
            if _ACTIVE_SESSION is self:
                _ACTIVE_SESSION = None

    def __enter__(self):
        if self._entered:
            raise RuntimeError("RunSession 不能重复进入")
        global _ACTIVE_SESSION
        with _SESSION_LOCK:
            if _ACTIVE_SESSION is not None:
                raise RuntimeError("已有活动的 RunSession，不能嵌套进入")
            _ACTIVE_SESSION = self
        self._entered = True
        try:
            self._start()
        except BaseException:
            self._abort_start()
            self._entered = False
            self._release_active()
            raise
        return self

    def _start(self):
        self._started_dt = datetime.now().astimezone()
        stamp = self._started_dt.strftime("%Y%m%d-%H%M%S")
        root = self._logs_root
        if root is None:
            root = os.path.join(os.getcwd(), "logs")
        day_dir = os.path.join(
            root,
            self._started_dt.strftime("%Y-%m"),
            self._started_dt.strftime("%Y-%m-%d"),
        )
        os.makedirs(day_dir, exist_ok=True)

        suffix = 1
        while True:
            run_id = f"run_{stamp}_{self.kind}_{self._slug}"
            if suffix > 1:
                run_id += f"_{suffix}"
            candidate = os.path.join(day_dir, run_id)
            try:
                os.mkdir(candidate)
            except FileExistsError:
                suffix += 1
                continue
            self.run_id = run_id
            self.run_dir = candidate
            break

        self.log_path = os.path.join(self.run_dir, RUN_LOG_NAME)
        self.meta_path = os.path.join(self.run_dir, RUN_META_NAME)
        self.index_path = os.path.join(self.run_dir, RUN_INDEX_NAME)
        self.report_path = os.path.join(self.run_dir, RUN_REPORT_NAME)

        self._index_handle = open(self.index_path, "w", encoding="utf-8", newline="")
        self._index_handle.write(INDEX_HEADER)
        self._index_handle.flush()
        self._log_handle = open(self.log_path, "w", encoding="utf-8")
        self._original_stdout = sys.stdout
        self._tee = Tee(self._original_stdout, self._log_handle, text_signal=self._text_callback)
        sys.stdout = self._tee
        self._stdout_installed = True

        self._outcome = "running"
        self._write_meta()
        self._previous_sink = Basic_Lib.set_shot_sink(self._on_match)
        self._sink_installed = True
        self._context_cm = log_context(task=self._task, account=self._account)
        self._context_cm.__enter__()
        self._context_entered = True
        self._open = True
        log_main(f"运行开始：{self.name}", level=0)

    def _abort_start(self):
        """进入阶段失败时的尽力清理，不改写已经抛出的原始异常。"""
        if self._context_entered and self._context_cm is not None:
            try:
                self._context_cm.__exit__(None, None, None)
            except Exception:
                pass
            self._context_entered = False
        if self._sink_installed:
            try:
                Basic_Lib.set_shot_sink(self._previous_sink)
            except Exception:
                pass
            self._sink_installed = False
        if self._tee is not None:
            try:
                self._tee.flush()
            except Exception:
                pass
        if self._stdout_installed:
            sys.stdout = self._original_stdout
            self._stdout_installed = False
        for handle_name in ("_index_handle", "_log_handle"):
            handle = getattr(self, handle_name)
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
                setattr(self, handle_name, None)
        self._open = False

    def _ensure_open(self):
        if not self._open:
            raise RuntimeError("RunSession 尚未进入或已经结束")

    def _meta_payload(self):
        return {
            "schema": SCHEMA,
            "run_id": self.run_id,
            "kind": self.kind,
            "name": self.name,
            "outcome": self._outcome,
            "started_at": _iso(self._started_dt),
            "ended_at": _iso(self._ended_dt),
            "duration_ms": self._duration_ms,
            "log_file": RUN_LOG_NAME,
            "index_file": RUN_INDEX_NAME,
            "report_file": RUN_REPORT_NAME,
            "checks": [dict(check) for check in self._checks],
            "shot_count": self._shot_count,
            "error": self._error,
        }

    def _write_meta(self):
        _write_json_atomic(self.meta_path, self._meta_payload())

    def _refresh_meta(self):
        """运行中刷新 run.json（检查后），失败只告警，不影响业务。"""
        try:
            self._write_meta()
        except Exception as error:
            self._warn(f"更新运行元数据失败：{error}")

    def mark_stopped(self):
        """入口已捕获 TaskStopped 后显式标记本次运行被中断。"""
        self._ensure_open()
        self._stopped = True

    def _warn(self, message):
        try:
            log_shot(message, fallback_level0=True)
        except Exception:
            pass

    def _warn_after_close(self, message):
        try:
            log_shot(message, level=0)
        except Exception:
            pass

    def _save_window_capture(self, hwnd, category, label):
        if hwnd is None:
            self._warn(f"{category} 截图失败：未提供窗口句柄")
            return None
        try:
            img = Basic_Lib.screenshot_window(hwnd)
        except TaskStopped:
            raise
        except Exception as error:
            self._warn(f"{category} 截图失败：{error}")
            return None
        if img is None:
            self._warn(f"{category} 截图失败：窗口截图为空")
            return None
        return self._save_window_image(img, category, label)

    def _save_window_image(self, img, category, label):
        safe_label = _filename_part(label, category)
        with self._io_lock:
            if not self._open:
                return None
            filename = None

            def build_name(seq):
                nonlocal filename
                filename = f"{seq:06d}_{category}_{safe_label}.jpg"
                return filename

            def make_row(seq, when, width, height, name):
                return [
                    str(seq), when, category, "manual", "-", "-", "-",
                    f"{width}x{height}", "-", name, category, str(label or ""),
                ]

            return self._write_image(img, category, build_name, make_row)

    def _on_match(self, img, origin, model_path, score, threshold, hit,
                  left_up=None, right_down=None, search_range=None, offset=None):
        """Basic_Lib 的匹配 sink：按本次 shot_mode 决定是否保存自动图。"""
        if not self._open or self.shot_mode == "off":
            return None
        if self.shot_mode == "miss" and hit:
            return None
        with self._io_lock:
            if self._auto_saved >= AUTO_SHOT_LIMIT:
                return None
            try:
                if left_up is None:
                    display = img
                else:
                    display = Basic_Lib._draw_boxes(
                        img, left_up, right_down, search_range,
                        origin in ("match_model", "models_all"),
                    )
                template = os.path.splitext(os.path.basename(os.fspath(model_path or "")))[0]
                template = template or str(origin or "-")
                safe_template = _filename_part(template, str(origin or "match"))
                score_for_name = _score_text(score)
                marker = "hit" if hit else "miss"

                def build_name(seq):
                    return f"{seq:06d}_{marker}_{safe_template}_{score_for_name}.jpg"

                def make_row(seq, when, width, height, name):
                    return [
                        str(seq), when, marker, str(origin or "-"), template,
                        str(score), str(threshold), f"{width}x{height}",
                        f"{offset[0]},{offset[1]}" if offset else "-", name,
                        "match", template,
                    ]

                return self._write_image(img, "match", build_name, make_row, display=display)
            except TaskStopped:
                raise
            except Exception as error:
                self._warn(f"自动截图失败：{error}")
                return None

    def _write_image(self, img, category, build_name, make_row, display=None):
        """写一张图、成功后才占号并写 index.tsv；所有失败都不外抛。"""
        with self._io_lock:
            if not self._open:
                return None
            seq = self._next_seq
            while True:
                name = build_name(seq)
                path = os.path.join(self.run_dir, name)
                if not os.path.exists(path):
                    break
                seq += 1
            try:
                ok = Basic_Lib.write_image(path, img if display is None else display)
            except TaskStopped:
                raise
            except Exception as error:
                ok = False
                self._warn(f"截图保存异常：{error}")
            if not ok:
                try:
                    if os.path.exists(path):
                        os.remove(path)
                except OSError:
                    pass
                self._warn(f"截图保存失败：{category}")
                return None

            self._next_seq = seq + 1
            self._shot_count += 1
            if category == "match":
                self._auto_saved += 1
            height, width = img.shape[0:2]
            when = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            try:
                row = make_row(seq, when, width, height, name)
                if self._index_handle is not None:
                    self._index_handle.write("\t".join(_tsv_field(cell) for cell in row) + "\n")
                    self._index_handle.flush()
            except Exception as error:
                self._warn(f"截图索引写入失败：{error}")
            return seq

    def capture(self, label, *, hwnd):
        """手动截图，不受 debug 档位和自动图 8000 张上限影响。"""
        self._ensure_open()
        seq = self._save_window_capture(hwnd, "capture", label)
        if seq is not None:
            self._refresh_meta()
        return seq

    def check(self, check_id, ok, detail="", *, hwnd=None):
        """记录检查结果；失败不抛异常，返回布尔结果。"""
        self._ensure_open()
        cid = str(check_id)
        if not cid.strip():
            raise ValueError("检查 id 不能为空")
        if cid in self._check_ids:
            raise ValueError(f"检查 id 重复：{cid}")
        passed = bool(ok)
        self._check_ids.add(cid)
        detail_text = "" if detail is None else str(detail)
        shot = None
        if not passed and hwnd is not None:
            shot = self._save_window_capture(hwnd, "check_fail", cid)
        self._checks.append({
            "id": cid,
            "ok": passed,
            "detail": detail_text,
            "at": _iso(datetime.now().astimezone(), milliseconds=True),
            "shot": shot,
        })
        message = f"检查{'通过' if passed else '失败'} {cid}"
        if detail_text:
            message += f"：{detail_text}"
        try:
            if passed:
                log_info(message, fallback_level0=True)
            else:
                log_eror(message, fallback_level0=True)
        except Exception:
            pass
        self._refresh_meta()
        return passed

    def _decide_outcome(self, exc_value):
        if exc_value is not None:
            return "stopped" if isinstance(exc_value, TaskStopped) else "error"
        if self._stopped:
            return "stopped"
        if any(not check["ok"] for check in self._checks):
            return "failed"
        if self._checks:
            return "passed"
        return "completed"

    def _write_final_log(self, outcome):
        if outcome == "stopped":
            log_quit("运行已停止", level=0)
        elif outcome == "error":
            log_eror(f"运行异常：{self._error}", level=0)
        elif outcome == "failed":
            log_main("运行结束：失败（存在未通过检查）", level=0)
        else:
            log_main(f"运行结束：{outcome}", level=0)

    def _close_io(self):
        warnings = []
        if self._index_handle is not None:
            try:
                self._index_handle.close()
            except Exception as error:
                warnings.append(f"关闭截图索引失败：{error}")
            self._index_handle = None
        if self._tee is not None:
            try:
                self._tee.flush()
            except Exception as error:
                warnings.append(f"冲刷运行日志失败：{error}")
        if self._stdout_installed:
            sys.stdout = self._original_stdout
            self._stdout_installed = False
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except Exception as error:
                warnings.append(f"关闭运行日志失败：{error}")
            self._log_handle = None
        if self._sink_installed:
            try:
                Basic_Lib.set_shot_sink(self._previous_sink)
            except Exception as error:
                warnings.append(f"清除截图接收器失败：{error}")
            self._sink_installed = False
        if self._context_entered and self._context_cm is not None:
            try:
                self._context_cm.__exit__(None, None, None)
            except Exception as error:
                warnings.append(f"恢复日志上下文失败：{error}")
            self._context_entered = False
        self._open = False
        return warnings

    def _render_report(self):
        import tools.render_shots as render_shots
        text_lines = render_shots.render_run(self.run_dir)
        render_shots.write_index(self.run_dir, text_lines)

    def __exit__(self, exc_type, exc_value, traceback):
        if not self._entered:
            return False
        finalize_error = None
        try:
            try:
                outcome = self._decide_outcome(exc_value)
                self._outcome = outcome
                if isinstance(exc_value, TaskStopped):
                    self._stopped = True
                elif exc_value is not None:
                    self._error = f"{type(exc_value).__name__}: {exc_value}"
                self._ended_dt = datetime.now().astimezone()
                self._duration_ms = max(
                    0, int((self._ended_dt - self._started_dt).total_seconds() * 1000)
                )

                # 先吐出调用方留下的无换行尾行，避免与「运行结束」日志粘在同一行。
                try:
                    if self._tee is not None:
                        self._tee.flush()
                except Exception as error:
                    self._warn(f"冲刷运行日志失败：{error}")
                try:
                    self._write_final_log(outcome)
                except Exception as error:
                    self._warn(f"写入运行结果日志失败：{error}")
                try:
                    log_shot(
                        f"本次截图 {self._shot_count} 张，报告：{self.report_path}",
                        level=0,
                    )
                except Exception as error:
                    self._warn(f"写入截图摘要失败：{error}")
            except BaseException as error:
                finalize_error = error
                self._warn(f"运行收尾失败：{error}")
                raise
            finally:
                warnings = self._close_io()
                for message in warnings:
                    self._warn_after_close(message)

            # 只有收尾前段和清理都正常走完，才继续写元数据与报告。
            try:
                self._write_meta()
            except Exception as error:
                self._warn_after_close(f"写入运行元数据失败：{error}")
            try:
                self._render_report()
            except Exception as error:
                self._warn_after_close(f"生成运行报告失败：{error}")
        except BaseException:
            # 收尾自身出错不能覆盖业务代码原本抛出的异常。
            if exc_value is not None and finalize_error is not None:
                return False
            raise
        finally:
            # 即使收尾自身出现异常，也必须恢复全局会话状态。
            self._open = False
            self._entered = False
            self._release_active()
        return False
