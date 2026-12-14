"""Схемы промежуточного отчета Григорьевой А. (подсистема цифровой концентрации).

Основа — схемы из ее отчета по практике (diplom_docs/_tools/diagrams.py); убраны
связи с другой подсистемой, этапы обозначены как «следующий этап».
"""

from pathlib import Path

from diagrams import (ACT, ACTOR, ARROW, ASSOC, COMP, DEP, DOC, GROUP, LBL, ORTHO, OTHER, PLANNED,
                      RETURN, STORE, TEXT, UC, _cls, _lanes)
from drawio import Diagram, table_label

OUT = Path(__file__).resolve().parents[2] / "anna" / "drafts" / "report"


def use_case():
    d = Diagram("Варианты использования")
    d.node("Подсистема управления цифровой концентрацией", 160, 20, 680, 600,
           "rounded=0;fillColor=none;verticalAlign=top;fontStyle=1;")
    user = d.node("Пользователь", 50, 280, 40, 80, ACTOR)
    trusted = d.node("Доверенное лицо", 920, 440, 40, 80, ACTOR)
    os_actor = d.node("Операционная<br>система", 920, 130, 40, 80, ACTOR)

    left = [
        "Управлять профилями концентрации",
        "Настроить списки сайтов и программ",
        "Привязать профиль к проекту или задаче",
        "Запустить концентрацию",
        "Завершить сессию досрочно",
        "Просмотреть историю сессий",
        "Управлять настройками и данными",
    ]
    uc = {}
    for i, text in enumerate(left):
        uc[text] = d.node(text, 190, 60 + i * 78, 260, 56, UC)
        d.edge(user, uc[text], style=ASSOC + "entryX=0;entryY=0.5;")

    right = {
        "apply": ("Применить ограничения", 70),
        "preview": ("Просмотреть ограничения перед запуском", 160),
        "notify": ("Уведомить о блокировке и оставшемся времени", 250),
        "restore": ("Восстановить строгий режим после перезапуска", 340),
        "password": ("Снять строгий режим по паролю", 440),
        "set_pw": ("Задать пароль доверенного лица", 530),
    }
    for key, (text, y) in right.items():
        uc[key] = d.node(text, 560, y, 250, 56, UC)

    side = ASSOC + "entryX=1;entryY=0.5;"
    d.edge(os_actor, uc["apply"], style=side)
    d.edge(os_actor, uc["restore"], style=side)
    d.edge(trusted, uc["password"], style=side)
    d.edge(trusted, uc["set_pw"], style=side)

    start = uc["Запустить концентрацию"]
    d.edge(start, uc["apply"], "«include»", DEP + LBL + "exitX=0.85;exitY=0.1;entryX=0.1;entryY=0.85;")
    d.edge(start, uc["preview"], "«include»", DEP + LBL + "exitX=0.95;exitY=0.25;entryX=0.05;entryY=0.75;")
    d.edge(start, uc["notify"], "«include»", DEP + LBL + "exitX=1;exitY=0.5;entryX=0;entryY=0.7;")
    d.edge(uc["password"], uc["Завершить сессию досрочно"], "«extend»",
           DEP + LBL + "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    return d.save(OUT, "01_use_case")


def er_model():
    d = Diagram("Модель данных")
    grey = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#EEEEEE;"
    box = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#FFFFFF;"
    planned = box + "dashed=1;strokeColor=#888888;"

    def table(name, rows, x, y, w, style, note=""):
        h = 42 + 17 * len(rows)
        return d.node(table_label(name, rows, note), x, y, w, h, style)

    project = table("project", ["id: INTEGER PK", "name: TEXT", "…"], 20, 20, 210, grey,
                    "(справочник)")
    task = table("task", ["id: INTEGER PK", "project_id: FK → project", "name: TEXT", "…"],
                 20, 170, 210, grey, "(справочник)")
    profile = table("focus_profile", [
        "id: INTEGER PK", "name: TEXT UNIQUE", "duration_min: INTEGER",
        "mode: soft | strict", "site_mode: black | white", "app_mode: black | white",
        "unlock_policy: none | password", "project_id: FK → project NULL",
        "task_id: FK → task NULL", "created_at, updated_at: DATETIME",
    ], 310, 20, 280, box)
    rule = table("focus_rule", [
        "id: INTEGER PK", "profile_id: FK → focus_profile", "resource_type: site | app",
        "kind: list | exception", "value: TEXT (домен или путь к exe)", "title: TEXT",
    ], 680, 20, 270, box)
    session = table("focus_session", [
        "id: INTEGER PK", "profile_id: FK → focus_profile NULL", "profile_name: TEXT",
        "profile_snapshot: JSON", "mode: soft | strict", "task_id: FK → task NULL",
        "started_at: DATETIME (UTC)", "planned_end_at: DATETIME (UTC)",
        "ended_at: DATETIME NULL", "status: active | finished",
        "end_reason: completed | early_soft |", "      password | recovered NULL",
        "unlock_hash: TEXT NULL",
    ], 310, 290, 280, box)
    block = table("focus_block_event", [
        "id: INTEGER PK", "session_id: FK → focus_session", "occurred_at: DATETIME",
        "resource_type: site | app", "target: TEXT", "action: blocked | terminated",
    ], 680, 290, 270, box)
    bypass = table("focus_bypass_attempt", [
        "id: INTEGER PK", "session_id: FK → focus_session", "occurred_at: DATETIME",
        "attempt_type: TEXT", "details: TEXT", "prevented: BOOLEAN",
    ], 680, 480, 270, planned, "(следующий этап)")
    table("app_setting", ["key: TEXT PK", "value: TEXT", "ключи модуля: focus.*"],
          20, 380, 210, box)
    usage = table("site_usage", ["id: INTEGER PK", "started_at: DATETIME", "domain: TEXT",
                                 "seconds: INTEGER", "task_id: FK → task NULL"],
                  20, 500, 210, planned, "(следующий этап)")

    rel = "edgeStyle=orthogonalEdgeStyle;endFill=0;startFill=0;endSize=12;startSize=12;"
    one_many = rel + "startArrow=ERmandOne;endArrow=ERmany;"
    opt_many = rel + "startArrow=ERzeroToOne;endArrow=ERmany;"
    d.edge(project, task, style=one_many)
    d.edge(project, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.15;")
    d.edge(task, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.6;")
    d.edge(task, session, style=opt_many + "exitX=1;exitY=0.8;entryX=0;entryY=0.3;")
    d.edge(task, usage, style=opt_many + "exitX=0;exitY=0.7;entryX=0;entryY=0.3;",
           points=[(8, 290), (8, 560)])
    d.edge(profile, rule, style=one_many + "exitX=1;exitY=0.2;entryX=0;entryY=0.3;")
    d.edge(profile, session, style=opt_many)
    d.edge(session, block, style=one_many + "exitX=1;exitY=0.25;entryX=0;entryY=0.4;")
    d.edge(session, bypass, style=one_many + "exitX=1;exitY=0.8;entryX=0;entryY=0.4;")
    return d.save(OUT, "02_er_model")


def session_states():
    d = Diagram("Состояния сессии")
    st = "rounded=1;arcSize=30;fillColor=#FFFFFF;strokeColor=#333333;"
    start = d.node("", 30, 247, 26, 26, "ellipse;fillColor=#000000;strokeColor=#000000;")
    setup = d.node("Настройка и просмотр ограничений", 100, 230, 170, 60, st)
    active = d.node("<b>Активна</b><br>ограничения применены", 380, 230, 180, 60, st)
    recover = d.node("Восстановление при запуске приложения", 380, 520, 180, 60, st)
    done = d.node("Завершена по времени", 820, 40, 220, 50, st)
    early = d.node("Прервана досрочно<br>(мягкий режим)", 820, 235, 220, 50, st)
    pw = d.node("Снята по паролю<br>(строгий режим)", 820, 395, 220, 50, st)
    closed = d.node("Закрыта при восстановлении", 820, 525, 220, 50, st)
    end = d.node("", 1120, 295, 30, 30, "ellipse;shape=endState;fillColor=#000000;")

    lbl = ARROW + "verticalAlign=bottom;"
    d.edge(start, setup, style=ARROW)
    d.edge(setup, active, "запуск", lbl)
    d.edge(active, done, "время истекло / снять ограничения",
           lbl + "exitX=0.8;exitY=0;entryX=0;entryY=0.5;", points=[(524, 65)])
    d.edge(active, early, "«Завершить досрочно» / снять ограничения", lbl)
    d.edge(active, pw, "верный пароль / снять ограничения",
           lbl + "exitX=0.8;exitY=1;entryX=0;entryY=0.5;", points=[(524, 420)])
    d.edge(active, active, "", ARROW + "exitX=0.1;exitY=0;entryX=0.4;entryY=0;",
           points=[(398, 180), (452, 180)])
    d.node("доступ к запрещенному ресурсу /<br>блокировка и запись события",
           300, 135, 220, 40, TEXT.format("center"))
    d.edge(active, recover, "", ARROW + "exitX=0.2;exitY=1;entryX=0.2;entryY=0;")
    d.node("сбой или<br>перезапуск", 300, 385, 110, 40, TEXT.format("right"))
    d.edge(recover, active, "", ARROW + "exitX=0.6;exitY=0;entryX=0.6;entryY=1;")
    d.node("[строгий режим и время<br>не истекло] / применить снова", 494, 455, 200, 40,
           TEXT.format("left"))
    d.edge(recover, closed, "[мягкий режим или время истекло] /<br>снять ограничения", lbl)
    for s in (done, early, pw, closed):
        d.edge(s, end, style=ARROW + "edgeStyle=orthogonalEdgeStyle;")
    return d.save(OUT, "03_session_states")


def start_sequence():
    d = Diagram("Запуск и завершение сессии")
    names = ["Пользователь", "Окно запуска", "Сервис сессий", "БД",
             "Блокировщик сайтов", "Блокировщик программ"]
    life = "shape=umlLifeline;perimeter=lifelinePerimeter;container=0;collapsible=0;size=44;"
    cx = {}
    for i, n in enumerate(names):
        x = 20 + i * 165
        d.node(n, x, 20, 140, 690, life)
        cx[n] = x + 70

    def msg(a, b, y, text, ret=False):
        style = (RETURN if ret else ARROW) + "verticalAlign=bottom;" + LBL
        d.edge(label=text, style=style, src_pt=(cx[a], y), tgt_pt=(cx[b], y))

    msg("Пользователь", "Окно запуска", 100, "Начать с фокусом")
    msg("Окно запуска", "Сервис сессий", 140, "start(профиль, задача)")
    msg("Сервис сессий", "БД", 180, "создать сессию со снимком профиля")
    msg("Сервис сессий", "Блокировщик сайтов", 220, "apply(домены)")
    msg("Блокировщик сайтов", "Сервис сессий", 260, "hosts записан, кэш DNS сброшен", ret=True)
    msg("Сервис сессий", "Блокировщик программ", 300, "start(правила)")
    msg("Сервис сессий", "Окно запуска", 340, "сессия активна, обратный отсчет", ret=True)

    frame = "shape=umlFrame;whiteSpace=wrap;html=1;width=150;height=26;fillColor=none;"
    d.node("loop [каждую секунду]", 330, 370, 700, 110, frame)
    msg("Блокировщик программ", "Сервис сессий", 420, "on_blocked(программа)")
    msg("Сервис сессий", "БД", 460, "запись focus_block_event")

    d.node("opt [время истекло]", 180, 500, 850, 200, frame)
    msg("Сервис сессий", "Блокировщик сайтов", 550, "clear()")
    msg("Сервис сессий", "Блокировщик программ", 590, "stop()")
    msg("Сервис сессий", "БД", 630, "ended_at, end_reason = completed")
    msg("Сервис сессий", "Окно запуска", 670, "уведомление «Ограничения сняты»", ret=True)
    return d.save(OUT, "04_sequence_start")


ALL = (use_case, er_model, session_states, start_sequence)


# Итоговый отчет: схемы по фактической реализации, функции следующего этапа – пунктиром.
PLANNED = "dashed=1;strokeColor=#888888;fontColor=#555555;"


def use_case_final():
    d = Diagram("Варианты использования (итоговый отчет)")
    d.node("Подсистема управления цифровой концентрацией", 160, 20, 680, 560,
           "rounded=0;fillColor=none;verticalAlign=top;fontStyle=1;")
    user = d.node("Пользователь", 50, 250, 40, 80, ACTOR)
    os_actor = d.node("Операционная<br>система", 920, 90, 40, 80, ACTOR)
    browser = d.node("Браузер<br>с расширением", 920, 300, 40, 80, ACTOR)

    left = [
        "Создать и изменить профиль",
        "Настроить черный или белый список сайтов",
        "Настроить черный или белый список программ",
        "Запустить сессию концентрации",
        "Завершить сессию досрочно",
        "Просмотреть историю сессий",
    ]
    uc = {}
    for i, text in enumerate(left):
        uc[text] = d.node(text, 190, 60 + i * 80, 260, 56, UC)
        d.edge(user, uc[text], style=ASSOC + "entryX=0;entryY=0.5;")

    right = {
        "preview": ("Просмотреть ограничения перед запуском", 60, ""),
        "apps": ("Закрыть запрещенные программы", 150, ""),
        "sites": ("Ограничить запросы к сайтам", 240, ""),
        "clear": ("Снять ограничения", 330, ""),
        "recover": ("Снять оставшиеся ограничения после сбоя", 420, ""),
        "strict": ("Строгий режим и пароль доверенного лица (следующий этап)", 505, PLANNED),
    }
    for key, (text, y, extra) in right.items():
        uc[key] = d.node(text, 560, y, 250, 56, UC + extra)

    side = ASSOC + "entryX=1;entryY=0.5;"
    d.edge(os_actor, uc["apps"], style=side)
    d.edge(browser, uc["sites"], style=side)
    d.edge(browser, uc["clear"], style=side)

    start = uc["Запустить сессию концентрации"]
    stop = uc["Завершить сессию досрочно"]
    d.edge(start, uc["preview"], "«include»",
           DEP + LBL + "exitX=0.8;exitY=0.05;entryX=0.1;entryY=0.85;")
    d.edge(start, uc["apps"], "«include»", DEP + LBL + "exitX=0.95;exitY=0.25;entryX=0;entryY=0.7;")
    d.edge(start, uc["sites"], "«include»", DEP + LBL + "exitX=1;exitY=0.5;entryX=0;entryY=0.6;")
    d.edge(stop, uc["clear"], "«include»", DEP + LBL + "exitX=1;exitY=0.3;entryX=0;entryY=0.6;")
    return d.save(OUT, "f1_use_case")


def er_model_final():
    d = Diagram("Модель данных (итоговый отчет)")
    grey = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#EEEEEE;"
    box = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#FFFFFF;"
    planned = box + PLANNED

    def table(name, rows, x, y, w, style, note=""):
        h = 42 + 17 * len(rows)
        return d.node(table_label(name, rows, note), x, y, w, h, style)

    project = table("project", ["id: INTEGER PK", "name: TEXT", "…"], 20, 20, 210, grey,
                    "(общая)")
    task = table("task", ["id: INTEGER PK", "project_id: FK → project", "name: TEXT", "…"],
                 20, 170, 210, grey, "(общая)")
    profile = table("focus_profile", [
        "id: INTEGER PK", "name: TEXT UNIQUE", "duration_min: INTEGER",
        "mode: soft | strict", "site_mode: black | white", "app_mode: black | white",
        "unlock_policy: none | password", "project_id: FK → project NULL",
        "task_id: FK → task NULL", "created_at, updated_at: DATETIME",
    ], 310, 20, 280, box)
    rule = table("focus_rule", [
        "id: INTEGER PK", "profile_id: FK → focus_profile", "resource_type: site | app",
        "kind: list | exception", "value: TEXT (домен или путь к exe)", "title: TEXT NULL",
    ], 680, 20, 270, box)
    session = table("focus_session", [
        "id: INTEGER PK", "profile_id: FK → focus_profile NULL", "profile_name: TEXT",
        "profile_snapshot: JSON", "mode: soft | strict", "task_id: FK → task NULL",
        "started_at: DATETIME (UTC)", "planned_end_at: DATETIME (UTC)",
        "ended_at: DATETIME NULL", "status: active | finished",
        "end_reason: completed | early_soft |", "      password | recovered NULL",
        "unlock_hash: TEXT NULL",
    ], 310, 290, 280, box)
    block = table("focus_block_event", [
        "id: INTEGER PK", "session_id: FK → focus_session", "occurred_at: DATETIME",
        "resource_type: site | app", "target: TEXT", "action: blocked | terminated",
    ], 680, 290, 270, planned, "(следующий этап)")
    table("app_setting", ["key: TEXT PK", "value: TEXT"], 20, 380, 210, grey, "(общая)")

    rel = "edgeStyle=orthogonalEdgeStyle;endFill=0;startFill=0;endSize=12;startSize=12;"
    one_many = rel + "startArrow=ERmandOne;endArrow=ERmany;"
    opt_many = rel + "startArrow=ERzeroToOne;endArrow=ERmany;"
    d.edge(project, task, style=one_many)
    d.edge(project, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.15;")
    d.edge(task, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.6;")
    d.edge(task, session, style=opt_many + "exitX=1;exitY=0.8;entryX=0;entryY=0.3;")
    d.edge(profile, rule, style=one_many + "exitX=1;exitY=0.2;entryX=0;entryY=0.3;")
    d.edge(profile, session, style=opt_many)
    d.edge(session, block, style=one_many + PLANNED + "exitX=1;exitY=0.25;entryX=0;entryY=0.4;")
    return d.save(OUT, "f2_er_model")


def session_states_final():
    d = Diagram("Состояния мягкой сессии")
    st = "rounded=1;arcSize=30;fillColor=#FFFFFF;strokeColor=#333333;"
    start = d.node("", 20, 247, 26, 26, "ellipse;fillColor=#000000;strokeColor=#000000;")
    preview = d.node("Предпросмотр<br>ограничений", 70, 230, 150, 60, st)
    active = d.node("<b>Активна</b><br>ограничения применены", 380, 230, 190, 60, st)
    confirm = d.node("Подтверждение досрочного завершения", 380, 40, 190, 60, st)
    clearing = d.node("Снятие ограничений", 760, 230, 180, 60, st)
    recover = d.node("Восстановление при следующем запуске", 380, 440, 190, 60, st)
    done = d.node("Завершена<br>(completed, early_soft, recovered)", 1040, 230, 200, 60, st)
    end = d.node("", 1300, 245, 30, 30, "ellipse;shape=endState;fillColor=#000000;")

    lbl = ARROW + "verticalAlign=bottom;"
    d.edge(start, preview, style=ARROW)
    d.edge(preview, active, "«Начать<br>фокус»", lbl)
    d.edge(preview, end, "«Отмена»", lbl + "exitX=0.5;exitY=1;entryX=0.5;entryY=1;",
           points=[(145, 560), (1315, 560)])
    d.edge(active, active, "", ARROW + "exitX=0.1;exitY=1;entryX=0.35;entryY=1;",
           points=[(399, 330), (446, 330)])
    d.node("каждую секунду /<br>закрыть программы,<br>продлить аренду правил",
           250, 315, 140, 50, TEXT.format("right"))
    d.edge(active, confirm, "", ARROW + "exitX=0.3;exitY=0;entryX=0.3;entryY=1;")
    d.node("«Завершить<br>досрочно»", 300, 140, 130, 40, TEXT.format("right"))
    d.edge(confirm, active, "", ARROW + "exitX=0.7;exitY=1;entryX=0.7;entryY=0;")
    d.node("«Продолжить фокус»", 514, 140, 140, 40, TEXT.format("left"))
    d.edge(confirm, clearing, "«Завершить фокус»", lbl + "exitX=1;exitY=0.5;entryX=0.5;entryY=0;",
           points=[(850, 70)])
    d.edge(active, clearing, "время истекло", lbl)
    d.edge(clearing, done, "сняты", lbl)
    d.edge(clearing, active, "ошибка / показать «Повторить»",
           ARROW + "verticalAlign=top;exitX=0.3;exitY=1;entryX=0.9;entryY=1;",
           points=[(814, 310), (551, 310)])
    d.edge(active, recover, "", ARROW + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    d.node("сбой<br>приложения", 485, 360, 100, 40, TEXT.format("left"))
    d.edge(recover, done, "ограничения сняты / recovered",
           lbl + "exitX=1;exitY=0.5;entryX=0.5;entryY=1;", points=[(1140, 470)])
    d.edge(done, end, style=ARROW)
    return d.save(OUT, "f3_session_states")


def sequence_final():
    d = Diagram("Запуск и завершение сессии (итоговый отчет)")
    names = ["Пользователь", "Раздел «Фокус»", "SessionService", "БД",
             "WindowsBlocker", "Расширение браузера"]
    life = "shape=umlLifeline;perimeter=lifelinePerimeter;container=0;collapsible=0;size=44;"
    cx = {}
    for i, n in enumerate(names):
        x = 20 + i * 165
        d.node(n, x, 20, 140, 850, life)
        cx[n] = x + 70

    def msg(a, b, y, text, ret=False):
        style = (RETURN if ret else ARROW) + "verticalAlign=bottom;" + LBL
        d.edge(label=text, style=style, src_pt=(cx[a], y), tgt_pt=(cx[b], y))

    msg("Пользователь", "Раздел «Фокус»", 100, "запуск профиля")
    msg("Раздел «Фокус»", "SessionService", 135, "preview(профиль)")
    msg("SessionService", "Раздел «Фокус»", 170, "план: длительность, списки", ret=True)
    msg("Пользователь", "Раздел «Фокус»", 205, "«Начать фокус»")
    msg("Раздел «Фокус»", "SessionService", 240, "start(план)")
    msg("SessionService", "БД", 275, "запись сессии со снимком")
    msg("SessionService", "WindowsBlocker", 310, "apply(ограничения)")
    d.node("закрыть программы,<br>записать hosts", cx["WindowsBlocker"] + 8, 325, 130, 34,
           TEXT.format("left") + "fontStyle=2;")
    msg("WindowsBlocker", "Расширение браузера", 380, "правила сайтов, срок 8 с")
    msg("Расширение браузера", "WindowsBlocker", 415, "подтверждение", ret=True)
    msg("SessionService", "БД", 450, "фиксация транзакции")
    msg("SessionService", "Раздел «Фокус»", 485, "сессия активна", ret=True)

    frame = "shape=umlFrame;whiteSpace=wrap;html=1;width=160;height=26;fillColor=none;"
    d.node("loop [каждую секунду]", 180, 505, 850, 125, frame)
    msg("Раздел «Фокус»", "SessionService", 555, "tick()")
    msg("SessionService", "WindowsBlocker", 585, "poll(): закрыть программы")
    msg("WindowsBlocker", "Расширение браузера", 615, "продлить срок правил")

    d.node("opt [время истекло]", 180, 645, 850, 210, frame)
    msg("SessionService", "WindowsBlocker", 695, "clear()")
    msg("WindowsBlocker", "Расширение браузера", 730, "снять правила")
    msg("Расширение браузера", "WindowsBlocker", 765, "подтверждение", ret=True)
    msg("SessionService", "БД", 800, "ended_at, end_reason = completed")
    msg("SessionService", "Раздел «Фокус»", 835, "итог и запись в истории", ret=True)
    return d.save(OUT, "f4_sequence")


def process_asis_final():
    """Существующий способ сосредоточенной работы в NormDev."""
    d = Diagram("Существующий процесс")
    ys = _lanes(d, ["Исполнитель", "Компьютер исполнителя", "Руководитель"], 1180,
                [190, 140, 110])
    plan = d.node("Берёт задачу клиента и решает поработать без отвлечений", 80, ys[0] + 20,
                  210, 70, ACT)
    self_ctrl = d.node("Сам закрывает вкладки, выключает уведомления", 340, ys[0] + 20,
                       210, 70, ACT)
    q = d.node("Отвлекло уведомление или привычка?", 590, ys[0] + 5, 260, 100,
               "rhombus;fillColor=#FFFFFF;strokeColor=#333333;")
    back = d.node("Возвращается к задаче, когда заметит отвлечение", 890, ys[0] + 20, 230, 70,
                  ACT)
    browser = d.node("Браузер: документация, рабочие сервисы и отвлекающие сайты рядом",
                     80, ys[1] + 35, 260, 70, DOC)
    chats = d.node("Telegram: чаты клиентов и личные чаты в одном приложении", 380, ys[1] + 35,
                   250, 70, DOC)
    ext = d.node("Личное расширение-блокировщик – у кого-то есть, у кого-то нет", 680, ys[1] + 35,
                 260, 70, DOC)
    lead = d.node("Видит только итог: задача сделана позже срока", 340, ys[2] + 25, 260, 60, ACT)
    lab = ARROW + LBL
    d.edge(plan, self_ctrl, style=ARROW)
    d.edge(self_ctrl, q, style=ARROW)
    d.edge(q, back, "да", lab)
    d.edge(q, plan, "нет – работа идёт", lab + ORTHO + "exitX=0.5;exitY=0;entryX=0.5;entryY=0;",
           points=[(720, ys[0] + 2), (185, ys[0] + 2)])
    d.edge(browser, q, style=DEP + ORTHO + "exitX=0.5;exitY=0;entryX=0.2;entryY=0.8;")
    d.edge(chats, q, style=DEP + ORTHO + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    d.edge(ext, q, "может ограничить сайты", DEP + LBL + ORTHO + "exitX=0.5;exitY=0;entryX=0.8;entryY=0.8;")
    d.edge(back, lead, style=DEP + ORTHO + "exitX=0.5;exitY=1;entryX=1;entryY=0.5;")
    d.node("сплошная стрелка – действия исполнителя; пунктир – источники отвлечений и средства; "
           "сведений о сосредоточенной работе никто не собирает", 60, ys[2] + 120, 1100, 24,
           TEXT.format("left"))
    return d.save(OUT, "f5_process_asis")


def process_tobe_final():
    """Сосредоточенная работа с подсистемой и граница версии."""
    d = Diagram("Процесс с подсистемой")
    ys = _lanes(d, ["Исполнитель", "TimeTracker на компьютере исполнителя", "Браузер и ОС"],
                1180, [120, 190, 150])
    pick = d.node("Выбирает профиль и смотрит сводку ограничений", 80, ys[0] + 25, 220, 70, ACT)
    work = d.node("Работает над задачей; рабочий таймер ведётся отдельно", 360, ys[0] + 25,
                  240, 70, ACT)
    stop = d.node("Завершает досрочно с подтверждением или ждёт окончания", 660, ys[0] + 25,
                  250, 70, ACT)
    look = d.node("Смотрит историю сессий", 960, ys[0] + 30, 170, 60, ACT)
    svc = d.node("SessionService: снимок профиля, одна активная сессия, проверка раз в 1 с",
                 80, ys[1] + 30, 280, 70, ACT)
    clear = d.node("Снятие ограничений; после сбоя – при следующем запуске", 440, ys[1] + 30,
                   250, 70, ACT)
    db = d.node("Локальная база SQLite: профили и история", 800, ys[1] + 60, 230, 80, STORE)
    ext = d.node("Расширение Chrome/Edge: правила сайтов", 80, ys[2] + 40, 240, 60, ACT)
    hosts = d.node("Файл hosts: чёрный список сайтов", 380, ys[2] + 40, 220, 60, ACT)
    proc = d.node("Процессы: закрытие запрещённых программ", 660, ys[2] + 40, 240, 60, ACT)
    lab = ARROW + LBL
    d.edge(pick, svc, "запуск", lab + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    d.edge(pick, work, style=ARROW)
    d.edge(work, stop, style=ARROW)
    d.edge(stop, clear, style=ARROW + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    d.edge(svc, ext, style=DEP + "exitX=0.3;exitY=1;entryX=0.5;entryY=0;")
    d.edge(svc, hosts, style=DEP + ORTHO + "exitX=0.7;exitY=1;entryX=0.3;entryY=0;")
    d.edge(svc, proc, style=DEP + ORTHO + "exitX=0.95;exitY=1;entryX=0.3;entryY=0;",
           points=[(346, ys[2] + 15), (732, ys[2] + 15)])
    d.edge(svc, db, style=DEP + ORTHO + "exitX=0.5;exitY=0;entryX=0.5;entryY=0;",
           points=[(220, ys[1] + 15), (915, ys[1] + 15)])
    d.edge(clear, db, style=DEP + "exitX=1;exitY=0.6;entryX=0;entryY=0.4;")
    d.edge(db, look, style=DEP + ORTHO + "exitX=1;exitY=0.3;entryX=0.5;entryY=1;")
    d.node("Граница текущей версии: подсистема индивидуальная, история хранится только на "
           "компьютере исполнителя и руководителю не передаётся", 60, ys[2] + 160, 1100, 24,
           TEXT.format("left") + "fontStyle=2;")
    return d.save(OUT, "f6_process_tobe")


def components_final():
    d = Diagram("Компоненты")
    comp = COMP + "arcSize=6;"
    pkg = GROUP + "align=left;spacingLeft=8;"
    inner = GROUP + "fillColor=#FFFFFF;align=left;spacingLeft=8;fontStyle=0;"
    d.node("app/core – общая часть приложения", 20, 20, 320, 290, pkg)
    main = d.node("<b>MainWindow</b><br>главное окно, раздел «Фокус» в меню", 40, 60, 280, 60,
                  comp)
    start = d.node("<b>app/main.py, startup.py</b><br>один экземпляр (QLockFile), "
                   "снятие остатков при запуске", 40, 140, 280, 70, comp)
    ui = d.node("<b>app/core/ui</b><br>тема, кнопки, поля, диалоги", 40, 230, 280, 60, comp)

    d.node("app/focus – подсистема цифровой концентрации", 380, 20, 720, 560, pkg)
    d.node("Слой интерфейса (app/focus/ui)", 400, 55, 680, 110, inner)
    sec = d.node("<b>FocusSection</b><br>профили, редактор, активная сессия, история", 420, 90,
                 330, 60, comp)
    ctrl = d.node("<b>SessionController</b><br>проверка раз в 1 с", 770, 90, 290, 60, comp)
    d.node("Доменный слой (без Qt)", 400, 180, 680, 110, inner)
    prof = d.node("<b>ProfileService</b>, rules<br>проверка и нормализация", 420, 215, 300, 60,
                  comp)
    sess = d.node("<b>SessionService</b><br>запуск, завершение, восстановление, история", 740,
                  215, 320, 60, comp)
    d.node("Блокировщики (app/focus/blocker)", 400, 305, 680, 165, inner)
    win = d.node("<b>WindowsBlocker</b><br>порядок применения и снятия", 600, 340, 300, 55, comp)
    hb = d.node("<b>HostsBlocker</b>", 420, 410, 200, 45, comp)
    pb = d.node("<b>ProcessBlocker</b>", 640, 410, 200, 45, comp)
    bb = d.node("<b>BrowserBlocker</b>", 860, 410, 200, 45, comp)
    host = d.node("<b>browser/host.py</b> – программа связи Native Messaging", 420, 500, 640,
                  55, comp)

    d.node("Хранилище", 20, 340, 320, 200, pkg)
    orm = d.node("<b>SQLAlchemy</b> и <b>Alembic</b><br>focus_profile, focus_rule, "
                 "focus_session", 40, 375, 280, 65, comp)
    db = d.node("Файл SQLite normdev.db", 80, 455, 200, 65, STORE)

    d.node("Операционная система и браузер", 1140, 20, 260, 560, pkg)
    hosts = d.node("Файл hosts, ipconfig /flushdns", 1160, 380, 220, 55, comp)
    procs = d.node("Процессы: psutil, QueryFullProcessImageNameW", 1160, 290, 220, 65, comp)
    ext = d.node("<b>Расширение Chrome/Edge</b><br>declarativeNetRequest", 1160, 490, 220, 65,
                 comp)
    d.node("<b>app/timetracking</b><br>учёт времени (другая часть проекта); его сигналы "
           "не завершают сессию", 1160, 70, 220, 90, OTHER)

    dep = DEP + ORTHO
    d.edge(main, sec, style=ARROW + "exitX=1;exitY=0.5;entryX=0;entryY=0.5;")
    d.edge(start, sess, "recover()", DEP + LBL + ORTHO + "exitX=1;exitY=0.7;entryX=0.5;entryY=1;",
           points=[(360, 189), (360, 296), (900, 296)])
    d.edge(sec, ui, style=dep + "exitX=0.2;exitY=1;entryX=1;entryY=0.5;")
    d.edge(sec, ctrl, style=DEP)
    d.edge(sec, prof, style=DEP + "exitX=0.3;exitY=1;entryX=0.3;entryY=0;")
    d.edge(ctrl, sess, style=DEP)
    d.edge(sess, win, style=DEP + "exitX=0.4;exitY=1;entryX=0.7;entryY=0;")
    d.edge(win, hb, style=ARROW)
    d.edge(win, pb, style=ARROW)
    d.edge(win, bb, style=ARROW)
    d.edge(prof, orm, style=dep + "exitX=0;exitY=0.8;entryX=1;entryY=0.3;")
    d.edge(orm, db, style=DEP)
    d.edge(hb, hosts, style=dep + "exitX=0.5;exitY=1;entryX=0;entryY=0.5;",
           points=[(520, 474), (1125, 474), (1125, 407)])
    d.edge(pb, procs, style=dep + "exitX=0.5;exitY=1;entryX=0;entryY=0.5;",
           points=[(740, 486), (1140, 486), (1140, 322)])
    d.edge(bb, host, "policy.json", DEP + LBL)
    d.edge(host, ext, "Native Messaging", DEP + LBL + ORTHO + "exitX=1;exitY=0.5;entryX=0;entryY=0.5;")
    d.node("сплошная стрелка – создаёт / включает; пунктир – использует", 20, 600, 700, 24,
           TEXT.format("left"))
    return d.save(OUT, "f7_components")


def classes_final():
    d = Diagram("Классы")
    box = ("rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;"
           "fillColor=#FFFFFF;strokeColor=#333333;")

    def cls(name, attrs, methods, x, y, w, stereotype=""):
        lines = len(attrs) + len(methods) + (1 if stereotype else 0)
        h = 34 + 19 * lines + (10 if attrs else 0) + (10 if methods else 0)
        return d.node(_cls(name, attrs, methods, stereotype), x, y, w, h, box)

    sec = cls("FocusSection (Qt)", ["open_dialog"], ["create_profile(), edit_profile(id)",
              "start_profile(id), stop_session(id)", "prepare_close()"], 20, 20, 330)
    ctrl = cls("SessionController (QObject)", ["active: SessionInfo", "timer: QTimer 1 с"],
               ["start(plan), stop(id), refresh()", "сигналы: changed, finished, recovered"],
               400, 20, 340)
    prof = cls("ProfileService", [], ["create(draft), update(id, draft)", "get(id), list()"],
               20, 260, 300)
    sess = cls("SessionService", ["_blocker: Blocker", "_now: () → datetime"],
               ["preview(profile_id) → SessionPlan", "start(plan) → SessionInfo",
                "stop(id), tick(), recover()", "active(), history()"], 380, 260, 360)
    draft = cls("ProfileDraft", ["name, duration_min", "sites, apps", "site_mode, app_mode"], [],
                20, 430, 300)
    plan = cls("SessionPlan / SessionInfo", ["profile_name, duration_min, limits",
               "started_at, planned_end_at, ended_at", "end_reason"], [], 20, 600, 360)
    blk = cls("Blocker", ["simulated, warnings"], ["apply(limits)", "poll()", "clear()"],
              800, 260, 240, "protocol")
    mem = cls("MemoryBlocker", [], [], 800, 470, 160)
    win = cls("WindowsBlocker", [], ["apply / poll / clear"], 1000, 470, 220)
    hb = cls("HostsBlocker", [], ["apply(sites), clear()"], 820, 640, 220)
    pb = cls("ProcessBlocker", ["mode, paths"], ["poll() → ScanResult"], 1060, 640, 230)
    bb = cls("BrowserBlocker", ["revision, mode"], ["apply(sites, mode)", "poll(), clear()"],
             1310, 640, 220)
    lim = cls("Limits", ["sites, apps", "site_mode, app_mode"], [], 1100, 260, 220)
    use = DEP
    impl = "dashed=1;endArrow=block;endFill=0;endSize=12;"
    comp = "endArrow=diamondThin;endFill=1;endSize=14;"
    d.edge(sec, ctrl, style=use)
    d.edge(sec, prof, style=use + ORTHO + "exitX=0.3;exitY=1;entryX=0.3;entryY=0;")
    d.edge(ctrl, sess, style=use)
    d.edge(prof, draft, style=use)
    d.edge(sess, plan, style=use + ORTHO + "exitX=0.3;exitY=1;entryX=0.8;entryY=0;")
    d.edge(sess, blk, style=use)
    d.edge(blk, lim, style=use)
    d.edge(mem, blk, style=impl)
    d.edge(win, blk, style=impl)
    for part in (hb, pb, bb):
        d.edge(part, win, style=comp + ORTHO + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    d.node("ромб – композиция (WindowsBlocker состоит из трёх блокировщиков); пустой треугольник "
           "– реализация; пунктир – зависимость", 20, 800, 1300, 24, TEXT.format("left"))
    return d.save(OUT, "f8_classes")


FINAL = (use_case_final, er_model_final, session_states_final, sequence_final,
         process_asis_final, process_tobe_final, components_final, classes_final)


if __name__ == "__main__":
    for fn in ALL:
        print(fn())
