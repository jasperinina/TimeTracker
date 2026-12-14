"""Приоритетные материалы к защите Анны. Выступление не составляется."""
import hashlib
import io
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, Preformatted, Spacer, Table, TableStyle

from build_defense_pdfs import MobileDoc, heading, markup, styles
from defense_visuals import Diagram, VISUALS

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'docs/anna/drafts/defense/priority'
QA=ROOT/'docs/anna/drafts/qa/defense-terms-20261210'
PREVIOUS_QA=ROOT/'docs/anna/drafts/qa/defense-priority-20261210'
DNR='https://developer.chrome.com/docs/extensions/reference/api/declarativeNetRequest'
INCOGNITO='https://developer.chrome.com/docs/extensions/reference/manifest/incognito'

styles['p-body']=ParagraphStyle('priority-body',parent=styles['body'],leading=19.5,spaceAfter=9)
styles['p-title']=ParagraphStyle('priority-title',parent=styles['visual-title'],spaceAfter=12)
styles['p-source']=ParagraphStyle('priority-source',parent=styles['small'],fontSize=11.5,leading=15,spaceBefore=5)
styles['p-cell']=ParagraphStyle('priority-cell',fontName='Guide',fontSize=12,leading=15,textColor=colors.HexColor('#1D2939'))

def p(text,kind='p-body'):
    return Paragraph(markup(text),styles[kind])

def flow(nodes,height=180):
    return {'figure':dict(id='priority-flow',kind='flow',nodes=nodes,height=height)}

def figure(book,key,height=None,**changes):
    spec=next(s.copy() for s in VISUALS[book] if s['id']==key)
    if height is not None: spec['height']=height
    spec.update(changes)
    return {'figure':spec}

def page(title,*body,source=''):
    return dict(title=title,body=list(body),source=source)

PROGRAMS='app/focus/blocker/processes.py: ProcessBlocker.poll; app/focus/ui/session_controller.py.'
RULES='app/focus/domain/rules.py; app/focus/browser/extension/rules.js.'
SESSIONS='app/focus/domain/sessions.py: start, tick, _finish, recover.'

A=[
page('Блокировки: понять механизм',
     'Твоя формулировка BLACK/WHITE верна. Важное уточнение: ограничиваются ресурсы в области действия конкретного механизма, а не абсолютно всё на компьютере.',
     '**Программы:** приложение проверяет запущенные экземпляры программ - процессы - и пытается завершить запрещённые. **Сайты:** браузер применяет правила запросов; в BLACK дополнительно используется системный файл Windows для настройки доменных адресов.',
     {'topics':[(1,'Программы и собственный код'),(6,'Сайты: два разных механизма'),(10,'Домены, поддомены и адреса'),(13,'Сложные сайты и загруженное содержимое'),(16,'Связь с расширением и область действия'),(18,'Попытки обхода'),(20,'Сбой и снятие ограничений')]},
     'Материал привязан к коду 524b10e. Примеры адресов условные. Где описано ожидаемое поведение по коду, это не означает новый живой эксперимент.'),
page('1. Что происходит с программой',
     '**psutil - библиотека Python для работы с процессами.** Её функция process_iter() возвращает работающие процессы. Процесс - запущенный экземпляр программы.',
     flow(['psutil.process_iter(): список процессов','Отобрать безопасно проверяемые','Сравнить путь с BLACK / WHITE','terminate(): завершить процесс'],205),
     'Например, для Chat.exe читаем пользователя и путь к exe - исполняемому файлу программы. Мой блокировщик решает, нужно ли завершение.',
     'Это **контроль после запуска**. Программа может успеть появиться до очередной проверки. Мы не устанавливали системную политику, запрещающую Windows создать процесс.',source=PROGRAMS),
page('2. Почему сравнивается полный путь',
     {'code':['C:/Apps/Chat/Chat.exe','C:/Other/Chat.exe']},
     'Для нашего блокировщика это разные программы: совпадения имени Chat.exe недостаточно. Путь приводится к единому виду, чтобы регистр букв и разделители не мешали сравнению.',
     'При сохранении профиля проверяется формат пути. Перед применением ограничений отдельно проверяется наличие файла. Если файл перенесён, профиль нужно исправить.',
     '**Следствие для обхода:** BLACK одного пути не охватывает копию в другом каталоге. В WHITE новая копия не становится разрешённой только из-за знакомого имени.',source='app/focus/domain/rules.py: normalize_app_path; ProcessBlocker.validate, poll.'),
page('3. Главное условие BLACK / WHITE',
     {'code':['blocked = (','    path in self.paths','    if self.mode is ListMode.BLACK','    else path not in self.paths',')']},
     'Это условие из ProcessBlocker.poll. poll - мой метод одной проверки процессов. self.paths - сохранённые нормализованные пути, path - путь проверяемого процесса.',
     '**BLACK:** завершать путь, который входит в список. **WHITE:** завершать путь, которого в списке нет.',
     'Само сравнение ещё не закрывает процесс. После защитных проверок вызывается process.terminate() - метод psutil, который запрашивает у Windows завершение этого процесса.',source='app/focus/blocker/processes.py: blocked и process.terminate().'),
page('4. Почему WHITE не закрывает Windows',
     'Фраза «закрывается всё, кроме списка» требует уточнения. В WHITE проверяются пользовательские процессы текущего интерактивного сеанса Windows.',
     'Защищаются системные имена и пути, само приложение, процессы его запуска. Службы и процессы другого пользователя или другого сеанса не должны завершаться этим правилом.',
     'Если безопасно определить процесс не удалось, он может быть пропущен. При отказе завершения возможно предупреждение.',
     '**Вывод:** это широкий контроль пользовательских приложений с защитными исключениями. Полноту на всех возможных процессах и защиту от обхода мы не гарантируем.',source='ProcessBlocker._protected_path, _white_protected_pids, poll.'),
page('5. Что дала библиотека, что написано в проекте',
     '**psutil:** перечисление процессов, пользователь, путь, имя и вызов завершения. **Windows:** фактически исполняет системный запрос на завершение.',
     '**Мой ProcessBlocker:** нормализация и сравнение путей, BLACK/WHITE, защищённые процессы, отбор по пользователю и сеансу, обработка недоступных процессов и предупреждений.',
     '**ctypes - стандартный модуль Python для вызова системных функций.** Через него мой код вызывает Windows API - функции самой Windows - для уточнения пути и номера сеанса. Прямых вызовов библиотеки pywin32 в app/focus нет.',
     'Точная формулировка: «Я реализовала правила контроля процессов, используя psutil и Windows API».',source='processes.py; blocker/windows_image.py; requirements.txt.'),
page('6. Сайт и программа ограничиваются по-разному',
     flow(['Расширение устанавливает правила DNR','Браузер создаёт сетевой запрос','Браузер разрешает или блокирует запрос'],180),
     'Для сайтов не нужно закрывать весь Chrome. В подключённом профиле расширение передаёт браузеру правила, а браузер применяет их к запросам.',
     'DNR - declarativeNetRequest, интерфейс браузера для задания правил запросов. Chromium - основа Chrome и Edge. Мой код формирует условия и срок; браузер сопоставляет запросы с правилами.',
     'В BLACK сайтов есть ещё hosts. Это отдельный механизм, работающий с разрешением доменного имени в адрес.',source='extension/rules.js, background.js; blocker/windows.py, hosts.py.'),
page('7. Что делает hosts',
     '**hosts - системный файл Windows**, который связывает имена сайтов с сетевыми IP-адресами. Наш код добавляет в него свои записи:',
     {'code':['0.0.0.0 example.com',':: example.com']},
     'Упрощённый пример записей. Вместо обычного внешнего адреса имя получает адрес, не ведущий к нужному сайту. Наш код добавляет собственный помеченный блок и при снятии удаляет именно его.',
     'В коде перечисляются основной домен, www. и m. Произвольные поддомены автоматически не охватываются. Для изменения системного файла нужны права администратора.',
     '**Почему этого мало:** hosts не задаёт WHITE и не гарантирует остановку уже установленных соединений. В наших испытаниях одного hosts оказалось недостаточно.',source='app/focus/blocker/hosts.py; tests/focus/test_hosts.py.'),
page('8. BLACK сайтов в текущей версии',
     'Если расширение подключено, WindowsBlocker применяет **hosts и браузерное BLACK-правило**. requestDomains - поле правила со списком доменов. Действие block означает запрет подходящего запроса.',
     'Если расширение не подключено, BLACK может работать только через hosts с предупреждением об ограничениях. WHITE сайтов требует подключённого расширения.',
     'Когда браузер с расширением открывается после старта BLACK, очередной poll - вызов периодической проверки - может подключить браузерную часть.',
     'Текущая реализация BLACK всё равно записывает hosts, поэтому права администратора нужны даже при подключённом расширении.',source='WindowsBlocker.apply, poll, warnings; extension/rules.js.'),
page('9. Как устроен WHITE сайтов',
     figure('03','priority',230),
     'Внутри нашей пары правил общий block имеет приоритет 1, allow выбранных доменов - 2. Поэтому выбранный домен проходит, остальные подходящие запросы ограничиваются.',
     'В коде перечислены типы запросов: страницы, картинки, скрипты, шрифты, медиа, WebSocket и другие. Это не фильтр любого сетевого обмена всей Windows.',source='app/focus/browser/extension/rules.js: buildRules, RESOURCE_TYPES.'),
page('10. Что сохраняется из введённого URL',
     {'code':['https://www.Example.com/a?x=1#top','             -> example.com','','https://docs.example.com:8443/help','             -> docs.example.com']},
     'Схема, порт, путь, параметры и фрагмент не сохраняются как условия. Регистр приводится к нижнему, начальное www. удаляется. IDNA/Punycode - стандартная запись международного доменного имени ASCII-символами; так обрабатывается кириллица.',
     '**Сейчас нельзя:** разрешить только /help, отдельно один порт или одно видео. В профиле сохраняется домен, а не исходный URL.',source=RULES),
page('11. Матрица доменов: правило example.com',
     'Один элемент списка: example.com. Поведение относится к новым подходящим запросам в браузере с активным расширением.',
     {'matrix':[
         ['Адрес запроса','BLACK','WHITE'],
         ['example.com','Запрет','Доступ'],
         ['www.example.com','Запрет','Доступ'],
         ['docs.example.com','Запрет','Доступ'],
         ['a.docs.example.com','Запрет','Доступ'],
         ['example.ru','Доступ','Запрет'],
         ['otherexample.com','Доступ','Запрет'],
         ['example.com.other.net','Доступ','Запрет']
     ]},
     'Похожие строки не становятся поддоменами. requestDomains сопоставляет доменное имя, а не ищет слово example.com в любом месте URL.',
     {'link':('Семантика requestDomains: Chrome',DNR+'#property-RuleCondition-requestDomains')},source=RULES),
page('12. Если указан именно поддомен',
     '**В списке docs.example.com:** правило расширения охватывает docs.example.com и a.docs.example.com. Оно не распространяется вверх на example.com и вбок на mail.example.com.',
     '**В списке www.example.com:** нормализация уберёт www. и сохранит example.com. Поэтому через текущий редактор нельзя выделить только www-вариант.',
     '**example.com и example.ru:** разные домены; связь между ними автоматически не определяется. Зеркала и другие адреса сервиса нужно учитывать отдельно.',
     'Для hosts область уже: конкретные добавленные имена. Не переносите на него охват поддоменов из расширения.',source=RULES+' Поддомены: семантика requestDomains.'),
page('13. CDN, авторизация и перенаправления',
     '**CDN - сеть серверов доставки ресурсов сайта**, например картинок, шрифтов и скриптов. Адреса этих ресурсов могут отличаться от адреса основной страницы.',
     'Разрешённая страница example.com может загружать картинки с img.other.net, шрифт с fonts.other.net и вход с login.other.net. В WHITE эти отдельные домены не разрешаются автоматически.',
     'Результат: основная страница открылась, но оформление, картинки или вход не работают. Нужно разобраться, какие дополнительные домены необходимы, и добавить их в профиль.',
     'При переходе на другой домен проверяется новый запрос. Разрешение исходного адреса не разрешает автоматически адрес назначения.',
     '**Сейчас нет:** автоматического сбора зависимостей сайта и смыслового определения «это тот же сервис».',source='extension/rules.js: requestDomains и resourceTypes.'),
page('14. HTTP, порт, IP и кириллица',
     '**HTTP/HTTPS:** введённый протокол не сохраняется. regex - шаблон проверки адреса. Наш шаблон охватывает HTTP(S) и WS(S), то есть веб-запросы и WebSocket-соединения. Смена http на https не создаёт другое доменное правило.',
     '**Порт:** корректный порт принимается при разборе URL, но затем отбрасывается. Отдельно ограничить только :8443 нельзя.',
     '**IP и wildcard:** числовой IP-адрес, localhost и *.example.com редактор не принимает. Wildcard - запись со звёздочкой вместо части имени. Для охвата поддоменов наша запись звёздочки не требует.',
     '**Кириллица:** пример.рф переводится в ASCII-форму. Это нормализация, а не распознавание похожих букв или всех доменов одного бренда.',source='normalize_domain; tests/focus/test_rules.py; extension/rules.js.'),
page('15. Почему уже открытая страница может остаться',
     'Блокировка запроса не удаляет уже отображённый текст и не закрывает вкладку. Уже загруженное видео или другой контент может некоторое время оставаться доступным.',
     'DNR действует на запросы, проходящие через сетевой стек браузера. Обычный HTTP-кэш сам по себе не означает обход DNR. Но service worker - фоновый скрипт сайта - может отдать ресурс из своего хранилища CacheStorage без такого запроса.',
     'В проекте нет принудительной очистки кэша, остановки всех существующих соединений и content scripts для удаления ленты или Shorts.',
     {'link':('Граница DNR и service worker: Chrome',DNR+'#interactions-with-service-workers')},source='extension/background.js, rules.js; отсутствие content scripts в manifest.json.'),
page('16. Как приложение связано с расширением',
     figure('03','ack',235,nodes=['Приложение: новая версия A','policy.json: файл правил','host: локальная Python-программа','Браузер: применить правила A'],ack_caption='ACK: подтверждение версии A и режима.'),
     'policy.json - файл с режимом, доменами и сроком. host передаёт его расширению через Native Messaging - стандартный канал обмена браузера с локальной программой.',
     'ACK - подтверждение применения версии и режима. Формат данных, проверка ответа и срока написаны в проекте; канал связи и применение правил предоставляет браузер.',source='blocker/browser.py; browser/state.py, host.py; extension/background.js.'),
page('17. Другой профиль и инкогнито',
     '**Другой браузер или профиль без расширения:** браузерные правила там не гарантируются. В BLACK отдельно могут действовать записи hosts. WHITE сайтов не является глобальным запретом для всех браузеров.',
     '**Инкогнито:** расширению должно быть разрешено работать в этом режиме. Текущее приложение не проверяет покрытие каждого такого окна и не запрещает его открывать.',
     'Наличие одного подключённого клиента не доказывает контроль всех профилей компьютера. Другой браузер при этом может отдельно ограничиваться списком программ.',
     {'link':('Режим incognito в документации Chrome',INCOGNITO)},source='manifest.json; BrowserBlocker._clients, validate.'),
page('18. Попытки обхода сайтов',
     '**Повторить запрос к запрещённому домену:** расширение снова применит действующее правило; простого повторного клика недостаточно.',
     '**Перейти на другой домен или зеркало:** BLACK исходного домена сам их не найдёт. В WHITE новый домен останется закрытым, если он вне разрешённых.',
     '**Сменить DNS или включить VPN:** DNS находит IP по домену; VPN передаёт трафик через другой сервер. Они не отменяют DNR-проверку прежнего домена в подключённом браузере. Устойчивость к конкретным VPN/прокси не проверялась.',
     '**Открыть по IP:** такое имя не входит в доменный BLACK. Доступность реального сайта по IP не гарантируется. В WHITE такой HTTP(S)-запрос подпадает под общий block.',source='normalize_domain; extension/rules.js. Это анализ кода, не новые живые испытания.'),
page('19. Попытки обхода программ и отключение защиты',
     '**Повторно запустить тот же запрещённый exe:** при следующей успешной проверке блокировщик снова попытается его завершить.',
     '**Перенести или переименовать exe:** изменится полный путь. BLACK прежнего пути его не охватит; в WHITE новый путь обычно остаётся неразрешённым, с учётом защитных исключений.',
     '**Отключить расширение или принудительно завершить TimeTracker:** мягкий режим этого не запрещает. Строгая защита от действий владельца компьютера отложена.',
     'После ошибки контроллер может остановить опрос и ждать повтора. Поэтому нельзя обещать непрерывную блокировку при любом отказе.',source='ProcessBlocker.poll; SessionController._failed; мягкий объём первой практики.'),
page('20. Что остаётся после аварии',
     '**Браузер:** правила имеют срок 8 секунд, который приложение продлевает. При потере связи или истечении срока предусмотрена очистка. Это не обещание снятия ровно через 8 секунд при любом зависании.',
     '**Программы:** исчезнувшее приложение больше не выполняет очередные проверки. Завершённые ранее программы сами не открываются.',
     '**hosts:** аренды нет. Собственный блок может остаться до следующего запуска и успешного recover.',
     '**Сессия:** при recover очищаются ограничения и записывается recovered. Отказ очистки не должен показываться как успешное завершение.',source=SESSIONS+' browser/state.py; extension/background.js.'),
page('21. Что означает «снять ограничения»',
     {'code':['self._blocker.clear()','row.ended_at = now','row.end_reason = reason','row.status = SessionStatus.FINISHED']},
     'Сокращённый фрагмент _finish. clear - мой метод снятия ограничений; row - запись сессии в БД. Сначала выполняется очистка, затем сохраняется завершение.',
     'Для программ сбрасываются пути контроля. Для браузера публикуется OFF и снимаются правила. Из hosts удаляется собственный блок.',
     'Снятие не открывает ранее закрытые приложения и не возвращает несохранённые документы. При ошибке очистки нужен повтор, а не ложное сообщение об успехе.',source='SessionService._finish; WindowsBlocker.clear.'),
page('22. Короткие ответы про границы',
     '**«Вы написали свой механизм Windows?»** Я написала логику отбора процессов и управления сессией. Завершение выполняет Windows через psutil; собственного драйвера нет.',
     '**«Запрещено всё на компьютере?»** Нет. Программы и сайты имеют разные области контроля, а у WHITE программ есть защитные исключения.',
     '**«Можно обойти?»** Мягкий режим не защищает от отключения компонентов владельцем компьютера. Повторный запуск того же exe контролируется; смена среды или пути может выйти за область правил.',
     '**«Все нюансы проверены?»** Есть автотесты и живые серии. Частные случаи доменов, кэша, инкогнито и VPN нужно отличать от реально измеренных сценариев.')
]

B=[
page('История, сбои и тесты: к вопросам комиссии',
     'Цель подготовки: объяснить свой продукт, показать границы реализации и связать результат проверки с конкретным требованием.',
     {'topics':[(1,'План на 10–14 декабря'),(2,'Зачем нужна история'),(4,'Сбой и ошибка очистки'),(5,'Для чего написаны тесты'),(6,'Как устроен один автотест'),(8,'Что подтверждено измерениями'),(10,'Свой код и библиотеки'),(12,'Вопросы для самопроверки')]},
     'Выступление не составляется: его подготовим по презентации. Здесь только понимание продукта и ответы на вопросы.'),
page('1. План подготовки без 13 декабря',
     '**10 декабря:** разобраться с контролем программ: путь, BLACK/WHITE, psutil и собственный код. После чтения объяснить механизм без подсказки.',
     '**11 декабря, 4 часа:** 50 мин программы; 60 мин сайты; 50 мин доменные случаи и обходы; 40 мин ответы на вопросы; 40 мин перерывы. При наличии ещё 1–2 ч разобрать слабые места по коду.',
     '**12 декабря, 4 часа:** 45 мин история; 45 мин сбои; 60 мин тесты и результаты; 50 мин вопросы комиссии; 40 мин перерывы. Дополнительное время - на ошибки в ответах.',
     '**13 декабря:** без подготовки. **14 декабря:** 45–60 мин повторить схемы и контрольные вопросы; новые большие темы не добавлять.'),
page('2. Что хранит история',
     'История концентрации - это завершённые фокус-сессии: имя профиля на старте, начало, окончание/длительность и причина завершения.',
     'Причины: completed - по времени; early_soft - досрочно после подтверждения; recovered - закрыта при восстановлении после сбоя.',
     'SQLite - встроенная БД, которая хранит данные в локальном файле. SQLAlchemy - библиотека Python для работы с таблицами и записями. Моя логика определяет, когда создавать и завершать запись сессии.',
     '**Это не журнал посещений.** История не означает, что записаны все открытые сайты и попытки запуска программ. Таблица focus_block_event пока не является полноценным работающим журналом блокировок.',source='FocusSession, FocusBlockEvent; SessionService.history.'),
page('3. Зачем история и снимок профиля',
     'Пользователь видит, какие сессии завершены, сколько длились и были ли прерваны. Это даёт результат работы функции и материал для проверки сохранности данных.',
     'Имя и правила сохраняются в снимке запуска. Если профиль переименовать или удалить, прежняя сессия всё равно должна описывать прежние условия.',
     'После перезапуска история читается из БД, а не восстанавливается по тексту на экране. Активная сессия показывается отдельно.',
     '**Ограничение вывода:** наличие истории не доказывает рост продуктивности и не означает безошибочную блокировку каждого ресурса.',source='SessionService.history; tests/focus/test_sessions.py: history_survives_profile_changes_deletion_and_database_reopen.'),
page('4. Какие сбои нужно уметь объяснить',
     '**Не удалось запустить:** часть ограничений могла уже примениться. Класс управления сессией SessionService пытается их снять и откатить запись неудачного старта.',
     '**Не удалось снять:** нельзя сообщать «всё завершено». При отказе clear - метода снятия ограничений - запись остаётся активной для повторной попытки.',
     '**Приложение аварийно завершилось:** аренда правил и recover - метод очистки после сбоя - решают разные части восстановления. Файл hosts может потребовать следующего запуска.',
     '**Длительность recovered:** включает время до восстановления, поэтому это не точный замер активности до аварии.',source='SessionService.start, _finish, recover; test_sessions.py; browser/state.py.'),
page('5. Для чего здесь автотесты',
     'Тест задаёт условия, вызывает код и проверяет ожидаемый результат. Например: запретить конкретный путь; проверить, что другой путь не закрыт; убедиться, что после clear контроль прекращён.',
     'Особенно важны ошибки, которые неудобно каждый раз воспроизводить вручную: отказ файла hosts, потеря ACK - подтверждения от расширения, сбой записи БД, недоступный процесс.',
     'После исправления тест помогает заметить возвращение прежней ошибки. Это регрессионная проверка.',
     '**pytest - библиотека Python для запуска тестов и получения их результатов.** Проверяемые сценарии, подмены и утверждения написаны в проекте.',source='tests/focus; requirements-dev.txt.'),
page('6. Один тест контроля программы',
     {'code':['process = FakeProcess()','blocker = make_blocker([process])','blocker.apply((process.path,))','blocker.poll()','assert process.terminated']},
     'Сокращённый учебный пример с существующими помощниками test_processes.py. FakeProcess имитирует процесс; terminate у него меняет флаг, а не закрывает реальное приложение.',
     'apply задаёт ограничения, poll выполняет одну проверку. assert проверяет условие: если process.terminated не истинно, этот тест не проходит.',
     'Тест проверяет решение моего блокировщика: нужный процесс выбран для завершения. Он не подтверждает, что Windows всегда даст право закрыть настоящий exe.',
     'Рядом есть проверки полного пути, другого пользователя, защищённых процессов и повторного запуска после clear.',source='tests/focus/test_processes.py: FakeProcess, make_blocker.'),
page('7. Что проверяют разные уровни',
     '**Логика и подмены:** нормализация адресов, выбор процессов, отсчёт времени, реакции на ошибки. Быстро и воспроизводимо, без реальных ограничений.',
     '**Связка компонентов:** сервис + временная БД, подтверждение правил и состояние экрана. pytest-qt - дополнение pytest для проверок графического интерфейса. Здесь проверяется согласованность частей.',
     '**Живые проверки:** настоящий exe, системный hosts и реальный Chrome/Edge. Они подтверждают работу выбранных механизмов в данном окружении.',
     'Например, подставной Chrome может подтвердить корректность сформированного правила, но не заменить проверку запроса настоящим браузером.',source='tests/focus; browser_rules.mjs; browser_worker.mjs; материалы measurements-20261207.'),
page('8. Какие результаты можно назвать',
     'В сериях программ BLACK/WHITE и сайтов Chrome/Edge BLACK/WHITE запрещённые и разрешённые ресурсы дали по 10/10 в каждой проверенной группе.',
     'Использовались повторные обращения к двум доменам и два собственных exe, а не десятки разных сервисов. Глобальный WHITE на всех рабочих приложениях не испытывался.',
     'Пять досрочных снятий WHITE сайтов уложились в 30 с. Это верхние оценки с навигацией, не чистое время выполнения кода очистки.',
     '**248** - случаи тестов концентрации. collect-only лишь собирает список тестов, не выполняя их. **443 passed** означает прежние 443 успешных случая полного проекта, включая чужую часть.',source='qa/measurements-20261207: programs.json, browser-observations.json, black-after-fix.json; tests/focus.'),
page('9. Реальная ошибка и её исправление',
     'Первый вариант BLACK через hosts не закрыл доступ к тестовому запрещённому домену в двух уже открытых браузерах: 0/10 блокировок в каждом.',
     'Факт записи hosts был подтверждён, но конкретную причину сохранившегося доступа мы не установили. Нельзя уверенно приписывать её VPN, DNS over HTTPS или кэшу.',
     'После добавления BLACK в расширение новая серия дала 10/10 блокировок и 10/10 доступных разрешённых обращений в каждом браузере.',
     '**На защите:** объяснить, что проверка выявила границу первоначального решения и привела к изменению реализации. Старый неуспех не скрывать.',source='measurements-20261207/black-before-fix.json; black-after-fix.json.'),
page('10. Как отвечать «самописное или библиотека?»',
     '**Готовое:** PySide6 - библиотека интерфейса; SQLAlchemy - библиотека работы с БД; SQLite - локальная БД; psutil - библиотека работы с процессами. Windows API - системные функции; DNR и Native Messaging - браузерные правила запросов и канал связи.',
     '**Моя логика:** профили и правила, редактор концентрации, выбор BLACK/WHITE, снимок запуска, управление сессией, защищённый отбор процессов, генерация правил, ACK, срок действия, очистка и история.',
     '**Общая часть проекта:** окно, инфраструктура БД, общие UI-компоненты. Их я использовала как окружение. Учёт времени Дениса не является моей реализацией.',
     'Нельзя отвечать одним словом «самописное»: нужно назвать библиотечный механизм и свою логику поверх него.',source='app/focus; app/core; requirements.txt.'),
page('11. Связь со вторым модулем',
     'Оба раздела запускаются в одной оболочке и используют общую БД. Время работы и время концентрации - разные записи и разные смыслы.',
     'Общий класс FocusInfoFromDb - адаптер чтения данных: он получает связанные профили и фокус-время для экранов учёта времени.',
     'Но обычный редактор не выбирает task_id - идентификатор задачи, а фокус не запускается автоматически по старту рабочего таймера. Поля и сигналы предусмотрены; готовый сценарий связи с задачей заявлять нельзя.',
     'Пересекающиеся 25 минут фокуса внутри часа работы не добавляют к нему ещё 25 минут.',source='app/core/integration.py; app/timetracking/ui/ports.py; app/focus/domain/sessions.py.'),
page('12. Вопросы комиссии: механизм',
     '**Почему запрещённый exe успел открыться?** Контроль идёт после запуска, при очередной проверке. Это не запрет создания процесса средствами Windows.',
     '**Почему разрешённый сайт открылся без картинок?** Картинки могли запрашиваться с другого домена, который не включён в WHITE.',
     '**Почему docs.example.com блокируется вместе с example.com?** В расширении requestDomains охватывает поддомены. В hosts это отдельные перечисленные адреса.',
     '**Можно ли обойти?** Мягкий режим не препятствует отключению компонентов. Нужно назвать область действия и отличить её от будущей строгой защиты.'),
page('13. Вопросы комиссии: данные и проверки',
     '**Удалён профиль - почему история осталась?** В сессии сохранены имя и снимок условий конкретного запуска.',
     '**Сбой - что произойдёт?** Браузерные правила имеют аренду; hosts очищается при следующем успешном recover; программы автоматически не открываются обратно.',
     '**Почему тест с FakeProcess полезен?** Он проверяет правило отбора и безопасно воспроизводит ошибки, но не заменяет живую проверку Windows.',
     '**Как понять, что ты готова?** Объяснить четыре механизма без чтения, разобрать незнакомый доменный пример и назвать ограничения результата 10/10.'),
page('14. Почему выбраны эти технологии',
     '**PySide6 - библиотека интерфейса для Python на основе Qt.** Qt предоставляет окна, элементы управления и события. Это общий набор средств интерфейса проекта; сценарии концентрации реализуются моим кодом.',
     '**SQLite:** подходит для локального хранения без сервера. **SQLAlchemy:** модели, связи и транзакции вместо ручного формирования каждого SQL-запроса. **Alembic:** обновление структуры БД между версиями.',
     '**psutil - библиотека работы с процессами:** даёт их список и метод завершения. **ctypes - стандартный модуль Python:** позволяет вызывать нужные функции Windows.',
     'Причина выбора - соответствие задаче и совместимость со стеком проекта. Я не доказывала, что эти инструменты быстрее всех альтернатив.',source='requirements.txt; app/focus; общие компоненты app/core.'),
page('15. Что достаточно знать о конкурентах',
     'Назвать 2–3 аналога: Cold Turkey, Freedom, FocusMe. Цель своей работы - реализовать и проверить требуемый сценарий в существующем настольном проекте.',
     'Для этой защиты важнее показать механизм собственной реализации, её проверку и границы, чем подробно перечислять функции рынка.',
     'Не заявлять, что аналогов нет, что все они закрыты или что сочетание учёта времени и фокуса уникально. Свой вклад обосновывается реализованным решением и проверками.',
     '**Формат ответа на уточнение:** решение → как работает → чем проверено → где ограничение.')
]


def footer(label):
    def paint(canvas,doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor('#D6DEE5'))
        canvas.line(18,24,342,24)
        canvas.setFont('Guide',9)
        canvas.setFillColor(colors.HexColor('#24496C'))
        canvas.drawString(18,12,'К темам')
        canvas.linkRect('', 'contents',(18,7,90,23),relative=0,thickness=0)
        canvas.setFillColor(colors.HexColor('#667085'))
        canvas.drawCentredString(180,12,label)
        canvas.drawRightString(342,12,str(doc.page))
        canvas.restoreState()
    return paint


def matrix(rows):
    data=[[p(cell,'p-cell') for cell in row] for row in rows]
    table=Table(data,colWidths=[174,69,69],hAlign='LEFT')
    table.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#EDF3F8')),
        ('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#CCD7E0')),
        ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),4),
        ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
    ]))
    return table


def build(filename,pages,label):
    story=[]
    overflow=[]
    for index,spec in enumerate(pages):
        if index: story.append(PageBreak())
        key='contents' if index==0 else f'topic-{index}'
        title=Paragraph(f'<a name="{key}"/>'+markup(spec['title']),styles['p-title'])
        title.guide_key=key
        content=[title]
        for item in spec['body']:
            if isinstance(item,str): content.append(p(item))
            elif 'figure' in item: content.extend([Diagram(item['figure']),Spacer(1,8)])
            elif 'code' in item: content.append(Preformatted('\n'.join(item['code']),styles['code-block']))
            elif 'matrix' in item: content.extend([matrix(item['matrix']),Spacer(1,9)])
            elif 'topics' in item:
                for number,text in item['topics']:
                    content.append(Paragraph(f'<link href="#topic-{number}" color="#24496C">'+markup(text)+'</link>',styles['p-body']))
            elif 'link' in item:
                text,url=item['link']
                content.append(Paragraph(f'<link href="{escape(url)}" color="#24496C">{escape(text)}</link>',styles['p-source']))
            else: raise ValueError(item)
        if spec['source']: content.append(p('Код и проверка: '+spec['source'],'p-source'))
        h=0
        for item in content:
            _,height=item.wrap(312,580)
            h+=height+item.getSpaceBefore()+item.getSpaceAfter()
        if h>574: overflow.append((index,spec['title'],h))
        story.extend(content)
    assert not overflow,(filename,overflow)
    path=OUT/filename
    doc=MobileDoc(str(path),pagesize=(360,640),leftMargin=18,rightMargin=18,
                  topMargin=20,bottomMargin=34,title=pages[0]['title'],author='Анна Григорьева')
    doc.section_pages={}
    doc.build(story,onFirstPage=footer(label),onLaterPages=footer(label))
    reader=PdfReader(path)
    assert len(reader.pages)==len(pages),(filename,len(reader.pages),len(pages))
    writer=PdfWriter();writer.clone_document_from_reader(reader)
    for index,spec in enumerate(pages): writer.add_outline_item(spec['title'],index)
    writer.page_layout='/SinglePage'
    stream=io.BytesIO();writer.write(stream);path.write_bytes(stream.getvalue())
    final=PdfReader(path)
    assert len(final.outline)==len(pages)
    links=0
    for pdf_page in final.pages:
        for ref in pdf_page.get('/Annots',[]):
            obj=ref.get_object()
            if obj.get('/Subtype')!='/Link': continue
            links+=1
            if '/Dest' in obj:
                dest=obj['/Dest']
                assert isinstance(dest,list) and dest[0].get_object().get('/Type')=='/Page'
    topic_count=sum(len(item['topics']) for item in pages[0]['body'] if isinstance(item,dict) and 'topics' in item)
    assert links>=len(pages)+topic_count
    renders=QA/path.stem;renders.mkdir(exist_ok=True)
    previous_hashes=set()
    for previous in (PREVIOUS_QA/path.stem).glob('page-*.png'):
        with Image.open(previous) as im:
            previous_hashes.add(hashlib.sha256(im.convert('RGB').crop((0,0,im.width,818)).tobytes()).hexdigest())
    changed=[]
    pdf=pdfium.PdfDocument(path)
    for i in range(len(pdf)):
        page_obj=pdf[i];bitmap=page_obj.render(scale=1.35)
        im=bitmap.to_pil().convert('RGB')
        im.save(renders/f'page-{i+1:02}.png')
        digest=hashlib.sha256(im.crop((0,0,im.width,818)).tobytes()).hexdigest()
        if digest not in previous_hashes: changed.append(i+1)
        bitmap.close();page_obj.close()
    pdf.close()
    bounds=[]
    with pdfplumber.open(path) as pdf:
        for i,page_obj in enumerate(pdf.pages):
            text=page_obj.extract_text() or ''
            assert '\ufffd' not in text and '\u25a0' not in text
            assert not re.search(r'\[(?:S)?\d+\]',text)
            body=page_obj.crop((0,0,360,606)).extract_text() or ''
            norm=lambda s:re.sub(r'\s+','',s.translate(str.maketrans({'—':'-','–':'-','‑':'-','−':'-'})).replace('**',''))
            for item in pages[i]['body']:
                if isinstance(item,str): assert norm(item) in norm(body),(filename,i,item[:50])
                elif 'matrix' in item:
                    for row in item['matrix']:
                        for cell in row: assert norm(cell) in norm(body),(filename,i,cell)
            for c in page_obj.chars:
                if c['text'].strip() and (c['x0']<17 or c['x1']>344 or c['top']<17 or c['bottom']>634): bounds.append((i+1,c['text']))
    assert not bounds,(filename,bounds[:10])
    contacts=QA/'contacts';contacts.mkdir(exist_ok=True)
    for start in range(0,len(changed),8):
        n=min(8,len(changed)-start);sheet=Image.new('RGB',(800,720*((n+1)//2)),'#E0E6EB');draw=ImageDraw.Draw(sheet)
        for offset in range(n):
            number=changed[start+offset]
            with Image.open(renders/f'page-{number:02}.png') as im:
                x=5+(offset%2)*400;y=22+(offset//2)*720
                sheet.paste(im.convert('RGB').resize((390,693),Image.Resampling.LANCZOS),(x,y))
                draw.text((x,y-18),f'{filename[:2]} / {number}',fill='#1D2939')
        sheet.save(contacts/f'{path.stem}-{start//8+1}.jpg',quality=90)
    return dict(file=str(path),pages=len(pages),bounds_errors=0,content_preserved=True,links=links,
                unchanged_rasters=len(pages)-len(changed),review_pages=changed)


def main():
    OUT.mkdir(parents=True,exist_ok=True);QA.mkdir(parents=True,exist_ok=True)
    (QA/'materials.json').write_text(json.dumps({'blocking':A,'questions':B},ensure_ascii=False,indent=2),encoding='utf-8')
    results=[build('01_blocking_domains_and_bypasses.pdf',A,'A · Блокировки'),
             build('02_history_failures_tests_and_questions.pdf',B,'B · Проверки')]
    approved=Path('C:/My/Study/диплом документы/Отчет, ПрИ-402 Григорьева.docx')
    assert hashlib.sha256(approved.read_bytes()).hexdigest()=='2ec94bace82de034ef148ea3828a1af414f861768b8f50f91a081245e022dfa3'
    (QA/'validation.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))


if __name__=='__main__':main()
