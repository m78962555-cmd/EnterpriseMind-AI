const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString("zh-TW", {maximumFractionDigits: 0});
const sum = (rows, col) => rows.reduce((a,r) => a+r[col], 0);
const pages = {dashboard:"營運總覽", stock:"補貨作業", docs:"文件查閱"};
document.querySelector(".skip").onclick = event => {
  event.preventDefault();
  $("view").focus();
};
let stockTerm="", docTerm="", selected="IT-SOP-001", desc=true, request=0;

// 只插入已轉義的資料文字，避免文件或商品名稱被當成 HTML。
function esc(value) {
  const el=document.createElement("span");
  el.textContent=String(value);
  return el.innerHTML;
}
function dates([a,b]) {
  return !a ? "尚無資料" : (a===b ? a : a+" – "+b);
}
function table(labels,rows) {
  return `<div class="scroll" tabindex="0"><table><thead><tr>
    ${labels.map(x=>`<th scope="col">${x}</th>`).join("")}
    </tr></thead><tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${x}</td>`).join("")}</tr>`).join("")}
    </tbody></table></div>`;
}
function stockTable(rows) {
  return table(["商品與編號","現有量","安全量","缺口（件）","快照日期"],
    rows.map(([,name,,qty,limit,gap,date])=>[esc(name),qty,limit,`<b class="warn">${gap}</b>`,date]));
}

function overview(data) {
  const {months,people,orders,period,stock}=data;
  $("period").textContent="訂單期間　"+dates(period);
  const max=Math.max(1,...people.map(r=>r[1]));
  const metrics=[["累計營業額（NT$）",fmt(sum(months,2))],["在職員工",sum(people,1)+" 人"],
    ["訂單總數",fmt(orders)+" 筆"],["低庫存商品",stock.length+" 項"]];
  $("content").innerHTML=`<div class="metrics">${metrics.map(([label,value],i)=>
    `<div class="metric"><small>${label}</small><strong class="${i===3?"warn":""}">${value}</strong></div>`).join("")}</div>
    <div class="grid"><section class="panel">
      <div class="row"><h2>每月營業額</h2><select id="year" aria-label="營業額年份"></select></div>
      <div id="chart"></div></section>
      <section><h2>各部門在職人數</h2>${people.sort((a,b)=>b[1]-a[1]).map(([d,n])=>
        `<div class="dept"><div class="row">${esc(d)}<b>${n}</b></div>
        <div class="bar"><i style="width:${100*n/max}%"></i></div></div>`).join("")||"尚無部門"}</section>
    </div>
    <section class="rule"><div class="row"><h2>優先補貨</h2>
    <button id="all" class="link">查看全部 ${stock.length} 項 →</button></div>
    ${stock.length?stockTable(stock.slice(0,3)):"目前無低庫存商品"}</section>`;
  $("all").onclick=()=>{stockTerm="";location.hash="stock"};
  const years=[...new Set(months.map(r=>r[0].slice(0,4)))].reverse();
  $("year").replaceChildren(...years.map(y=>new Option(y+" 年",y)));
  $("year").hidden=!years.length;
  $("year").onchange=()=>draw(months.filter(r=>r[0].startsWith($("year").value)),period[1]);
  $("year").onchange();
}

function draw(rows,end) {
  if(!rows.length){$("chart").textContent="尚無已完成訂單";return}
  const peak=Math.max(1,Math.ceil(Math.max(...rows.map(r=>r[2]))/4000000))*4;
  let svg='<svg viewBox="0 0 720 242" role="img" aria-label="各月營業額，數值見下方表格">';
  for(let step=0;step<=4;step++){
    const y=208-step*47;
    svg+=`<path stroke="var(--line)" d="M30 ${y}H716"/><text fill="var(--muted)" y="${y+5}">${step*peak/4}</text>`;
  }
  const cutoff=new Date(end+"T00:00:00Z");
  cutoff.setUTCDate(cutoff.getUTCDate()+1);
  const partial=cutoff.getUTCDate()!==1 && rows.some(r=>r[0]===end.slice(0,7));
  for(const [m,,v] of rows){
    const month=Number(m.slice(5)),x=43+(month-1)*57,h=v/1000000*188/peak;
    svg+=`<rect x="${x}" y="${208-h}" height="${h}" width="34"
      fill="${partial&&m===end.slice(0,7)?"var(--warn)":"var(--accent)"}">
      <title>${m} · NT$${fmt(v)}</title></rect>
      <text fill="var(--muted)" x="${x+17}" y="232" text-anchor="middle">${month}月</text>`;
  }
  $("chart").innerHTML=`<small>新台幣百萬元 · 僅計已完成訂單</small>${svg}</svg>
    <small>${partial?"末月資料僅至 "+end+"，尚非完整月份。":"金額依下單日期彙總。"}</small>
    <details><summary>查看每月數值</summary>${table(["月份","完成訂單","營業額（NT$）"],
     rows.map(([m,n,v])=>[m,n,v.toLocaleString("zh-TW",{minimumFractionDigits:2,maximumFractionDigits:2})]))}</details>`;
}

function work(data) {
  $("period").textContent="庫存快照　"+dates(data.dates);
  $("content").innerHTML=`<div class="grid"><section class="panel">
   <div class="tools"><input type="search" id="q" aria-label="搜尋商品或編號" placeholder="搜尋商品或編號">
   <button class="link" id="sort"></button><button class="solid" id="download">匯出篩選結果 Excel</button></div>
   <p id="count" class="muted" role="status"></p><div id="rows"></div></section>
   <aside class="side"><small>全部 ${data.stock.length} 項的安全庫存缺口</small>
   <div class="number warn">${fmt(sum(data.stock,5))} 件</div>
   <section class="rule"><h2>補貨前確認</h2><p>先核對在途量，再決定採購量。表內缺口只計算安全量與現有量的差額。</p>
   <div class="note"><small>WH-SOP-002　版本 1.0</small><p>等於安全量時不列入。</p>
   <button class="solid" id="policy">查看補貨流程 →</button></div></section></aside></div>`;
  function filter(){
    stockTerm=$("q").value;
    const rows=data.stock.filter(r=>r[1].toLowerCase().includes(stockTerm.trim().toLowerCase()));
    if(!desc) rows.reverse();
    $("sort").textContent=desc?"缺口由大到小 ↓":"缺口由小到大 ↑";
    $("rows").innerHTML=stockTable(rows);
    $("count").textContent=rows.length?`符合 ${rows.length} 項 · 缺口 ${sum(rows,5)} 件`:
      (stockTerm?"查無品項，請清除搜尋條件。":"目前無低庫存商品。");
  }
  $("q").value=stockTerm;
  $("q").oninput=filter;
  $("sort").onclick=()=>{desc=!desc;filter()};
  $("policy").onclick=()=>{selected="WH-SOP-002";docTerm="";location.hash="docs"};
  $("download").onclick=async e=>{
    const button=e.currentTarget;
    button.disabled=true;
    $("status").textContent="正在產生 Excel…";
    try{
      const url="/stock.xlsx?"+new URLSearchParams({q:stockTerm,sort:desc?"desc":"asc"});
      const res=await fetch(url);
      if(!res.ok)throw Error();
      const a=document.createElement("a");
      a.href=URL.createObjectURL(await res.blob());
      a.download="補貨清單.xlsx";
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
      if(button.isConnected)$("status").textContent="已產生補貨清單，請查看瀏覽器下載。";
    }catch{if(button.isConnected)$("status").textContent="匯出失敗，請檢查資料庫後重試。"}
    finally{button.disabled=false}
  };
  filter();
}

function library({docs}){
  $("period").textContent=docs.length+" 份內部流程";
  $("content").innerHTML=`<div class="grid library"><section>
    <input id="q" type="search" placeholder="搜尋文件、部門或關鍵字" aria-label="搜尋文件">
    <div class="tools muted" role="status" id="hits"></div><div class="list" id="list"></div>
    </section><article id="doc" aria-live="polite"></article></div>`;
  function pick(text,button){
    selected=text.split("｜")[0].slice(2);
    $("list").querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b===button));
    const [title,meta,,...parts]=text.split("\n\n");
    $("doc").innerHTML=`<h2>${esc(title.slice(2))}</h2><small>${esc(meta.replace("employee","內部員工"))}</small>`+
      parts.map(s=>s.startsWith("## ")?`<h3>${esc(s.slice(3))}</h3>`:`<p>${esc(s)}</p>`).join("");
  }
  function filter(){
    docTerm=$("q").value;
    const matches=docs.filter(x=>x.toLowerCase().includes(docTerm.trim().toLowerCase()));
    $("hits").textContent=matches.length?"找到 "+matches.length+" 份文件":"查無文件，請更換關鍵字。";
    $("doc").hidden=!matches.length;
    $("list").replaceChildren();
    const current=matches.find(x=>x.startsWith("# "+selected+"｜"))||matches[0];
    for(const text of matches){
      const [id,title]=text.split("\n")[0].slice(2).split("｜");
      const button=document.createElement("button");
      button.innerHTML=esc(title)+"<br><small>"+esc(id)+"</small>";
      button.onclick=()=>pick(text,button);
      $("list").append(button);
    }
    if(current){
      const button=$("list").children[matches.indexOf(current)];
      pick(current,button);
      $("list").scrollTop=button.offsetTop;
    }
  }
  $("q").value=docTerm;
  $("q").oninput=filter;
  filter();
}

// 使用遞增序號，避免先前較慢的回應覆寫目前分頁。
async function show(){
  const id=++request, key=location.hash.slice(1);
  const page=Object.hasOwn(pages,key)?key:"dashboard";
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.page===page));
  $("title").textContent=pages[page];
  document.title="EnterpriseMind｜"+pages[page];
  $("period").textContent="";
  $("content").replaceChildren();
  $("status").textContent="正在讀取資料…";
  $("reload").textContent="重新整理";
  try{
    const res=await fetch("/api/"+page,{signal:AbortSignal.timeout(15000)});
    if(!res.ok)throw Error();
    const data=await res.json();
    if(id!==request)return;
    ({dashboard:overview,stock:work,docs:library})[page](data);
    $("status").textContent="";
  }catch{
    if(id!==request)return;
    $("status").textContent=page==="docs"?"無法讀取文件，請確認本機服務。":"資料暫時無法取得，請確認本機服務及 PostgreSQL。";
    $("reload").textContent="重試";
  }
}
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{location.hash=b.dataset.page});
function theme(night){
  document.body.dataset.theme=night?"夜間":"日間";
  $("theme").textContent=night?"切換日間模式":"切換夜間模式";
  try{localStorage.setItem("em-theme",document.body.dataset.theme)}catch{}
}
$("theme").onclick=()=>theme(document.body.dataset.theme!=="夜間");
try{theme(localStorage.getItem("em-theme")==="夜間")}catch{}
$("reload").onclick=show;
window.onhashchange=()=>{window.scrollTo(0,0);show()};
show();
