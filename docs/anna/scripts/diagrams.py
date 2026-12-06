"""Диаграммы этапа проектирования (первая практика)."""

from pathlib import Path

from drawio import Diagram, table_label

OUT = Path(__file__).resolve().parent.parent / "drafts" / "diagrams"

ACTOR = "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;"
UC = "ellipse;fillColor=#FFFFFF;strokeColor=#333333;"
ASSOC = "endArrow=none;"
DEP = "dashed=1;endArrow=open;endSize=10;"
GROUP = "rounded=1;arcSize=3;fillColor=#F5F5F5;strokeColor=#666666;verticalAlign=top;fontStyle=1;"
COMP = "rounded=1;fillColor=#FFFFFF;strokeColor=#333333;"
PLANNED = "rounded=1;dashed=1;fillColor=#FFFFFF;strokeColor=#888888;fontColor=#444444;"
ARROW = "endArrow=block;endFill=1;"
RETURN = "dashed=1;endArrow=open;"


def use_case():
    d = Diagram("Варианты использования")
    d.node("Подсистема цифровой концентрации", 160, 20, 640, 560,
           "rounded=0;fillColor=none;verticalAlign=top;fontStyle=1;")
    user = d.node("Пользователь", 50, 250, 40, 80, ACTOR)
    tt = d.node("Подсистема учета<br>времени", 880, 60, 40, 80, ACTOR)
    trusted = d.node("Доверенное лицо", 880, 380, 40, 80, ACTOR)

    col1 = [
        "Управлять профилями концентрации",
        "Настроить списки сайтов и программ",
        "Привязать профиль к задаче",
        "Запустить концентрацию",
        "Завершить сессию досрочно",
        "Просмотреть историю",
        "Управлять настройками и данными",
    ]
    uc = {}
    for i, text in enumerate(col1):
        uc[text] = d.node(text, 190, 70 + i * 70, 250, 56, UC)
        d.edge(user, uc[text], style=ASSOC + "entryX=0;entryY=0.5;")

    right = {
        "analytics": ("Предоставить данные о концентрации", 60),
        "start_task": ("Запустить профиль при начале задачи", 130),
        "notify": ("Уведомить о блокировке и оставшемся времени", 205),
        "preview": ("Просмотреть ограничения перед запуском", 280),
        "password": ("Снять строгий режим по паролю", 370),
        "set_pw": ("Задать пароль доверенного лица", 460),
    }
    for key, (text, y) in right.items():
        uc[key] = d.node(text, 520, y, 250, 56, UC)

    d.edge(tt, uc["start_task"], style=ASSOC)
    d.edge(tt, uc["analytics"], style=ASSOC)
    d.edge(trusted, uc["password"], style=ASSOC)
    d.edge(trusted, uc["set_pw"], style=ASSOC)

    start = uc["Запустить концентрацию"]
    d.edge(start, uc["preview"], "«include»", DEP)
    d.edge(start, uc["notify"], "«include»", DEP)
    d.edge(uc["start_task"], start, "«include»",
           DEP + "exitX=0;exitY=0.5;entryX=0.85;entryY=0.1;")
    d.edge(uc["password"], uc["Завершить сессию досрочно"], "«extend»", DEP)
    return d.save(OUT, "01_use_case")


def architecture():
    d = Diagram("Архитектура")
    ui_group = d.node("Представление — app/focus/ui (PySide6)", 20, 20, 700, 130, GROUP)
    ui_items = ["Список профилей", "Редактор профиля", "Окно предпросмотра",
                "Активная сессия", "История", "Значок в трее"]
    ui = [d.node(t, 30 + i * 113, 65, 105, 60, COMP) for i, t in enumerate(ui_items)]

    main = d.node("<b>Главное окно</b><br>app/core<br>вкладки «Учет времени» и «Концентрация»",
                  790, 20, 200, 130, COMP)

    d.node("Логика — app/focus/domain", 20, 190, 700, 130, GROUP)
    rules = d.node("Правила и нормализация<br><i>rules.py</i>", 40, 235, 200, 65, COMP)
    service = d.node("Сервис сессий<br><i>session_service.py</i>", 260, 235, 200, 65, COMP)
    repo = d.node("Репозитории<br><i>repository.py</i>", 480, 235, 220, 65, COMP)

    tt = d.node("<b>Учет времени</b><br>app/timetracking<br>(Закусилов Д.)",
                790, 190, 200, 130, "rounded=1;fillColor=#EEEEEE;strokeColor=#666666;")

    d.node("Блокировка — app/focus/blocker", 20, 360, 460, 130, GROUP)
    sites = d.node("Блокировщик сайтов<br><i>файл hosts</i>", 35, 405, 135, 65, COMP)
    apps = d.node("Блокировщик программ<br><i>psutil</i>", 180, 405, 135, 65, COMP)
    protected = d.node("Защищенный перечень процессов", 325, 405, 140, 65, COMP)

    d.node("Данные — app/core", 500, 360, 220, 130, GROUP)
    db = d.node("SQLite<br><i>SQLAlchemy, Alembic</i>", 520, 405, 180, 65,
                "shape=cylinder3;boundedLbl=1;size=10;fillColor=#FFFFFF;")

    d.node("Windows", 20, 530, 460, 90, GROUP)
    hosts = d.node("Файл hosts, кэш DNS", 35, 565, 200, 40, COMP)
    procs = d.node("Процессы пользователя", 265, 565, 200, 40, COMP)

    d.node("Планируется во второй практике", 790, 400, 200, 220,
           GROUP + "dashed=1;fillColor=#FAFAFA;")
    d.node("Служба строгого режима<br><i>app/focus/service</i>", 800, 440, 180, 75, PLANNED)
    d.node("Расширение браузера", 800, 535, 180, 60, PLANNED)

    d.edge(main, ui_group, style=ARROW + "exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    d.edge(ui[3], service, style=ARROW)
    d.edge(ui[1], rules, style=ARROW)
    d.edge(ui[4], repo, style=ARROW)
    d.edge(service, rules, style=ARROW)
    d.edge(service, repo, style=ARROW)
    d.edge(service, sites, style=ARROW)
    d.edge(service, apps, style=ARROW)
    d.edge(apps, protected, style=ARROW)
    d.edge(repo, db, style=ARROW)
    d.edge(sites, hosts, style=ARROW)
    d.edge(apps, procs, style=ARROW)
    d.edge(tt, service, "события таймера",
           ARROW + "exitX=0.3;exitY=0;entryX=0.9;entryY=0;verticalAlign=bottom;",
           points=[(850, 170), (440, 170)])
    d.edge(db, tt, "данные<br>для аналитики",
           DEP + "exitX=1;exitY=0.3;entryX=0;entryY=0.7;labelBackgroundColor=#FFFFFF;",
           points=[(750, 424), (750, 281)])
    return d.save(OUT, "02_architecture")


def er_model():
    d = Diagram("Модель данных")
    grey = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#EEEEEE;"
    box = "rounded=0;align=left;verticalAlign=top;spacingLeft=6;spacingTop=2;fillColor=#FFFFFF;"
    planned = box + "dashed=1;strokeColor=#888888;"

    def table(name, rows, x, y, w, style, note=""):
        h = 42 + 17 * len(rows)
        return d.node(table_label(name, rows, note), x, y, w, h, style)

    project = table("project", ["id: INTEGER PK", "name: TEXT", "…"], 20, 20, 210, grey, "(учет времени)")
    task = table("task", ["id: INTEGER PK", "project_id: FK → project", "name: TEXT",
                          "planned_minutes: INTEGER", "…"], 20, 170, 210, grey, "(учет времени)")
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
        "unlock_hash: TEXT NULL (П2)",
    ], 310, 290, 280, box)
    block = table("focus_block_event", [
        "id: INTEGER PK", "session_id: FK → focus_session", "occurred_at: DATETIME",
        "resource_type: site | app", "target: TEXT", "action: blocked | terminated",
    ], 680, 290, 270, box)
    bypass = table("focus_bypass_attempt", [
        "id: INTEGER PK", "session_id: FK → focus_session", "occurred_at: DATETIME",
        "attempt_type: TEXT", "details: TEXT", "prevented: BOOLEAN",
    ], 680, 480, 270, planned, "(П2)")
    table("app_setting", ["key: TEXT PK", "value: TEXT"], 20, 380, 210, box)
    usage = table("site_usage", ["id: INTEGER PK", "started_at: DATETIME", "domain: TEXT",
                                 "seconds: INTEGER", "task_id: FK → task NULL"],
                  20, 500, 210, planned, "(П3)")

    rel = "edgeStyle=orthogonalEdgeStyle;endFill=0;startFill=0;endSize=12;startSize=12;"
    one_many = rel + "startArrow=ERmandOne;endArrow=ERmany;"
    opt_many = rel + "startArrow=ERzeroToOne;endArrow=ERmany;"
    d.edge(project, task, style=one_many)
    d.edge(project, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.15;")
    d.edge(task, profile, style=opt_many + "exitX=1;exitY=0.3;entryX=0;entryY=0.6;")
    d.edge(task, session, style=opt_many + "exitX=1;exitY=0.8;entryX=0;entryY=0.3;")
    d.edge(task, usage, style=opt_many + "exitX=0;exitY=0.7;entryX=0;entryY=0.3;"
           "points=[];", points=[(8, 290), (8, 560)])
    d.edge(profile, rule, style=one_many + "exitX=1;exitY=0.2;entryX=0;entryY=0.3;")
    d.edge(profile, session, style=opt_many)
    d.edge(session, block, style=one_many + "exitX=1;exitY=0.25;entryX=0;entryY=0.4;")
    d.edge(session, bypass, style=one_many + "exitX=1;exitY=0.8;entryX=0;entryY=0.4;")
    return d.save(OUT, "03_er_model")


def session_states():
    d = Diagram("Состояния сессии")
    st = "rounded=1;arcSize=30;fillColor=#FFFFFF;strokeColor=#333333;"
    text = "text;align={};verticalAlign=middle;"
    start = d.node("", 30, 247, 26, 26, "ellipse;fillColor=#000000;strokeColor=#000000;")
    setup = d.node("Настройка и предпросмотр", 100, 230, 170, 60, st)
    active = d.node("<b>Активна</b><br>ограничения применены", 380, 230, 180, 60, st)
    recover = d.node("Восстановление при запуске приложения", 380, 520, 180, 60, st)
    done = d.node("Завершена по таймеру", 820, 40, 220, 50, st)
    early = d.node("Прервана досрочно<br>(мягкий режим)", 820, 235, 220, 50, st)
    pw = d.node("Снята по паролю<br>(строгий режим, П2)", 820, 395, 220, 50, st + "dashed=1;")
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
           300, 135, 220, 40, text.format("center"))
    d.edge(active, recover, "", ARROW + "exitX=0.2;exitY=1;entryX=0.2;entryY=0;")
    d.node("сбой или<br>перезапуск", 300, 385, 110, 40, text.format("right"))
    d.edge(recover, active, "", ARROW + "exitX=0.6;exitY=0;entryX=0.6;entryY=1;")
    d.node("[строгий режим и время<br>не истекло] / применить снова", 494, 455, 200, 40,
           text.format("left"))
    d.edge(recover, closed, "[мягкий режим или время истекло] /<br>снять ограничения", lbl)
    for s in (done, early, pw, closed):
        d.edge(s, end, style=ARROW + "edgeStyle=orthogonalEdgeStyle;")
    return d.save(OUT, "04_session_states")


def start_sequence():
    d = Diagram("Запуск и завершение сессии")
    names = ["Пользователь", "Окно предпросмотра", "Сервис сессий", "БД",
             "Блокировщик сайтов", "Блокировщик программ"]
    life = "shape=umlLifeline;perimeter=lifelinePerimeter;container=0;collapsible=0;size=44;"
    cx = {}
    for i, n in enumerate(names):
        x = 20 + i * 165
        d.node(n, x, 20, 140, 690, life)
        cx[n] = x + 70

    def msg(a, b, y, text, ret=False):
        style = (RETURN if ret else ARROW) + "verticalAlign=bottom;labelBackgroundColor=#FFFFFF;"
        d.edge(label=text, style=style, src_pt=(cx[a], y), tgt_pt=(cx[b], y))

    msg("Пользователь", "Окно предпросмотра", 100, "Запустить")
    msg("Окно предпросмотра", "Сервис сессий", 140, "start(профиль, задача)")
    msg("Сервис сессий", "БД", 180, "создать сессию со снимком профиля")
    msg("Сервис сессий", "Блокировщик сайтов", 220, "apply(домены)")
    msg("Блокировщик сайтов", "Сервис сессий", 260, "hosts записан, кэш DNS сброшен", ret=True)
    msg("Сервис сессий", "Блокировщик программ", 300, "start(правила)")
    msg("Сервис сессий", "Окно предпросмотра", 340, "сессия активна, обратный отсчет", ret=True)

    frame = "shape=umlFrame;whiteSpace=wrap;html=1;width=150;height=26;fillColor=none;"
    d.node("loop [каждую секунду]", 330, 370, 700, 110, frame)
    msg("Блокировщик программ", "Сервис сессий", 420, "on_blocked(программа)")
    msg("Сервис сессий", "БД", 460, "запись focus_block_event")

    d.node("opt [время истекло]", 180, 500, 850, 200, frame)
    msg("Сервис сессий", "Блокировщик сайтов", 550, "clear()")
    msg("Сервис сессий", "Блокировщик программ", 590, "stop()")
    msg("Сервис сессий", "БД", 630, "ended_at, end_reason = completed")
    msg("Сервис сессий", "Окно предпросмотра", 670, "уведомление «Сессия завершена»", ret=True)
    return d.save(OUT, "05_sequence_start")


if __name__ == "__main__":
    for fn in (use_case, architecture, er_model, session_states, start_sequence):
        print(fn())
