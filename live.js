(() => {
"use strict";
const $ = (s) => document.querySelector(s);
const fmt = (n) => "$" + Number(n || 0).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const pct = (n) => (n >= 0 ? "+" : "") + Number(n || 0).toFixed(2) + "%";
const safe = (s) => String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let snapshot = null;
const liveQuotes = new Map();
let liveUniverse = [];
let liveCursor = 0;
let liveBusy = false;
let apiBase = (localStorage.getItem("sp-api-base") || "https://stockpilot-api-w2jt.onrender.com").replace(/\/$/, "");
let paper = JSON.parse(localStorage.getItem("sp-paper") || "null") || {cash:100000,positions:{},orders:[]};
let alerts = JSON.parse(localStorage.getItem("sp-alerts") || "[]");

function quote(ticker){const t=ticker.toUpperCase(),live=liveQuotes.get(t);if(live&&Date.now()-live.receivedAt<5*60*1000){const base=snapshot?.quotes?.find(q=>q.ticker===t)||{};return {...base,...live.quote};}return snapshot?.quotes?.find(q=>q.ticker===t)||null;}
function savePaper(){localStorage.setItem("sp-paper",JSON.stringify(paper));}
function saveAlerts(){localStorage.setItem("sp-alerts",JSON.stringify(alerts));}
function goPage(name){
  document.querySelectorAll(".page").forEach(p=>p.classList.toggle("active",p.id==="page-"+name));
  document.querySelectorAll(".nav-link[data-page]").forEach(a=>a.classList.toggle("active",a.dataset.page===name));
  if($("#pageName")) $("#pageName").textContent=name==="ailab"?"AI Lab":name==="portfolio"?"Paper portfolio":name[0].toUpperCase()+name.slice(1);
  if(location.hash!=="#"+name) history.replaceState(null,"","#"+name);
  if(name==="portfolio") renderPaper();
  if(name==="alerts") renderAlerts();
  if(name==="watchlist") renderWatch();
}
function renderScanner(){
  if(!snapshot || !$("#scannerRows")) return;
  const q=($("#symbolSearch")?.value||"").toLowerCase(), filter=$("#signalFilter")?.value||"all", sort=$("#sortFilter")?.value||"score";
  let data=snapshot.quotes.filter(x=>x.ticker.toLowerCase().includes(q) && (filter==="all"||x.signal===filter)).map(x=>quote(x.ticker)||x);
  data.sort((a,b)=>sort==="change"?b.change_pct-a.change_pct:sort==="ticker"?a.ticker.localeCompare(b.ticker):b.score-a.score);
  $("#scannerRows").innerHTML=data.map(x=>'<tr><td><span class="ticker">'+safe(x.ticker)+'</span><span class="company">'+(x.is_live?'LIVE quote':'Daily snapshot')+'</span></td><td>'+fmt(x.price)+'</td><td class="'+(x.change_pct>=0?"positive":"negative")+'">'+pct(x.change_pct)+'</td><td>'+x.rsi+'</td><td>'+pct(x.momentum_20d_pct)+'</td><td><span class="signal '+(x.signal==="Bullish"?"bull":x.signal==="Watch"?"watch":"neutral")+'">'+x.signal+'</span></td><td class="score">'+x.score+'/100</td><td><button class="remove-watch" data-add="'+safe(x.ticker)+'" title="Add to watchlist">＋</button></td></tr>').join("")||'<tr><td colspan="8">No matching symbols.</td></tr>';
}
function renderTop(){
  if(!snapshot||!$("#opportunityRows"))return;
  $("#opportunityRows").innerHTML=snapshot.quotes.slice(0,5).map(x=>quote(x.ticker)||x).map(x=>'<tr><td><span class="ticker">'+safe(x.ticker)+'</span><span class="company">Market data</span></td><td>'+fmt(x.price)+'</td><td class="'+(x.change_pct>=0?"positive":"negative")+'">'+pct(x.change_pct)+'</td><td><span class="signal '+(x.signal==="Bullish"?"bull":x.signal==="Watch"?"watch":"neutral")+'">'+x.signal+'</span></td><td class="score">'+x.score+'</td></tr>').join("");
}
function renderWatch(){
  const symbols=JSON.parse(localStorage.getItem("sp-watchlist")||'["NVDA","MSFT","AAPL","META"]');
  $("#watchRows").innerHTML=symbols.map(t=>{const q=quote(t);return '<div class="watch-item"><div><b>'+safe(t)+'</b><small>'+(q?fmt(q.price)+' · '+pct(q.change_pct):"Not in current data snapshot")+'</small></div><button class="remove-watch" data-remove="'+safe(t)+'">Remove ×</button></div>';}).join("")||'<p class="muted">Your watchlist is empty.</p>';
}
function renderMarket(){
  if(!snapshot)return;
  renderScanner();renderTop();renderWatch();
  const map=[["SPY","spxValue","spxChange"],["QQQ","qqqValue","qqqChange"],["DIA","diaValue","diaChange"]];
  map.forEach(([t,v,c])=>{const q=quote(t);if(q){$( "#"+v).textContent=fmt(q.price);$("#"+c).textContent=pct(q.change_pct)+" today";$("#"+c).className="stat-foot "+(q.change_pct>=0?"positive":"negative");}});
  $("#connectionState").textContent=liveQuotes.size?"LIVE":"DAILY";
  $("#chartDataCaption").textContent="Daily historical chart · snapshot "+new Date(snapshot.generated_at).toLocaleString()+" · live quote overlay "+(liveQuotes.size?"enabled":"waiting for backend");
  const demo=document.querySelector(".page-heading .demo-tag"); if(demo) demo.textContent="MARKET SNAPSHOT";
  if(snapshot.errors?.length) $("#apiStatus").textContent="Daily snapshot loaded with "+snapshot.errors.length+" symbol errors.";
  else $("#apiStatus").textContent="Daily history loaded · "+snapshot.quotes.length+" symbols · "+new Date(snapshot.generated_at).toLocaleString();
  renderMarketChart();
  checkAlerts();
}
function renderMarketChart(){
  const a=snapshot?.history?.SPY,b=snapshot?.history?.QQQ,canvas=$("#marketChart");
  if(!canvas||!a?.length||!window.Chart)return;
  const mapA=new Map(a.map(x=>[x.date,x.close])),mapB=new Map((b||[]).map(x=>[x.date,x.close]));
  const labels=a.slice(-180).map(x=>x.date),baseA=mapA.get(labels[0])||1,baseB=mapB.get(labels[0])||1;
  const one=labels.map(d=>(mapA.get(d)||baseA)/baseA*100),two=labels.map(d=>(mapB.get(d)||baseB)/baseB*100);
  const old=Chart.getChart(canvas);if(old)old.destroy();
  new Chart(canvas,{type:"line",data:{labels,datasets:[{label:"SPY",data:one,borderColor:"#5aa2ff",pointRadius:0,borderWidth:2,tension:.2},{label:"QQQ",data:two,borderColor:"#75839a",pointRadius:0,borderWidth:1.5,tension:.2}]},options:{responsive:true,maintainAspectRatio:false,interaction:{mode:"index",intersect:false},plugins:{legend:{display:false}},scales:{x:{grid:{display:false},ticks:{color:"#68758b",maxTicksLimit:7}},y:{position:"right",grid:{color:"#1a2231"},ticks:{color:"#68758b",callback:v=>v.toFixed(0)}}}}});
}
function runRealBacktest(){
  const ticker=$("#btAsset").value, mode=$("#btStrategy").value, raw=snapshot?.history?.[ticker];
  if(!raw||raw.length<40){$("#btCaption").textContent="No historical snapshot for "+ticker+". Refresh market data.";return;}
  const prices=raw.map(x=>x.close), capital=Math.max(100,Number($("#capital").value)||10000), cost=(Number($("#cost").value)||0)/10000;
  let equity=capital,hold=capital,peak=capital,maxDD=0,curve=[],bench=[],rets=[],prevPos=0;
  for(let i=1;i<prices.length;i++){
    const start=Math.max(0,i-20),window=prices.slice(start,i),avg=window.reduce((s,v)=>s+v,0)/window.length;
    const pos=mode==="momentum"?(prices[i-1]>avg?1:0):(prices[i-1]<avg*.985?1:0);
    const r=prices[i]/prices[i-1]-1, strat=pos*r-(pos!==prevPos?cost:0);
    equity*=1+strat;hold*=1+r;peak=Math.max(peak,equity);maxDD=Math.min(maxDD,equity/peak-1);
    rets.push(strat);curve.push(equity);bench.push(hold);prevPos=pos;
  }
  const mean=rets.reduce((s,v)=>s+v,0)/rets.length,sd=Math.sqrt(rets.reduce((s,v)=>s+(v-mean)**2,0)/rets.length),sharpe=sd?mean/sd*Math.sqrt(252):0;
  $("#btReturn").textContent=((equity/capital-1)*100).toFixed(2)+"%";$("#btBenchmark").textContent=((hold/capital-1)*100).toFixed(2)+"%";$("#btDrawdown").textContent=(maxDD*100).toFixed(2)+"%";$("#btSharpe").textContent=sharpe.toFixed(2);
  $("#btCaption").textContent=ticker+" · "+raw.length+" daily observations · real historical snapshot";
  const canvas=$("#backtestChart");if(!window.Chart)return;const old=Chart.getChart(canvas);if(old)old.destroy();
  new Chart(canvas,{type:"line",data:{labels:raw.slice(1).map(x=>x.date),datasets:[{label:"Strategy",data:curve,borderColor:"#5aa2ff",pointRadius:0,borderWidth:2},{label:"Buy & hold",data:bench,borderColor:"#75839a",pointRadius:0,borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:"#9eabc0"}}},scales:{x:{grid:{display:false},ticks:{color:"#68758b",maxTicksLimit:7}},y:{grid:{color:"#1a2231"},ticks:{color:"#68758b"}}}}});
}
function paperSummary(){
  let market=0,pl=0,positions=[];
  Object.entries(paper.positions).forEach(([ticker,p])=>{const q=quote(ticker),price=q?.price||p.avgCost,value=price*p.qty;market+=value;pl+=(price-p.avgCost)*p.qty;positions.push({ticker,...p,price,value,pl:(price-p.avgCost)*p.qty});});
  return {market,pl,positions,equity:paper.cash+market};
}
function renderPaper(){
  const s=paperSummary();
  $("#paperEquity").textContent=fmt(s.equity);$("#paperCash").textContent=fmt(paper.cash);$("#paperMarketValue").textContent=fmt(s.market);$("#paperPositionCount").textContent=s.positions.length;
  $("#paperPositions").innerHTML=s.positions.map(p=>'<tr><td class="ticker">'+safe(p.ticker)+'</td><td>'+p.qty.toFixed(3)+'</td><td>'+fmt(p.avgCost)+'</td><td>'+fmt(p.price)+'</td><td class="'+(p.pl>=0?"positive":"negative")+'">'+fmt(p.pl)+'</td></tr>').join("")||'<tr><td colspan="5">No open positions.</td></tr>';
  $("#paperOrders").innerHTML=paper.orders.slice(0,15).map(o=>'<tr><td>'+new Date(o.time).toLocaleString()+'</td><td>'+safe(o.ticker)+'</td><td>'+o.side.toUpperCase()+'</td><td>'+o.qty+'</td><td>'+fmt(o.price)+'</td><td>'+fmt(o.total)+'</td></tr>').join("")||'<tr><td colspan="6">No paper orders yet.</td></tr>';
}
function placePaperOrder(){
  const ticker=$("#paperTicker").value.trim().toUpperCase(),side=$("#paperSide").value,qty=Number($("#paperQty").value),q=quote(ticker);
  if(!/^[A-Z.-]{1,12}$/.test(ticker)||!q||!Number.isFinite(qty)||qty<=0){$("#paperMessage").textContent="Enter a valid symbol in the data snapshot and a positive share quantity.";return;}
  const price=q.price,total=price*qty,p=paper.positions[ticker]||{qty:0,avgCost:0};
  if(side==="buy"){
    if(total>paper.cash){$("#paperMessage").textContent="Not enough virtual cash.";return;}
    const newQty=p.qty+qty;p.avgCost=(p.qty*p.avgCost+total)/newQty;p.qty=newQty;paper.positions[ticker]=p;paper.cash-=total;
  }else{
    if(qty>p.qty){$("#paperMessage").textContent="You do not own enough shares in this paper account.";return;}
    p.qty-=qty;paper.cash+=total;if(p.qty<1e-8)delete paper.positions[ticker];else paper.positions[ticker]=p;
  }
  paper.orders.unshift({ticker,side,qty,price,total,time:new Date().toISOString()});paper.orders=paper.orders.slice(0,100);savePaper();renderPaper();$("#paperMessage").textContent=side.toUpperCase()+" simulated: "+qty+" "+ticker+" at "+fmt(price)+".";
}
function renderAlerts(){
  $("#alertRows").innerHTML=alerts.map((a,i)=>{const q=quote(a.ticker),hit=q&&(a.direction==="above"?q.price>=a.price:q.price<=a.price);return '<div class="activity"><i class="activity-icon '+(hit?"blue":"")+'">'+(hit?"!":"♢")+'</i><div><b>'+safe(a.ticker)+' '+(a.direction==="above"?"above":"below")+' '+fmt(a.price)+'</b><small>'+(q?"Last "+fmt(q.price):"Waiting for quote")+(hit?" · THRESHOLD REACHED":"")+'</small></div><button class="remove-watch" data-alert-remove="'+i+'">Remove ×</button></div>';}).join("")||'<p class="muted">No alerts configured.</p>';
}
function checkAlerts(){renderAlerts();}
async function api(path,options={}){
  if(!apiBase)throw new Error("Add your backend URL in Settings first.");
  const response=await fetch(apiBase.replace(/\/$/,"")+path,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});
  const data=await response.json().catch(()=>({detail:"Unexpected API response"}));
  if(!response.ok)throw new Error(data.detail||"API request failed");
  return data;
}
async function refreshLiveQuotes(){
  if(liveBusy||!apiBase||!snapshot?.quotes?.length)return;
  liveBusy=true;
  try{
    if(!liveUniverse.length)liveUniverse=snapshot.quotes.map(q=>q.ticker);
    const batch=liveUniverse.slice(liveCursor,liveCursor+30);
    liveCursor=(liveCursor+30)%liveUniverse.length;
    const d=await api("/api/market/live?symbols="+encodeURIComponent(batch.join(",")));
    (d.quotes||[]).forEach(q=>liveQuotes.set(q.ticker,{quote:q,receivedAt:Date.now()}));
    renderMarket();
    $("#apiStatus").textContent="Live quotes · "+liveQuotes.size+"/"+liveUniverse.length+" symbols cached · Finnhub · "+new Date(d.as_of).toLocaleTimeString();
  }catch(e){if($("#apiStatus"))$("#apiStatus").textContent="Daily prices remain available. Live feed: "+e.message;}
  finally{liveBusy=false;}
}
async function refreshData(){
  try{
    const response=await fetch("./data/market.json?ts="+Date.now(),{cache:"no-store"});
    if(!response.ok)throw new Error("Market snapshot has not been generated yet.");
    snapshot=await response.json();
    if(!snapshot.quotes?.length)throw new Error("The market snapshot contains no quotes.");
    renderMarket();
  }catch(err){
    $("#connectionState").textContent="WAITING";
    $("#apiStatus").textContent="Market snapshot unavailable: "+err.message;
    $("#chartDataCaption").textContent="Automated market data is waiting for its first successful refresh.";
    if($("#opportunityRows")) $("#opportunityRows").innerHTML='<tr><td colspan="5">Waiting for market data snapshot.</td></tr>';
    if($("#scannerRows")) $("#scannerRows").innerHTML='<tr><td colspan="8">Waiting for market data snapshot.</td></tr>';
    ["spxValue","qqqValue","diaValue"].forEach(id=>{if($("#"+id)) $("#"+id).textContent="—";});
    const canvas=$("#marketChart"); if(canvas&&window.Chart&&window.Chart.getChart(canvas)) window.Chart.getChart(canvas).destroy();
    const tag=document.querySelector(".page-heading .demo-tag"); if(tag) tag.textContent="WAITING FOR FEED";
  }
}
async function trainModel(){
  $("#mlStatus").textContent="Training model…";
  try{const d=await api("/api/model/train",{method:"POST",body:JSON.stringify({ticker:$("#mlTicker").value,period:$("#mlPeriod").value})});
    $("#mlAccuracy").textContent=(d.metrics.accuracy*100).toFixed(1)+"%";$("#mlPrecision").textContent=(d.metrics.precision*100).toFixed(1)+"%";$("#mlAuc").textContent=d.metrics.roc_auc==null?"N/A":d.metrics.roc_auc.toFixed(3);$("#mlRows").textContent=d.test_rows;
    $("#mlStatus").textContent="Trained on "+d.training_rows+" rows · "+d.validation+". "+d.warning;
    $("#modelStatusText").textContent="Trained · "+d.ticker;$("#modelProgress").style.width="100%";
  }catch(e){$("#mlStatus").textContent=e.message;}
}
async function predictModel(){try{const d=await api("/api/model/predict?symbol="+encodeURIComponent($("#mlTicker").value));$("#mlPrediction").textContent=d.ticker+": "+(d.probability_positive_5d*100).toFixed(1)+"% estimated probability of positive 5-session return. "+d.interpretation;}catch(e){$("#mlPrediction").textContent=e.message;}}
async function checkBackend(){
  apiBase=$("#apiBaseInput").value.trim().replace(/\/$/,"");localStorage.setItem("sp-api-base",apiBase);
  try{const d=await api("/api/health");$("#apiStatus").textContent="API online · "+d.mode+" · live quotes "+(d.live_quotes_configured?"configured":"need FINNHUB_API_KEY")+" · ML model "+(d.model_exists?"trained":"not trained");}
  catch(e){$("#apiStatus").textContent=apiBase?"API unavailable: "+e.message:"No backend URL configured. Market data feed works independently.";}
}
function bind(){
  $("#apiBaseInput").value=apiBase;
  $("#checkApi").onclick=checkBackend;
  $("#refreshBtn").onclick=refreshData;
  $("#scanNow").onclick=()=>{goPage("markets");renderScanner();};
  $("#rescan").onclick=refreshData;
  $("#runBacktest").onclick=runRealBacktest;
  $("#paperSubmit").onclick=placePaperOrder;
  $("#trainModel").onclick=trainModel;
  $("#predictModel").onclick=predictModel;
  $("#addAlert").onclick=()=>{const ticker=$("#alertTicker").value.trim().toUpperCase(),price=Number($("#alertPrice").value),direction=$("#alertDirection").value;if(!quote(ticker)||!Number.isFinite(price)||price<=0){$("#alertRows").innerHTML='<p class="muted">Choose a ticker in the current market feed and enter a positive target.</p>';return;}alerts.push({ticker,price,direction,created:new Date().toISOString()});saveAlerts();renderAlerts();$("#alertPrice").value="";};
  $("#alertRows").addEventListener("click",e=>{const b=e.target.closest("[data-alert-remove]");if(b){alerts.splice(Number(b.dataset.alertRemove),1);saveAlerts();renderAlerts();}});
  $("#symbolSearch").addEventListener("input",renderScanner);$("#signalFilter").addEventListener("change",renderScanner);$("#sortFilter").addEventListener("change",renderScanner);
  $("#nav").addEventListener("click",e=>{const a=e.target.closest("[data-page]");if(a&&["portfolio","ailab","alerts","watchlist","markets","backtest","overview","strategies","settings"].includes(a.dataset.page)){setTimeout(()=>{if(a.dataset.page==="portfolio"){$("#pageName").textContent="Paper portfolio";renderPaper();}if(a.dataset.page==="ailab")$("#pageName").textContent="AI Lab";if(a.dataset.page==="alerts")renderAlerts();if(a.dataset.page==="watchlist")renderWatch();if(a.dataset.page==="markets")renderScanner();},0);}});
  document.addEventListener("click",e=>{
    const add=e.target.closest("[data-add]");if(add){e.preventDefault();e.stopImmediatePropagation();const list=JSON.parse(localStorage.getItem("sp-watchlist")||'["NVDA","MSFT","AAPL","META"]');if(!list.includes(add.dataset.add))list.push(add.dataset.add);localStorage.setItem("sp-watchlist",JSON.stringify(list));renderWatch();return;}
    const rem=e.target.closest("[data-remove]");if(rem){e.preventDefault();e.stopImmediatePropagation();const list=JSON.parse(localStorage.getItem("sp-watchlist")||'["NVDA","MSFT","AAPL","META"]').filter(t=>t!==rem.dataset.remove);localStorage.setItem("sp-watchlist",JSON.stringify(list));renderWatch();}
  },true);
  const form=$("#addWatch");if(form)form.onclick=()=>{const t=$("#watchInput").value.trim().toUpperCase();if(!/^[A-Z.-]{1,12}$/.test(t))return;const list=JSON.parse(localStorage.getItem("sp-watchlist")||'[]');if(!list.includes(t))list.push(t);localStorage.setItem("sp-watchlist",JSON.stringify(list));$("#watchInput").value="";renderWatch();};
}
bind();refreshData();checkBackend();
setTimeout(refreshLiveQuotes,4000);
setInterval(refreshLiveQuotes,30000);
const hash=location.hash.slice(1);if(["portfolio","ailab","alerts"].includes(hash))goPage(hash);
setInterval(refreshData,5*60*1000);
})();