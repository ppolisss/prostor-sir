import { $, api, esc, ib, icon, day, end, number, criteria, keys, close, toast, report } from './ui.js';
import { datasetSelect, cards, catalogCards, table, details, exclusions, compare, method, matrices, seminar } from './results.js';
import { editVenue } from './editor.js';
import { auth, profile, thresholds, exactWeights, historyList, snapshot, historicVenue, confirmDelete } from './account.js';

const main=$('#main');
const tabs={search:'Подбор',catalog:'Каталог',history:'История'};
const selected=new Set();
let boot, user, query, result, page, saved, fresh;
let mode='grid', sequence=0, timer;
const admin=()=>user?.role==='admin';
const preferences=source=>({weights:{...source.weights},thresholds:structuredClone(source.thresholds)});
const heading=(title,subtitle)=>`<div class="hero"><h1>${title}</h1><p>${subtitle}</p></div>`;
const errorState=(heading,text,action='')=>`<div class="panel empty"><h3>${esc(heading)}</h3><p>${esc(text)}</p>${action}</div>`;
const btn=(action,title,cls='',symbol='')=>`<button type="button" class="btn ${cls}" data-action="${action}">${symbol?icon(symbol):''}${title}</button>`;

function header() {
  $('#header').innerHTML=`<div class="wrap bar">
    <a class="brand" href="#search"><img src="/static/mark.svg" alt="" width="34" height="34">Простор</a>
    <nav>${Object.entries(tabs).map(([key,title])=>`<a href="#${key}" ${page===key?'aria-current="page"':''}>${title}</a>`).join('')}</nav>
    <span class="city">${icon('pin')}Санкт-Петербург</span>
    <button class="btn account" data-action="account">${icon('user')} <span>${esc(user?.name??'Войти')}</span></button>
    </div>`;
}

function requestForm(){
  const field=(key,symbol,title,type,extra,value,suffix='')=>`<label class="entry">${icon(symbol)}<span>
    <small>${title}</small><span class="fieldvalue">
    <input required type="${type}" aria-label="${title}" name="${key}" value="${esc(query[key])}" ${extra}>
    <span class="display">${value}</span>${suffix}</span></span></label>`;
  return `<form id="request" class="panel">
    ${field('date','calendar','Дата мероприятия','date','max="9999-12-31"',day(query.date))}
    ${field('time','clock','Время · 4 часа','time','max="20:00"',query.time+' – '+end(query.time))}
    ${field('guests','people','Участники','number','min="1" max="1000000" inputmode="numeric"',number(query.guests),' чел.')}
    ${field('budget','wallet','Бюджет до','number','min="0" max="10000000000" inputmode="numeric"',number(query.budget),' ₽')}
    <button class="btn primary" type="submit">${icon('search')}Подобрать</button></form>
    <p id="dirty" class="muted" role="status" hidden>Условия изменены. Нажмите «Подобрать», чтобы обновить результаты.</p>`;
}

function weightsPanel(){
  const peak=Math.max(...Object.values(query.weights));
  const max=peak<=1?1:peak<=10?10:Math.max(50,peak);
  return `<div class="weighthead"><h2>Веса критериев</h2>${ib('exact','edit','Задать точные веса')}${ib('reset','reset','Сбросить веса и пороги')}</div>
    <div class="sliders">${keys.map(k=>`<label class="criterion">
      <span>${criteria[k][0]}</span><output id="out-${k}" for="w-${k}"></output>
      <input type="range" min="0" max="${max}" step="${max===50 && Number.isInteger(query.weights[k])?'1':'any'}" value="${query.weights[k]}" id="w-${k}"
      data-key="${k}" aria-label="${criteria[k][0]}"></label>`).join('')}</div>
    <p class="muted note">Ползунки задают относительные веса. Справа показана доля каждого критерия.</p>
    ${btn('thresholds','Пороги SIR','','tune')}
    <button class="help" data-action="method">${icon('info')}Как работает SIR</button>
    <button class="help" data-action="seminar">${icon('list')}Пример семинара</button>`;
}

function drawWeights() {
  const total=Object.values(query.weights).reduce((a,b)=>a+b,0);
  for(const k of keys){
    const value=query.weights[k], range=$('#w-'+k);
    range.style.setProperty('--progress',value / range.max *100+'%');
    const share=total ? Math.round(value/total*1000)/10 : 0;
    $('#out-'+k).value=number(share)+'%';
    range.setAttribute('aria-valuetext',number(share)+'%, вес '+value);
  }
}

function searchPage(){
  main.innerHTML=`<div class="wrap">${heading('Подбор площадки','Найдите зал для лекции, семинара или мастер-класса')}
    ${requestForm()}<div class="layout">
      <aside>${btn('filters','Веса и пороги SIR','mobile','tune')}<div class="weights panel">${weightsPanel()}</div></aside>
      <section id="matches"><div class="toolbar">
        <h2>Рекомендации <span id="count" class="count"></span></h2>
        ${datasetSelect(query.dataset)}
        ${btn('save','<span>Сохранить</span>','save','bookmark')}
        <div class="toggle">${ib('grid','grid','Плитка') + ib('list','list','Таблица с потоками SIR')}</div>
      </div>
      <div id="results" aria-live="polite"></div></section>
    </div></div>`;
  $('.save').setAttribute('aria-label','Сохранить расчёт');
  drawWeights();
  const form=$('#request');
  form.onsubmit=e=>{
    e.preventDefault();
    refresh().then(ok=>{
      if(ok && matchMedia('(max-width:760px)').matches) $('#matches').scrollIntoView({behavior:'smooth'});
    }).catch(report);
  };
  form.oninput=e=>{
    const f=e.target;
    const value=f.value;
    f.nextElementSibling.textContent= !value?'—': f.type==='date'?day(value):
      f.type==='time'?value+' – '+end(value):number(+value);
    $('[type="submit"]',form).classList.add('changed');
    $('#dirty').hidden=false;
  };
  for (const f of form.querySelectorAll('input[type=date],input[type=time]')){
    f.onclick=()=>{try{f.showPicker();}catch{}};
  }
  $('.weights').oninput=e=>{
    if(!e.target.dataset.key) return;
    query.weights[e.target.dataset.key]=Number((+e.target.value).toPrecision(5));
    drawWeights();
    clearTimeout(timer);
    timer=setTimeout(()=>refresh().catch(report),120);
  };
}

function readForm(){
  const form=$('#request');
  if(!form.reportValidity()) return false;
  const {date,time,guests,budget}=Object.fromEntries(new FormData(form));
  Object.assign(query,{date,time,guests:+guests,budget:+budget});
  $('[type="submit"]',form).classList.remove('changed');
  $('#dirty').hidden=true;
  return true;
}

async function refresh(){
  clearTimeout(timer);
  if(page!=='search') return false;
  const requestId=++sequence;
  if(!readForm()){
    result=null;
    selected.clear();
    tray();
    $('#count').textContent='—';
    $('#results').removeAttribute('aria-busy');
    $('#results').innerHTML=errorState('Проверьте параметры','Заполните все поля заявки и нажмите «Подобрать».');
    return false;
  }
  $('#results').setAttribute('aria-busy','true');
  try{
    const data=await api('rank','POST',query);
    if(requestId!==sequence) return false;
    result=data;
    paintResults();
    return true;
  }catch(error){
    if(requestId!==sequence) return false;
    result=null;
    $('#count').textContent='—';
    $('#results').innerHTML=errorState('Проверьте параметры',error.message,btn('reset','Вернуть исходные веса'));
    selected.clear();
    tray();
    return false;
  }finally{
    if(requestId===sequence) $('#results').removeAttribute('aria-busy');
  }
}

function paintResults(){
  if(!result || page!=='search') return;
  const {items}=result;
  for (const id of selected) if(!items.some(i=>i.venue.id===id)) selected.delete(id);
  if(items.length<2) selected.clear();
  $('#count').textContent=items.length;
  for(const b of document.querySelectorAll('.toggle button')) b.setAttribute('aria-pressed',String(b.dataset.action===mode));
  const empty=errorState('Подходящих залов нет',query.dataset==='real'?
    'Проверьте доступность и условия аренды в каталоге. В подбор попадают только подтверждённые площадки.':
    'Попробуйте изменить время, число участников или бюджет.',btn('catalog','Открыть каталог'));
  $('#results').innerHTML=(items.length===1?'<p class="notice">Подходит один зал. Попарное сравнение не требуется.</p>':'')+
    (!items.length?empty:mode==='grid'?cards(items,selected):table(items,selected))+
    (mode==='list'&&items.length>1?matrices(items):'')+exclusions(result)+
    `<p class="muted foot">${query.dataset==='demo'?'Учебные залы и тарифы вымышлены. Фотографии иллюстративные.':'Доступность указана по данным каталога. Уточните её перед бронированием.'}</p>`;
  tray();
}

function tray(){
  const n=selected.size;
  $('#tray').innerHTML=n?`<span>Выбрано ${n} из 4</span><button class="btn primary" data-action="compare" ${n<2?'disabled':''}>Сравнить</button>${ib('clear','x','Очистить сравнение')}`:'';
}

async function catalogPage(id){
  main.innerHTML=`<div class="wrap">${heading('Каталог площадок','Залы Санкт-Петербурга, условия аренды и источники данных')}
    <div class="toolbar catalogbar">${datasetSelect(query.dataset)}
      <label class="find">${icon('search')}<input id="find" type="search" placeholder="Название, адрес или метро" aria-label="Поиск по каталогу"></label>
      ${admin()?btn('add','Добавить зал','primary','plus'):''}</div>
    <section id="catalog"></section></div>`;
  const {venues}=await api('venues');
  if(id!==sequence) return;
  boot.venues=venues;
  $('#find').oninput=fillCatalog;
  fillCatalog();
}
function fillCatalog(){
  const text=$('#find').value.trim().toLowerCase();
  const cards=boot.venues.filter(v=>v.demo===(query.dataset==='demo') &&
    [v.name,v.address,v.metro].join(' ').toLowerCase().includes(text));
  $('#catalog').innerHTML=cards.length?catalogCards(cards,admin()):errorState('Залы не найдены','Проверьте название или выберите другой каталог.');
}

async function historyPage(id){
  main.innerHTML=`<div class="wrap">${heading('История подборов','Откройте расчёт или сравните его с актуальными данными')}
    <section id="history"></section></div>`;
  if(!user){
    $('#history').innerHTML=errorState('Войдите в профиль','Сохраняйте результаты и сравнивайте версии рейтинга.',btn('account','Войти','primary'));
    return;
  }
  const {history}=await api('history');
  if(id!==sequence) return;
  $('#history').innerHTML=history.length?historyList(history):errorState('Здесь пока нет расчётов','Сохраните первый результат на странице подбора.',btn('search','Подобрать зал','primary'));
}

async function render(){
  const id=++sequence;
  clearTimeout(timer);
  close();
  selected.clear();
  tray();
  result=saved=fresh=null;
  page=Object.hasOwn(tabs,location.hash.slice(1))?location.hash.slice(1):'search';
  header();
  document.title='Простор — '+tabs[page];
  if(page==='catalog') return catalogPage(id);
  if(page==='history') return historyPage(id);
  searchPage();
  await refresh();
}

async function signIn(next=null){
  auth(boot.first_run,async account=>{
    user=account;
    boot.first_run=false;
    header();
    if(next) return next();
    Object.assign(query,preferences(user));
    await render();
  });
}

async function save(){
  if(!readForm()) return;
  if(!user) return signIn(save);
  clearTimeout(timer);
  const id=++sequence;
  const h=await api('history','POST',{query});
  if(id===sequence){
    result=h.result;
    paintResults();
    $('#results').removeAttribute('aria-busy');
  }
  toast('Расчёт сохранён в истории');
}

async function act(action,id,button){
  const venue=boot.venues.find(v=>v.id===id);
  switch(action){
    case 'close': return close();
    case 'search': case 'catalog': location.hash=action;return;
    case 'account':
      if(!user) return signIn();
      return profile(user,query,account=>{user=account;header();});
    case 'logout':
      await api('logout','POST',{});
      user=null;
      Object.assign(query,preferences(boot));
      return render();
    case 'reset':
      Object.assign(query,preferences(boot));
      $('.weights').innerHTML=weightsPanel();
      drawWeights();
      return refresh();
    case 'filters':
      button.closest('aside').classList.toggle('open');return;
    case 'method':return method();
    case 'seminar':return seminar((await api('seminar')).scenarios);
    case 'thresholds':return thresholds(query,values=>{query.thresholds=values;return refresh();});
    case 'grid':case 'list':mode=action;paintResults();return;
    case 'save':return save();
    case 'exact':return exactWeights(query,weights=>{
      query.weights=weights;
      $('.weights').innerHTML=weightsPanel();
      drawWeights();
      return refresh();
    });
    case 'select':
      if(selected.has(id)) selected.delete(id);
      else if(selected.size===4) return toast('За раз можно сравнить до четырёх залов');
      else selected.add(id);
      paintResults();return;
    case 'clear':selected.clear();paintResults();return;
    case 'compare':return compare(result.items.filter(i=>selected.has(i.venue.id)));
    case 'details':{
      const item=result.items.find(i=>i.venue.id===id);
      return details(item.venue,{item,result});
    }
    case 'excluded':{
      const skip=result.excluded.find(i=>i.venue.id===id);
      return details(skip.venue,{reasons:skip.reasons});
    }
    case 'venue':return details(venue,{admin:admin()});
    case 'add':case 'edit':
      return editVenue(venue||null,query.dataset,async v=>{query.dataset=v.demo?'demo':'real';await render();});
    case 'remove':return confirmDelete('Зал «'+venue.name+'»',async()=>{
      await api('venues/'+id,'DELETE',undefined,{'If-Match':'"'+venue.version+'"'});
      await render();
      toast('Зал удалён');
    });
    case 'forget':return confirmDelete('Сохранённый расчёт',async()=>{
      await api('history/'+id,'DELETE');
      await render();
      toast('Расчёт удалён');
    });
    case 'snapshot':
      saved=await api('history/'+id);
      fresh=null;
      return snapshot(saved);
    case 'versions':
      fresh=await api('rank','POST',saved.query);
      return snapshot(saved,fresh);
    case 'oldVenue':case 'newVenue':return historicVenue((action==='oldVenue'?saved.result:fresh),id);
    case 'backSnapshot':return snapshot(saved,fresh);
    case 'repeat':{
      const h=await api('history/'+id);
      query=structuredClone(h.query);
      close();
      location.hash='search';
      return;
    }
  }
}

document.addEventListener('click',async e=>{
  const button=e.target.closest('button[data-action]');
  if(!button || button.dataset.pending) return;
  button.dataset.pending='1';
  try{await act(button.dataset.action,+button.dataset.id,button);}
  catch(error){report(error);}
  finally{delete button.dataset.pending;}
});
document.addEventListener('change',e=>{
  if(e.target.id!=='dataset') return;
  query.dataset=e.target.value;
  selected.clear();
  tray();
  if(page==='search') refresh().catch(report);
  else fillCatalog();
});

async function init(){
  boot=await api('bootstrap');
  user=boot.user;
  const next=new Date(boot.today+'T12:00:00Z');
  next.setUTCDate(next.getUTCDate()+7);
  query={date:next.toISOString().slice(0,10),time:'14:00',guests:30,budget:20000,dataset:'demo',...preferences(user||boot)};
  window.addEventListener('hashchange',()=>{window.scrollTo(0,0);render().catch(report);});
  await render();
}
init().catch(err=>{main.innerHTML=errorState('Не удалось загрузить данные',err.message,'<a class="btn" href="/">Повторить</a>');});
