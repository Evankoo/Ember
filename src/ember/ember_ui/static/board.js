/* 首页 and project pages (markup from ember_ui/pages/board.py): tabs, folding rows, the side panel's
   card view, prompt copying, the project filter and the home search. Copying uses the same prompt the
   copy dialog shows; nothing is opened and nothing is written. mount(root,options) wires one page; an
   edition may supply prompt(fields) and search(query), and address:false when the address bar is its own. */
(()=>{
async function askPrompt(fields,root){const body=new URLSearchParams([['csrf',root.dataset.csrf],...fields]),response=await fetch('/api/execution/preview-prompt',{method:'POST',headers:{Accept:'application/json'},body}),data=await response.json();if(!response.ok||data.error)throw new Error(data.csrf_token?'页面放久了，刷新一下再复制':data.error||'提示词生成失败');return data.prompt}
async function askSearch(query){const response=await fetch('/api/board/search?q='+encodeURIComponent(query),{headers:{Accept:'application/json'}}),data=await response.json();if(!response.ok)throw new Error();return data.html}
function mount(root,custom={}){
const options={prompt:askPrompt,search:askSearch,address:true,...custom},abort=new AbortController(),signal=abort.signal;
const $=selector=>root.querySelector(selector),$$=(selector,from=root)=>[...from.querySelectorAll(selector)];
const cards=JSON.parse(document.getElementById('boardCards')?.textContent||'{}'),info=$('[data-board-info]'),peek=$('[data-board-peek]');
const esc=value=>String(value??'').replace(/[&<>"]/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[char]));
const toast=(text,type='info')=>window.EmberUI?.toast(text,type,4000);

/* tabs, kept in the address bar */
function files(kind){$$('[data-board-files]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.boardFiles===kind)));window.EmberProjectMaterialSwitch?.(kind)}
function go(view,kind){if(!$(`[data-board-view="${view}"]`))return;$$('[data-board-view]').forEach(item=>item.hidden=item.dataset.boardView!==view);$$('[data-board-tab]').forEach(tab=>{const on=tab.dataset.boardTab===view;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1});if(root.dataset.board!=='project'){if(options.address)history.replaceState(null,'',location.pathname+location.search+(view==='all'?'#homeAllTasks':''));return}if(view==='files'){$('.project-material-pane').hidden=false;files(kind||$('[data-board-files][aria-pressed=true]')?.dataset.boardFiles||'delivery')}if(!options.address)return;const next=new URLSearchParams(location.search);view==='matters'?next.delete('view'):next.set('view',view==='files'?$('[data-board-files][aria-pressed=true]').dataset.boardFiles:view);history.replaceState(null,'',location.pathname+(next.size?'?'+next:'')+location.hash)}
$('.bd-tabs').addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key))return;const tabs=$$('[data-board-tab]'),index=tabs.indexOf(document.activeElement);if(index<0)return;event.preventDefault();const next=tabs[(index+(event.key==='ArrowRight'?1:tabs.length-1))%tabs.length];go(next.dataset.boardTab);next.focus()});

/* copying: a prompt the browser refused to copy stays ready, so the second press copies at once */
let ready=null;
async function copyPrompt(button){const key=button.dataset.boardCopy;button.disabled=true;try{if(ready?.key!==key)ready={key,text:await options.prompt(JSON.parse(key),root)};const copied=await window.EmberUI?.copyPrompt(ready.text);toast(copied?'提示词已复制，粘贴到你想用的 AI 工具里':'没复制成功，请再点一次',copied?'info':'error');if(copied)ready=null}catch(error){toast(error.message||'提示词生成失败','error')}finally{button.disabled=false}}

/* the side panel */
let opener=null;
function closePeek(){if(!peek||peek.hidden)return;peek.hidden=true;info.hidden=false;$$('.selected').forEach(row=>row.classList.remove('selected'));opener?.focus();opener=null}
function openPeek(id,row){const card=cards[id];if(!card||!peek)return;if($('[data-board-view="now"]')?.hidden)go('now');opener=row||null;$$('.bd-card').forEach(item=>item.classList.toggle('selected',item.dataset.boardCard===id));const state={wait:'等你定',doing:'进行中',done:'已完成'}[card.state],fields=JSON.stringify([['action_path','/actions/continue-task'],['task_id',card.id]]);
peek.innerHTML=`<button class="bd-more" type="button" data-board-close>返回</button><h2>${esc(card.title)}</h2><p class="bd-soft">${state}，${esc(card.updated)} 更新${card.long_term?'，长期任务':''}</p>${card.asks?.length?`<h2>要你定的</h2><div class="bd-asks">${card.asks.map(esc).join('<br>')}</div>`:''}${card.result?`<h2>做到哪了</h2><p>${esc(card.result)}</p>`:''}<h2>属于</h2><p>${esc([card.project,card.matter].filter(Boolean).join('，'))}</p><h2>任务卡</h2><p class="bd-path">${esc(card.path)}</p><div class="bd-peek-actions"><button class="button primary" type="button" data-board-copy="${esc(fields)}">复制提示词</button><form method="post" action="/actions/continue-task" data-execution-confirm data-execution-label="复制提示词"><input type="hidden" name="csrf" value="${esc(root.dataset.csrf)}"><input type="hidden" name="task_id" value="${esc(card.id)}"><button class="button ghost" type="submit" data-execution-confirm-trigger>先看一眼</button></form><a class="button ghost" href="${esc(card.href)}">打开任务详情</a></div>`;
info.hidden=true;peek.hidden=false;peek.scrollTop=0;peek.focus({preventScroll:true});if(matchMedia('(max-width:1180px)').matches)document.getElementById('boardPanel').scrollIntoView({behavior:'smooth'})}

/* the project page's filter: a match opens the bars that hold it, clearing puts them back */
const filterInput=document.getElementById('boardFilterInput'),bars=$$('.bd-main details').map(item=>[item,item.open]);let kind='all',filtering=false;
function filter(){const query=filterInput.value.trim().toLowerCase(),active=kind!=='all'||query;let shown=0;$$('.bd-main .bd-row').forEach(row=>{const name=row.closest('.bd-group')?.querySelector('summary b')?.textContent.toLowerCase()||'',text=(row.textContent+' '+(cards[row.dataset.boardCard]?.result||'')).toLowerCase();row.hidden=!((kind==='all'||row.dataset.kind===kind)&&(!query||text.includes(query)||name.includes(query)));if(!row.hidden)shown+=1});if(active&&!filtering)bars.forEach(entry=>entry[1]=entry[0].open);if(active||filtering)bars.forEach(([bar,open])=>{const named=kind==='all'&&query&&bar.matches('.bd-group')&&bar.querySelector('summary b').textContent.toLowerCase().includes(query),any=named||$$('.bd-row',bar).some(row=>!row.hidden);if(named)shown+=1;bar.hidden=Boolean(active)&&!any;bar.open=active?any:open});filtering=Boolean(active);$$('.bd-duty').forEach(title=>{let next=title.nextElementSibling,any=false;while(next&&!next.classList.contains('bd-duty')){if(next.classList.contains('bd-group')&&!next.hidden)any=true;next=next.nextElementSibling}title.hidden=!any});document.getElementById('boardNoMatch').hidden=!active||shown>0}
filterInput?.addEventListener('input',filter);

root.addEventListener('click',event=>{const target=event.target.closest('button,a');if(!target)return;if(target.dataset.boardCopy){event.preventDefault();copyPrompt(target)}else if(target.dataset.boardTab)go(target.dataset.boardTab);else if(target.dataset.boardGo)go(target.dataset.boardGo);else if(target.dataset.boardCard)openPeek(target.dataset.boardCard,target);else if('boardClose' in target.dataset)closePeek();else if(target.dataset.boardFiles)go('files',target.dataset.boardFiles);else if(target.dataset.boardFilter){kind=target.dataset.boardFilter;$$('[data-board-filter]').forEach(button=>button.setAttribute('aria-pressed',String(button===target)));filter()}});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!document.querySelector('dialog[open]')&&!root.querySelector('.bd-results:not([hidden])'))closePeek()},{signal});

/* the home search: 事项, 近期待办, every task card and 项目 in one list */
const searchInput=document.getElementById('boardSearchInput'),results=document.getElementById('boardSearchResults');
if(searchInput){let timer,serial=0,index=-1,composing=false;const show=open=>{results.hidden=!open;searchInput.setAttribute('aria-expanded',String(open))},rows=()=>$$('a',results),mark=next=>{const list=rows();if(!list.length)return;index=(next+list.length)%list.length;list.forEach((row,at)=>row.classList.toggle('active',at===index));list[index].scrollIntoView({block:'nearest'})};
async function run(){const query=searchInput.value.trim(),turn=++serial;index=-1;if(!query){show(false);return}try{const markup=await options.search(query);if(turn!==serial)return;results.innerHTML=markup;results.scrollTop=0;show(true)}catch(error){if(turn!==serial)return;results.innerHTML='<p class="bd-empty">搜索暂时用不了，请稍后再试。</p>';show(true)}}
const later=()=>{clearTimeout(timer);timer=setTimeout(run,180)};
searchInput.addEventListener('compositionstart',()=>composing=true);searchInput.addEventListener('compositionend',()=>{composing=false;later()});searchInput.addEventListener('input',()=>{if(!composing)later()});searchInput.addEventListener('focus',()=>{if(results.innerHTML&&searchInput.value.trim())show(true)});
searchInput.addEventListener('keydown',event=>{if(composing||event.isComposing)return;if(event.key==='ArrowDown'){event.preventDefault();mark(index+1)}else if(event.key==='ArrowUp'){event.preventDefault();mark(index<0?-1:index-1)}else if(event.key==='Enter'){event.preventDefault();if(index>=0)rows()[index]?.click();else{clearTimeout(timer);run()}}else if(event.key==='Escape'&&!results.hidden){event.preventDefault();event.stopPropagation();show(false)}});
document.addEventListener('pointerdown',event=>{if(!document.getElementById('boardSearch').contains(event.target))show(false)},{signal})}

/* arriving by link */
function arrive(){if(root.dataset.board==='home'){if(location.hash==='#homeAllTasks')go('all');return}const view=new URLSearchParams(location.search).get('view');if(view==='delivery'||view==='input')go('files',view);const bar=location.hash.startsWith('#matter-')&&document.getElementById(decodeURIComponent(location.hash.slice(1)));if(bar){bar.open=true;bar.scrollIntoView({block:'start'})}}
if(options.address){window.addEventListener('hashchange',arrive,{signal});window.addEventListener('load',arrive,{signal})}
return {go,destroy(){abort.abort()}};
}
window.EmberBoard={mount};
const own=document.querySelector('.bd[data-board]');if(own)mount(own);
})();
