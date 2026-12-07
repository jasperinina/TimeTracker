"""П6 · 01: профили мягкого режима с чёрными/белыми списками ресурсов.

Основа: актуальный макет «01 Фокус · профили», требования ФТ-1.1, 1.2.
Отложенные настройки читаются из существующих данных, но не редактируются здесь.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.ui.controls import Note
from app.core.ui.table import Column, Table, TableRow
from app.core.ui.widgets import IconButton, StatusPill, text
from app.focus.domain.models import FocusProfile, ListMode, Mode, ResourceType, RuleKind
from app.focus.domain.profiles import ProfileService


class _ProfileName(QLabel):
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Ячейка вложена в контейнеры общей таблицы: закрепляем фактическую
        # высоту переноса после получения реальной ширины, включая первый показ.
        needed = self.heightForWidth(event.size().width())
        if needed > 0 and self.minimumHeight() != needed:
            self.setMinimumHeight(needed)


class ProfileRow(TableRow):
    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit()
            return
        super().keyPressEvent(event)


class ProfilesList(QWidget):
    edit_requested = Signal(int)
    start_requested = Signal(int)

    def __init__(self, profiles: ProfileService, parent=None) -> None:
        super().__init__(parent)
        self._profiles = profiles
        self._launch_enabled = False
        self._start_buttons: list[IconButton] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        self.table = Table(
            [
                Column("Профиль"),
                Column("Режим", 110),
                Column("Что ограничено"),
                Column("Досрочное завершение"),
                Column("", 28),
                Column("", 28),
            ],
            "Пока нет профилей",
            "Создайте профиль и выберите сайты и программы, которые отвлекают",
        )
        root.addWidget(self.table, 1)
        notes = QHBoxLayout()
        notes.setSpacing(16)
        notes.addWidget(
            Note(
                "Время концентрации учитывается отдельно от рабочего. "
                "В мягком режиме сессию можно завершить самостоятельно."
            ),
            1,
        )
        notes.addWidget(
            Note(
                "Для чёрного списка сайтов нужны права администратора. "
                "Для контроля запросов Chrome/Edge подключите расширение TimeTracker Focus.",
                "warning",
                icon="alert-triangle",
            ),
            1,
        )
        root.addLayout(notes)
        self.refresh()

    def refresh(self) -> None:
        self._start_buttons = []
        self.table.set_rows([self._row(profile) for profile in self._profiles.list()])

    def set_launch_available(self, available: bool) -> None:
        self._launch_enabled = available
        for button in self._start_buttons:
            button.setEnabled(available and button.property("softProfile"))

    def _row(self, profile: FocusProfile) -> QWidget:
        name_cell = QWidget()
        layout = QVBoxLayout(name_cell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        name = _ProfileName(profile.name)
        name.setProperty("role", "cell-medium")
        name.setWordWrap(True)
        layout.addWidget(name)
        layout.addWidget(text(f"{profile.duration_min} мин", "caption"))
        counts = []
        for kind, label in ((ResourceType.SITE, "Сайты"), (ResourceType.APP, "Программы")):
            count = sum(r.resource_type is kind and r.kind is RuleKind.LIST for r in profile.rules)
            if kind is ResourceType.APP and profile.app_mode is ListMode.WHITE:
                label = "Разрешено программ"
            if kind is ResourceType.SITE and profile.site_mode is ListMode.WHITE:
                label = "Разрешено сайтов"
            counts.append(f"{label}: {count}")
        limits = text("\n".join(counts), "cell-secondary")
        limits.setWordWrap(True)
        soft = profile.mode is Mode.SOFT
        ending = text("Можно завершить\nсамостоятельно" if soft else "По условиям профиля", "cell")
        ending.setWordWrap(True)
        edit = IconButton("pencil", f"Изменить профиль «{profile.name}»")
        edit.clicked.connect(lambda: self.edit_requested.emit(profile.id))
        start = IconButton("play", f"Запустить профиль «{profile.name}»")
        start.setProperty("softProfile", soft)
        start.setEnabled(self._launch_enabled and soft)
        start.clicked.connect(lambda: self.start_requested.emit(profile.id))
        self._start_buttons.append(start)
        row = ProfileRow(
            self.table.columns,
            [
                name_cell,
                StatusPill("Мягкий" if soft else "Строгий", "brand" if soft else "warning"),
                limits,
                ending,
                start,
                edit,
            ],
        )
        row.activated.connect(lambda: self.edit_requested.emit(profile.id))
        row.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        row.setAccessibleName(f"Профиль {profile.name}, {profile.duration_min} минут")
        row.setProperty("profileId", profile.id)
        return row
