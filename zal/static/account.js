import { $, api, close, criteria, esc, ib, icon, keys, modal, money, number, signed, toast, report } from './ui.js';
import {details, exclusions, summary, table} from './results.js';

function submitForm(handler) {
  const form=$('#dialog form');
  form.onsubmit=async e=>{
    e.preventDefault();
    const button=$('[type="submit"]',form);
    if(button.disabled) return;
    button.disabled=true;
    try{await handler(Object.fromEntries(new FormData(form)));}
    catch(error){report(error);}
    finally{button.disabled=false;}
  };
}

export function auth(first, success, register=false) {
  const name=register?'Регистрация':'Вход в Простор';
  modal(name,`<form class="stack">
    ${register&&first?'<p class="notice">Первый зарегистрированный пользователь становится администратором каталога.</p>':''}
    ${register?'<label>Имя<input name="name" maxlength="80" autocomplete="name" required></label>':''}
    <label>Электронная почта<input type="email" name="email" autocomplete="email" maxlength="254" required></label>
    <label>Пароль<input type="password" name="password" minlength="8" maxlength="128" placeholder="Не менее 8 символов" autocomplete="${register?'new':'current'}-password" required></label>
    <div class="error" role="alert"></div>
    <button class="btn primary" type="submit">${register?'Создать аккаунт':'Войти'}</button>
    <button type="button" class="link" id="switch">${register?'Уже есть аккаунт? Войти':'Зарегистрироваться'}</button>
    </form>`);
  $('#switch').onclick=()=>auth(first,success,!register);
  submitForm(async data=>{
    const {user}=await api(register?'register':'login','POST',data);
    close();
    await success(user);
  });
}

export function profile(user, query, success){
  modal('Профиль',`<form class="stack">
    <p>${esc(user.email)} · ${user.role==='admin'?'Администратор':'Организатор'}</p>
    <label>Имя<input name="name" required maxlength="80" value="${esc(user.name)}"></label>
    <label class="inline"><input name="apply" type="checkbox" checked> Запомнить текущие веса и пороги SIR</label>
    <p class="muted">Настройки профиля применяются при следующем входе. Условия отдельных мероприятий доступны в истории.</p>
    <div class="error" role="alert"></div>
    <div class="actions"><button type="button" class="btn" data-action="logout">Выйти</button>
    <button type="submit" class="btn primary">Сохранить</button></div></form>`);
  submitForm(async data=>{
    const {weights,thresholds}=data.apply?query:user;
    const updated=await api('profile','PUT',{name:data.name,weights,thresholds});
    close();
    success(updated.user);
    toast('Профиль сохранён');
  });
}

export function exactWeights(query,success) {
  const fields=keys.map(k=>`<label class="weightrow">${criteria[k][0]}
    <input type="number" step="any" min="0" max="1000000" required name="${k}" value="${query.weights[k]}"></label>`).join('');
  modal('Точные веса',`<form>
    <p>Укажите относительную важность каждого критерия. Например, веса 30 и 10 дают то же соотношение, что 0,3 и 0,1. Нулевой вес отключает вклад критерия в рейтинг.</p>
    ${fields}<div class="error" role="alert"></div>
    <div class="actions"><button type="button" class="btn" data-action="close">Отмена</button>
    <button class="btn primary" type="submit">Применить</button></div></form>`);
  submitForm(async data=>{
    const weights=Object.fromEntries(keys.map(k=>[k,+data[k]]));
    if(!keys.some(k=>weights[k]>0)) throw Error('Хотя бы один вес должен быть больше нуля.');
    close();
    await success(weights);
  });
}

export function thresholds(query, success){
  const fields=keys.slice(0,5).map(k=>{
    const title=k==='walk'?'Пешком от метро':criteria[k][0];
    return `<span>${title}, ${criteria[k][1]}</span>${['q','p'].map(key=>
      `<input type="number" aria-label="${title} · ${key}" name="${k}_${key}" required min="${key==='q'?0:1}" max="10000000000" value="${query.thresholds[k][key]}">`).join('')}`;
  }).join('');
  modal('Пороги SIR',`<form><p>До порога безразличия q включительно преимущество не учитывается. При достижении p оно становится полным.</p>
    <p class="notice">Например, при q = 0 и p = 3 000 ₽ экономия 1 500 ₽ даёт степень предпочтения 0,5.</p>
    <div class="thresholds"><b>Критерий</b><b>q</b><b>p</b>${fields}</div>
    <div class="error" role="alert"></div>
    <div class="actions"><button type="button" class="btn" data-action="close">Отмена</button>
    <button type="submit" class="btn primary">Применить</button></div></form>`);
  submitForm(async data=>{
    const values={};
    for (const k of keys.slice(0,5)){
      const q=+data[k+'_q'], p=+data[k+'_p'];
      if(q>=p) throw Error(criteria[k][0]+' — задайте q меньше p.');
      values[k]={q,p};
    }
    close();
    await success(values);
  });
}

const stamp = date=>new Date(date).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',dateStyle:'short',timeStyle:'short'});
const tag = h=>`<span class="status ${h.stale?'warning':''}">${h.stale?'Нужен пересчёт':'Актуально'}</span>`;
const kind=q=>q.dataset==='real'?'Реальные залы':q.dataset==='demo'?'Учебные залы':'Общий каталог';

export function historyList(list) {
  return list.map(h=>`<article class="historyrow panel">
    <div><p class="muted">${stamp(h.created_at)} · ${kind(h.query)} ${tag(h)}</p>
    <h3>${summary(h.query)}</h3><span>Залов в подборке ${h.count}${h.winner?' · '+(h.count>1?'На первом месте ':'')+esc(h.winner):''}</span></div>
    <div class="actions"><button class="btn" data-action="snapshot" data-id="${h.id}">Открыть</button>
    <button class="btn" data-action="repeat" data-id="${h.id}">${icon('reset')} Повторить</button>
    ${ib('forget','trash','Удалить расчёт','',h.id)}</div></article>`).join('');
}

function diff(old, current){
  const rows = new Map(old.items.map(i=>[i.venue.id,[i,null]]));
  for(const i of current.items) rows.set(i.venue.id,[rows.get(i.venue.id)?.[0],i]);
  const cells=(i,r)=>!i?'<td colspan="3">Вне подборки</td>':
    `<td>${r.items.length>1?i.place:'—'}</td><td>${money(i.values.price)}</td><td>${r.items.length>1?signed(i.score):'—'}</td>`;
  return rows.size?`<div class="scroll"><table><thead><tr><th></th><th colspan="3">Сохранено</th><th colspan="3">Сейчас</th></tr>
    <tr><th>Зал</th>${'<th>Место</th><th>Цена</th><th>SIR</th>'.repeat(2)}</tr></thead><tbody>
    ${[...rows.values()].map(([before,after])=>`<tr><td class="venuecell">${esc((after||before).venue.name)}</td>${cells(before,old)}${cells(after,current)}</tr>`).join('')}
    </tbody></table></div>`:'<p>В обеих версиях нет подходящих залов.</p>';
}

export function snapshot(h, current) {
  const q=h.query;
  modal('Сохранённый расчёт',`<p>${stamp(h.created_at)} · ${kind(q)} ${tag(h)}</p><h3>${summary(q)}</h3>
    ${h.stale?'<p class="notice">Каталог изменился. Исходные данные сохранены. Сравните их с новым расчётом при тех же условиях.</p>':''}
    <details class="slots"><summary>Веса и пороги</summary><div class="scroll"><table><thead><tr><th>Критерий</th><th>Вес</th><th>q</th><th>p</th></tr></thead><tbody>
    ${keys.map(k=>`<tr><td>${criteria[k][0]}</td><td>${number(q.weights[k])}</td><td>${q.thresholds[k]?.q??'—'}</td><td>${q.thresholds[k]?.p??'—'}</td></tr>`).join('')}</tbody></table></div></details>
    <h3>Сохранённые результаты</h3>${h.result.items.length?table(h.result.items,null,'oldVenue'):'Подходящих залов нет.'}
    ${exclusions(h.result,'oldVenue')}
    ${current?`<h3>Сравнение с текущим каталогом</h3>${diff(h.result,current)}${exclusions(current,'newVenue')}`:''}
    <div class="actions">${current?'':`<button class="btn" data-action="versions">Сравнить версии</button>`}
    <button class="btn primary" data-action="repeat" data-id="${h.id}">Повторить подбор</button></div>`,true);
}

export function historicVenue(result,id) {
  const item=result.items.find(i=>i.venue.id===id);
  const omit=result.excluded.find(i=>i.venue.id===id);
  details((item||omit).venue,{item,result,reasons:omit?.reasons,back:'backSnapshot'});
}

export function confirmDelete(name,action){
  modal('Подтвердите удаление',`<p>${esc(name)} будет удалён. Отменить это действие нельзя.</p>
    <div class="actions"><button class="btn" data-action="close">Отмена</button>
    <button class="btn danger" id="confirm">Удалить</button></div>`);
  $('#confirm').onclick=async e=>{
    e.target.disabled=true;
    try{await action();close();} catch(err){report(err);e.target.disabled=false;}
  };
}
