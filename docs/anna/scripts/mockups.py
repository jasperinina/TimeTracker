"""Макеты экранов подсистемы концентрации: рендер виджетов PySide6 в PNG.

Запуск интерпретатором проекта (там установлен PySide6):
  C:\\My\\Study\\diplom_pr1\\.venv\\Scripts\\python mockups.py
"""

import sys
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDateEdit,
    QDialogButtonBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QMainWindow, QProgressBar, QPushButton, QRadioButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

OUT = Path(__file__).resolve().parent.parent / "drafts" / "diagrams"


def table(headers, rows, stretch=0):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            t.setItem(r, c, QTableWidgetItem(value))
    header = t.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.Stretch)
    t.setFocusPolicy(Qt.NoFocus)
    return t


def buttons(*names):
    box = QHBoxLayout()
    for n in names:
        box.addWidget(QPushButton(n))
    box.addStretch()
    return box


def main_window(inner_index):
    win = QMainWindow()
    win.setWindowTitle("NormDev — учет времени и концентрация")
    tabs = QTabWidget()
    tabs.addTab(QLabel("Подсистема учета времени"), "Учет времени")
    focus = QTabWidget()
    focus.addTab(profiles_page(), "Профили")
    focus.addTab(active_page(), "Активная сессия")
    focus.addTab(history_page(), "История")
    focus.setCurrentIndex(inner_index)
    tabs.addTab(focus, "Концентрация")
    tabs.setCurrentIndex(1)
    win.setCentralWidget(tabs)
    win.resize(980, 620)
    return win


def profiles_page():
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.addLayout(buttons("Создать", "Изменить", "Копировать", "Удалить"))
    lay.addWidget(table(
        ["Название", "Режим", "Длительность", "Проект / задача", "Сайтов", "Программ"],
        [
            ["Глубокая работа", "Строгий", "90 мин", "ВКР / Глава 2", "6", "2"],
            ["Учеба", "Мягкий", "45 мин", "Курс Python / Модуль 3", "4", "1"],
            ["Без соцсетей", "Мягкий", "120 мин", "—", "8", "0"],
        ],
    ))
    summary = QGroupBox("Выбранный профиль")
    s = QVBoxLayout(summary)
    s.addWidget(QLabel(
        "Строгий режим, 90 мин. Блокируются сайты: vk.com, youtube.com, t.me, "
        "pikabu.ru, twitch.tv, reddit.com.\nПрограммы: Telegram.exe, steam.exe. "
        "Исключения: docs.python.org. Досрочное снятие — по паролю доверенного лица."
    ))
    lay.addWidget(summary)
    start = QPushButton("Запустить концентрацию…")
    start.setDefault(True)
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(start)
    lay.addLayout(row)
    return page


def list_editor(title, items, placeholder):
    box = QGroupBox(title)
    lay = QVBoxLayout(box)
    lst = QListWidget()
    lst.addItems(items)
    lay.addWidget(lst)
    add = QHBoxLayout()
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    add.addWidget(edit)
    add.addWidget(QPushButton("Добавить"))
    add.addWidget(QPushButton("Удалить"))
    lay.addLayout(add)
    return box


def profile_editor():
    dlg = QWidget()
    dlg.setWindowTitle("Профиль концентрации")
    lay = QVBoxLayout(dlg)
    form = QFormLayout()
    name = QLineEdit("Глубокая работа")
    form.addRow("Название:", name)
    dur = QSpinBox()
    dur.setRange(5, 480)
    dur.setValue(90)
    dur.setSuffix(" мин")
    form.addRow("Длительность:", dur)
    modes = QHBoxLayout()
    group = QButtonGroup(dlg)
    soft, strict = QRadioButton("Мягкий"), QRadioButton("Строгий")
    strict.setChecked(True)
    for b in (soft, strict):
        group.addButton(b)
        modes.addWidget(b)
    modes.addStretch()
    form.addRow("Режим:", modes)
    pw = QCheckBox("Разрешить досрочное снятие по паролю доверенного лица")
    pw.setChecked(True)
    form.addRow("", pw)
    task = QComboBox()
    task.addItems(["ВКР / Глава 2", "— не привязан —"])
    form.addRow("Проект / задача:", task)
    lay.addLayout(form)

    tabs = QTabWidget()
    sites = QWidget()
    sl = QVBoxLayout(sites)
    mode = QComboBox()
    mode.addItems(["Черный список (блокировать перечисленные)",
                   "Белый список (разрешить только перечисленные)"])
    row = QHBoxLayout()
    row.addWidget(QLabel("Режим списка:"))
    row.addWidget(mode, 1)
    sl.addLayout(row)
    lists = QHBoxLayout()
    lists.addWidget(list_editor("Сайты", ["vk.com", "youtube.com", "t.me", "pikabu.ru",
                                          "twitch.tv", "reddit.com"], "адрес или домен"))
    lists.addWidget(list_editor("Исключения", ["docs.python.org"], "разрешенный домен"))
    sl.addLayout(lists)
    tabs.addTab(sites, "Сайты")
    apps = QWidget()
    al = QVBoxLayout(apps)
    al.addWidget(list_editor("Программы", ["Telegram.exe", "steam.exe"], "путь к .exe"))
    tabs.addTab(apps, "Программы")
    lay.addWidget(tabs)

    bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Save).setText("Сохранить")
    bb.button(QDialogButtonBox.Cancel).setText("Отмена")
    lay.addWidget(bb)
    dlg.resize(720, 600)
    return dlg


def preview():
    dlg = QWidget()
    dlg.setWindowTitle("Запуск концентрации")
    lay = QVBoxLayout(dlg)
    title = QLabel("Профиль «Глубокая работа»")
    f = QFont()
    f.setPointSize(13)
    f.setBold(True)
    title.setFont(f)
    lay.addWidget(title)
    info = QLabel(
        "<table cellspacing=6>"
        "<tr><td><b>Режим:</b></td><td>строгий</td></tr>"
        "<tr><td><b>Длительность:</b></td><td>90 мин, до 16:30</td></tr>"
        "<tr><td><b>Задача:</b></td><td>ВКР / Глава 2</td></tr>"
        "<tr><td><b>Сайты:</b></td><td>vk.com, youtube.com, t.me, pikabu.ru, twitch.tv, reddit.com"
        " (включая www и поддомены)</td></tr>"
        "<tr><td><b>Программы:</b></td><td>Telegram.exe, steam.exe</td></tr>"
        "<tr><td><b>Разрешены:</b></td><td>docs.python.org</td></tr>"
        "<tr><td><b>Завершение:</b></td><td>досрочно — только по паролю доверенного лица</td></tr>"
        "</table>"
    )
    info.setWordWrap(True)
    lay.addWidget(info)
    warn = QLabel("Запущенные программы из списка будут закрыты. Сохраните открытые документы.")
    warn.setStyleSheet("color:#9a5b00")
    warn.setWordWrap(True)
    lay.addWidget(warn)
    bb = QDialogButtonBox()
    bb.addButton("Запустить", QDialogButtonBox.AcceptRole).setDefault(True)
    bb.addButton("Отмена", QDialogButtonBox.RejectRole)
    lay.addWidget(bb)
    dlg.resize(560, 360)
    return dlg


def active_page():
    page = QWidget()
    lay = QVBoxLayout(page)
    head = QLabel("«Глубокая работа» · строгий режим · ВКР / Глава 2")
    head.setAlignment(Qt.AlignCenter)
    lay.addWidget(head)
    timer = QLabel("01:12:35")
    f = QFont()
    f.setPointSize(40)
    f.setBold(True)
    timer.setFont(f)
    timer.setAlignment(Qt.AlignCenter)
    lay.addWidget(timer)
    bar = QProgressBar()
    bar.setValue(20)
    bar.setFormat("осталось 72 из 90 мин")
    lay.addWidget(bar)
    stats = QLabel("Заблокировано обращений: 5  ·  сайтов: 4  ·  программ: 1  ·  окончание в 16:30")
    stats.setAlignment(Qt.AlignCenter)
    lay.addWidget(stats)
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    lay.addWidget(line)
    lay.addWidget(QLabel("Последние блокировки:"))
    lay.addWidget(table(["Время", "Тип", "Ресурс", "Действие"], [
        ["15:24:10", "сайт", "youtube.com", "заблокирован"],
        ["15:31:47", "программа", "Telegram.exe", "закрыта"],
        ["15:40:02", "сайт", "vk.com", "заблокирован"],
    ], stretch=2))
    row = QHBoxLayout()
    row.addStretch()
    stop = QPushButton("Завершить досрочно…")
    row.addWidget(stop)
    lay.addLayout(row)
    return page


def history_page():
    page = QWidget()
    lay = QVBoxLayout(page)
    filt = QHBoxLayout()
    filt.addWidget(QLabel("Период:"))
    d1, d2 = QDateEdit(QDate(2026, 11, 1)), QDateEdit(QDate(2026, 11, 7))
    for d in (d1, d2):
        d.setCalendarPopup(True)
        filt.addWidget(d)
    filt.addWidget(QLabel("Профиль:"))
    prof = QComboBox()
    prof.addItems(["Все профили"])
    filt.addWidget(prof)
    filt.addStretch()
    lay.addLayout(filt)
    lay.addWidget(table(
        ["Дата", "Профиль", "Режим", "Задача", "План", "Факт", "Завершение", "Блокировок"],
        [
            ["07.11 14:00", "Глубокая работа", "строгий", "ВКР / Глава 2", "90", "90", "по таймеру", "7"],
            ["06.11 19:10", "Учеба", "мягкий", "Курс Python / Модуль 3", "45", "21", "досрочно", "3"],
            ["05.11 10:30", "Без соцсетей", "мягкий", "—", "120", "120", "по таймеру", "12"],
            ["04.11 15:00", "Учеба", "мягкий", "Курс Python / Модуль 3", "45", "45", "по таймеру", "2"],
        ],
        stretch=3,
    ))
    lay.addWidget(QLabel("Выберите сессию, чтобы увидеть журнал блокировок."))
    return page


def save(widget, name):
    widget.ensurePolished()
    widget.adjustSize() if widget.width() < 100 else None
    widget.grab().save(str(OUT / name))
    print(OUT / name)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(app.style().standardPalette())
    f = app.font()
    f.setPointSize(10)
    app.setFont(f)
    OUT.mkdir(exist_ok=True)
    save(main_window(0), "06_ui_profiles.png")
    save(profile_editor(), "07_ui_profile_editor.png")
    save(preview(), "08_ui_preview.png")
    save(main_window(1), "09_ui_active_session.png")
    save(main_window(2), "10_ui_history.png")
