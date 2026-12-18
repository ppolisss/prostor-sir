import { esc, icon, modal, api, close, toast } from './ui.js';

const equipment = {
  screen: 'Проектор с экраном или панель',
  mic: 'Микрофон',
  board: 'Флипчарт',
};

// Время 24:00 допустимо для конца интервала, но не поддерживается input[type=time].
const endTime = 'type="text" maxlength="5" placeholder="24:00" ' +
  'pattern="([01][0-9]|2[0-3]):[0-5][0-9]|24:00" title="Время в формате ЧЧ:ММ, до 24:00"';

function slotRow(slot = {}) {
  return `<div class="slot">
    <label>Дата<input type="date" name="date" required value="${esc(slot.date ?? '')}"></label>
    <label>Начало<input type="time" name="start" required value="${esc(slot.start ?? '')}"></label>
    <label>Конец<input ${endTime} name="end" required value="${esc(slot.end ?? '')}"></label>
    <button class="iconbtn" type="button" aria-label="Удалить интервал">${icon('trash')}</button>
  </div>`;
}

function readVenue(form, venue) {
  const data = Object.fromEntries(new FormData(form));
  for (const field of form.querySelectorAll('input[type="number"]')) {
    data[field.name] = field.value === '' ? null : field.valueAsNumber;
  }
  for (const name of Object.keys(equipment)) {
    data[name] = data[name] === '' ? null : data[name] === 'true';
  }
  data.demo = data.demo === 'true';
  data.verified = data.verified === 'true';
  // Учебную иллюстрацию нельзя выдавать за фотографию реального зала.
  data.photo = data.demo === venue?.demo ? venue.photo : '';
  data.busy = Array.from(form.querySelectorAll('.slot'), row =>
    Object.fromEntries(Array.from(row.querySelectorAll('input'), f => [f.name, f.value]))
  );
  delete data.date;
  delete data.start;
  delete data.end;
  return data;
}

export function editVenue(venue, dataset, onSaved) {
  const values = venue ?? { demo: dataset === 'demo', verified: false, busy: [] };
  const input = (name, label, attrs, full = false) =>
    `<label class="${full ? 'full' : ''}">${label}
      <input name="${name}" value="${esc(values[name] ?? '')}" ${attrs}>
    </label>`;
  const number = (name, label, min, max) => input(name, label,
    `type="number" min="${min}" max="${max}" step="1" inputmode="numeric"`);
  const select = (name, label, options) =>
    `<label>${label}<select name="${name}">${options.map(([value, text]) =>
      `<option value="${value}" ${(values[name] ?? '') === value ? 'selected' : ''}>${text}</option>`
    ).join('')}</select></label>`;

  modal(venue ? 'Редактировать зал' : 'Добавить зал', `
    <form id="editor">
      <div class="fields">
        ${select('demo', 'Каталог', [[true, 'Учебные данные'], [false, 'Реальные данные']])}
        ${select('verified', 'Статус проверки', [[false, 'Не подтверждён'], [true, 'Подтверждён']])}
        <p class="notice full" id="verification" aria-live="polite"></p>
        ${input('name', 'Название зала', 'required maxlength="120" autofocus', true)}
        ${input('address', 'Адрес', 'required maxlength="250"', true)}
        ${input('metro', 'Станция метро', 'maxlength="100"')}
        ${number('walk', 'Пешком от метро, мин', 0, 1440)}
        ${number('capacity', 'Мест при рассадке «театр»', 1, 1000000)}
        ${number('area', 'Площадь, м²', 1, 1000000)}
        <label class="full">Описание
          <textarea name="description" rows="3" maxlength="2000">${esc(values.description ?? '')}</textarea>
        </label>
      </div>
      <h3>Стоимость и часы работы</h3>
      <div class="fields">
        ${number('rate', 'Будни, ₽/ч', 0, 100000000)}
        ${number('weekend_rate', 'Выходные, ₽/ч', 0, 100000000)}
        ${number('min_hours', 'Минимальная аренда, ч', 1, 24)}
        <p class="muted">Укажите ставку для события на 4 часа. При большем минимуме оплачивается весь минимальный срок.</p>
        ${input('opens', 'Открытие', 'type="time"')}
        ${input('closes', 'Закрытие, ЧЧ:ММ', endTime)}
      </div>
      <h3>Оборудование в стоимости аренды</h3>
      <div class="fields">
        ${Object.entries(equipment).map(([name, label]) => select(name, label,
          [['', 'Неизвестно'], [true, 'Включено'], [false, 'Не включено']])).join('')}
      </div>
      <h3>Занятые интервалы</h3>
      <p class="muted">Укажите время по Санкт-Петербургу. Для окончания в полночь введите 24:00.</p>
      <div id="slots">${values.busy.map(slotRow).join('')}</div>
      <button type="button" id="add-slot" class="btn">${icon('plus')} Добавить интервал</button>
      <h3>Проверка данных</h3>
      <div class="fields">
        ${input('source', 'Ссылка на источник', 'type="url" maxlength="2048" placeholder="https://"')}
        ${input('checked_at', 'Дата проверки', 'type="date"')}
      </div>
      <p class="error" role="alert" hidden></p>
      <div class="actions">
        <button type="button" class="btn" id="cancel-edit">Отмена</button>
        <button type="submit" class="btn primary">${venue ? 'Сохранить изменения' : 'Добавить зал'}</button>
      </div>
    </form>`, true);

  const form = document.getElementById('editor');
  const slots = form.querySelector('#slots');
  const add = form.querySelector('#add-slot');
  const error = form.querySelector('.error');
  const submit = form.querySelector('[type="submit"]');
  const status = form.elements.namedItem('verified');

  function updateStatus() {
    const verified = status.value === 'true';
    for (const field of form.querySelectorAll('.fields input, .fields select')) {
      if (!['name', 'address', 'source', 'verified', 'demo'].includes(field.name)) {
        field.required = verified;
      }
    }
    const real = form.elements.namedItem('demo').value === 'false';
    form.elements.namedItem('source').required = verified && real;
    form.querySelector('#verification').textContent = verified
      ? 'Зал участвует в подборе. Проверьте тарифы, комплектацию и занятость.' +
        (real ? ' Для реального зала обязательна ссылка на источник.' : '')
      : 'Зал не участвует в подборе. Для сохранения достаточно названия и адреса. Неизвестные значения оставьте пустыми.';
  }
  status.addEventListener('change', updateStatus);
  form.elements.namedItem('demo').addEventListener('change', () => {
    status.value = 'false';
    updateStatus();
  });
  updateStatus();

  add.addEventListener('click', () => {
    slots.insertAdjacentHTML('beforeend', slotRow());
    slots.lastElementChild.querySelector('input').focus();
  });
  slots.addEventListener('click', event => {
    const row = event.target.closest('button')?.closest('.slot');
    if (!row) return;
    const next = row.nextElementSibling?.querySelector('input') ?? add;
    row.remove();
    next.focus();
  });
  form.querySelector('#cancel-edit').addEventListener('click', () => close());
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submit.disabled) return;
    submit.disabled = true;
    error.hidden = true;
    let response;
    try {
      const body = readVenue(form, venue);
      response = venue
        ? await api(`venues/${venue.id}`, 'PUT', body, { 'If-Match': `"${venue.version}"` })
        : await api('venues', 'POST', body);
    } catch (reason) {
      error.textContent = reason.message;
      error.hidden = false;
      error.scrollIntoView({ block: 'nearest' });
      submit.disabled = false;
      return;
    }
    if (form.isConnected) close();
    toast(venue ? 'Изменения сохранены' : 'Зал добавлен');
    try {
      await onSaved(response.venue);
    } catch (reason) {
      toast('Зал сохранён. Не удалось обновить каталог. ' + reason.message);
    }
  });
}
