# -*- coding: utf-8 -*-
"""「结界养成设置」弹窗：按账号配置结界卡放置顺序与寄养 12 项完整顺序。

与 ``settings_dialog`` / ``after_run_dialog`` / ``thirty_dialog`` 刻意分开：
那三个分别管界面偏好、完成动作与寮三十任务参数，这个只管结界养成一个任务。
四个配置入口各进各的弹窗，弹窗里也不混放无关项——进错了页面一眼就能看出来。

读写与归一化全在 ``ui/jiejie_settings.py``（不依赖 Qt），这里只负责摆放控件与联动。
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    ComboBox,
    FluentIcon,
    FlowLayout,
    HeaderCardWidget,
    MessageBoxBase,
    PushButton,
    SubtitleLabel,
    TransparentToolButton,
)

from libs import Task_Lib

from . import jiejie_settings as js
from . import theme

# 控件尺寸：第一行放「优先放置结界卡」与「寄养优先类型」两个下拉。
# 108 + 132 + 8 + 12 + 108 + 150 = 518px，加上卡片左右各 24px 内边距，
# 680px 的弹窗宽度装得下。高度钉死，避免父窗口偏矮时被压成细条。
COMBO_WIDTH = 132
PRESET_COMBO_WIDTH = 150
CARD_LABEL_WIDTH = 108
COMBO_HEIGHT = 32
LABEL_HEIGHT = 20

# 纵向留白：比 MessageBoxBase 的默认值（上下 24）紧一档。
VIEW_MARGIN_V = 16
CARD_VIEW_MARGIN_V = 14
CARD_HEADER_HEIGHT = 40
BUTTON_GROUP_HEIGHT = 69
PREVIEW_PILL_HEIGHT = 26


def _style_text_label(label, token):
    """给普通 QLabel 应用当前主题文字色（QSS 读取即时颜色）"""
    label.setStyleSheet(f"color: {theme.color(token)}; background: transparent;")


class _CardPill(QLabel):
    """顺序预览里的一张卡：太鼓用蓝色系，斗鱼用绿色系。"""

    def __init__(self, item, parent=None):
        super().__init__(item, parent)
        is_taiko = Task_Lib.jiejie_item_type(item) == "太鼓"
        if is_taiko:
            bg = theme.color("COLOR_ROW_BG_RUNNING")
            fg = theme.color("COLOR_LOG_TASK")
            border = theme.color("COLOR_ACCENT")
        else:
            bg = theme.color("COLOR_PANEL_BG")
            fg = theme.color("COLOR_STATUS_DONE")
            border = theme.color("COLOR_STATUS_DONE")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(PREVIEW_PILL_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            "border-radius: 6px; padding: 0 8px; font-size: 9pt; font-weight: 600;"
        )
        self.adjustSize()


class _PreviewToken(QWidget):
    """卡 + 箭头作为一个整体参与换行，避免箭头单独落到下一行行首。"""

    def __init__(self, item, has_arrow, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.pill = _CardPill(item, self)
        layout.addWidget(self.pill)
        if has_arrow:
            arrow = QLabel("›", self)
            arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
            arrow.setFixedSize(10, PREVIEW_PILL_HEIGHT)
            arrow.setStyleSheet(
                f"color: {theme.color('COLOR_TEXT_TERTIARY')}; font-size: 13pt; background: transparent;"
            )
            layout.addWidget(arrow)
        self.adjustSize()


class _OrderPreview(QFrame):
    """所见即所得：从左到右、从上到下展示最终 12 项顺序。"""

    def __init__(self, order, parent=None):
        super().__init__(parent)
        self.setObjectName("orderPreview")
        self.setStyleSheet(
            f"QFrame#orderPreview {{ background-color: {theme.color('COLOR_PANEL_BG')}; "
            f"border: 1px solid {theme.color('COLOR_ROW_BORDER')}; border-radius: 8px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(5)

        self.caption = CaptionLabel("最终顺序（从左到右，越靠前越优先）", self)
        self.caption.setTextColor(
            theme.light_color("COLOR_TEXT_TERTIARY"), theme.dark_color("COLOR_TEXT_TERTIARY")
        )
        layout.addWidget(self.caption)

        self.flow_host = QWidget(self)
        self.flow = FlowLayout(self.flow_host, needAni=False, isTight=False)
        self.flow.setContentsMargins(0, 0, 0, 0)
        self.flow.setHorizontalSpacing(2)
        self.flow.setVerticalSpacing(5)
        layout.addWidget(self.flow_host)

        self.order = []
        self.pills = []
        self.set_order(order)

    def set_order(self, order):
        self.order = list(order)
        # removeAllWidgets() 只摘出布局项，旧控件仍留在 flow_host 上并与新项重叠。
        # 逐项取出后立即隐藏并脱离父级，再 deleteLater，切换预设时不会出现重影。
        while self.flow.count():
            old = self.flow.takeAt(0)
            if old is not None:
                old.hide()
                old.setParent(None)
                old.deleteLater()
        self.pills = []
        for index, item in enumerate(self.order):
            token = _PreviewToken(item, index != len(self.order) - 1, self.flow_host)
            self.pills.append(token.pill)
            self.flow.addWidget(token)
        self.flow_host.adjustSize()
        self.flow_host.updateGeometry()
        self.adjustSize()


class _AccountCard(QWidget):
    """单个账号的配置卡片：放置下拉 + 预设下拉 + 完整顺序预览。"""

    def __init__(self, account, role, settings, parent=None):
        super().__init__(parent)
        self.account = account
        self._syncing = False
        self._warnings = []
        self._order = list(settings["priority"])
        preset = Task_Lib.jiejie_priority_preset(self._order)
        self._last_preset_text = preset or js.CUSTOM_ORDER_LABEL
        self._ignore_next_activated = False

        title = f"{account}（{role}）" if role else account
        self.header = HeaderCardWidget(title, self)
        # 便于测试与外部读取卡片标题（与 HeaderCardWidget 的属性同名）
        self.headerLabel = self.header.headerLabel
        self.header.headerView.setFixedHeight(CARD_HEADER_HEIGHT)
        self.header.viewLayout.setContentsMargins(24, CARD_VIEW_MARGIN_V, 24, CARD_VIEW_MARGIN_V)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.header)

        content = QVBoxLayout()
        content.setSpacing(theme.SPACE_MD)

        # ---- 第一行：优先放置结界卡 + 寄养优先类型 ----
        row = QHBoxLayout()
        row.setSpacing(theme.SPACE_MD)

        card_label = BodyLabel("优先放置结界卡", self)
        card_label.setFixedWidth(CARD_LABEL_WIDTH)
        row.addWidget(card_label)

        self.card_combo = ComboBox(self)
        self.card_combo.addItems(list(js.CARD_OPTIONS))
        self.card_combo.setCurrentText(settings["card"])
        self.card_combo.setFixedSize(COMBO_WIDTH, COMBO_HEIGHT)
        row.addWidget(self.card_combo)
        row.addSpacing(theme.SPACE_XL)

        priority_label = BodyLabel("寄养优先类型", self)
        priority_label.setFixedWidth(CARD_LABEL_WIDTH)
        row.addWidget(priority_label)

        self.priority_combo = ComboBox(self)
        self.priority_combo.addItems(list(js.PRESET_OPTIONS) + [js.CUSTOM_ORDER_LABEL])
        self.priority_combo.setCurrentText(self._last_preset_text)
        self.priority_combo.setFixedSize(PRESET_COMBO_WIDTH, COMBO_HEIGHT)
        row.addWidget(self.priority_combo)
        row.addStretch()
        content.addLayout(row)

        self.order_preview = _OrderPreview(self._order, self)
        content.addWidget(self.order_preview)
        self.header.viewLayout.addLayout(content)

        self.priority_combo.currentIndexChanged.connect(self._on_priority_changed)
        # 已经显示「自定义顺序…」时再次点选它，currentIndexChanged 不会发出；
        # activated 用来覆盖这种「重开编辑」的交互。切换预设时它会重复到达，
        # 用 _ignore_next_activated 把 currentIndexChanged 已经处理过的那次让掉。
        self.priority_combo.activated.connect(self._on_priority_activated)

    # ---- 联动 ----

    def _on_priority_changed(self, _index=None):
        if self._syncing:
            return
        text = self.priority_combo.currentText()
        if text == js.CUSTOM_ORDER_LABEL:
            self._ignore_next_activated = True
            self._open_custom_dialog()
        elif text in js.PRIORITY_PRESETS:
            self._apply_order(js.PRIORITY_PRESETS[text])

    def _on_priority_activated(self, _index=None):
        if self._ignore_next_activated:
            self._ignore_next_activated = False
            return
        if self.priority_combo.currentText() == js.CUSTOM_ORDER_LABEL:
            self._open_custom_dialog()

    def _set_combo_text(self, text):
        self._syncing = True
        try:
            self.priority_combo.setCurrentText(text)
        finally:
            self._syncing = False

    def _apply_order(self, order):
        self._order = list(order)
        self.order_preview.set_order(self._order)
        preset = Task_Lib.jiejie_priority_preset(self._order)
        text = preset or js.CUSTOM_ORDER_LABEL
        self._last_preset_text = text
        self._set_combo_text(text)

    def _open_custom_dialog(self):
        previous_text = self._last_preset_text
        # MessageBoxBase 会把自身尺寸设成 parent 的尺寸；parent 若是账号卡片，
        # 弹窗只有卡片高，12 行会被压叠。必须挂到设置弹窗这个顶层窗口上。
        dialog = JiejieOrderDialog(self._order, self.window())
        if dialog.exec():
            self._apply_order(dialog.values())
        else:
            # 取消：恢复到选择前的下拉状态，预览保持原顺序不变。
            self._set_combo_text(previous_text)

    # ---- 取值 ----

    def values(self):
        return {
            "card": self.card_combo.currentText(),
            "priority": list(self._order),
        }


class _OrderRow(QFrame):
    """自定义顺序弹窗里的一行：名次 + 类型/收益 + 上移/下移。"""

    def __init__(self, index, item, total, on_up, on_down, parent=None):
        super().__init__(parent)
        self.item = item
        self.setObjectName("orderRow")
        self.setFixedHeight(32)
        self.setStyleSheet(
            f"QFrame#orderRow {{ background-color: {theme.color('COLOR_PANEL_BG')}; "
            f"border: 1px solid {theme.color('COLOR_ROW_BORDER')}; border-radius: 6px; }}"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 6, 0)
        layout.setSpacing(8)

        self.rank_label = QLabel(str(index + 1), self)
        self.rank_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rank_label.setFixedWidth(22)
        _style_text_label(self.rank_label, "COLOR_TEXT_TERTIARY")
        layout.addWidget(self.rank_label)

        dot = QLabel("●", self)
        dot.setFixedWidth(12)
        dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dot.setStyleSheet(
            f"color: {theme.color('COLOR_ACCENT' if Task_Lib.jiejie_item_type(item) == '太鼓' else 'COLOR_STATUS_DONE')}; "
            "font-size: 8pt; background: transparent;"
        )
        layout.addWidget(dot)

        self.name_label = QLabel(
            f"{Task_Lib.jiejie_item_type(item)} {Task_Lib.jiejie_item_value(item)}", self
        )
        _style_text_label(self.name_label, "COLOR_TEXT_PRIMARY")
        self.name_label.setStyleSheet(
            f"color: {theme.color('COLOR_TEXT_PRIMARY')}; font-size: 10.5pt; font-weight: 600; background: transparent;"
        )
        layout.addWidget(self.name_label)
        layout.addStretch()

        self.up_button = TransparentToolButton(self)
        self.up_button.setIcon(FluentIcon.UP.icon())
        self.up_button.setFixedSize(28, 28)
        self.up_button.setEnabled(index > 0)
        self.up_button.setToolTip("上移")
        self.up_button.clicked.connect(on_up)
        layout.addWidget(self.up_button)

        self.down_button = TransparentToolButton(self)
        self.down_button.setIcon(FluentIcon.DOWN.icon())
        self.down_button.setFixedSize(28, 28)
        self.down_button.setEnabled(index < total - 1)
        self.down_button.setToolTip("下移")
        self.down_button.clicked.connect(on_down)
        layout.addWidget(self.down_button)


class JiejieOrderDialog(MessageBoxBase):
    """自定义寄养顺序：12 项任意排列，上下移动调整，确定时校验完整无重复。"""

    def __init__(self, order, parent=None):
        super().__init__(parent)
        self._order = list(order)

        self.titleLabel = SubtitleLabel("编辑寄养顺序", self)
        self.viewLayout.addWidget(self.titleLabel)

        hint = CaptionLabel(
            "越靠上越优先。上下移动可调整 12 项收益的先后；确定时会校验完整且不重复。", self
        )
        hint.setWordWrap(True)
        hint.setTextColor(
            theme.light_color("COLOR_TEXT_TERTIARY"), theme.dark_color("COLOR_TEXT_TERTIARY")
        )
        self.viewLayout.addWidget(hint)

        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(4)
        self.viewLayout.addLayout(self.rows_layout)

        tail_row = QHBoxLayout()
        tail_row.addWidget(
            CaptionLabel("这份顺序会直接显示在主界面的「最终顺序」中。", self)
        )
        tail_row.addStretch()
        self.reset_button = PushButton("恢复默认", self)
        self.reset_button.clicked.connect(lambda: self._set_order(js.DEFAULT_PRIORITY))
        tail_row.addWidget(self.reset_button)
        self.viewLayout.addLayout(tail_row)

        self.yesButton.setText("确定")
        self.cancelButton.setText("取消")
        self.widget.setMinimumWidth(620)
        self.viewLayout.setSpacing(7)
        self.viewLayout.setContentsMargins(24, 16, 24, 12)
        self.buttonGroup.setFixedHeight(BUTTON_GROUP_HEIGHT)
        self.buttonLayout.setContentsMargins(24, 12, 24, 12)

        self.rows = []
        self._rebuild_rows()

    def _set_order(self, order):
        self._order = list(order)
        self._rebuild_rows()

    def _rebuild_rows(self):
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.rows = []
        total = len(self._order)
        for index, item in enumerate(self._order):
            row = _OrderRow(
                index,
                item,
                total,
                lambda _checked=False, i=index: self._move(i, -1),
                lambda _checked=False, i=index: self._move(i, 1),
                self,
            )
            self.rows_layout.addWidget(row)
            self.rows.append(row)

    def _move(self, index, delta):
        target = index + delta
        if target < 0 or target >= len(self._order):
            return
        self._order[index], self._order[target] = self._order[target], self._order[index]
        self._rebuild_rows()

    def values(self):
        return list(self._order)

    def validate(self):
        valid = (
            len(self._order) == js.PRIORITY_COUNT
            and len(set(self._order)) == js.PRIORITY_COUNT
            and set(self._order) == set(js.PRIORITY_OPTIONS)
        )
        if valid:
            return True
        QMessageBox.warning(
            self,
            "顺序无效",
            "自定义顺序必须包含全部 12 项且不能重复。",
        )
        return False


class JiejieSettingsDialog(MessageBoxBase):
    """结界养成配置弹窗；确定后由 ``validate()`` 直接落盘"""

    # 保存成功后主窗口用它写一行控制台反馈，不再写死寮三十文案
    SAVED_MESSAGE = "结界养成设置已保存到 config/Setting.yml"

    def __init__(self, parent=None):
        super().__init__(parent)

        current = js.load_jiejie_settings()

        self.titleLabel = SubtitleLabel("结界养成设置", self)
        self.viewLayout.addWidget(self.titleLabel)

        self.hint_label = CaptionLabel(
            "按账号分别配置；下拉可选预设或自定义 12 项顺序，下方「最终顺序」即运行时实际选卡顺序。", self
        )
        self.hint_label.setWordWrap(True)
        self.hint_label.setTextColor(
            theme.light_color("COLOR_TEXT_TERTIARY"), theme.dark_color("COLOR_TEXT_TERTIARY")
        )
        self.viewLayout.addWidget(self.hint_label)

        # 一个账号一张卡片，竖排；账号只有两个时正好一屏看完，
        # 账号变多只是变高（用户已确认先不考虑多账号场景）。
        self.cards = []
        for account in current["accounts"]:
            card = _AccountCard(
                account,
                current["roles"].get(account),
                current["settings"][account],
                self,
            )
            self.viewLayout.addWidget(card)
            self.cards.append(card)

        # 打开时若有回落，直接告诉用户改了什么，避免「我明明设过」的困惑
        if current["warnings"]:
            self.warning_label = CaptionLabel("；".join(current["warnings"]), self)
            self.warning_label.setWordWrap(True)
            self.warning_label.setTextColor(
                theme.light_color("COLOR_LOG_SKIP"), theme.dark_color("COLOR_LOG_SKIP")
            )
            self.viewLayout.addWidget(self.warning_label)

        self.yesButton.setText("保存")
        self.cancelButton.setText("取消")
        self.widget.setMinimumWidth(680)

        # 纵向留白整体收紧一档，给钉死高度的下拉腾出空间。
        self.viewLayout.setSpacing(theme.SPACE_MD)
        self.viewLayout.setContentsMargins(24, VIEW_MARGIN_V, 24, VIEW_MARGIN_V)
        self.buttonGroup.setFixedHeight(BUTTON_GROUP_HEIGHT)
        self.buttonLayout.setContentsMargins(24, 12, 24, 12)

    def values(self):
        """当前弹窗里全部账号的配置，结构直接喂给 ``save_jiejie_settings``"""
        return {card.account: card.values() for card in self.cards}

    def validate(self):
        """点「保存」时调用；写盘失败就弹提示并保持弹窗打开，方便重试"""
        if js.save_jiejie_settings(self.values()):
            return True

        QMessageBox.warning(
            self,
            "保存失败",
            "无法写入 config/Setting.yml。\n\n"
            "请检查文件是否被设为只读、目录是否可写；"
            "若配置文件已损坏，请先手动修复再保存。",
        )
        return False
