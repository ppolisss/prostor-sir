export const $ = (selector, root=document) => root.querySelector(selector);
export const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
export const number = n => n == null ? '—' : n.toLocaleString('ru-RU', {maximumFractionDigits: 3});
export const money = n => n == null ? '—' : number(n) + ' ₽';
export const decimal = n => n.toLocaleString('ru-RU', {minimumFractionDigits: 2, maximumFractionDigits: 3});
export const signed = n => (n>0 ? '+' : '') + decimal(n);
export const day = date => new Date(date+'T12:00:00').toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'}).replace(/\sг\.$/,'');
export const end = time => time && (String(+time.slice(0,2)+4).padStart(2,'0')+time.slice(2));
export const criteria = {
  price:['Стоимость аренды','₽'], capacity:['Вместимость','мест'], area:['Площадь зала','м²'],
  walk:['Близость к метро','мин'], reserve:['Запас времени','мин'], screen:['Проектор или панель',''],
  mic:['Микрофон',''], board:['Флипчарт','']
};
export const keys = Object.keys(criteria);
const icons = {
  pin:'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
  people:'M13.5 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 20a7.5 6 0 0 1 15 0M17 4.5a3.7 3.7 0 0 1 0 7.1M19 14.5Q22 16 22 20',
  calendar:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M7 3v4m10-4v4M3 10h18M8 14h.4m3.6 0h.4m3.6 0h.4M8 17.5h.4m3.6 0h.4',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
  wallet:'M20 8H5a2 2 0 0 1-.5-4L17 2v6M3 6v12a2 2 0 0 0 2 2h15V8M21 12h-4a2 2 0 0 0 0 4h4Z',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5.5 5.5',
  reset:'M3 11a9 9 0 1 1 2 7M3 5v6h6',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M4 5h.5m4.5 0h12M4 12h.5m4.5 0h12M4 19h.5m4.5 0h12',
  trophy:'M6 3h12v5c0 5-3 7-6 7s-6-2-6-7zM6 5H2c0 5 2 7 5 7M18 5h4c0 5-2 7-5 7M12 15v6m-5 0h10',
  compare:'M4 19v-7m5.3 7V5m5.4 14V9M20 19V3',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 16v-5m0-4v.4',
  down:'M6 9l6 6 6-6', right:'m9 6 6 6-6 6',
  bookmark:'M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-5-7 5z',
  check:'m4 12 5 5L20 6', plus:'M4 12h16M12 4v16', x:'M5 5l14 14M19 5 5 19',
  area:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6m5 1 8-8',
  walk:'M16.5 4.2a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 1 1 3.4 0M6 13l1-4 5-2 3 4 4 1M12 7l-2 7 5 3 1 5m-6-8-2 5-4 2',
  tune:'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0m7 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  trash:'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7',
  external:'M13 4h7v7M20 4 10 14M9 5H4v15h15v-5',
  edit:'M4 16 16 4q2-2 4 0t0 4L8 20l-5 1zM14 6l4 4',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2'
};
export const icon = name => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
export const ib = (action, symbol, label, cls='', id='') =>
  `<button type="button" class="iconbtn ${cls}" title="${esc(label)}" aria-label="${esc(label)}" data-action="${action}" data-id="${id}">${icon(symbol)}</button>`;

export async function api(path, method='GET', body=undefined, headers={}) {
  const response = await fetch('/api/'+path, {
    method, headers:{'X-Zal':'1','Content-Type':'application/json',...headers},
    body:JSON.stringify(body)
  }).catch(() => { throw Error('Нет соединения с сервисом. Проверьте запуск сервера.'); });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) throw Error(result?.error || 'Сервис не смог обработать запрос.');
  return result;
}

const dialog = $('#dialog');
export function modal(title, bodyHtml, wide=false) {
  dialog.className=wide?'wide':'';
  dialog.innerHTML=`<div class="modalhead"><h2 id="modal-title">${esc(title)}</h2>${ib('close','x','Закрыть')}</div>
    <div class="modalbody">${bodyHtml}</div>`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
export function close() { dialog.close(); }
dialog.addEventListener('click', e => {
  if(e.target!==dialog) return;
  const r=dialog.getBoundingClientRect();
  if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) close();
});

let timeout;
export function toast(text) {
  const msg=$('#messages');
  msg.textContent=text;
  clearTimeout(timeout);
  timeout=setTimeout(()=>msg.textContent='',3600);
}
export function report(error) {
  const box=dialog.open && $('.error',dialog);
  if(box) {
    box.textContent=error.message;
    box.scrollIntoView({block:'nearest'});
  } else if(dialog.open) {
    const p=document.createElement('p');
    p.className='error';
    p.textContent=error.message;
    $('.modalbody',dialog).prepend(p);
    dialog.scrollTop=0;
  } else toast(error.message);
}
