// 只保存分頁記憶體中的對話，不把文件、提問寫入瀏覽器儲存空間。
(()=>{
const panel=$("assistant"), box=$("question"), log=$("transcript"), docs=$("sourceDoc");
let lastRead, threads=[], active, controller, ready=false, checking=false;
const node=(tag,text="",cls="")=>{
  const el=document.createElement(tag);
  el.textContent=text; el.className=cls;
  return el;
};
function action(title,fn){
  const b=node("button",title);
  b.type="button"; b.onclick=fn;
  return b;
}
// 僅建立允許的排版元素，模型產生的 HTML 與網址一律當文字。
function inline(parent,line){
  for(const piece of line.split(/(\*\*[^*]+\*\*)/)){
    if(piece.startsWith("**")&&piece.endsWith("**")&&piece.length>4)
      parent.append(node("strong",piece.slice(2,-2)));
    else parent.append(piece);
  }
}
function format(parent,text){
  parent.replaceChildren();
  const lines=text.split("\n");
  const cells=s=>s.trim().replace(/^\||\|$/g,"").split("|").map(x=>x.trim());
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if(line.includes("|")&&lines[i+1]?.includes("|")&&cells(lines[i+1]).every(x=>/^:?-{3,}:?$/.test(x))){
      const table=node("table");
      const row=(s,tag)=>{
        const tr=table.insertRow();
        for(const value of cells(s)){
          const cell=node(tag);inline(cell,value);tr.append(cell);
        }
      };
      row(line,"th");i++;
      while(lines[i+1]?.includes("|"))row(lines[++i],"td");
      parent.append(table);
    }else if(/^#{1,6} /.test(line)){
      const heading=node("h3");inline(heading,line.replace(/^#+ /,""));parent.append(heading);
    }else{
      inline(parent,line.replace(/^[-*] /,"• "));
      if(i<lines.length-1)parent.append("\n");
    }
  }
}
function controls(){
  const busy=!!controller;
  $("sendChat").hidden=busy;$("stopChat").hidden=!busy;
  $("sendChat").disabled=!ready||!active||!box.value.trim();
  for(const id of ["sourceDoc","threads","newChat"])$(id).disabled=busy||!active;
  $("checkModel").disabled=checking||busy;
  box.disabled=busy;
}
async function check(){
  if(checking||controller)return;
  checking=true;ready=false;controls();
  $("modelState").textContent="正在確認本機模型…";
  try{
    const [a,b]=await Promise.all(["/api/docs","/api/model"].map(path=>fetch(path,{signal:AbortSignal.timeout(9000)})));
    if(!a.ok||!b.ok)throw Error();
    const data=await a.json(), model=await b.json();
    const current=active?.doc||(location.hash==="#docs"?selected:"auto");
    docs.replaceChildren(new Option("營運數據 · 唯讀報表","reports"),new Option("自動搜尋全部 "+data.docs.length+" 份 SOP","auto"));
    for(const text of data.docs){
      const [id,title]=text.split("\n")[0].slice(2).split("｜");
      const opt=new Option(title+" · "+id,id);
      opt.dataset.version=text.split("\n")[2].split("｜")[0];docs.add(opt);
    }
    docs.value=current;
    if(!docs.value)docs.selectedIndex=0;
    if(!docs.value)throw Error();
    if(!active||active.doc!==docs.value)create();
    ready=model.ready;
    $("modelState").textContent=ready?"本機已連線 · "+model.name:"模型離線，請執行 Start-AI.cmd";
  }catch{$("modelState").textContent="無法連線，請檢查本機服務"}
  finally{checking=false;controls()}
}
function create(){
  if(!docs.value||controller)return;
  const t={doc:docs.value,turns:[],draft:"",version:docs.selectedOptions[0].dataset.version};
  threads.unshift(t);switchTo(t);
}
function titles(){
  $("threads").replaceChildren(...threads.map((t,i)=>new Option((t.turns[0]?.q||"新對話")+" · "+(t.doc==="auto"?"自動搜尋":t.doc==="reports"?"營運數據":t.doc),i)));
  $("threads").value=threads.indexOf(active);
}
function switchTo(t){
  if(active)active.draft=box.value;
  active=t;docs.value=t.doc;box.value=t.draft;
  $("notice").textContent="";titles();render();controls();
}
async function jump(id,section){
  panel.close();lastRead=id;selected=id;docTerm="";
  history.replaceState(null,"","#docs");
  await show();
  if(!$("doc")||selected!==id)return;
  const target=[...$("doc").querySelectorAll("h3")].find(h=>h.textContent.startsWith(section+" "))||$("doc");
  target.tabIndex=-1;target.focus();target.scrollIntoView({block:"center"});
}
const exportQuestion="幫我找出所有低於安全庫存的商品，並製作 Excel 補貨清單。";
function previewCard(task){
  const wrap=node("section","","exportCard");
  wrap.append(node("h3",task.rows.length+" 項商品 · 缺口 "+task.gap+" 件"),
    node("small","快照 "+task.date+"　任務 "+task.token.slice(0,8)),
    node("p","範圍為全部低於安全量的商品。請核對在途量，下載不會建立採購單。"));
  const area=node("div","","exportRows");
  area.tabIndex=0;area.setAttribute("aria-label","補貨清單預覽，可捲動核對所有品項");
  const grid=node("table");
  const head=grid.createTHead().insertRow();
  for(const title of ["商品與供應商","現有","安全量","缺口"]){
    const th=node("th",title);th.scope="col";head.append(th);
  }
  const body=grid.createTBody();
  for(const [id,name,supplier,qty,safe,gap] of task.rows){
    const row=body.insertRow();
    row.insertCell().append(node("span",name),node("small",supplier+" · ID "+id));
    for(const n of [qty,safe,gap])row.insertCell().textContent=n;
  }
  area.append(grid);wrap.append(area);
  if(!task.rows.length)wrap.append(node("p","無缺貨，下載檔只包含欄名。"));
  const msg=node("small");msg.setAttribute("role","status");
  const confirm=action("",async()=>{
    if(task.busy||task.expired)return;
    task.busy=true;sync();
    try{
      const res=await fetch("/api/replenishment/confirm",{method:"POST",
        headers:{"Content-Type":"application/json"},signal:AbortSignal.timeout(15000),
        body:JSON.stringify({token:task.token,confirmed:true})});
      if(res.status===409){task.expired=true;return}
      if(!res.ok||!res.headers.get("Content-Type")?.includes("spreadsheetml"))throw Error();
      const file=await res.blob();
      const a=node("a");a.href=URL.createObjectURL(file);
      a.download="補貨清單-"+task.date+"-"+task.token.slice(0,8)+".xlsx";
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
      task.saved=true;task.failed=false;
    }catch{task.failed=true}
    finally{task.busy=false;sync();if(active.turns.some(t=>t.preview===task)&&!wrap.isConnected)render()}
  });
  const refresh=action("重新預覽",()=>{
    if(controller)return;
    box.value=exportQuestion;controls();$("composer").requestSubmit();
  });
  function sync(){
    confirm.disabled=!!(task.busy||task.expired);
    confirm.textContent=task.busy?"正在準備檔案…":task.saved?"再次下載原檔":"確認並下載 Excel";
    msg.textContent=task.expired?"快照變動或任務已失效，請重新預覽。":task.failed?"無法取得檔案，請重試。":
      task.saved?"已產生檔案，請查看瀏覽器下載。":"請在 10 分鐘內確認。";
    refresh.disabled=!!task.busy;
  }
  sync();wrap.append(msg,confirm,refresh);
  return wrap;
}
async function taskHistory(){
  const area=$("taskEvents");
  area.textContent="正在讀取…";
  try{
    const res=await fetch("/api/replenishment/history",{signal:AbortSignal.timeout(6000)});
    if(!res.ok)throw Error();
    const {events}=await res.json();
    area.replaceChildren();
    if(!events.length)area.textContent="本次服務尚無補貨任務。";
    for(const event of events){
      const row=node("div");
      row.append(node("strong",event.state+" · "+event.count+" 項 / "+event.gap+" 件"),
        node("small",event.time.replace("T"," ")+" · "+event.id));
      area.append(row);
    }
  }catch{area.textContent="無法讀取，請收合後再試。"}
}
$("taskLog").ontoggle=()=>{if($("taskLog").open)taskHistory()};
function render(){
  $("taskLog").hidden=active.doc!=="reports";
  $("taskLog").open=false;
  log.replaceChildren();
  box.setAttribute("aria-label",active.doc==="reports"?"詢問營運數據":"詢問文件內容");
  box.placeholder=active.doc==="reports"?"詢問人數、銷售額、同期營收或庫存…":"輸入你的問題…";
  if(!active.turns.length){
    if(active.doc==="reports"){
      log.append(node("h3","想查哪一項營運數據？"),node("p","每次查一項報表。只讀取彙總或商品資料，無法修改庫存。"));
      for(const q of [exportQuestion,"目前公司各部門有多少人？","哪五項商品的銷售額最高？","今年和去年同期的營業額差多少？","目前有哪些商品低於安全庫存？"])
        log.append(action(q,()=>{box.value=q;controls();box.focus()}));
      return;
    }
    if(active.doc==="auto"){
      log.append(node("h3","想查哪一項公司流程？"),node("p","每次提問會搜尋所有可讀文件，列出相關原文。請說明完整問題，首次建立索引需要一些時間。"));
      for(const q of ["新進員工如何申請電腦？有庫存時多久可領取？","庫存低於安全量時如何計算補貨缺口？","公司購買筆電補助金額是多少？"])
        log.append(action(q,()=>{box.value=q;controls();box.focus()}));
      return;
    }
    log.append(node("h3","想查這份文件的哪一段？"),node("p","回答只依據上方文件。切換文件會建立新對話。"));
    const qs=active.doc==="IT-SOP-001"?["如何申請電腦？有庫存時多久能領取？","購買電腦的補助金額是多少？"]:["請用表格整理作業流程與分工。","有哪些例外情況？"];
    for(const q of qs)log.append(action(q,()=>{box.value=q;controls();box.focus()}));
  }
  for(const t of active.turns){
    const result=node("div","","answer");
    log.append(node("p",t.q,"asked"),node("small",t.done?(active.doc==="reports"?"營運查詢 · ":active.doc==="auto"?"檢索結果 · ":"助理摘要 · ")+t.seconds+" 秒":t.state||"正在查閱文件…"),result);
    if(t.done){
      if(active.doc==="auto"){
        result.textContent=t.text.trim();
        if(t.sources.length){
          const links=node("div","","source");
          links.append(node("small","核對原文"));
          t.sources.forEach((ref,i)=>links.append(action(
            (i+1)+". "+ref.title+" · "+ref.doc+" · "+ref.version+" · 第 "+ref.section+" 段",
            ()=>jump(ref.doc,String(ref.section)))));
          log.append(links);
        }
        continue;
      }
      if(t.preview){result.append(previewCard(t.preview));continue}
      format(result,t.text);
      if(active.doc==="reports")continue;
      const id=active.doc;
      const refs=new Set([...t.text.matchAll(/第\s*([1-5])\s*[段節]/g)].map(m=>m[1]));
      const links=node("div","","source");
      links.append(node("small","核對原文　"+id+" · "+active.version));
      if(refs.size){
        for(const ref of refs)links.append(action("第 "+ref+" 段",()=>jump(id,ref)));
      }else links.append(action("查看全文",()=>jump(id)));
      log.append(links);
    }else result.textContent=t.text;
  }
  const last=[...log.querySelectorAll(".asked")].at(-1);
  // 清空後先重新計算捲動區高度，避免沿用上一份報表的偏移量。
  log.scrollTop=0;
  if(last)log.scrollTop=last.getBoundingClientRect().top-log.getBoundingClientRect().top-12;
}
$("composer").onsubmit=async e=>{
  e.preventDefault();
  const q=box.value.trim();
  if(!ready||!active||controller||!q)return;
  const prev=active.turns.filter(t=>t.done).at(-1);
  const previous=prev&&active.doc!=="auto"&&active.doc!=="reports"?(prev.q+"\n"+prev.text).slice(0,700):"";
  const turn={q,text:"",sources:[]};
  active.turns.push(turn);box.value="";titles();
  controller=new AbortController();controls();render();
  const answer=log.lastElementChild;
  $("notice").textContent=active.doc==="reports"?"正在核對查詢範圍…":active.doc==="auto"?"正在搜尋文件與核對段落…":"正在生成…";$("stopChat").focus();
  try{
    const res=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({doc:active.doc,question:q,previous}),signal:controller.signal});
    if(!res.ok)throw Error(res.status===429?"模型忙碌，請稍後重試。":"無法送出，請確認文件與服務。");
    const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
    let pending="";
    while(true){
      const {value,done}=await reader.read();
      if(done)break;
      const lines=(pending+value).split("\n");pending=lines.pop();
      for(const line of lines){
        if(!line)continue;
        const part=JSON.parse(line);
        if(part.error)throw Error(part.error);
        if(part.preview)turn.preview=part.preview;
        if(part.source)turn.sources.push(part.source);
        if(part.text){
          const follow=log.scrollHeight-log.scrollTop-log.clientHeight<64;
          turn.text+=part.text;answer.append(part.text);
          if(follow)log.scrollTop=log.scrollHeight;
        }
        if(part.done&&turn.text.trim()){turn.done=true;turn.seconds=part.seconds}
      }
    }
    if(!turn.done)throw Error("回答中斷，請重試。");
    $("notice").textContent=turn.preview?"請先核對預覽，再確認下載。":active.doc==="reports"?"可輸入下一個獨立問題。":active.doc==="auto"&&!turn.sources.length?"未找到可引用的段落。":"已完成，請核對原文。";
  }catch(err){
    turn.state=controller.signal.aborted?"已停止生成":"回答未完成";
    $("notice").textContent=controller.signal.aborted?"已停止，可編輯後重送。":err instanceof TypeError?"連線中斷，請重新連線。":err.message;
    box.value=q;
    if(!controller.signal.aborted)setTimeout(check,0);
  }finally{
    controller=null;render();controls();if(panel.open)box.focus();
  }
};

$("stopChat").onclick=()=>controller?.abort();
box.oninput=controls;
box.onkeydown=e=>{
  if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){
    e.preventDefault();$("composer").requestSubmit();
  }
};
$("openChat").onclick=()=>{
  panel.showModal();$("openChat").setAttribute("aria-expanded","true");
  if(!controller&&location.hash==="#docs"&&active&&active.doc!==selected&&lastRead!==selected){
    docs.value=selected;create();
  }
  lastRead=location.hash==="#docs"?selected:null;check();
};
$("closeChat").onclick=()=>panel.close();
panel.onclose=()=>{$("openChat").setAttribute("aria-expanded","false");$("openChat").focus()};
$("checkModel").onclick=check;
$("newChat").onclick=create;
docs.onchange=create;
$("threads").onchange=()=>switchTo(threads[Number($("threads").value)]);
})();
