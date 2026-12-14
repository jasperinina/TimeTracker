"""Векторные учебные схемы: без изменения приложения или утверждённого отчёта."""
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Flowable, Paragraph

BLUE = '#24496C'
GREEN = '#067647'
RED = '#B42318'
AMBER = '#925B08'
PALE = '#EDF3F8'


class Diagram(Flowable):
    """Векторный рисунок с крупными подписями для страницы шириной 360 pt."""
    def __init__(self, spec):
        super().__init__()
        self.spec = spec
        self.width = 312
        self.height = spec.get('height', 240)

    def text(self, x, y, w, text, size=13, color=BLUE, bold=False, align=0):
        style = ParagraphStyle('diagram', fontName='Guide-Bold' if bold else 'Guide',
                               fontSize=size, leading=size * 1.24,
                               textColor=colors.HexColor(color), alignment=align)
        p = Paragraph(escape(text).replace('\n', '<br/>'), style)
        _, h = p.wrap(w, 500)
        p.drawOn(self.canv, x, y-h)
        return h

    def box(self, x, top, w, h, text, color=BLUE, fill=PALE, size=13):
        c = self.canv
        c.setStrokeColor(colors.HexColor(color))
        c.setFillColor(colors.HexColor(fill))
        c.roundRect(x, top-h, w, h, 7, fill=1, stroke=1)
        # Vertically center a wrapped label, never scale the text to fit.
        style = ParagraphStyle('measure', fontName='Guide', fontSize=size, leading=size*1.24)
        p = Paragraph(escape(text).replace('\n', '<br/>'), style)
        _, text_h = p.wrap(w-16, h)
        assert text_h <= h-8, (self.spec['id'], text, text_h, h)
        self.text(x+8, top-(h-text_h)/2, w-16, text, size, color)

    def arrow(self, x1, y1, x2, y2, color=BLUE, dashed=False):
        import math
        c = self.canv
        c.setStrokeColor(colors.HexColor(color))
        c.setLineWidth(1.5)
        c.setDash(4, 3) if dashed else c.setDash()
        c.line(x1, y1, x2, y2)
        c.setDash()
        angle = math.atan2(y2-y1, x2-x1)
        for delta in (-0.5, 0.5):
            c.line(x2, y2, x2-7*math.cos(angle+delta), y2-7*math.sin(angle+delta))

    def draw(self):
        s = self.spec
        kind = s['kind']
        top = self.height-5
        if kind in ('flow', 'layers'):
            rows = s['nodes']
            gap = 13
            h = min(55, (self.height-10-gap*(len(rows)-1))/len(rows))
            for i, label in enumerate(rows):
                y = top-i*(h+gap)
                self.box(12, y, 288, h, label, size=13)
                if i < len(rows)-1:
                    self.arrow(156, y-h-2, 156, y-h-gap+2)
        elif kind == 'lists':
            self.text(5, top, 147, 'BLACK\nЗапретить список', bold=True, align=1)
            self.text(166, top, 141, 'WHITE\nРазрешить список', bold=True, align=1)
            self.text(8, top-46, 300, 'В обоих списках: example.net', size=12, align=1)
            for i, domain in enumerate(['example.net', 'docs.example.net', 'example.com']):
                y = top-78-i*47
                for x, denied in [(3, i < 2), (165, i == 2)]:
                    label = domain+'\n'+('ЗАПРЕТ' if denied else 'ДОСТУП')
                    self.box(x, y, 144, 43, label,
                             RED if denied else GREEN,
                             '#FEF3F2' if denied else '#ECFDF3', size=11.8)
            self.text(4, 24, 304, 'Для запросов в подключённом браузере.', size=11.5)
        elif kind == 'outcomes':
            self.box(30, top, 252, 42, 'Активная мягкая сессия')
            for i, (trigger, result) in enumerate(s['rows']):
                y = top-64-i*60
                self.text(3, y, 130, trigger, size=13)
                self.arrow(132, y-15, 151, y-15)
                self.box(157, y+1, 150, 45, result, size=12.5)
        elif kind == 'ownership':
            self.text(0, top, 150, 'ГОТОВЫЕ СРЕДСТВА', size=12.5, bold=True)
            self.text(164, top, 148, 'МОЯ ЛОГИКА', size=12.5, bold=True)
            for i, (left, right) in enumerate(s['rows']):
                y = top-29-i*61
                self.box(0, y, 147, 54, left, size=12)
                self.arrow(150, y-27, 161, y-27)
                self.box(166, y, 146, 54, right, GREEN, '#ECFDF3', size=12)
        elif kind == 'database':
            self.box(26, top, 260, 55, 'Профиль\nИмя, минуты, режимы')
            self.arrow(74, top-55, 74, top-87)
            self.text(89, top-60, 200, 'Один профиль - много правил', size=11.5)
            self.box(26, top-89, 260, 51, 'Правила\nДомен или путь .exe')
            self.arrow(294, top-27, 308, top-27)
            self.arrow(308, top-27, 308, top-175)
            self.arrow(308, top-175, 287, top-175)
            self.box(26, top-153, 260, 65, 'Сессии: много запусков\nСвоя копия условий + результат')
        elif kind == 'compensation':
            for i, label in enumerate(['1. Создать запись в транзакции', '2. Применить внешние ограничения']):
                y = top-i*62
                self.box(5, y, 302, 47, label)
                if i == 0:
                    self.arrow(156, y-48, 156, y-60)
            self.arrow(80, top-110, 80, top-133, GREEN)
            self.arrow(235, top-110, 235, top-133, RED)
            self.box(0, top-136, 150, 71, 'УСПЕХ\nПодтвердить\nзапись', GREEN, '#ECFDF3')
            self.box(162, top-136, 150, 71, 'ОШИБКА\nОчистить +\nоткатить запись', RED, '#FEF3F2')
            self.text(2, 23, 308, 'Ошибка очистки тоже должна быть видна.', size=11.5)
        elif kind == 'priority':
            self.box(12, top, 288, 54, 'WHITE: разрешён example.net')
            for i, (domain, answer) in enumerate([
                ('example.net', '1: запрет\n2: разрешение ПОБЕЖДАЕТ'),
                ('example.com', '1: запрет\nНет разрешающего правила'),
            ]):
                y = top-78-i*75
                self.text(1, y, 113, domain, size=12.5, bold=True)
                self.arrow(115, y-20, 138, y-20)
                self.box(145, y+5, 166, 65, answer,
                         GREEN if i == 0 else RED,
                         '#ECFDF3' if i == 0 else '#FEF3F2', size=12.3)
        elif kind == 'sequence':
            nodes = s.get('nodes', ['Приложение: новая версия A', 'Файл policy.json: версия A',
                     'Host: передать расширению', 'Браузер: применить правила A'])
            for i, text in enumerate(nodes):
                y = top-i*50
                self.box(3, y, 256, 39, text, size=12.5)
                if i < 3:
                    self.arrow(130, y-40, 130, y-48)
            self.arrow(263, top-172, 300, top-172, GREEN)
            self.arrow(300, top-172, 300, top-18, GREEN)
            self.arrow(300, top-18, 262, top-18, GREEN)
            self.text(1, 28, 307, s.get('ack_caption','Обратно: ACK с той же версией A и режимом.'), size=12, color=GREEN)
        elif kind == 'lease':
            self.text(0, top, 312, 'Условная шкала, секунды', bold=True)
            x = lambda t: 17+t*19.3
            y = top-72
            self.arrow(12, y, 302, y)
            for t in (0, 3, 6, 14):
                self.canv.setStrokeColor(colors.HexColor(BLUE))
                self.canv.line(x(t), y-5, x(t), y+5)
                self.text(x(t)-8, y-12, 35, str(t), size=12)
            self.text(4, top-27, 278, 'Продления: 0, 3, 6. Последний срок: 6 + 8 = 14.', size=12)
            self.box(0, top-121, 312, 51, 'После 6 с приложение исчезло.\nПродлений больше нет.', RED, '#FEF3F2', size=12.5)
            self.box(0, top-185, 312, 49, 'Срок истёк: попытка убрать правила.\nНе обещание точного момента очистки.', size=12)
        elif kind == 'overlap':
            self.text(0, top, 312, 'Один и тот же час', bold=True)
            self.text(0, top-36, 312, 'Учёт работы: 60 минут', size=13)
            self.box(0, top-62, 312, 43, '60 минут работы', size=13)
            self.text(0, top-123, 312, 'Фокус внутри работы: 25 минут', size=13)
            self.box(48, top-149, 130, 43, '25 минут', GREEN, '#ECFDF3')
            self.text(0, 31, 312, '60 минут работы; из них 25 - с фокусом.\nСкладывать до 85 минут нельзя.', size=13, bold=True)
        elif kind == 'evidence':
            for i, (num, label) in enumerate(s['rows']):
                y = top-i*76
                c = self.canv
                c.setFillColor(colors.HexColor(PALE))
                c.setStrokeColor(colors.HexColor(BLUE))
                c.circle(31, y-27, 27, fill=1, stroke=1)
                self.text(6, y-19, 50, num, size=17, bold=True, align=1)
                self.text(73, y-5, 237, label, size=13)
        elif kind == 'map':
            for i, (title, names) in enumerate(s['rows']):
                y = top-i*46
                self.box(0, y, 312, 40, title+'\n'+names, size=12)
        elif kind == 'tiles':
            for i, text in enumerate(s['nodes']):
                x = (i % 2)*162
                y = top-(i//2)*115
                self.box(x, y, 150, 103, text, size=12.5)
        elif kind == 'steps':
            for i, label in enumerate(s['nodes']):
                x = i*15
                y = top-i*45
                self.box(x, y, 312-x, 37, f'{i+1}. {label}', size=13)
        elif kind == 'filter':
            for i, label in enumerate(s['nodes']):
                w=312-i*16
                x=(312-w)/2
                y=top-i*48
                c=self.canv
                c.setFillColor(colors.HexColor(PALE))
                c.setStrokeColor(colors.HexColor(BLUE))
                path=c.beginPath()
                path.moveTo(x,y);path.lineTo(x+w,y)
                path.lineTo(x+w-7,y-39);path.lineTo(x+7,y-39);path.close()
                c.drawPath(path,stroke=1,fill=1)
                self.text(x+12,y-4,w-24,label,size=12.4,align=1)
                if i < len(s['nodes'])-1:
                    self.arrow(156,y-40,156,y-46)
        elif kind == 'ladder':
            for i, (title, label) in enumerate(s['rows']):
                y = top-i*77
                self.box(i*12, y, 312-i*12, 65, title+'\n'+label,
                         [GREEN, AMBER, BLUE][i], ['#ECFDF3', '#FFFAEB', PALE][i], size=12.5)
        else:
            raise ValueError(kind)


# Во всех схемах: упрощение для понимания, а не новый протокол измерений.
VISUALS = {
    '01': [
        dict(id='recipe', section=2, title='Конфигурация, снимок и исполнение', kind='flow', height=215,
             intro='Изменяемая конфигурация отделена от данных запуска.', nodes=[
                 'FocusProfile\nРедактируемая конфигурация',
                 'SessionPlan / profile_snapshot\nУсловия предпросмотра и запуска',
                 'FocusSession\nВременные отметки, статус, результат'],
             memory='История и активная сессия используют зафиксированные условия.',
             question='Зачем start получает SessionPlan, а не только profile_id?',
             answer='Чтобы применять подтверждённые условия, не перечитывая изменившиеся правила профиля.'),
        dict(id='lists', section=3, title='Одни адреса, противоположный смысл', kind='lists', height=265,
             intro='Пример относится к расширению Chrome/Edge.',
             memory='BLACK: список запретов. WHITE: список разрешений.',
             question='Почему доменный WHITE не равен разрешению отдельного URL?',
             answer='Правило охватывает домен и поддомены; путь страницы в этом сценарии не задаётся.'),
        dict(id='start', section=5, title='Пять ступеней запуска', kind='flow', height=245,
             intro='Кнопка запуска ещё не доказывает применение правил.', nodes=[
                 'Выбрать профиль', 'Посмотреть и подтвердить условия',
                 'Проверить и сохранить снимок', 'Применить ограничения; дождаться ACK',
                 'Показать активную сессию'],
             memory='Показать - проверить - применить - подтвердить.',
             question='Как обрабатывается частичное применение ограничений?',
             answer='Выполняются компенсирующая очистка и откат записи. Ошибка очистки сообщается отдельно.'),
        dict(id='end', section=7, title='Один фокус, три исхода', kind='outcomes', height=255,
             intro='История объясняет, почему закончилась сессия.', rows=[
                 ('Время истекло', 'completed\nПо времени'),
                 ('Подтвердила отмену', 'early_soft\nДосрочно'),
                 ('После сбоя перезапустила', 'recovered\nПосле перезапуска')],
             memory='По времени - по решению - после сбоя.',
             question='recovered показывает точное время до аварии?',
             answer='Нет. Запись закрывается при очистке после перезапуска.'),
    ],
    '02': [
        dict(id='tools', section=10, title='Инструменты и моя работа', kind='ownership', height=245,
             intro='Библиотека даёт действие. Мой код задаёт условия.', rows=[
                 ('Qt: кнопки и окна', 'Когда запускать\nи что показать'),
                 ('SQLAlchemy:\nзапись в БД', 'Какие данные\nсчитать допустимыми'),
                 ('psutil:\nпроцессы', 'Кого ограничить\nи кого защитить')],
             memory='Готовые механизмы + мои правила = поведение подсистемы.',
             question='Если psutil завершает процесс, в чём моя работа?',
             answer='В отборе процессов, режимах списков, защите и обработке ошибок.'),
        dict(id='storage', section=5, title='Кто что делает с данными', kind='layers', height=225,
             intro='Это разные роли, а не три отдельные базы.', nodes=[
                 'Мой сервис\nПроверяет смысл операции',
                 'SQLAlchemy\nОбращается к таблицам и транзакциям',
                 'SQLite\nХранит таблицы в файле'],
             memory='Сервис решает. SQLAlchemy обращается. SQLite хранит.',
             question='А где Alembic?',
             answer='Обновляет структуру базы между версиями приложения.'),
        dict(id='clock-code', section=4, title='Расчёт остатка: инварианты', kind='code',
             intro='Эквивалентное разбиение выражения из remaining_seconds. Ветка завершённой сессии опущена.',
             code=['seconds = ceil(', '    (info.planned_end_at',
                   '     - self.now()).total_seconds()', ')',
                   'return max(', '    0, min(info.planned_seconds, seconds)', ')'],
             explain=['Округление вверх не допускает преждевременного нуля.',
                      'Ограничение диапазона исключает отрицательный остаток и значение больше плановой длительности.'],
             memory='0 <= remaining <= planned_seconds.',
             question='Какая проблема остаётся при переводе системных часов?',
             answer='Расчёт основан на UTC-времени ОС. Ограничение диапазона не делает часы монотонными.'),
    ],
    '03': [
        dict(id='db', section=2, title='Профиль, правила и запуски', kind='database', height=250,
             intro='Упрощённая карта трёх основных таблиц.',
             memory='Один профиль - много правил и много запусков.',
             question='Удаление профиля должно стирать весь смысл истории?',
             answer='Нет. В сессии отдельно сохранены имя и снимок условий.'),
        dict(id='rollback', section=3, title='Почему одного отката БД мало', kind='compensation', height=250,
             intro='База и Windows не выполняют одну общую транзакцию.',
             memory='Откат БД отменяет запись. Очистка отменяет внешнее действие.',
             question='Откат транзакции сам удалит добавленный блок hosts?',
             answer='Нет. Нужна отдельная компенсирующая очистка.'),
        dict(id='priority', section=5, title='Белый список: какое правило победит', kind='priority', height=250,
             intro='Внутри этих DNR-правил у разрешения приоритет выше.',
             memory='Запретить остальное; разрешить выбранное с приоритетом 2.',
             question='Для example.net подходят и общий запрет, и разрешение. Итог?',
             answer='Доступ: разрешение с приоритетом 2 выше запрета с приоритетом 1.'),
        dict(id='ack', section=6, title='Применение версии и ACK', kind='sequence', height=245,
             intro='A - условное обозначение версии, в коде это revision.',
             memory='Успех: совпадают revision и mode, error отсутствует.',
             question='Можно принять старый ACK для версии B?',
             answer='Нет. Версия и режим должны совпасть с ожидаемыми.'),
        dict(id='lease', section=7, title='Аренда, которую надо продлевать', kind='lease', height=255,
             intro='Продления на 0, 3 и 6 с условные; это не замер периода опроса.',
             memory='Не «сессия на 8 секунд», а короткий срок браузерных правил.',
             question='У hosts есть такая же аренда?',
             answer='Нет. После сбоя его блок очищается при следующем успешном recover.'),
        dict(id='process-filter', section=8, title='Процессы проходят через фильтры', kind='filter', height=245,
             intro='Схема отбора, а не системный запрет запуска программы.', nodes=[
                 'Список работающих процессов',
                 'Текущий пользователь\nи подходящий сеанс',
                 'Не защищённый процесс\nи не системное приложение',
                 'Проверен полный путь\nи выполнено условие BLACK / WHITE',
                 'Попытка завершить\nОтказ возможен'],
             memory='Получить - безопасно проверить - отобрать - завершить.',
             question='Нельзя безопасно определить процесс. Его всё равно закрывают?',
             answer='Нет. Недостаточно проверенные процессы могут пропускаться.'),
        dict(id='finish-code', section=9, title='Завершение: порядок побочных эффектов', kind='code',
             intro='Дословный фрагмент SessionService._finish; контекст сокращён.',
             code=['self._blocker.clear()', 'now = max(self.now(), row.started_at)',
                   'row.ended_at = now', 'row.end_reason = reason',
                   'row.status = SessionStatus.FINISHED'],
             explain=['Сначала выполняется внешняя очистка, затем обновляется запись.',
                      'При исключении из clear завершённое состояние не фиксируется. Изменения БД подтверждает транзакция вызывающего метода.'],
             memory='Ошибка очистки не должна выглядеть как успешное завершение.',
             question='Делает ли такой порядок БД и ОС одной атомарной операцией?',
             answer='Нет. Отказ commit после внешнего действия остаётся отдельным сценарием согласования.'),
    ],
    '04': [
        dict(id='overlap', section=1, title='Пересечение рабочих и фокус-интервалов', kind='overlap', height=250,
             intro='Здесь интервалы перекрываются во времени.',
             memory='Рабочее время и время фокуса - два измерения одного периода.',
             question='Почему focus_seconds нельзя прибавлять к рабочему времени?',
             answer='Измерения могут описывать одни и те же моменты; сумма даст двойной учёт пересечения.'),
        dict(id='adapter', section=3, title='Как соединены два модуля', kind='flow', height=240,
             intro='Путь запроса на чтение; не автоматический запуск фокуса.', nodes=[
                 'Экран учёта времени\nЗапрашивает FocusInfo',
                 'Общий код: FocusInfoFromDb\nРеализует контракт; читает БД',
                 'Общая база\nПрофили и сессии фокуса'],
             memory='Контракт говорит «что получить». Адаптер знает «как прочитать».',
             question='Наличие адаптера означает, что task_id уже выбирается в редакторе?',
             answer='Нет. Обычный сценарий первой практики такую связь не заполняет.'),
        dict(id='numbers', section=6, title='Три числа - три разных смысла', kind='evidence', height=245,
             intro='Не смешивай подсчёт тестов с живыми испытаниями.', rows=[
                 ('248', 'Собраны случаи тестов фокуса.\nСбор - не новый прогон.'),
                 ('120', 'Проверок ресурсов в шести группах.\nПовторные обращения к узкому набору.'),
                 ('5/5', 'Досрочных снятий WHITE сайтов\nв пределах 30 с в проверенных условиях.')],
             memory='Тестовые случаи - проверки ресурсов - проверки снятия.',
             question='10/10 в серии доказывает успех на любом компьютере?',
             answer='Нет. Вывод ограничен проверенными ресурсами и окружением.'),
    ],
    '05': [
        dict(id='market', section=5, title='Классы аналогов и заменителей', kind='map', height=245,
             intro='Сравниваем назначение; это не рейтинг качества.', rows=[
                 ('Блокировка сайтов и приложений', 'Cold Turkey / Freedom / FocusMe'),
                 ('Браузерные правила', 'LeechBlock NG'),
                 ('Ограничения для macOS', 'SelfControl'),
                 ('Учёт активности и фокус', 'RescueTime'),
                 ('Мотивация и меньше уведомлений', 'Forest / Windows Focus')],
             memory='Сначала задача и платформа. Потом функции и условия.',
             question='Все конкуренты закрыты и не соединяют учёт с фокусом?',
             answer='Нет. SelfControl открыт; RescueTime уже описывает такие направления.'),
        dict(id='mechanisms', section=7, title='Разные задачи - разные инструменты', kind='tiles', height=245,
             intro='Выбранное сочетание механизмов первой версии.', nodes=[
                 'hosts\nBLACK имён\nСистемный файл\nНужны права',
                 'Расширение DNR\nBLACK / WHITE\nЗапросы внутри\nChrome / Edge',
                 'psutil + мой код\nBLACK / WHITE\nКонтроль уже\nзапущенных .exe',
                 'Не реализовано\nДрайвер, прокси,\nстрогая защита\nот обхода'],
             memory='Сайт - запросы браузера. Программа - процессы Windows.',
             question='Можно заменить всё одним hosts и получить белый список?',
             answer='Нет. У hosts нет общего правила «запретить всё, кроме».')
    ],
    '06': [
        dict(id='speech', section=7, title='Пять опор для выступления', kind='steps', height=240,
             intro='Пересказывай своими словами, держась за пять опор.', nodes=[
                 'Зачем: ограничить отвлечения', 'Что: профили, списки, сессия',
                 'Как: БД, браузер, процессы', 'Проверка: результат и границы',
                 'Дальше: строгий режим'],
             memory='Зачем - что - как - проверка - дальше.',
             question='Можешь раскрыть каждую опору одним предложением?',
             answer='Попробуй вслух: цель - меньше отвлечений; профиль - план; сессия - запуск; проверка - что получилось; дальше - строгий режим.'),
        dict(id='claims', section=5, title='Лестница доказательств', kind='ladder', height=245,
             intro='Каждая ступень требует своих оснований.', rows=[
                 ('1. Механизм работает', 'Код, автотесты и живой сценарий'),
                 ('2. Показатель достигнут', 'Измерение в заданных условиях'),
                 ('3. Люди стали продуктивнее', 'Нужно исследование с пользователями')],
             memory='Работает код ≠ доказан рост продуктивности.',
             question='Что можно честно сказать по нашей первой практике?',
             answer='Проверены функции и внутренние показатели в описанных условиях. Эффект для людей ещё не измерен.'),
        dict(id='dnr-code', section=4, title='Разрешающее правило WHITE', kind='code',
             intro='Фрагмент объекта buildRules; переносы строк изменены для телефона.',
             code=['priority: 2,', 'action: {type: "allow"},',
                   'condition: {', '  requestDomains: [',
                   '    ...new Set(policy.sites)', '  ],',
                   '  resourceTypes: RESOURCE_TYPES', '}'],
             explain=['Set удаляет повторяющиеся домены. requestDomains задаёт область совпадения.',
                      'Разрешение с priority 2 перекрывает общий запрет с priority 1 внутри этой пары правил.'],
             memory='Результат определяется условием, действием и приоритетом.',
             question='Почему это правило не обеспечивает глобальный WHITE Windows?',
             answer='Оно применяется API Chromium в подключённом профиле браузера; процессы и другие браузеры вне этой области.')
    ],
}
