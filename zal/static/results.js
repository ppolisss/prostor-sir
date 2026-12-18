import {esc, number, money, decimal, signed, day, end, criteria, keys, icon, ib, modal} from './ui.js';

const unknown = 'Не уточнено';
const line = station => {
  const name=station || '';
  if(/Василеостровская|Гостиный|Маяковская|Приморская|Беговая/.test(name)) return '#309661';
  if(/Петроградская|Невский|Горьковская|Московская|Сенная|Фрунзенская/.test(name)) return '#3474bd';
  if(/Чкаловская|Адмиралтейская|Спортивная|Садовая/.test(name)) return '#855da8';
  if(/Достоевская|Лиговский|Спасская|Новочеркасская/.test(name)) return '#df8824';
  return '#e34342';
};
const metro = v => `<div class="metro">${v.metro?`<span class="m" style="--metro:${line(v.metro)}">М</span>${esc(v.metro)}`:'Метро не уточнено'}
  ${v.walk!=null?`<span class="dot">·</span>${icon('walk')} ${v.walk} мин`:''}</div>`;
const equipment = value => value == null ? unknown : value ? 'Включено' : 'Не включено';
const valueText = (k,n) => !criteria[k][1] ? equipment(n) : number(n)+' '+criteria[k][1];
const source = v => v.source ? `<a class="link" href="${esc(v.source)}" target="_blank" rel="noopener noreferrer">Источник ${icon('external')}</a>` : '';
const photo = v => `<img alt="" loading="lazy" class="${v.demo&&/^hall(10|[0-9])$/.test(v.photo)?'':'placeholder'}"
  src="/static/${v.demo&&/^hall(10|[0-9])$/.test(v.photo)?'media/'+v.photo+'.jpg':'petersburg.svg'}">`;

export function datasetSelect(dataset){
  return `<label class="dataset"><select aria-label="Каталог площадок" id="dataset">
    <option value="demo" ${dataset==='demo'?'selected':''}>Учебные залы</option>
    <option value="real" ${dataset==='real'?'selected':''}>Реальные залы</option>
    </select>${icon('down')}</label>`;
}

const badge = (i,single) => `<span class="badge ${i.place===1?'leader':''}">
  ${single?'Подходит':(i.place===1?icon('trophy'):'')+i.place+' место'}</span>`;
const chip = i => `<span class="chip ${i.score<0?'negative':''}" title="Превосходство ${decimal(i.s_flow)} − уступка ${decimal(i.i_flow)}">SIR ${signed(i.score)} ${icon('info')}</span>`;
const detailsBtn = (v,action='details') =>
  `<button type="button" class="card-title" data-action="${action}" data-id="${v.id}">${esc(v.name)}</button>`;
const facts = v => `<span>${icon('people')} ${number(v.capacity)} мест</span><span>${icon('area')} ${number(v.area)} м²</span>`;

function compareBtn(v,selected) {
  const active=selected.has(v.id);
  return ib('select',active?'check':'compare',(active?'Убрать из сравнения':'Сравнить')+' · '+v.name,
    'compare'+(active?' active':''),v.id);
}

export function cards(items, selected) {
  const single=items.length===1;
  return `<div class="cards">${items.map(i=>{
    const v=i.venue;
    return `<article class="card">
      <div class="cover">${photo(v)}${badge(i,single)}${single?'':compareBtn(v,selected)}</div>
      <div class="inside">
        <div class="titleline">${detailsBtn(v)}<div class="price">${money(i.values.price)} <small>/ 4 ч</small></div></div>
        ${metro(v)}
        <div class="facts">${facts(v)}${single?'':chip(i)}</div>
      </div>
    </article>`;
  }).join('')}</div>`;
}

export function catalogCards(venues, admin) {
  return `<div class="cards catalogue">${venues.map(v=>`<article class="card">
    <div class="cover">${photo(v)}<span class="badge">${v.demo?'Учебный зал':v.verified?'Проверено':'Требует проверки'}</span>
    ${admin?ib('edit','edit','Изменить · '+v.name,'compare',v.id):''}</div>
    <div class="inside">${detailsBtn(v,'venue')}<p class="address">${esc(v.address)}</p>
    ${metro(v)}<div class="facts">${facts(v)}${v.rate!=null?`<strong>${money(v.rate)}/ч</strong>`:''}</div></div>
    </article>`).join('')}</div>`;
}

export function table(items, selected=null, action='details') {
  const ranked=items.length>1;
  return `<div class="scroll"><table><thead><tr>${ranked?'<th>Место</th>':''}
    <th>Зал и адрес</th><th>За 4 ч</th>${ranked?'<th>Поток S</th><th>Поток I</th><th>S − I</th>':''}
    ${selected&&ranked?'<th>Сравнить</th>':''}</tr></thead><tbody>
    ${items.map(i=>`<tr class="${i.place===1?'winner':''}">
      ${ranked?`<td>${i.place}</td>`:''}<td class="venuecell">
      <button class="text-btn" data-action="${action}" data-id="${i.venue.id}">${esc(i.venue.name)}</button>
      <small>${esc(i.venue.address)}</small></td><td>${money(i.values.price)}</td>
      ${ranked?`<td>${decimal(i.s_flow)}</td><td>${decimal(i.i_flow)}</td><td><b>${signed(i.score)}</b></td>`:''}
      ${selected&&ranked?`<td>${compareBtn(i.venue,selected)}</td>`:''}</tr>`).join('')}
    </tbody></table></div>`;
}

export function exclusions(result,action='excluded'){
  if(!result.excluded.length) return '';
  return `<details class="omit" ${!result.items.length?'open':''}>
    <summary>Почему не подошли другие залы <span class="count">${result.excluded.length}</span>${icon('down')}</summary>
    ${result.excluded.map(({venue:v,reasons})=>`<div><button class="text-btn" data-action="${action}" data-id="${v.id}">${esc(v.name)}</button>
      <span>${reasons.map(esc).join(' ')}</span></div>`).join('')}</details>`;
}

export function compare(items) {
  const rows=keys.map(k=>{
    const small=['price','walk'].includes(k);
    const values=items.map(i=>i.values[k]);
    const best=(small?Math.min:Math.max)(...values);
    return `<tr><th>${k==='walk'?'Пешком от метро':criteria[k][0]} ${small?'↓':'↑'}</th>
      ${values.map(n=>`<td class="${n===best && values.some(v=>v!==best)?'best':''}">${valueText(k,n)}</td>`).join('')}</tr>`;
  });
  modal('Сравнение залов',`<p>Зелёным отмечены лучшие значения среди выбранных залов. Места и потоки рассчитаны для всей подборки.</p>
    <div class="scroll"><table class="comparison"><thead><tr><th>Критерий</th>
    ${items.map(({venue:v})=>`<th><button data-action="details" data-id="${v.id}" class="text-btn">${esc(v.name)}</button><br>${source(v)}</th>`).join('')}</tr></thead>
    <tbody>${rows.join('')}${[['place','Место'],['s_flow','Поток превосходства'],['i_flow','Поток уступки'],['score','Разность S − I']].map(([key,title])=>
    `<tr><th>${title}</th>${items.map(i=>`<td>${key==='place'?i.place:decimal(i[key])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="muted">Стрелка ↓ означает, что лучше меньшее значение, ↑ — большее. Для оборудования учитывается только включение в цену.</p>`,true);
}

function breakdown(i,r){
  const ranked=r.items.length>1;
  const best = keys.map(k=>[k,(i.superiority[k]-i.inferiority[k])*r.weights[k]])
    .sort((a,b)=>b[1]-a[1]);
  const strengths=best.filter(([,score])=>score>0).slice(0,2).map(([k])=>criteria[k][0].toLowerCase());
  const weaknesses=best.filter(([,score])=>score<0).reverse().slice(0,2).map(([k])=>criteria[k][0].toLowerCase());
  return `<h3>${ranked?`${i.place} место · SIR ${signed(i.score)}`:'Единственный подходящий зал'}</h3>
    ${ranked?`<div class="flows"><div>Превосходство<b>${decimal(i.s_flow)}</b></div>−
    <div>Уступка<b>${decimal(i.i_flow)}</b></div>=<div>Разность<b>${signed(i.score)}</b></div></div>
    <p>${strengths.length?'Наибольший вклад в пользу зала дают следующие критерии — '+strengths.join(', ')+'. ':''}
    ${weaknesses.length?'Основные уступки по сравнению с другими залами — '+weaknesses.join(', ')+'.':''}</p>`:'<p>Других вариантов для попарного сравнения нет.</p>'}
    <div class="scroll"><table class="breakdown"><thead><tr><th>Критерий</th><th>Значение</th>
    ${ranked?'<th>Вес</th><th>S</th><th>I</th><th>Вклад</th>':''}</tr></thead><tbody>
    ${keys.map(k=>`<tr><td>${k==='walk'?'Пешком от метро':criteria[k][0]}</td>
    <td>${valueText(k,i.values[k])}</td>${ranked?`<td>${number(r.weights[k]*100)}%</td>
    <td>${decimal(i.superiority[k])}</td><td>${decimal(i.inferiority[k])}</td>
    <td>${signed((i.superiority[k]-i.inferiority[k])*r.weights[k])}</td>`:''}</tr>`).join('')}</tbody></table></div>
    ${ranked?'<p class="muted">S и I — суммы прямых и обратных предпочтений по критерию. Вклад равен весу, умноженному на разность S и I. В таблице числа округлены.</p>':''}`;
}

export function details(v, {item,result,admin=false,reasons=[],back=''}={}) {
  const pairs=[
    ['Метро',v.metro?esc(v.metro)+(v.walk!=null?` · ${v.walk} мин пешком`:''):unknown],
    ['Театр',v.capacity!=null?number(v.capacity)+' мест':unknown],
    ['Площадь',v.area!=null?number(v.area)+' м²':unknown],
    ['Часы работы',v.opens&&v.closes?v.opens+'–'+v.closes:unknown],
    ['Тариф в будни',v.rate!=null?money(v.rate)+'/ч':unknown],
    ['Тариф в выходные',v.weekend_rate!=null?money(v.weekend_rate)+'/ч':unknown],
    ['Минимальная оплата',v.min_hours!=null?v.min_hours+' ч':unknown],
    ...keys.slice(5).map(k=>[criteria[k][0],equipment(v[k])])
  ];
  modal(v.name,`${back?`<button class="link" data-action="${back}">← Назад к расчёту</button>`:''}
    <p>${icon('pin')} ${esc(v.address)}</p>
    ${reasons.length?`<p class="notice">${reasons.map(esc).join(' ')}</p>`:''}
    ${v.description?`<p>${esc(v.description)}</p>`:''}
    ${item?breakdown(item,result):''}
    <h3>Условия аренды</h3><dl class="specs">${pairs.map(([label,value])=>`<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl>
    <p class="muted">По выходным действует тариф субботы и воскресенья. При минимуме свыше 4 часов оплачивается весь минимальный срок.</p>
    <details class="slots"><summary>Занятые интервалы</summary>
      ${v.busy.map(s=>`<div>${day(s.date)} · ${s.start}–${s.end}</div>`).join('') || (v.verified?'Нет отмеченных интервалов.':'Сведения о занятости не подтверждены.')}</details>
    <p class="muted">${v.demo?'Учебные данные. Фотография служит иллюстрацией.':v.verified?'Данные подтверждены администратором.':'Требуется проверка условий и доступности.'}
    ${v.checked_at?'Дата сверки — '+day(v.checked_at)+'.':''} ${source(v)}</p>
    ${admin?`<div class="actions"><button class="btn danger" data-action="remove" data-id="${v.id}">${icon('trash')} Удалить</button>
    <button class="btn primary" data-action="edit" data-id="${v.id}">${icon('edit')} Изменить</button></div>`:''}`,true);
}

export function method(){
  modal('Как работает SIR',`<p>Сначала сервис проверяет данные, расписание, вместимость и бюджет. В расчёт попадают только доступные на все четыре часа залы.</p>
  <h3>1. Сравнение по парам</h3><p>Для цены и времени пешком лучше меньшее значение. Для площади, числа мест и запаса до закрытия — большее. Оборудование даёт преимущество, если входит в цену у одного зала и не входит у другого.</p>
  <h3>2. Сила предпочтения</h3><p>Разницу до q включительно считаем несущественной. От p и выше преимущество полное. Между q и p степень предпочтения равна (разница − q) / (p − q).</p>
  <h3>3. Рейтинг</h3><p>По каждому критерию складываем преимущества зала перед остальными (S) и преимущества остальных перед ним (I). Умножаем каждую сумму на долю веса критерия и складываем по строке.</p>
  <p class="notice">Итог SIR = поток превосходства − поток уступки. Чем больше разность, тем выше место. При равенстве результатов залы делят место.</p>
  <p class="muted">Значение зависит от набора доступных залов. В карточке можно посмотреть вклад каждого критерия.</p>
  <button type="button" class="btn primary" data-action="seminar">Разобрать пример семинара</button>`);
}

export function matrices(items) {
  const columns=['Цена, ₽','Мест','м²','Метро, мин','Запас, мин','Экран¹','Микрофон','Флипчарт'];
  return `<details class="omit matrices"><summary>Матрицы SIR ${icon('down')}</summary>
    <p class="muted">¹ Проектор с экраном либо демонстрационная панель. Для оборудования 1 означает включение в цену, 0 — отсутствие или доплату.</p>
    ${[['values','Матрица решений'],['superiority','Матрица превосходства S'],['inferiority','Матрица уступки I']]
      .map(([field,name])=>`<h3>${name}</h3><section class="scroll"><table>
      <thead><tr><th>Зал</th>${columns.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>
      ${items.map(i=>`<tr><td class="venuecell">${esc(i.venue.name)}</td>${keys.map(k=>`<td>${number(i[field][k])}</td>`).join('')}</tr>`).join('')}
      </tbody></table></section>`).join('')}</details>`;
}

export function seminar(cases){
  modal('Учебный семинар',`<p>30 участников, 4 часа, бюджет 20 000 ₽. Зал А стоит 16 000 ₽ и находится в 12 минутах от метро. Зал Б стоит 19 000 ₽, до него идти 4 минуты. Другие характеристики одинаковы.</p>
    <p class="notice">Малый зал исключён. ${esc(cases[0].excluded[0].reasons[0])}</p>
    <p>Оба порога q равны нулю. Разницы в цене и времени пути достигают порогов p в 3 000 ₽ и 8 минут. У каждого из остальных шести критериев вес 0,1.</p>
    <div class="scenarios">${['Важнее цена','Важнее метро','Равные веса'].map((label,index)=>
      `<button type="button" class="btn" data-case="${index}">${label}</button>`).join('')}</div>
    <section id="example" aria-live="polite"></section>`,true);
  const controls=document.querySelectorAll('[data-case]');
  function display(index){
    for (const b of controls) b.setAttribute('aria-pressed',String(+b.dataset.case===index));
    const {weights,items}=cases[index];
    document.getElementById('example').innerHTML=`<h3>Вес цены ${number(weights.price)} · вес пути ${number(weights.walk)}</h3>
      <div class="scroll"><table><thead><tr><th>Зал</th><th>Поток S</th><th>Поток I</th><th>S − I</th><th>Место</th></tr></thead>
      <tbody>${items.map(i=>`<tr class="${i.place===1?'winner':''}"><td>${esc(i.venue.name)}</td>
        <td>${decimal(i.s_flow)}</td><td>${decimal(i.i_flow)}</td><td>${signed(i.score)}</td>
        <td>${i.place}</td></tr>`).join('')}</tbody></table></div>
      <p>${items[1].place===1?'Залы А и Б делят первое место.':esc(items[0].venue.name)+' занимает первое место.'}</p>
      ${matrices(items)}`;
  }
  for (const b of controls) b.onclick=()=>display(+b.dataset.case);
  display(0);
}

export const summary = q => `${day(q.date)}, ${q.time}–${end(q.time)} · ${number(q.guests)} чел. · до ${money(q.budget)}`;
