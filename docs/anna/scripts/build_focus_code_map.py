"""Краткая карта вызовов концентрации, без запуска приложения."""
import ast
import hashlib
import json

import build_defense_priority as pdf

ROOT=pdf.ROOT
QA=ROOT/'docs/anna/drafts/qa/focus-code-map-20261210'
pdf.QA=QA
pdf.PREVIOUS_QA=QA/'previous'

P=pdf.page
F=pdf.flow
PAGES=[
P('Карта кода «Фокус»: кто кого вызывает',
  'Краткий маршрут по основным классам и действиям: от запуска приложения до истории завершённой сессии. Вспомогательные элементы оформления опущены.',
  'Запись **SessionService.start()** означает метод start класса SessionService. Стрелка в схеме показывает следующий вызов; **сигнал Qt** - уведомление, которое запускает подключённый обработчик.',
  {'topics':[(1,'Основные классы и данные'),(2,'Запуск приложения'),(3,'Сохранение профиля'),(4,'Запуск сессии'),(5,'Вызовы блокировщиков'),(6,'Таймер и обновление экрана'),(7,'Завершение и история'),(8,'Ошибки, повтор и выход')]},
  'app/focus - подсистема концентрации. app/main.py и app/core здесь показаны как общие точки подключения. Карта сверена с кодом 524b10e.'),
P('1. Классы: роли в одной странице',
  '**FocusSection** собирает раздел «Фокус» и связывает действия экранов с управлением сессией.',
  '**ProfilesList / ProfileEditor** показывают профили и редактор. **ActiveSessionView / SessionHistory** показывают текущую сессию и историю.',
  '**SessionController** соединяет интерфейс с логикой: таймер, запуск/остановка, состояние ошибок и уведомления экрану.',
  '**ProfileService** проверяет и сохраняет профили. **SessionService** управляет запуском, сроком, завершением и восстановлением сессий.',
  '**WindowsBlocker** вызывает конкретные блокировщики: **HostsBlocker**, **BrowserBlocker**, **ProcessBlocker**.',
  '**FocusProfile / FocusRule / FocusSession** - модели записей БД. **ProfileDraft / SessionPlan / SessionInfo / Limits** - объекты данных формы, плана, состояния и ограничений.',
  source='ui/section.py, editor.py, profiles.py, sessions.py, history.py; domain; blocker.'),
P('2. Что выполняется при запуске',
  F(['main(): Qt, один экземпляр, БД','prepare_focus(): собрать объекты','sessions.recover(): очистить остатки','MainWindow → FocusSection: создать экран'],210),
  'QApplication - объект библиотеки Qt, управляющий интерфейсом. acquire_app_lock() не допускает обычный второй экземпляр; init_db() открывает БД и возвращает session_factory - средство создания сеансов работы с ней.',
  'prepare_focus() создаёт WindowsBlocker и SessionService, затем вызывает recover(). Возвращает FocusStartup: сервис, результат восстановления или ошибку. MainWindow передаёт это в FocusSection.',
  'Открытие вкладки заново не вызывает recover(): очистка выполняется при старте приложения или явном повторе после ошибки.',
  source='app/main.py; app/focus/startup.py; app/core/main_window.py: _build_focus_tab.'),
P('3. Нажатие «Сохранить профиль»',
  F(['ProfileEditor.save(): прочитать форму','ProfileDraft: собрать введённые данные','ProfileService.create() / update(): БД','saved → _saved() → show_list()'],210),
  'save() собирает имя, минуты, сайты, программы и режимы в ProfileDraft. При создании вызывает create(), при редактировании - update().',
  'ProfileService проверяет и нормализует значения, сохраняет профиль и правила через SQLAlchemy - библиотеку работы с БД. Изменения подтверждаются транзакцией: связанной операцией записи.',
  'Затем editor.saved.emit(profile.id) отправляет сигнал saved. Обработчик FocusSection._saved() вызывает show_list(), и список перечитывается. **Сохранение профиля не включает блокировку.**',
  source='ui/editor.py: save; domain/profiles.py: create, update; ui/section.py: _saved.'),
P('4. Нажатие «Запустить»',
  F(['ProfilesList: start_requested(id)','FocusSection.start_profile(): preview','StartSessionDialog: подтверждение','SessionController.start(plan)','SessionService.start() → blocker.apply()'],270),
  'preview() готовит SessionPlan - условия предпросмотра. Диалог показывает их; только подтверждение вызывает controller.start(plan).',
  'SessionService.start() проверяет отсутствие другой сессии, создаёт запись и снимок правил, применяет ограничения и подтверждает запись в БД.',
  'После успеха контроллер сохраняет активное состояние, запускает таймер и отправляет changed - сигнал обновления экрана.',
  source='ui/section.py: start_profile; ui/session_controller.py: start; domain/sessions.py: start.'),
P('5. Кто выполняет блокировку',
  'SessionService вызывает **WindowsBlocker.apply(limits)**. limits - объект Limits со списками сайтов/программ и режимами BLACK/WHITE.',
  F(['HostsBlocker.apply(): файл hosts','BrowserBlocker.apply(): связь с браузером','ProcessBlocker.apply() + poll(): процессы'],195),
  'Это укрупнённый порядок; браузерная часть зависит от режима и подключения. ProcessBlocker использует **psutil - библиотеку Python для процессов**; свой код выбирает, кого завершить.',
  'Для браузера BrowserBlocker пишет файл правил. **host.py - локальная программа связи** - передаёт их расширению. Там receive() вызывает validatePolicy(), buildRules() и браузерный updateSessionRules(); обратно идёт ACK - подтверждение.',
  source='blocker/windows.py, processes.py, browser.py; browser/host.py; extension/background.js.'),
P('6. Что работает во время сессии',
  {'code':['self.timer.setInterval(1000)','self.timer.timeout.connect(self.refresh)']},
  'Строки из SessionController. **QTimer - таймер Qt:** примерно раз в секунду отправляет timeout, а connect привязывает к нему метод refresh().',
  F(['SessionController.refresh()','SessionService.tick(): срок или poll','active() + remaining_seconds(): данные','changed → FocusSection._sync_session()','ActiveSessionView.refresh(): экран'],270),
  'До срока tick() вызывает poll() блокировщика - очередную проверку. После срока завершает сессию. Остаток вычисляется по времени окончания. Таймер фокуса независим от рабочего таймера.',
  source='ui/session_controller.py; domain/sessions.py; ui/section.py: _sync_session.'),
P('7. Завершение и запись в историю',
  F(['Подтверждённая кнопка → controller.stop(id)','SessionService.stop() / tick() → _finish()','blocker.clear() → записать завершение','finished → _session_finished() → история'],225),
  'При ручной остановке FocusSection показывает StopSessionDialog. Автоматически до _finish() доходит tick(), когда срок истёк.',
  'В _finish() сначала снимаются ограничения методом clear(), затем записываются конец, причина и статус. При ошибке clear успешное завершение не фиксируется.',
  'Контроллер отправляет finished. FocusSection._session_finished() обновляет историю: SessionHistory.refresh() читает завершённые записи через SessionService.history(). Открытие истории только читает данные.',
  source='domain/sessions.py: stop, tick, _finish, history; ui/section.py; ui/history.py.'),
P('8. Ошибки, повтор и выход',
  '**Ошибка старта:** SessionService пытается очистить уже применённые ограничения и откатить запись. Контроллер показывает ошибку вместо успешного запуска.',
  '**Ошибка во время проверки или остановки:** SessionController._failed() сохраняет сообщение, останавливает таймер и отправляет changed. Кнопка повтора вызывает retry(): восстановление, повтор stop() или refresh() - по текущему состоянию.',
  '**Сбой приложения:** при следующем запуске prepare_focus() вызывает recover(). При неудачной очистке запуск новой сессии блокируется до успешного повтора.',
  '**Обычное закрытие окна:** MainWindow.closeEvent() вызывает FocusSection.prepare_close(). Активный фокус требует подтверждённого завершения; если он остался активным, закрытие отменяется.',
  'Что помнить: **экран принимает действие → контроллер связывает UI и сервис → сервис управляет сессией → блокировщики меняют внешнее состояние → сигналы обновляют экран**. UI - пользовательский интерфейс.',
  source='SessionController._failed, retry; prepare_focus; FocusSection.prepare_close; MainWindow.closeEvent.')
]

# Проверяем названия по AST, не импортируя код приложения и не выполняя блокировки.
SYMBOLS={
 'app/main.py':['main'],
 'app/core/main_window.py':['MainWindow._build_focus_tab','MainWindow.closeEvent'],
 'app/focus/startup.py':['FocusStartup','acquire_app_lock','prepare_focus'],
 'app/focus/ui/section.py':['FocusSection.start_profile','FocusSection.stop_session','FocusSection._saved','FocusSection.show_list','FocusSection._sync_session','FocusSection._session_finished','FocusSection.prepare_close'],
 'app/focus/ui/profiles.py':['ProfilesList'],
 'app/focus/ui/editor.py':['ProfileEditor.save'],
 'app/focus/ui/sessions.py':['StartSessionDialog','StopSessionDialog','ActiveSessionView.refresh'],
 'app/focus/ui/history.py':['SessionHistory.refresh'],
 'app/focus/ui/session_controller.py':['SessionController.start','SessionController.stop','SessionController.refresh','SessionController.retry','SessionController._failed'],
 'app/focus/domain/profiles.py':['ProfileDraft','ProfileService.create','ProfileService.update'],
 'app/focus/domain/sessions.py':['SessionPlan','SessionInfo','SessionService.preview','SessionService.start','SessionService.tick','SessionService._finish','SessionService.history','SessionService.recover'],
 'app/focus/domain/models.py':['FocusProfile','FocusRule','FocusSession'],
 'app/focus/blocker/base.py':['Limits'],
 'app/focus/blocker/windows.py':['WindowsBlocker.apply','WindowsBlocker.poll','WindowsBlocker.clear'],
 'app/focus/blocker/hosts.py':['HostsBlocker.apply'],
 'app/focus/blocker/browser.py':['BrowserBlocker.apply'],
 'app/focus/blocker/processes.py':['ProcessBlocker.apply','ProcessBlocker.poll'],
}

def main():
    QA.mkdir(parents=True,exist_ok=True)
    for path,symbols in SYMBOLS.items():
        tree=ast.parse((ROOT/path).read_text(encoding='utf-8-sig'))
        top={node.name:node for node in tree.body if isinstance(node,(ast.ClassDef,ast.FunctionDef))}
        for symbol in symbols:
            name,_,method=symbol.partition('.')
            assert name in top,(path,symbol)
            if method:
                assert any(isinstance(n,ast.FunctionDef) and n.name==method for n in top[name].body),(path,symbol)
    source=(ROOT/'app/focus/ui/session_controller.py').read_text(encoding='utf-8')
    for line in PAGES[6]['body'][0]['code']: assert line in source
    result=pdf.build('03_code_execution_map.pdf',PAGES,'C · Карта кода')
    approved=ROOT.parent/'диплом документы/Отчет, ПрИ-402 Григорьева.docx'
    assert hashlib.sha256(approved.read_bytes()).hexdigest()=='2ec94bace82de034ef148ea3828a1af414f861768b8f50f91a081245e022dfa3'
    (QA/'materials.json').write_text(json.dumps(PAGES,ensure_ascii=False,indent=2),encoding='utf-8')
    (QA/'validation.json').write_text(json.dumps({'pdf':result,'symbols':SYMBOLS},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
