"""Вопрос о бездействии (П2 · 04 / 04б / 04в / 04г, ФТ-9, гипотеза H02).

Пользователь вернулся к компьютеру, а таймер шел: «Вас не было 23 минуты. Чем это
было?» Ответы: «Это была работа», «Перерыв», «Частично» (сколько учесть — 04б),
«Другая задача» (переназначить интервал — 04г), «Решить позже» — интервал остается
спорным в итоге дня. Несколько отсутствий подряд — один вопрос со списком (04в).

IdleActions — связь диалогов с сервисом: открывает нужный диалог, применяет ответ,
сообщает об изменении (changed). Диалоги открываются через подменяемую open_dialog
(в тестах — сценарий), как в HistoryActions.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from enum import StrEnum

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.core.ui.controls import Button, Note
from app.core.ui.dialog import ModalDialog
from app.core.ui.forms import SegmentedControl, TaskSelect, TextField
from app.core.ui.icons import pixmap
from app.core.ui.theme import set_role, theme
from app.core.ui.widgets import text
from app.timetracking.errors import TimeTrackingError
from app.timetracking.formatting import format_duration, plural
from app.timetracking.idle import CameBack, IdleInfo
from app.timetracking.intervals import local_tz
from app.timetracking.models import IdleResolution
from app.timetracking.module import TimeTracking
from app.timetracking.ui.controller import TimerController
from app.timetracking.ui.unfinished_dialog import time_of_day_in_session

LATER_HINT = "Без ответа интервал останется спорным в итоге дня"


def minutes_phrase(seconds: float) -> str:
    """«23 минуты» (не меньше минуты)."""
    return plural(max(1, round(seconds / 60)), "минуту", "минуты", "минут")


def minutes_of(seconds: float) -> str:
    """«из 23 минут», «из 21 минуты» — родительный падеж после «из»."""
    count = max(1, round(seconds / 60))
    one = count % 10 == 1 and count % 100 != 11
    return f"{count} {'минуты' if one else 'минут'}"


def idle_duration(seconds: float) -> str:
    """«23 мин»: длительность отсутствия в минутах, как в заголовке (не меньше минуты)."""
    return format_duration(max(1, round(seconds / 60)) * 60)


def idle_title(seconds: float) -> str:
    return f"Вас не было {minutes_phrase(seconds)}"


def span_text(info: IdleInfo, tz: tzinfo | None) -> str:
    start = info.started_at.astimezone(tz)
    end = info.end_or(info.started_at).astimezone(tz)
    return f"{start:%H:%M}–{end:%H:%M}"


@dataclass(frozen=True)
class Answer:
    resolution: IdleResolution
    split_at: datetime | None = None
    target_task_id: int | None = None

    def summary(self) -> str:
        return {
            IdleResolution.WORK: "Работа",
            IdleResolution.BREAK: "Перерыв",
            IdleResolution.PARTIAL: "Частично",
            IdleResolution.OTHER_TASK: "Другая задача",
        }.get(self.resolution, "")


@dataclass(frozen=True)
class TaskOption:
    task_id: int
    name: str
    project_name: str
    color: str

    @property
    def label(self) -> str:
        return f"{self.name} · {self.project_name}"


class Choice(StrEnum):
    """Что выбрали в главном вопросе (04): часть ответов требует второго шага."""

    WORK = "work"
    BREAK = "break"
    PARTIAL = "partial"
    OTHER = "other"
    LATER = "later"


# --- шкала ---


class IdleBar(QWidget):
    """Шкала: работа до ухода — цветом проекта, отсутствие — data/disputed,
    после возвращения — снова цветом проекта (П2 · 04)."""

    def __init__(
        self, start: datetime, idle_from: datetime, idle_to: datetime, end: datetime,
        color: str, parent=None,
    ) -> None:  # fmt: skip
        super().__init__(parent)
        self.setFixedHeight(24)
        self._points = (start, idle_from, idle_to, end)
        self._color = color
        theme().changed.connect(self.update)

    def shares(self) -> tuple[float, float, float]:
        start, idle_from, idle_to, end = self._points
        total = max((end - start).total_seconds(), 1)
        return (
            max((idle_from - start).total_seconds(), 0) / total,
            max((idle_to - idle_from).total_seconds(), 0) / total,
            max((end - idle_to).total_seconds(), 0) / total,
        )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        t = theme()
        colors = (f"project/{self._color}", "data/disputed", f"project/{self._color}")
        x = 0.0
        width = self.width()
        for share, token in zip(self.shares(), colors, strict=True):
            if share <= 0:
                continue
            w = width * share
            color = QColor(t.color(token))
            if token == "data/disputed":
                color.setAlphaF(0.55)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(x + 1, 0, max(w - 2, 4), self.height()), 6, 6)
            x += w
        painter.end()


class SplitBar(QWidget):
    """Шкала «Частично» (04б): работа — цветом бренда, перерыв — data/idle."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(24)
        self.share = 0.5
        theme().changed.connect(self.update)

    def set_share(self, share: float) -> None:
        self.share = min(max(share, 0.0), 1.0)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        t = theme()
        rect = QRectF(self.rect())
        painter.setBrush(QColor(t.color("data/idle")))
        painter.drawRoundedRect(rect, 6, 6)
        if self.share > 0:
            work = QRectF(rect)
            work.setWidth(max(rect.width() * self.share, 8))
            painter.setBrush(QColor(t.color("bg/brand")))
            painter.drawRoundedRect(work, 6, 6)
        painter.end()


def dot_label(caption: str, token: str) -> QWidget:
    item = QWidget()
    layout = QHBoxLayout(item)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    dot = QFrame()
    dot.setFixedSize(8, 8)
    dot.setStyleSheet(f"background: {theme().color(token)}; border-radius: 4px;")
    layout.addWidget(dot)
    item.label = text(caption, "body-medium")
    layout.addWidget(item.label)
    return item


def scale_row(*labels: str) -> QHBoxLayout:
    row = QHBoxLayout()
    for index, label in enumerate(labels):
        if index:
            row.addStretch(1)
        row.addWidget(text(label, "caption"))
    return row


# --- плитка ответа ---


class ChoiceTile(QFrame):
    """Вариант ответа 04: значок, заголовок и пояснение; срабатывает по щелчку,
    Enter или пробелу. Оформление — как у Option card."""

    clicked = Signal()

    def __init__(self, icon: str, icon_token: str, title: str, caption: str, parent=None):
        super().__init__(parent)
        self.setObjectName("OptionCard")
        set_role(self, "checked", "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        glyph = QLabel()
        glyph.setPixmap(pixmap(icon, theme().color(icon_token), 20))
        layout.addWidget(glyph, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.title = text(title, "body-medium")
        self.caption = text(caption, "caption-secondary")
        self.caption.setWordWrap(True)
        texts.addWidget(self.title)
        texts.addWidget(self.caption)
        layout.addLayout(texts, 1)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:
        set_role(self, "checked", "true")
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        set_role(self, "checked", "false")
        super().focusOutEvent(event)


# --- 04: «Вас не было N минут» ---


class IdleDialog(ModalDialog):
    """Один интервал. Результат — choice; «Работа» и «Перерыв» сразу окончательны,
    «Частично» и «Другая задача» требуют второго шага (IdleActions)."""

    def __init__(
        self,
        parent: QWidget | None,
        info: IdleInfo,
        now: datetime,
        tz: tzinfo | None,
        context_start: datetime | None = None,
    ) -> None:
        seconds = info.seconds(now)
        super().__init__(
            parent,
            idle_title(seconds),
            f"Таймер «{info.task_name}» продолжал идти. Чем это было?",
            icon="clock",
            tone="warning",
            width=520,
        )
        self.subtitle_label.setWordWrap(True)
        self.info = info
        self.choice = Choice.LATER
        end = info.end_or(now)
        start = context_start or info.started_at
        start = min(start, info.started_at)
        self.bar = IdleBar(start, info.started_at, end, max(now, end), info.project_color)
        bar_box = QVBoxLayout()
        bar_box.setSpacing(6)
        bar_box.addWidget(self.bar)
        labels = [f"{t.astimezone(tz):%H:%M}" for t in (start, info.started_at, end)]
        if start >= info.started_at:
            labels = labels[1:]
        bar_box.addLayout(scale_row(*labels, "сейчас"))
        self.body.addLayout(bar_box)

        grid = QGridLayout()
        grid.setSpacing(8)
        duration = idle_duration(seconds)
        self.work = ChoiceTile("check", "icon/positive", "Это была работа",
                               f"Учесть все {duration}")  # fmt: skip
        self.pause = ChoiceTile("pause", "icon/secondary", "Перерыв", "Исключить из учёта")
        self.partial = ChoiceTile("scissors", "icon/brand", "Частично",
                                  "Выбрать, сколько учесть")  # fmt: skip
        self.other = ChoiceTile("folder", "icon/brand", "Другая задача",
                                "Отнести к другой задаче")  # fmt: skip
        for index, (tile, choice) in enumerate(
            (
                (self.work, Choice.WORK),
                (self.pause, Choice.BREAK),
                (self.partial, Choice.PARTIAL),
                (self.other, Choice.OTHER),
            )
        ):
            tile.clicked.connect(lambda c=choice: self.choose(c))
            grid.addWidget(tile, index // 2, index % 2)
        self.body.addLayout(grid)

        self.later = Button("Решить позже", "ghost")
        self.later.clicked.connect(self.reject)
        self.footer_start.addWidget(self.later)
        hint = text(LATER_HINT, "caption")
        self.footer_end.addWidget(hint)

    def choose(self, choice: Choice) -> None:
        self.choice = choice
        self.accept()

    def submit(self) -> None:
        """Enter без выбора ничего не решает (нужен явный ответ)."""


# --- 04б: «Сколько из N минут было работой?» ---


class PartialDialog(ModalDialog):
    def __init__(self, parent: QWidget | None, info: IdleInfo, tz: tzinfo | None) -> None:
        end = info.end_or(info.started_at)
        total = (end - info.started_at).total_seconds()
        super().__init__(
            parent,
            f"Сколько из {minutes_of(total)} было работой?",
            f"{span_text(info, tz)} · {info.task_name}",
            icon="scissors",
            width=520,
        )
        self.info = info
        self._tz = tz
        self._total = total
        self.split_at: datetime | None = None

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, max(int(total) - 1, 1))
        self.slider.setSingleStep(60)
        self.slider.setPageStep(300)
        self._style_slider()
        theme().changed.connect(self._style_slider)
        self.body.addWidget(self.slider)
        legend = QHBoxLayout()
        self.work_label = dot_label("", "bg/brand")
        self.break_label = dot_label("", "data/idle")
        legend.addWidget(self.work_label)
        legend.addStretch(1)
        legend.addWidget(self.break_label)
        self.body.addLayout(legend)
        bar_box = QVBoxLayout()
        bar_box.setSpacing(6)
        self.bar = SplitBar()
        bar_box.addWidget(self.bar)
        self.scale = scale_row(
            f"{info.started_at.astimezone(tz):%H:%M}", f"{end.astimezone(tz):%H:%M}"
        )
        bar_box.addLayout(self.scale)
        self.body.addLayout(bar_box)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.time = TextField("Работа закончилась в", "ЧЧ:ММ")
        self.time.setFixedWidth(180)
        row.addWidget(self.time)
        row.addWidget(text("или передвиньте ползунок", "caption"), 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        self.body.addLayout(row)

        back = Button("Назад", "ghost")
        back.clicked.connect(self.reject)
        self.footer_start.addWidget(back)
        self.save_button = Button("Сохранить", "primary")
        self.save_button.clicked.connect(self.submit)
        self.footer_end.addWidget(self.save_button)

        self.slider.valueChanged.connect(self._on_slider)
        self.time.line.textEdited.connect(self._on_time)
        # по умолчанию — половина интервала, с точностью до минуты
        half = info.started_at + timedelta(seconds=total / 2)
        self.set_split(half.replace(second=0) if total >= 120 else half)

    def _style_slider(self) -> None:
        """Компонент Slider макета: дорожка bg/muted, пройденная часть и обводка
        ручки — bg/brand, ручка — bg/app."""
        t = theme()
        self.slider.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 4px; background: {t.color('bg/muted')};"
            " border-radius: 2px; }"
            f"QSlider::sub-page:horizontal {{ background: {t.color('bg/brand')};"
            " border-radius: 2px; }"
            f"QSlider::handle:horizontal {{ background: {t.color('bg/app')};"
            f" border: 2px solid {t.color('bg/brand')}; width: 14px; height: 14px;"
            " margin: -7px 0; border-radius: 9px; }"
        )

    def set_split(self, moment: datetime) -> None:
        offset = (moment - self.info.started_at).total_seconds()
        self.slider.blockSignals(True)
        self.slider.setValue(int(min(max(offset, 1), max(self._total - 1, 1))))
        self.slider.blockSignals(False)
        self._update(self.info.started_at + timedelta(seconds=self.slider.value()))
        self.time.set_value(f"{self._current.astimezone(self._tz):%H:%M}")

    def _on_slider(self, value: int) -> None:
        self._update(self.info.started_at + timedelta(seconds=value))
        self.time.set_value(f"{self._current.astimezone(self._tz):%H:%M}")
        self.time.set_error(None)

    def _on_time(self, _value: str) -> None:
        try:
            moment = self._parse()
        except ValueError:
            return
        self.slider.blockSignals(True)
        self.slider.setValue(int((moment - self.info.started_at).total_seconds()))
        self.slider.blockSignals(False)
        self._update(moment)

    def _update(self, moment: datetime) -> None:
        self._current = moment
        work = (moment - self.info.started_at).total_seconds()
        self.work_label.label.setText(f"Работа · {format_duration(work)}")
        self.break_label.label.setText(f"Перерыв · {format_duration(self._total - work)}")
        self.bar.set_share(work / self._total if self._total else 0)

    def _parse(self) -> datetime:
        end = self.info.end_or(self.info.started_at)
        moment = time_of_day_in_session(self.time.value(), self.info.started_at, end, self._tz)
        if moment >= end:
            raise ValueError("Время должно быть раньше возвращения")
        return moment

    def submit(self) -> None:
        text_value = f"{self._current.astimezone(self._tz):%H:%M}"
        if self.time.value().strip() == text_value:
            moment = self._current  # из ползунка — с точностью до секунды
        else:
            try:
                moment = self._parse()
            except ValueError as exc:
                self.time.set_error(str(exc))
                return
        self.split_at = moment
        self.accept()


# --- 04г: «Отнести N минут к другой задаче» ---


class OtherTaskDialog(ModalDialog):
    def __init__(
        self, parent: QWidget | None, info: IdleInfo, tasks: list[TaskOption], tz: tzinfo | None
    ) -> None:
        end = info.end_or(info.started_at)
        total = (end - info.started_at).total_seconds()
        super().__init__(
            parent,
            f"Отнести {minutes_phrase(total)} к другой задаче",
            f"{span_text(info, tz)} · сейчас записано на «{info.task_name}»",
            icon="folder",
            width=520,
        )
        self.subtitle_label.setWordWrap(True)
        self.info = info
        self._tz = tz
        self.target_task_id: int | None = None
        self.split_at: datetime | None = None

        self.task = TaskSelect([(t.task_id, t.label) for t in tasks])
        field = QVBoxLayout()
        field.setSpacing(6)
        field.addWidget(text("Задача", "label"))
        field.addWidget(self.task)
        self.task_error = text("", "error")
        self.task_error.setVisible(False)
        field.addWidget(self.task_error)
        self.body.addLayout(field)

        amount = QVBoxLayout()
        amount.setSpacing(6)
        amount.addWidget(text("Сколько отнести", "label"))
        self.amount = SegmentedControl(
            [("all", f"Все {idle_duration(total)}"), ("part", "Часть…")], "all"
        )
        amount_row = QHBoxLayout()
        amount_row.addWidget(self.amount)
        amount_row.addStretch(1)
        amount.addLayout(amount_row)
        self.until = TextField("", "ЧЧ:ММ", "До какого времени отнести; остаток — прежней задаче")
        self.until.setVisible(False)
        amount.addWidget(self.until)
        self.body.addLayout(amount)
        self.amount.changed.connect(lambda key: self.until.setVisible(key == "part"))
        self.body.addWidget(
            Note("Итог дня не изменится — меняется только распределение по задачам.")
        )

        back = Button("Назад", "ghost")
        back.clicked.connect(self.reject)
        self.footer_start.addWidget(back)
        self.save_button = Button("Отнести", "primary", icon="check")
        self.save_button.clicked.connect(self.submit)
        self.footer_end.addWidget(self.save_button)
        if not tasks:
            self.task_error.setText("Других задач нет — создайте задачу в разделе «Проекты»")
            self.task_error.setVisible(True)
            self.save_button.setEnabled(False)

    def submit(self) -> None:
        task_id = self.task.task_id()
        if task_id is None:
            return
        split_at = None
        if self.amount.value() == "part":
            end = self.info.end_or(self.info.started_at)
            try:
                split_at = time_of_day_in_session(
                    self.until.value(), self.info.started_at, end, self._tz
                )
                if split_at >= end:
                    raise ValueError("Время должно быть раньше возвращения")
            except ValueError as exc:
                self.until.set_error(str(exc))
                return
        self.target_task_id = task_id
        self.split_at = split_at
        self.accept()


# --- 04в: несколько отсутствий ---


class AbsenceRow(QFrame):
    """Строка отсутствия: время, задача и ответ (Работа / Перерыв / Частично / Другая…)."""

    changed = Signal()

    def __init__(self, info: IdleInfo, tz: tzinfo | None, ask_detail, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Kpi")
        self.info = info
        self.answer: Answer | None = None
        self._ask_detail = ask_detail  # (info, choice) → Answer | None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)
        seconds = info.seconds(info.started_at)
        layout.addWidget(text(f"{span_text(info, tz)} · {idle_duration(seconds)}", "body"))
        self.caption = text("", "caption")
        layout.addWidget(self.caption)
        self.segments = SegmentedControl(
            [
                ("work", "Работа"),
                ("break", "Перерыв"),
                ("partial", "Частично"),
                ("other", "Другая…"),
            ],  # fmt: skip
            compact=True,
        )
        self._clear_segments()
        self.segments.changed.connect(self._on_segment)
        row = QHBoxLayout()
        row.addWidget(self.segments)
        row.addStretch(1)
        layout.addLayout(row)
        self._sync()

    def set_answer(self, answer: Answer | None) -> None:
        self.answer = answer
        if answer is None:
            self._clear_segments()
        else:
            key = {
                IdleResolution.WORK: "work",
                IdleResolution.BREAK: "break",
                IdleResolution.PARTIAL: "partial",
                IdleResolution.OTHER_TASK: "other",
            }[answer.resolution]
            self.segments.set_value(key)
        self._sync()
        self.changed.emit()

    def _on_segment(self, key: str) -> None:
        if key == "work":
            self.set_answer(Answer(IdleResolution.WORK))
        elif key == "break":
            self.set_answer(Answer(IdleResolution.BREAK))
        else:
            choice = Choice.PARTIAL if key == "partial" else Choice.OTHER
            answer = self._ask_detail(self.info, choice)
            self.set_answer(answer if answer is not None else self.answer)

    def _clear_segments(self) -> None:
        group = self.segments._group
        group.setExclusive(False)
        for button in self.segments.buttons.values():
            button.setChecked(False)
        group.setExclusive(True)

    def _sync(self) -> None:
        pending = self.answer is None
        set_role(self, "historyRow", "long" if pending else "")
        set_role(self.caption, "role", "caption-warning" if pending else "caption")
        self.caption.setText("ещё не решено" if pending else self.info.task_name)


class MultiIdleDialog(ModalDialog):
    def __init__(
        self, parent: QWidget | None, infos: list[IdleInfo], tz: tzinfo | None, ask_detail
    ) -> None:
        super().__init__(
            parent,
            f"Пока вас не было — {plural(len(infos), 'отсутствие', 'отсутствия', 'отсутствий')}",
            "Таймер шёл всё это время. Ответьте сразу на все или по каждому.",
            icon="clock",
            tone="warning",
            width=560,
            scrollable=True,
        )
        self.subtitle_label.setWordWrap(True)
        bulk = QHBoxLayout()
        bulk.setSpacing(8)
        bulk.addWidget(text("Отметить все:", "body-secondary"))
        self.all_work = Button("Всё — работа", "secondary")
        self.all_break = Button("Всё — перерыв", "secondary")
        bulk.addWidget(self.all_work)
        bulk.addWidget(self.all_break)
        bulk.addStretch(1)
        self.body.addLayout(bulk)
        self.rows = [AbsenceRow(info, tz, ask_detail) for info in infos]
        for row in self.rows:
            self.body.addWidget(row)
        self.all_work.clicked.connect(lambda: self._mark_all(IdleResolution.WORK))
        self.all_break.clicked.connect(lambda: self._mark_all(IdleResolution.BREAK))

        later = Button("Решить позже", "ghost")
        later.clicked.connect(self.reject)
        self.footer_start.addWidget(later)
        self.save_button = Button("Сохранить ответы", "primary", icon="check")
        self.save_button.clicked.connect(self.submit)
        self.footer_end.addWidget(self.save_button)

    def answers(self) -> dict[int, Answer]:
        return {row.info.id: row.answer for row in self.rows if row.answer is not None}

    def _mark_all(self, resolution: IdleResolution) -> None:
        for row in self.rows:
            row.set_answer(Answer(resolution))

    def submit(self) -> None:
        self.accept()


# --- связь с сервисом ---


def exec_dialog(dialog: QDialog) -> int:
    return dialog.exec()


ToastFn = Callable[[str, str, list[tuple[str, Callable[[], None]]]], None]


class IdleActions(QObject):
    """Обработчик возвращения: задает вопрос, применяет ответы, показывает
    уведомление после автопаузы. Подключается к сигналам TimerController."""

    changed = Signal()

    def __init__(
        self,
        tt: TimeTracking,
        controller: TimerController,
        parent_widget: Callable[[], QWidget | None],
        open_dialog: Callable[[QDialog], int] = exec_dialog,
        show_toast: ToastFn | None = None,
        bring_to_front: Callable[[], None] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._tt = tt
        self._controller = controller
        self._parent = parent_widget
        self.open_dialog = open_dialog
        self._show_toast = show_toast
        self._bring_to_front = bring_to_front
        self._dialog: QDialog | None = None
        self._ask_again = False
        self.last_error: str | None = None
        controller.idle_returned.connect(self.on_returned)
        controller.idle_auto_paused.connect(self.on_auto_paused)
        controller.idle_started.connect(lambda _event: self.changed.emit())

    def tz(self) -> tzinfo:
        return local_tz(self._tt.tz())

    # --- сигналы контроллера ---

    def on_returned(self, _info: IdleInfo) -> None:
        self.changed.emit()
        if self._dialog is not None:
            # вопрос уже открыт, а пользователь снова отходил: один вопрос обо всем
            self._ask_again = True
            self._dialog.reject()
            return
        if self._bring_to_front is not None:
            self._bring_to_front()
        self.ask()

    def on_auto_paused(self, event: CameBack) -> None:
        self.changed.emit()
        if self._show_toast is None:
            return
        since = event.since.astimezone(self.tz())
        self._show_toast(
            "Учёт на паузе",
            f"Вас не было {minutes_phrase(event.seconds)} — таймер остановился в {since:%H:%M}.",
            [("Продолжить учёт", self._controller.resume)],
        )

    # --- вопрос ---

    def pending(self) -> list[IdleInfo]:
        """Спорные интервалы, на которые уже можно ответить (пользователь вернулся)."""
        return [i for i in self._tt.idle.pending() if i.ended_at is not None]

    def ask(self, infos: list[IdleInfo] | None = None) -> None:
        """Задать вопрос о спорных интервалах (все или переданные)."""
        while True:
            self._ask_again = False
            current = infos if infos is not None else self.pending()
            current = [i for i in current if i.ended_at is not None]
            if not current:
                return
            if len(current) == 1:
                self._ask_one(current[0])
            else:
                self._ask_many(current)
            if not self._ask_again:
                return
            infos = None

    def _ask_one(self, info: IdleInfo) -> None:
        while True:
            dialog = IdleDialog(self._parent(), info, self._tt.clock.now(), self.tz(),
                                self._context_start(info))  # fmt: skip
            if not self._open(dialog):
                return
            if dialog.choice is Choice.WORK:
                self.apply(info, Answer(IdleResolution.WORK))
                return
            if dialog.choice is Choice.BREAK:
                self.apply(info, Answer(IdleResolution.BREAK))
                return
            answer = self.ask_detail(info, dialog.choice)
            if answer is not None:
                self.apply(info, answer)
                return
            if self._ask_again:
                return
            # «Назад» — снова главный вопрос

    def _ask_many(self, infos: list[IdleInfo]) -> None:
        dialog = MultiIdleDialog(self._parent(), infos, self.tz(), self.ask_detail)
        if not self._open(dialog):
            return
        for info in infos:
            answer = dialog.answers().get(info.id)
            if answer is not None:
                self.apply(info, answer)

    def ask_detail(self, info: IdleInfo, choice: Choice) -> Answer | None:
        """Второй шаг: «Частично» (04б) или «Другая задача» (04г)."""
        if choice is Choice.PARTIAL:
            dialog = PartialDialog(self._parent(), info, self.tz())
            if self._open(dialog) and dialog.split_at is not None:
                return Answer(IdleResolution.PARTIAL, split_at=dialog.split_at)
            return None
        dialog = OtherTaskDialog(self._parent(), info, self.task_options(info), self.tz())
        if self._open(dialog) and dialog.target_task_id is not None:
            return Answer(IdleResolution.OTHER_TASK, dialog.split_at, dialog.target_task_id)
        return None

    def task_options(self, info: IdleInfo) -> list[TaskOption]:
        """Задачи для переназначения: сначала недавние, затем остальные; без текущей."""
        seen: set[int] = set()
        options = []
        for task in self._tt.tasks.recent(5) + self._tt.tasks.for_history():
            if task.id in seen or task.id == info.task_id or task.project.is_archived:
                continue
            seen.add(task.id)
            options.append(TaskOption(task.id, task.name, task.project.name, task.project.color))
        return options

    def apply(self, info: IdleInfo, answer: Answer) -> bool:
        try:
            self._tt.idle.resolve(info.id, answer.resolution, answer.split_at,
                                  answer.target_task_id)  # fmt: skip
        except TimeTrackingError as exc:
            self.last_error = str(exc)
            self._controller.error.emit(str(exc))
            return False
        self._controller.refresh()
        self.changed.emit()
        return True

    # --- внутреннее ---

    def _open(self, dialog: QDialog) -> bool:
        self._dialog = dialog
        try:
            return self.open_dialog(dialog) == QDialog.DialogCode.Accepted
        finally:
            self._dialog = None

    def _context_start(self, info: IdleInfo) -> datetime | None:
        """Начало записи, в которую попал интервал, — левый край шкалы 04."""
        status = self._controller.status
        if status.started_at is not None and status.started_at <= info.started_at:
            return status.started_at
        return info.started_at - min(timedelta(minutes=50), timedelta(seconds=info.seconds(
            info.started_at) * 2))  # fmt: skip
