// Локальное заполнение уже созданного протокола. Запускать встроенным Node
// с доступным @oai/artifact-tool; корень проекта передаётся первым аргументом.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';

const root = process.argv[2] || process.cwd();
const data = path.join(root, 'docs/anna/drafts/qa/measurements-20261207');
const output = path.join(data, 'outputs/01a22b56');
const file = path.join(output, 'Испытания_концентрации.xlsx');
const after = JSON.parse(await fs.readFile(path.join(data, 'black-after-fix.json'), 'utf8'));
const before = JSON.parse(await fs.readFile(path.join(data, 'black-before-fix.json'), 'utf8'));
const wb = await SpreadsheetFile.importXlsx(await FileBlob.load(file));
const summary = wb.worksheets.getItem('Испытания');
const raw = wb.worksheets.getItem('Замеры');
const serial = value => Date.parse(value) / 86400000 + 25569;

// Идентификаторы задают соответствие, порядок исходных результатов не меняется.
const pending = raw.getRange('A82:L121').values;
assert.equal(pending.length, 40);
for (let index = 0; index < pending.length; index++) {
  const [id, type, mode, browser, attempt, domain, expected] = pending[index];
  const forbidden = expected === 'Блокируется';
  assert.equal(type, 'Сайты');
  assert.equal(mode, 'Чёрный');
  assert.equal(domain, forbidden ? after.forbidden_domain : after.allowed_domain);
  assert.equal(id, `SITE-B-${browser}-${forbidden ? 'F' : 'A'}-${attempt}`);
  assert.equal(after.baseline[browser].both_accessible, true);
  const times = after.observations[browser][forbidden ? 'forbidden_times_utc' : 'allowed_times_utc'];
  assert.equal(times.length, 10);
  const row = 82 + index;
  raw.getRange(`H${row}:I${row}`).values = [['Да', forbidden ? 'Блокируется' : 'Доступен']];
  raw.getRange(`L${row}`).values = [[serial(`${after.date}T${times[attempt - 1]}Z`)]];
}
raw.getRange('L82:L121').setNumberFormat('yyyy-mm-dd hh:mm:ss');
summary.getRange('A5').values = [['Итоговые серии. Для чёрных сайтов — результат после исправления; исходная серия сохранена отдельно.']];

// Исходную неудачную серию сохраняем отдельно, чтобы она не была затёрта
// повторными измерениями и не смешивалась с итогом исправленной версии.
let initial;
try { initial = wb.worksheets.getItem('До исправления'); }
catch { initial = wb.worksheets.add('До исправления'); }
initial.showGridLines = false;
initial.getRange('A1:L41').copyFrom(raw.getRange('A1:L41'), 'all');
const initialRows = [];
for (const browser of ['Chrome', 'Edge']) {
  for (const kind of ['forbidden', 'allowed']) {
    const times = before.observations[browser][`${kind}_times_utc`];
    assert.equal(times.length, 10);
    for (let i = 0; i < times.length; i++) {
      initialRows.push([
        `BEFORE-${browser}-${kind === 'forbidden' ? 'F' : 'A'}-${i + 1}`,
        'Сайты', 'Чёрный', browser, i + 1,
        kind === 'forbidden' ? before.forbidden_domain : before.allowed_domain,
        kind === 'forbidden' ? 'Блокируется' : 'Доступен',
        'Да', 'Доступен', null, null, serial(`${before.date}T${times[i]}Z`),
      ]);
    }
  }
}
initial.getRange('A2:L41').values = initialRows;
initial.getRange('J2:J41').formulas = initialRows.map((_, i) => [`=IF(I${i + 2}=G${i + 2},1,0)`]);
const widths = [34,15,11,26,10,31,18,14,24,12,18,24];
for (let i = 0; i < widths.length; i++) {
  initial.getRange(`${String.fromCharCode(65 + i)}:${String.fromCharCode(65 + i)}`).format.columnWidth = widths[i];
}
initial.getRange('A1:L41').format.rowHeight = 28;
initial.getRange('L2:L41').setNumberFormat('yyyy-mm-dd hh:mm:ss');
initial.freezePanes.freezeRows(1);
initial.getRange('N:N').format.columnWidth = 56;
initial.getRange('N1:N9').format.font = {name:'Arial',size:10,color:'#202733'};
initial.getRange('N1:N9').format.wrapText = true;
initial.getRange('N1:N9').values = [
  ['ИСХОДНАЯ СЕРИЯ — ДО ИСПРАВЛЕНИЯ'],
  ['Чёрные сайты, только системный hosts. Внесение собственного блока hosts подтверждено.'],
  ['Chrome: запрещённые 0/10, разрешённые 10/10.'],
  ['Edge: запрещённые 0/10, разрешённые 10/10.'],
  ['Запрещённый example.net оставался доступен. Точная причина сохранения доступа не установлена.'],
  ['После добавления правил расширения выполнена новая серия. Итог находится на листах «Испытания» и «Замеры».'],
  ['Сеть, DNS, VPN и настройки браузеров ради успешного результата не менялись.'],
  ['Источник: black-before-fix.json. Время в столбце L — UTC.'],
  ['1 — ожидаемый результат совпал с фактом; 0 — не совпал.'],
];
initial.getRange('N1:N9').format.rowHeight = 48;
initial.getRange('N1').format.font.bold = true;
raw.getRange('N8:N11').values = [
  ['Чёрные сайты: итог с hosts и расширением 0.1.1. Два подключённых клиента подтвердили BLACK.'],
  ['Исходная серия hosts без правил расширения дала 0/10 блокировок в каждом браузере и сохранена отдельно.'],
  ['Источник итоговой чёрной серии: black-after-fix.json; исходной — black-before-fix.json.'],
  ['После exit example.net вновь открыт в обоих браузерах. Системный hosts восстановлен побайтно.'],
];
raw.getRange('N8:N11').format.rowHeight = 64;
raw.getRange('N8:N11').format.wrapText = true;

await wb.recalculate();
const totals = summary.getRange('C8:G20').values;
assert.equal(totals.length, 13);
for (let i = 0; i < totals.length; i++) {
  assert.deepEqual(totals[i], i === 12 ? [5,5,5,4,'Выполнено'] : [10,10,10,8,'Выполнено']);
}
assert.equal(raw.getRange('J2:J126').values.flat().filter(x => x === 1).length, 125);
assert.equal(initial.getRange('J2:J41').values.flat().filter(x => x === 0).length, 20);
const errors = [];
for (const sheet of [summary, raw, initial]) {
  for (const row of sheet.getUsedRange().values) {
    for (const value of row) if (typeof value === 'string' && /^#(REF!|DIV\/0!|VALUE!|N\/A|NAME\?|NUM!|SPILL!|CALC!)/.test(value)) errors.push(value);
  }
}
assert.deepEqual(errors, []);
console.log((await wb.inspect({kind:'region',sheetId:'Испытания',range:'A7:G20',maxChars:4200,tableMaxRows:14,tableMaxCols:7})).ndjson);
for (const [sheetName, range, name] of [
  ['Испытания','A1:G25','summary-final.png'],
  ['Замеры','A80:L95','measurements-black-final.png'],
  ['Замеры','N1:N11','method-final.png'],
  ['До исправления','A1:N12','before-fix-preview.png'],
]) {
  const preview = await wb.render({sheetName,range,scale:1,format:'png'});
  await fs.writeFile(path.join(output,name),new Uint8Array(await preview.arrayBuffer()));
}
const result = await SpreadsheetFile.exportXlsx(wb);
await result.save(file);
await fs.writeFile(path.join(output,'workbook-validation.json'),JSON.stringify({
  final_trials:125, before_fix_trials:40, before_fix_failures:20,
  summary:totals, formula_errors:errors, exported:file,
},null,2));
console.log('Verified and exported: '+file);
