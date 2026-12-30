/* 全部任务: the home page's read-only task browser. Search, project, type and status filters (久未更新 among them) stay in the
   address bar; rows load in batches as the page scrolls and open the task. Unfinished tasks are the default view; a search covers every status. The page renders
   the initial rows (ember_ui/pages/home.py); when data-overview-api is present, additional batches and filtered queries load from that endpoint while keeping full-dataset search. Row links may be paths or #hashes. */
(()=>{
function mount(root){
  const params=new URLSearchParams(location.search),batch=50;
  const search=document.getElementById('taskOverviewSearch'),project=document.getElementById('taskOverviewProject'),workType=document.getElementById('taskOverviewType'),chips=document.getElementById('taskOverviewStatus'),clear=document.getElementById('taskOverviewClear'),count=document.getElementById('taskOverviewCount'),scroll=document.getElementById('taskOverviewScroll'),tbody=document.getElementById('taskOverviewRows'),sentinel=document.getElementById('taskOverviewSentinel'),more=document.getElementById('taskOverviewLoadMore'),empty=document.getElementById('taskOverviewEmpty');
  const table=scroll.querySelector('table'),apiUrl=root.dataset.overviewApi||'';
  let rows=[...tbody.querySelectorAll('[data-overview-search]')],completeRows=apiUrl?null:rows;
  let limit=batch,status=['open','all','long_term','completed','stale'].includes(params.get('status'))?params.get('status'):'open',matches=rows;
  let total=apiUrl?Number(root.dataset.overviewTotal||rows.length):rows.length,allTotal=apiUrl?Number(root.dataset.overviewAllTotal||total):rows.length;
  let loading=false,requestId=0,searchTimer=0,controller=null;
  search.value=params.get('q')||'';project.value=params.get('project')||'';workType.value=params.get('type')||'';
  function activeView(query){return query&&status==='open'?'all':status;}
  function syncUrl(){
    const next=new URLSearchParams(location.search);
    search.value.trim()?next.set('q',search.value.trim()):next.delete('q');
    project.value?next.set('project',project.value):next.delete('project');
    workType.value?next.set('type',workType.value):next.delete('type');
    status==='open'?next.delete('status'):next.set('status',status);
    history.replaceState(null,'',location.pathname+(next.size?'?'+next:'')+location.hash);
  }
  function syncChrome(shown,totalCount){
    const query=search.value.trim().toLowerCase(),view=activeView(query);
    count.textContent=`显示 ${shown} / ${totalCount} 条`;
    sentinel.hidden=shown>=totalCount;
    empty.hidden=totalCount>0;
    table.hidden=totalCount===0;
    chips.querySelectorAll('.chip').forEach(chip=>{const active=chip.dataset.overviewStatusChoice===view;chip.classList.toggle('active',active);chip.setAttribute('aria-pressed',String(active));});
    clear.classList.toggle('dimmed',!(query||project.value||workType.value||status!=='open'));
    syncUrl();
  }
  function renderLocal(reset=false){
    const source=completeRows||rows;
    if(reset){limit=batch;scroll.scrollTop=0;}
    const query=search.value.trim().toLowerCase(),projectValue=project.value,typeValue=workType.value,view=activeView(query);
    matches=source.filter(row=>query.split(/\s+/).every(word=>row.dataset.overviewSearch.includes(word))&&(!projectValue||row.dataset.overviewProject===projectValue)&&(!typeValue||row.dataset.overviewType===typeValue)&&(view==='all'||(view==='open'?row.dataset.overviewStatus!=='completed':view==='stale'?row.dataset.overviewStale==='1':view==='long_term'?row.dataset.overviewLongTerm==='1':row.dataset.overviewStatus===view)));
    if(source!==rows){tbody.replaceChildren(...source);rows=source;}
    rows.forEach(row=>row.classList.add('hidden'));
    matches.slice(0,limit).forEach(row=>row.classList.remove('hidden'));
    syncChrome(Math.min(limit,matches.length),matches.length);
  }
  async function fetchRemote({append=false}={}){
    if(append&&loading)return;
    const query=search.value.trim(),projectValue=project.value,typeValue=workType.value;
    const offset=append?rows.length:0;
    const serial=++requestId;
    if(!append){controller?.abort();controller=new AbortController();}
    const signal=controller?.signal;
    loading=true;more.disabled=true;more.textContent='正在加载…';
    if(!append){scroll.scrollTop=0;syncChrome(rows.length,total);}
    const url=new URL(apiUrl,location.origin);
    if(query)url.searchParams.set('q',query);
    if(projectValue)url.searchParams.set('project',projectValue);
    if(typeValue)url.searchParams.set('type',typeValue);
    url.searchParams.set('status',status);
    url.searchParams.set('offset',String(offset));
    url.searchParams.set('limit',String(batch));
    try{
      const response=await fetch(url,{headers:{Accept:'application/json'},signal});
      if(!response.ok)throw new Error('overview');
      const data=await response.json();
      if(serial!==requestId)return;
      if(append)tbody.insertAdjacentHTML('beforeend',data.rows_html||'');
      else tbody.innerHTML=data.rows_html||'';
      rows=[...tbody.querySelectorAll('[data-overview-search]')];
      total=Number(data.total||0);
      allTotal=Number(data.all_total||total);
      if(allTotal>0&&rows.length>=allTotal)completeRows=[...rows];
      syncChrome(rows.length,total);
    }catch(error){
      if(error?.name==='AbortError'||serial!==requestId)return;
      count.textContent='任务列表暂时无法加载，请重试';
      sentinel.hidden=false;
    }finally{
      if(serial===requestId){loading=false;more.disabled=false;more.textContent='显示更多任务';}
    }
  }
  function render(reset=false,{immediate=false}={}){
    if(completeRows){renderLocal(reset);return;}
    clearTimeout(searchTimer);
    if(immediate){fetchRemote({append:false});return;}
    searchTimer=setTimeout(()=>fetchRemote({append:false}),120);
  }
  function reset(){search.value='';project.value='';workType.value='';status='open';render(true,{immediate:true});}
  function loadMore(){
    if(completeRows){if(limit<matches.length){limit+=batch;renderLocal();}}
    else if(!loading&&rows.length<total){fetchRemote({append:true});}
  }
  search.addEventListener('input',()=>render(true,{immediate:Boolean(completeRows)}));
  [project,workType].forEach(control=>control.addEventListener('change',()=>render(true,{immediate:true})));
  chips.addEventListener('click',event=>{const choice=event.target.closest('[data-overview-status-choice]');if(choice){status=choice.dataset.overviewStatusChoice;render(true,{immediate:true});}});
  clear.addEventListener('click',reset);root.querySelector('[data-overview-reset]')?.addEventListener('click',()=>{reset();search.focus();});
  more.addEventListener('click',loadMore);
  let observer=null;
  if('IntersectionObserver' in window){observer=new IntersectionObserver(entries=>{if(entries.some(entry=>entry.isIntersecting))loadMore();},{rootMargin:'120px'});observer.observe(sentinel);}
  function openRow(row){if(row.dataset.href.startsWith('#')){location.hash=row.dataset.href;return}const next=new URL(row.dataset.href,location.origin);next.searchParams.set('return_to',location.pathname+location.search+location.hash);location.href=next.pathname+next.search;}
  scroll.addEventListener('click',event=>{const row=event.target.closest('tr[data-href]');if(row&&!event.target.closest('a,button'))openRow(row);});
  scroll.addEventListener('keydown',event=>{const row=event.target.closest('tr[data-href]');if(row&&event.target===row&&(event.key==='Enter'||event.key===' ')){event.preventDefault();openRow(row);}});
  if(completeRows){
    renderLocal(true);
  }else{
    if(allTotal>0&&rows.length>=allTotal){completeRows=[...rows];renderLocal(true);}
    else{
      const matchesServer=(search.value.trim()===(root.dataset.overviewQuery||''))&&(project.value===(root.dataset.overviewProjectInitial||''))&&(workType.value===(root.dataset.overviewTypeInitial||''))&&(status===(root.dataset.overviewStatusInitial||'open'));
      if(matchesServer)syncChrome(rows.length,total);
      else fetchRemote({append:false});
    }
  }
  return {destroy(){observer?.disconnect();controller?.abort();clearTimeout(searchTimer);}};
}
window.EmberTaskOverview={mount};
const root=document.getElementById('homeAllTasks');if(root)mount(root);
})();
