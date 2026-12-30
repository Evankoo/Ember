/* 新建项目 dialog (markup: ember_ui/pages/shell.py): any [data-new-project] button opens it. Dropped, pasted
   or picked files are staged like the home page's; copying makes the prompt. No project or card is written.
   An edition may set window.EmberNewProject.stage(file) and .prompt(form) to work from its own data. */
(()=>{
const dialog=document.getElementById('newProjectDialog');if(!dialog)return;
const form=document.getElementById('newProjectForm'),text=form.elements.request_text,list=document.getElementById('newProjectFiles'),drop=document.getElementById('newProjectDrop'),pick=document.getElementById('newProjectPick'),copy=form.querySelector('[type=submit]');
const toast=(message,type='info')=>window.EmberUI?.toast(message,type,4000);
let uploading=0,copying=false;
const sync=()=>{copy.disabled=copying||uploading>0};
const hooks=window.EmberNewProject={};
const send=async(url,body)=>{const response=await fetch(url,{method:'POST',headers:{Accept:'application/json'},body}),data=await response.json();if(!response.ok||data.error)throw new Error(data.csrf_token?'页面放久了，刷新一下再试':data.error||'没成功，请再试一次');return data};
function chip(name,note){const node=document.createElement('span'),title=document.createElement('b'),detail=document.createElement('small'),remove=document.createElement('button');node.className='new-project-file';title.textContent=name;detail.textContent=note;remove.type='button';remove.textContent='×';remove.setAttribute('aria-label',`移除 ${name}`);remove.addEventListener('click',()=>node.remove());node.append(title,detail,remove);list.append(node);return{node,detail,fail(message){node.classList.add('error');detail.textContent=message}}}
async function add(file){const item=chip(file.name,'正在放入…');uploading+=1;sync();try{const body=new FormData();body.append('csrf',form.elements.csrf.value);body.append('file',file,file.name);const saved=await(hooks.stage?hooks.stage(file):send('/api/router/stage-file',body)),field=document.createElement('input');field.type='hidden';field.name='staged_file_id';field.value=saved.staging_id;item.node.append(field);item.detail.textContent=''}catch(error){item.fail(error.message)}finally{uploading-=1;sync()}}
document.addEventListener('click',event=>{if(event.target.closest?.('[data-new-project]')){dialog.showModal();text.focus()}else if(event.target.closest?.('[data-new-project-pick]'))pick.click();else if(event.target===dialog||event.target.closest?.('[data-new-project-close]'))dialog.close()});
drop.addEventListener('dragover',event=>{event.preventDefault();drop.classList.add('dragover')});
drop.addEventListener('dragleave',event=>{if(!drop.contains(event.relatedTarget))drop.classList.remove('dragover')});
dialog.addEventListener('dragover',event=>event.preventDefault());
dialog.addEventListener('drop',event=>{if(!event.dataTransfer.files.length){drop.classList.remove('dragover');return}event.preventDefault();drop.classList.remove('dragover');[...event.dataTransfer.items].filter(item=>item.kind==='file').forEach(item=>{const file=item.getAsFile();if(item.webkitGetAsEntry?.()?.isDirectory)chip(file?.name||'文件夹','').fail('文件夹放不进来，把路径写在上面');else if(file)add(file)})});
dialog.addEventListener('paste',event=>{const files=[...event.clipboardData.files];if(files.length){event.preventDefault();files.forEach(add)}});
pick.addEventListener('change',()=>{[...pick.files].forEach(add);pick.value='';text.focus()});
form.addEventListener('submit',async event=>{event.preventDefault();if(copying||uploading)return;copying=true;sync();try{const prompt=hooks.prompt?await hooks.prompt(form):(await send('/api/new-project/prompt',new URLSearchParams(new FormData(form)))).prompt,copied=await window.EmberUI?.copyPrompt(prompt);if(copied){form.reset();list.replaceChildren();dialog.close()}toast(copied?'提示词已复制，粘贴到你想用的 AI 工具里':'没复制成功，请再点一次',copied?'info':'error')}catch(error){toast(error.message,'error')}finally{copying=false;sync()}});
})();
