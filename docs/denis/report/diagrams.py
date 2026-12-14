"""Схемы промежуточного отчета Закусилова Д. (подсистема учета времени и аналитики).

Стиль повторяет схемы Григорьевой А. (diplom_docs/_tools/diagrams.py), чтобы отчеты
выглядели единообразно. Запуск: .venv/bin/python diagrams.py
"""

from pathlib import Path

from drawio import Diagram, table_label

OUT = Path(__file__).resolve().parent

ACTOR = "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;"
UC = "ellipse;fillColor=#FFFFFF;strokeColor=#333333;"
ASSOC = "endArrow=none;"
DEP = "dashed=1;endArrow=open;endSize=10;"
GROUP = "rounded=1;arcSize=3;fillColor=#F5F5F5;strokeColor=#666666;verticalAlign=top;fontStyle=1;"
COMP = "rounded=1;fillColor=#FFFFFF;strokeColor=#333333;"
OTHER = "rounded=1;fillColor=#EEEEEE;strokeColor=#666666;"
PLANNED = "rounded=1;dashed=1;fillColor=#FFFFFF;strokeColor=#888888;fontColor=#444444;"
ARROW = "endArrow=block;endFill=1;"
RETURN = "dashed=1;endArrow=open;"
LBL = "labelBackgroundColor=#FFFFFF;"
ORTHO = "edgeStyle=orthogonalEdgeStyle;"
TEXT = "text;align={};verticalAlign=middle;"


def journey_map():
    d = Diagram("Карта путей пользователя")
    box = COMP + "arcSize=8;"
    w, h = 200, 90

    def path(code, title, jobs, hyps, x, y, style=box):
        label = f"<b>{code}. {title}</b><br>{jobs}<br><i>Гипотезы: {hyps}</i>"
        return d.node(label, x, y, w, h, style)

    p1 = path("П1", "Первый запуск", "J05 · P0", "H02, H05, H06", 20, 20)
    p2 = path("П2", "Рабочий день", "J01, J02 · P0", "H02, H03, H06, H07, H10", 340, 20)
    p3 = path("П3", "Исправление истории", "J01, J02 · P0", "H01, H09", 660, 20)
    p4 = path("П4", "Отчет заказчику", "J03, J05 · P0", "H04, H05", 980, 20)
    p5 = path("П5", "Оценка работы", "J04 · P1", "H08", 820, 220)
    p6 = path("П6", "Обзор и аналитика", "задача не подтверждена", "нет, нужны интервью",
              340, 220, PLANNED + "arcSize=8;")

    lab = ARROW + "verticalAlign=bottom;"
    d.edge(p1, p2, "после<br>настройки", lab)
    d.edge(p2, p3, "итог дня", lab)
    d.edge(p3, p4, "подтвержденная<br>история", lab)
    d.edge(p3, p5, "архив", ARROW + LBL + ORTHO + "exitX=0.75;exitY=1;entryX=0.25;entryY=0;")
    d.edge(p4, p5, "архив", ARROW + LBL + ORTHO + "exitX=0.5;exitY=1;entryX=0.75;entryY=0;")
    data = DEP + ORTHO
    d.edge(p2, p6, "", data + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    d.edge(p3, p6, "данные", data + LBL + "exitX=0.25;exitY=1;entryX=1;entryY=0.3;")
    d.edge(p5, p6, "", data + "exitX=0;exitY=0.7;entryX=1;entryY=0.7;")
    d.node("сплошная стрелка – порядок путей;&nbsp;&nbsp;пунктир – данные для аналитики;"
           "&nbsp;&nbsp;пунктирная рамка – путь без основания в исследовании",
           20, 340, 1160, 24, TEXT.format("left"))
    return d.save(OUT, "01_journey_map")


def use_case():
    d = Diagram("Варианты использования")
    d.node("Подсистема учета рабочего времени и аналитики активности", 160, 20, 680, 690,
           "rounded=0;fillColor=none;verticalAlign=top;fontStyle=1;")
    user = d.node("Пользователь", 50, 320, 40, 80, ACTOR)
    os_actor = d.node("Операционная<br>система", 920, 210, 40, 80, ACTOR)

    left = [
        "Управлять проектами и задачами",
        "Запустить, приостановить, остановить таймер",
        "Сменить задачу",
        "Добавить или исправить запись",
        "Восстановить пропущенный интервал",
        "Подтвердить день",
        "Просмотреть статистику",
        "Сформировать отчет",
        "Управлять сбором данных",
    ]
    uc = {}
    for i, text in enumerate(left):
        uc[text] = d.node(text, 190, 60 + i * 72, 260, 56, UC)
        d.edge(user, uc[text], style=ASSOC + "entryX=0;entryY=0.5;")

    right = {
        "idle": ("Обработать бездействие", 80),
        "unfinished": ("Уточнить незавершенную сессию", 190),
        "check": ("Проверить границы и перекрытия", 300),
        "activity": ("Записать активность приложений", 410),
        "stats": ("Рассчитать итоги и план-факт", 500),
        "preview": ("Проверить состав экспорта", 590),
    }
    for key, (text, y) in right.items():
        uc[key] = d.node(text, 560, y, 250, 56, UC)

    side = ASSOC + "entryX=1;entryY=0.5;"
    d.edge(os_actor, uc["idle"], style=side)
    d.edge(os_actor, uc["activity"], style=side)

    timer = uc["Запустить, приостановить, остановить таймер"]
    d.edge(uc["idle"], timer, "«extend»", DEP + LBL + "exitX=0;exitY=0.5;")
    d.edge(uc["unfinished"], timer, "«extend»", DEP + LBL + "exitX=0;exitY=0.5;")
    d.edge(uc["Добавить или исправить запись"], uc["check"], "«include»",
           DEP + LBL + "exitX=1;exitY=0.5;entryX=0;entryY=0.4;")
    d.edge(uc["Восстановить пропущенный интервал"], uc["check"], "«include»",
           DEP + LBL + "exitX=0.95;exitY=0.25;entryX=0.05;entryY=0.75;")
    d.edge(uc["Сформировать отчет"], uc["preview"], "«include»", DEP + LBL)
    d.edge(uc["Просмотреть статистику"], uc["stats"], "«include»", DEP + LBL)
    d.edge(uc["Сформировать отчет"], uc["stats"], "«include»",
           DEP + LBL + "exitX=0.95;exitY=0.25;entryX=0.05;entryY=0.75;")
    d.edge(uc["Восстановить пропущенный интервал"], uc["activity"], "«include»",
           DEP + LBL + "exitX=0.95;exitY=0.75;entryX=0;entryY=0.5;")
    return d.save(OUT, "02_use_case")


def er_model():
    d = Diagram("Модель данных")
    grey = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#EEEEEE;"
    box = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#FFFFFF;"
    planned = box + "dashed=1;strokeColor=#888888;"

    def table(name, rows, x, y, w, style, note=""):
        h = 42 + 17 * len(rows)
        return d.node(table_label(name, rows, note), x, y, w, h, style)

    project = table("project", [
        "id: INTEGER PK", "name: TEXT", "client: TEXT NULL", "description: TEXT NULL",
        "status: active | on_hold | completed", "planned_minutes: INTEGER NULL",
        "color: TEXT", "archived_at: DATETIME NULL", "created_at: DATETIME",
    ], 40, 30, 270, box)
    report = table("report", [
        "id: INTEGER PK", "project_id: FK → project NULL", "period_start, period_end: DATE",
        "grouping: TEXT", "options: JSON", "created_at: DATETIME",
    ], 400, 30, 300, planned, "(следующий этап)")
    category = table("resource_category", [
        "id: INTEGER PK", "kind: app | site", "pattern: TEXT",
        "category: work | distracting | neutral", "project_id: FK → project NULL",
    ], 790, 30, 280, planned, "(следующий этап)")
    task = table("task", [
        "id: INTEGER PK", "project_id: FK → project", "name: TEXT",
        "state: not_started | in_progress | done", "planned_minutes: INTEGER NULL",
        "created_at: DATETIME",
    ], 40, 270, 270, box)
    entry = table("time_entry", [
        "id: INTEGER PK", "task_id: FK → task", "started_at: DATETIME (UTC)",
        "ended_at: DATETIME NULL (NULL – учет идет)", "source: timer | manual | restored",
        "is_estimate: BOOLEAN", "note: TEXT NULL", "last_seen_at: DATETIME",
        "reviewed_at: DATETIME NULL", "created_at, updated_at: DATETIME",
    ], 400, 270, 300, box)
    table("idle_period", [
        "id: INTEGER PK", "started_at: DATETIME", "ended_at: DATETIME NULL",
        "task_id: INTEGER NULL", "resolution: NULL | work | break |",
        "      partial | other_task | auto_pause", "split_at: DATETIME NULL",
        "target_task_id: INTEGER NULL", "created_at: DATETIME",
        "resolved_at: DATETIME NULL",
    ], 790, 270, 280, box)
    table("history_change", [
        "id: INTEGER PK", "action: added | updated | deleted |",
        "      restored | split | reviewed |", "      day_confirmed | day_unlocked",
        "entry_id: INTEGER NULL", "day: DATE NULL", "before, after: JSON NULL",
        "reason: TEXT NULL", "created_at: DATETIME",
    ], 400, 520, 300, box)
    table("day_confirmation", ["day: DATE PK", "confirmed_at: DATETIME"],
          790, 520, 280, box)
    table("activity_sample", [
        "id: INTEGER PK", "started_at: DATETIME", "seconds: INTEGER", "app: TEXT",
        "window_title: TEXT NULL", "domain: TEXT NULL",
    ], 40, 470, 270, planned, "(следующий этап)")
    table("app_setting", ["key: TEXT PK", "value: TEXT",
          "порог и режим бездействия"], 790, 630, 280, box)

    rel = "edgeStyle=orthogonalEdgeStyle;endFill=0;startFill=0;endSize=12;startSize=12;"
    one_many = rel + "startArrow=ERmandOne;endArrow=ERmany;"
    opt_many = rel + "startArrow=ERzeroToOne;endArrow=ERmany;"
    d.edge(project, task, style=one_many)
    d.edge(project, report, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.3;")
    d.edge(project, category, style=opt_many + "exitX=0.8;exitY=0;entryX=0.5;entryY=0;",
           points=[(256, 12), (930, 12)])
    d.edge(task, entry, style=one_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.2;")
    return d.save(OUT, "03_er_model")


def timer_states():
    d = Diagram("Состояния таймера")
    st = "rounded=1;arcSize=30;fillColor=#FFFFFF;strokeColor=#333333;"
    start = d.node("", 30, 262, 26, 26, "ellipse;fillColor=#000000;strokeColor=#000000;")
    stopped = d.node("<b>Остановлен</b><br>открытой записи нет", 100, 245, 180, 60, st)
    running = d.node("<b>Идет учет</b><br>открыта запись задачи", 500, 245, 190, 60, st)
    paused = d.node("<b>Пауза</b><br>задача запомнена", 500, 480, 190, 60, st)
    idle = d.node("<b>Спорный интервал</b><br>нет ввода дольше порога", 900, 245, 210, 60, st)
    unfinished = d.node("<b>Незавершенная сессия</b><br>запись осталась открытой", 100, 30,
                        210, 60, st)

    lab = ARROW + "verticalAlign=bottom;" + LBL
    d.edge(start, stopped, style=ARROW)
    d.edge(stopped, running, "старт(задача) /<br>открыть запись",
           lab + "exitX=1;exitY=0.3;entryX=0;entryY=0.3;")
    d.edge(running, stopped, "стоп / закрыть запись",
           lab + "exitX=0;exitY=0.75;entryX=1;entryY=0.75;verticalAlign=top;")
    d.edge(running, paused, "", ARROW + "exitX=0.25;exitY=1;entryX=0.25;entryY=0;")
    d.node("пауза /<br>закрыть запись", 380, 375, 160, 40, TEXT.format("right"))
    d.edge(paused, running, "", ARROW + "exitX=0.75;exitY=0;entryX=0.75;entryY=1;")
    d.node("продолжить / открыть<br>новую запись той же<br>задачи", 650, 370,
           200, 56, TEXT.format("left"))
    d.edge(paused, stopped, "стоп", lab + "exitX=0;exitY=0.5;entryX=0.5;entryY=1;" + ORTHO)
    d.edge(running, running, "", ARROW + "exitX=0.3;exitY=0;entryX=0.7;entryY=0;",
           points=[(557, 200), (633, 200)])
    d.node("смена задачи / закрыть<br>запись, открыть новую", 645, 160, 230, 40,
           TEXT.format("left"))
    d.edge(running, idle, "[режим «спрашивать»] нет ввода<br>дольше порога / спорный интервал",
           lab + "exitX=1;exitY=0.3;entryX=0;entryY=0.3;")
    d.edge(idle, running, "возврат / решение пользователя<br>(см. рисунок 5)",
           lab + "exitX=0;exitY=0.75;entryX=1;entryY=0.75;verticalAlign=top;")
    d.edge(running, paused, "", ARROW + "exitX=0.9;exitY=1;entryX=1;entryY=0.5;" + ORTHO,
           points=[(671, 340), (900, 340), (900, 510)])
    d.node("[режим «автопауза»] нет ввода<br>дольше порога / закрыть запись<br>"
           "на последней активности", 910, 455, 230, 56, TEXT.format("left"))
    d.edge(running, unfinished, "", ARROW + "exitX=0.1;exitY=0;entryX=1;entryY=0.5;" + ORTHO,
           points=[(519, 60)])
    d.node("закрытие приложения,<br>сон, сбой", 325, 66, 180, 40, TEXT.format("left"))
    d.edge(unfinished, stopped, "", ARROW + "exitX=0.4;exitY=1;entryX=0.4;entryY=0;")
    d.node("при запуске / уточнить конец<br>(по умолчанию – последняя<br>активность)", 200,
           130, 200, 56, TEXT.format("left"))
    d.node("Инвариант: в любой момент открыта не более одной записи time_entry", 100, 580, 700,
           24, TEXT.format("left") + "fontStyle=2;")
    return d.save(OUT, "04_timer_states")


def idle_activity():
    d = Diagram("Обработка бездействия")
    act = "rounded=1;arcSize=40;fillColor=#FFFFFF;strokeColor=#333333;"
    dec = "rhombus;fillColor=#FFFFFF;strokeColor=#333333;"
    start = d.node("", 312, 10, 26, 26, "ellipse;fillColor=#000000;strokeColor=#000000;")
    running = d.node("Учет идет, отслеживается время последнего ввода", 215, 60, 220, 50, act)
    q_idle = d.node("Нет ввода<br>дольше порога?", 250, 140, 150, 80, dec)
    q_mode = d.node("Режим<br>обработки", 250, 260, 150, 80, dec)
    autopause = d.node("Закрыть запись на моменте последней активности", 20, 380, 210, 56, act)
    notify = d.node("При возврате – уведомление «Учет на паузе»", 20, 470, 210, 56, act)
    mark = d.node("Отметить интервал как спорный (idle_period: pending)", 420, 380, 230, 56, act)
    back = d.node("Пользователь вернулся к компьютеру", 420, 470, 230, 50, act)
    dialog = d.node("Диалог «Вас не было N минут»; несколько отсутствий – один вопрос",
                    420, 550, 230, 60, act)
    q_answer = d.node("Ответ", 460, 645, 150, 80, dec)

    answers = [
        ("Работа: учесть интервал целиком", 20),
        ("Перерыв: исключить интервал", 230),
        ("Частично: учесть выбранную часть", 440),
        ("Другая задача: переназначить интервал", 650),
        ("Решить позже: интервал остается спорным в итоге дня", 860),
    ]
    boxes = [d.node(t, x, 770, 195, 60, act) for t, x in answers]
    recalc = d.node("Пересчитать итоги дня, записать решение", 420, 880, 230, 50, act)
    end = d.node("", 520, 965, 30, 30, "ellipse;shape=endState;fillColor=#000000;")
    end2 = d.node("", 110, 560, 30, 30, "ellipse;shape=endState;fillColor=#000000;")

    lab = ARROW + LBL
    d.edge(start, running, style=ARROW)
    d.edge(running, q_idle, style=ARROW)
    d.edge(q_idle, running, "нет", lab + "exitX=1;exitY=0.5;entryX=1;entryY=0.5;" + ORTHO,
           points=[(470, 180), (470, 85)])
    d.edge(q_idle, q_mode, "да", lab)
    d.edge(q_mode, autopause, "автопауза", lab + "exitX=0;exitY=0.5;entryX=0.5;entryY=0;" + ORTHO)
    d.edge(q_mode, mark, "спрашивать<br>(по умолчанию)",
           lab + "exitX=1;exitY=0.5;entryX=0.5;entryY=0;" + ORTHO)
    d.edge(autopause, notify, style=ARROW)
    d.edge(notify, end2, style=ARROW)
    d.edge(mark, back, style=ARROW)
    d.edge(back, dialog, style=ARROW)
    d.edge(dialog, q_answer, style=ARROW)
    for b in boxes:
        d.edge(q_answer, b, style=ARROW + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;" + ORTHO)
        d.edge(b, recalc, style=ARROW + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;" + ORTHO)
    d.edge(recalc, end, style=ARROW)
    return d.save(OUT, "05_idle_activity")


LANE = "rounded=0;fillColor=#F5F5F5;strokeColor=#666666;verticalAlign=middle;fontStyle=1;horizontal=0;"
LANE_BODY = "rounded=0;fillColor=none;strokeColor=#666666;"
ACT = "rounded=1;arcSize=25;fillColor=#FFFFFF;strokeColor=#333333;"
DOC = "shape=note;size=12;fillColor=#FFFFFF;strokeColor=#333333;"
STORE = "shape=cylinder3;boundedLbl=1;size=8;fillColor=#FFFFFF;strokeColor=#333333;"


def _lanes(d, names, width, heights, x0=20, y0=20, head=40):
    ys, y = [], y0
    for name, h in zip(names, heights):
        d.node(name, x0, y, head, h, LANE)
        d.node("", x0 + head, y, width, h, LANE_BODY)
        ys.append(y)
        y += h
    return ys


def process_asis():
    """Существующий процесс учета времени в NormDev (до внедрения подсистемы)."""
    d = Diagram("Существующий процесс учета")
    ys = _lanes(d, ["Заказчик", "Исполнитель", "Руководитель"], 1180, [110, 230, 190])
    task = d.node("Ставит задачу в чате клиента (Telegram)", 80, ys[0] + 25, 200, 60, ACT)
    work = d.node("Работает над задачами нескольких клиентов, переключается в течение дня",
                  80, ys[1] + 20, 200, 70, ACT)
    chat = d.node("Переписка в чатах клиентов", 60, ys[1] + 140, 150, 50, DOC)
    git = d.node("Коммиты в Git-репозиториях", 240, ys[1] + 140, 150, 50, DOC)
    sheet_q = d.node("Записал часы в таблицу?", 340, ys[1] + 15, 200, 80,
                     "rhombus;fillColor=#FFFFFF;strokeColor=#333333;")
    sheet = d.node("Таблица часов исполнителя", 600, ys[1] + 30, 170, 50, DOC)
    memory = d.node("По запросу восстанавливает часы по памяти, переписке и коммитам",
                    830, ys[1] + 20, 230, 70, ACT)
    collect = d.node("Собирает таблицы и ответы исполнителей, сверяет с перепиской",
                     560, ys[2] + 30, 250, 70, ACT)
    total = d.node("Сводит часы по проекту вручную", 870, ys[2] + 30, 180, 60, ACT)
    report = d.node("Отчет заказчику о выполненных работах", 1030, ys[0] + 25, 180, 60, DOC)
    est = d.node("Оценка себестоимости пакета и сроков похожих работ", 840, ys[2] + 115,
                 240, 55, ACT)

    lab = ARROW + LBL
    d.edge(task, work, style=ARROW)
    d.edge(work, sheet_q, style=ARROW)
    d.edge(sheet_q, sheet, "да", lab)
    d.edge(sheet_q, memory, "нет", lab + ORTHO + "exitX=0.5;exitY=0;entryX=0.5;entryY=0;",
           points=[(440, ys[1] + 8), (945, ys[1] + 8)])
    d.edge(work, chat, style=DEP + "exitX=0.25;exitY=1;entryX=0.5;entryY=0;")
    d.edge(work, git, style=DEP + "exitX=0.75;exitY=1;entryX=0.5;entryY=0;")
    d.edge(git, memory, "источники", DEP + LBL + ORTHO + "exitX=1;exitY=0.5;entryX=0.3;entryY=1;")
    d.edge(chat, git, style=DEP)
    d.edge(sheet, collect, style=ARROW + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    d.edge(memory, collect, "ответ в чате", lab + ORTHO + "exitX=0.7;exitY=1;entryX=0.9;entryY=0;")
    d.edge(collect, total, style=ARROW)
    d.edge(total, report, style=ARROW + ORTHO + "exitX=1;exitY=0.3;entryX=0.7;entryY=1;")
    d.edge(total, est, style=ARROW)
    d.node("сплошная стрелка – порядок действий; пунктир – источники, по которым "
           "восстанавливаются часы", 60, ys[2] + 200, 900, 24, TEXT.format("left"))
    return d.save(OUT, "06_process_asis")


def process_tobe():
    """Процесс учета с подсистемой и граница текущей версии."""
    d = Diagram("Процесс учета с подсистемой")
    ys = _lanes(d, ["Исполнитель", "TimeTracker на компьютере исполнителя", "Руководитель"],
                1180, [120, 220, 130])
    start = d.node("Запускает таймер по задаче из окна или трея", 80, ys[0] + 25, 200, 70, ACT)
    answer = d.node("Отвечает на вопрос о бездействии, исправляет пропуски", 330, ys[0] + 25,
                    210, 70, ACT)
    confirm = d.node("Подтверждает день или неделю", 590, ys[0] + 30, 180, 60, ACT)
    send = d.node("Передает итоги недели руководителю (сейчас – вручную: снимок или "
                  "выписка итогов)", 820, ys[0] + 20, 260, 80, ACT)
    record = d.node("TimerService: запись time_entry, отметка активности раз в 30 с",
                    80, ys[1] + 30, 220, 70, ACT)
    idle = d.node("IdleService: спорные интервалы, применение ответов", 340, ys[1] + 30,
                  210, 70, ACT)
    db = d.node("Локальная база SQLite (файл в профиле пользователя)", 340, ys[1] + 135,
                230, 70, STORE)
    totals = d.node("DayService, HistoryService: итоги дня и недели по проектам и задачам",
                    600, ys[1] + 30, 240, 70, ACT)
    export = d.node("Отчет PDF / CSV с предпросмотром состава (следующий этап)",
                    880, ys[1] + 60, 240, 70, PLANNED)
    receive = d.node("Получает итоги исполнителя по проектам и задачам", 820, ys[2] + 30,
                     260, 70, ACT)

    lab = ARROW + LBL
    d.edge(start, record, style=ARROW)
    d.edge(record, idle, style=ARROW)
    d.edge(idle, answer, "вопрос", lab + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    d.edge(answer, confirm, style=ARROW)
    d.edge(record, db, style=DEP + ORTHO + "exitX=0.5;exitY=1;entryX=0;entryY=0.5;")
    d.edge(idle, db, style=DEP)
    d.edge(db, totals, style=DEP + ORTHO + "exitX=1;exitY=0.5;entryX=0.5;entryY=1;")
    d.edge(totals, confirm, style=ARROW + "exitX=0.3;exitY=0;entryX=0.5;entryY=1;")
    d.edge(confirm, send, style=ARROW)
    d.edge(send, receive, style=ARROW + "exitX=0.3;exitY=1;entryX=0.3;entryY=0;")
    d.edge(totals, export, style=DEP + "exitX=1;exitY=0.7;entryX=0;entryY=0.5;")
    d.edge(export, receive, style=DEP + "exitX=0.8;exitY=1;entryX=0.8;entryY=0;")
    d.node("Граница текущей версии: учет индивидуальный, данные не покидают компьютер "
           "исполнителя; общего сервера и автоматической передачи руководителю нет",
           60, ys[2] + 140, 1100, 24, TEXT.format("left") + "fontStyle=2;")
    return d.save(OUT, "07_process_tobe")


def components():
    """Диаграмма компонентов приложения и подсистемы учета времени."""
    d = Diagram("Компоненты")
    comp = COMP + "arcSize=6;"
    pkg = GROUP + "align=left;spacingLeft=8;"
    d.node("app/core – общая часть приложения", 20, 20, 340, 300, pkg)
    main = d.node("<b>MainWindow</b><br>главное окно, боковое меню, значок в трее", 40, 60, 300,
                  60, comp)
    ui = d.node("<b>app/core/ui</b><br>тема, кнопки, поля, таблицы, диалоги", 40, 140, 300, 60,
                comp)
    events = d.node("<b>TimerEvents</b><br>сигналы таймера для других частей", 40, 220, 300,
                    60, comp)

    d.node("app/timetracking – подсистема учета времени", 400, 20, 700, 520, pkg)
    d.node("Слой интерфейса (app/timetracking/ui)", 420, 55, 660, 175,
           GROUP + "fillColor=#FFFFFF;align=left;spacingLeft=8;fontStyle=0;")
    pages = d.node("<b>Разделы</b><br>«Сегодня», «История», «Проекты»", 440, 90, 200, 60, comp)
    tray = d.node("<b>TrayPanel</b><br>панель трея", 660, 90, 170, 60, comp)
    dialogs = d.node("<b>Диалоги</b><br>записи, бездействие, незавершенная сессия", 850,
                     90, 210, 60, comp)
    ctrl = d.node("<b>TimerController, IdleActions</b><br>тик 1 с, отметка активности 30 с, "
                  "опрос простоя", 560, 165, 400, 50, comp)
    d.node("Доменный слой (без Qt)", 420, 245, 660, 190,
           GROUP + "fillColor=#FFFFFF;align=left;spacingLeft=8;fontStyle=0;")
    module = d.node("<b>TimeTracking</b><br>сборка сервисов", 440, 280, 170, 55, comp)
    services = d.node("<b>Сервисы</b><br>TimerService, EntryService, ProjectService, "
                      "TaskService, DayService, HistoryService, IdleService", 630, 280, 430,
                      55, comp)
    util = d.node("<b>Функции и порты</b><br>intervals, overlaps, formatting,<br>errors, "
                  "Clock, IdleSource", 790, 350, 270, 70, comp)
    models = d.node("<b>Модели</b><br>TimeEntry, IdlePeriod, HistoryChange, DayConfirmation",
                    440, 455, 330, 60, comp)

    d.node("Хранилище", 20, 360, 340, 180, pkg)
    orm = d.node("<b>SQLAlchemy 2.0</b> (ORM) и <b>Alembic</b><br>миграции 0001–0004", 40,
                 395, 300, 55, comp)
    db = d.node("Файл SQLite normdev.db", 90, 465, 200, 65, STORE)

    d.node("Операционная система", 1140, 20, 220, 210, pkg)
    gli = d.node("<b>GetLastInputInfo</b><br>(user32, Windows) – время последнего ввода",
                 1155, 60, 190, 75, comp)
    ioreg = d.node("<b>ioreg HIDIdleTime</b><br>(macOS)", 1155, 150, 190, 55, comp)

    focus = d.node("<b>app/focus</b><br>цифровая концентрация (другая часть проекта)",
                   1140, 380, 220, 70, OTHER)

    dep = DEP + ORTHO
    d.edge(main, pages, style=ARROW + "exitX=1;exitY=0.5;entryX=0;entryY=0.3;")
    d.edge(pages, ui, style=dep + "exitX=0;exitY=0.7;entryX=1;entryY=0.5;")
    d.edge(pages, ctrl, style=DEP)
    d.edge(tray, ctrl, style=DEP)
    d.edge(dialogs, ctrl, style=DEP)
    d.edge(ctrl, services, style=DEP)
    d.edge(ctrl, events, "сигналы", DEP + LBL + ORTHO + "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    d.edge(module, services, style=ARROW)
    d.edge(services, util, style=DEP)
    d.edge(services, models, style=DEP + ORTHO + "exitX=0.2;exitY=1;entryX=0.7;entryY=0;")
    d.edge(models, orm, style=DEP + ORTHO + "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    d.edge(orm, db, style=DEP)
    d.edge(util, gli, "ctypes", DEP + LBL + ORTHO + "exitX=1;exitY=0.5;entryX=0;entryY=0.5;")
    d.edge(util, ioreg, style=DEP + ORTHO + "exitX=1;exitY=0.3;entryX=0;entryY=0.5;")
    d.edge(events, focus, "подписка", DEP + LBL + ORTHO + "exitX=0.5;exitY=1;entryX=0;entryY=0.8;",
           points=[(190, 340), (380, 340), (380, 560), (1110, 560), (1110, 436)])
    d.node("сплошная стрелка – создает; пунктир – использует", 20, 575, 600, 24,
           TEXT.format("left"))
    return d.save(OUT, "08_components")


def _cls(name, attrs, methods, stereotype=""):
    head = (f"<i>«{stereotype}»</i><br>" if stereotype else "") + f"<b>{name}</b>"
    body = "<br>".join(attrs)
    meth = "<br>".join(methods)
    parts = [f'<div style="text-align:center">{head}</div>']
    if attrs:
        parts.append("<hr>" + body)
    if methods:
        parts.append("<hr>" + meth)
    return "".join(parts)


def classes():
    """Диаграмма классов основных сервисов подсистемы."""
    d = Diagram("Классы сервисов")
    box = ("rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;"
           "fillColor=#FFFFFF;strokeColor=#333333;")

    def cls(name, attrs, methods, x, y, w, stereotype=""):
        lines = len(attrs) + len(methods) + (1 if stereotype else 0)
        h = 34 + 19 * lines + (10 if attrs else 0) + (10 if methods else 0)
        return d.node(_cls(name, attrs, methods, stereotype), x, y, w, h, box)

    ctrl = cls("TimerController (QObject)", ["status: TimerStatus"],
               ["start(task_id), pause(), resume(), stop()", "poll_idle() – раз в 1 с",
                "resolve_unfinished(ended_at)",
                "сигналы: status_changed, tick, unfinished_detected,",
                "idle_started, idle_returned, idle_auto_paused"], 30, 20, 420)
    det = cls("IdleDetector", ["threshold_s: float"],
              ["observe(now, idle_s) → WentIdle | CameBack", "reset()"], 600, 20, 340)
    d.node("<b>TimeTracking</b> – сборка подсистемы: создает и хранит сервисы; общие "
           "clock: Clock, tz, idle_source: IdleSource", 10, 230, 1000, 510,
           GROUP + "align=left;spacingLeft=8;fontStyle=0;")
    timer = cls("TimerService", ["state: TimerState", "_task_id, _entry_id"],
                ["start(task_id, started_at=None)", "pause(at=None), resume()",
                 "stop(at=None), pause_idle(at)", "heartbeat(active_at=None)",
                 "mark_unfinished()", "resolve_unfinished(ended_at)", "sync()"], 30, 275, 290)
    idle = cls("IdleService", [], ["settings(), save_settings(s)",
               "went_idle(since, task_id, mode)", "came_back(period_id, back_at)",
               "pending(period=None)", "resolve(period_id, resolution,",
               "    split_at, target_task_id)", "_carve(a, b, now, task_id)"], 380, 275, 300)
    entries = cls("EntryService", [], ["add(draft, resolution=None)",
                  "update(entry_id, draft, resolution)", "preview(draft) → было / стало",
                  "split(entry_id, at, task_id)", "delete(id) → EntrySnapshot",
                  "restore(snapshot)", "in_period(period)"], 720, 275, 280)
    history = cls("HistoryService", [], ["day(day) → DayReview", "week(day) → WeekReview",
                  "confirm_day(day), confirm_week(day)", "unlock_day(day, reason)",
                  "changes() – журнал правок"], 30, 575, 290)
    day = cls("DayService", [], ["summary(day, tz) → DaySummary",
              "(учтено, оценка, спорное, пропуски)"], 380, 575, 300)
    proj = cls("ProjectService, TaskService", [], ["create, update, archive, complete",
               "duplicate, delete, summaries", "search(query), recent()"], 720, 575, 280)

    clock = cls("Clock", [], ["now() → datetime (UTC)"], 30, 800, 220, "interface")
    sysclk = cls("SystemClock", [], [], 10, 940, 120)
    fake = cls("FakeClock", [], ["set(t), advance(**delta)"], 140, 940, 190)
    src = cls("IdleSource", [], ["idle_seconds() → float | None"], 400, 800, 260, "protocol")
    win = cls("WindowsIdleSource", [], [], 360, 940, 160)
    mac = cls("MacIdleSource", [], [], 530, 940, 130)
    null = cls("NullIdleSource, FakeIdleSource", [], [], 360, 1010, 300)
    errors = cls("TimeTrackingError", [], [], 740, 800, 240)
    errs = d.node("<b>ValidationError</b> (field), <b>NotFoundError</b>,<br><b>OverlapError</b>, "
                  "<b>DayLockedError</b>,<br><b>TimerStateError</b>", 720, 940, 280, 70,
                  "rounded=0;fillColor=#FFFFFF;strokeColor=#333333;")

    use = DEP
    impl = "dashed=1;endArrow=block;endFill=0;endSize=12;"
    inh = "endArrow=block;endFill=0;endSize=12;"
    d.edge(ctrl, timer, style=use + "exitX=0.3;exitY=1;entryX=0.5;entryY=0;")
    d.edge(ctrl, idle, style=use + "exitX=0.8;exitY=1;entryX=0.5;entryY=0;")
    d.edge(ctrl, det, style=use)
    d.edge(ctrl, src, "опрос простоя", use + LBL + ORTHO + "exitX=1;exitY=0.8;entryX=0.5;entryY=0;",
           points=[(1030, 154), (1030, 770), (530, 770)])
    d.edge(idle, timer, "sync()", use + LBL + "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    d.edge(timer, entries, "check_interval", use + LBL + ORTHO +
           "exitX=0.5;exitY=1;entryX=0.5;entryY=1;", points=[(175, 552), (860, 552)])
    d.edge(sysclk, clock, style=impl)
    d.edge(fake, clock, style=impl)
    d.edge(win, src, style=impl)
    d.edge(mac, src, style=impl)
    d.edge(null, src, style=impl + ORTHO + "exitX=0;exitY=0.5;entryX=0.1;entryY=1;",
           points=[(345, 1028), (345, 910), (426, 910)])
    d.edge(errs, errors, style=inh)
    d.edge(style=use, src_pt=(140, 740), tgt_pt=(140, 800))
    d.node("все сервисы получают время через Clock", 150, 752, 260, 24, TEXT.format("left"))
    d.node("рамка – композиция (TimeTracking владеет сервисами); пустой треугольник – "
           "наследование / реализация; пунктир – зависимость", 10, 1060, 1000, 24,
           TEXT.format("left"))
    return d.save(OUT, "09_classes")


def idle_sequence():
    """Диаграмма последовательности: обнаружение бездействия и ответ «Частично»."""
    d = Diagram("Последовательность обработки бездействия")
    names = ["Пользователь", "TimerController", "IdleSource", "IdleDetector", "IdleService",
             "IdleActions,<br>диалоги", "SQLite"]
    xs = [60, 200, 340, 480, 640, 820, 980]
    top = 20
    head = "rounded=0;fillColor=#FFFFFF;strokeColor=#333333;fontStyle=1;"
    msg = ARROW + "verticalAlign=bottom;" + LBL
    ret = RETURN + "verticalAlign=bottom;" + LBL
    y = [100]

    def call(a, b, text, style=msg, step=36):
        d.edge(label=text, style=style, src_pt=(xs[a], y[0]), tgt_pt=(xs[b], y[0]))
        y[0] += step

    def note(text, x, w=300, h=26):
        d.node(text, x, y[0] - 14, w, h,
               "shape=note;size=10;fillColor=#FFFDE7;strokeColor=#999999;")
        y[0] += h + 24

    note("опрос раз в 1 с, пока идет учет; ввода нет с 11:05", xs[1] + 10, 330)
    call(1, 2, "idle_seconds()")
    call(2, 1, "600 с", ret)
    call(1, 3, "observe(11:15, 600)")
    call(3, 1, "WentIdle(since = 11:05)", ret)
    call(1, 4, "went_idle(11:05, task_id, ASK)")
    call(4, 6, "INSERT idle_period", step=48)
    note("пользователь вернулся в 11:28", xs[0] + 10, 220)
    call(1, 2, "idle_seconds()")
    call(2, 1, "0 с", ret)
    call(1, 3, "observe(11:28, 0)")
    call(3, 1, "CameBack(back_at = 11:28)", ret)
    call(1, 4, "came_back(period_id, 11:28)")
    call(4, 6, "UPDATE ended_at")
    call(1, 5, "сигнал idle_returned(info)")
    call(5, 0, "«Вас не было 23 минуты»")
    call(0, 5, "«Частично», работа до 11:20")
    call(5, 4, "resolve(id, PARTIAL, 11:20)", step=48)
    note("одна транзакция: при ошибке все изменения откатываются", xs[4] + 10, 340)
    call(4, 6, "_carve: закрыть запись в 11:20")
    call(4, 6, "новая запись с 11:28")
    call(4, 6, "UPDATE resolution, resolved_at")
    call(4, 1, "TimerService.sync()", ret)
    call(5, 0, "итоги дня пересчитаны", ret)
    bottom = y[0]
    for name, x in zip(names, xs):
        d.node(name, x - 65, top, 130, 44, head)
        d.edge(style="dashed=1;endArrow=none;", src_pt=(x, top + 44), tgt_pt=(x, bottom))
    return d.save(OUT, "10_idle_sequence")


ALL = (journey_map, use_case, er_model, timer_states, idle_activity, process_asis,
       process_tobe, components, classes, idle_sequence)


if __name__ == "__main__":
    for fn in ALL:
        print(fn())
