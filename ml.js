(() => {
"use strict";
const $=s=>document.querySelector(s);
let report=null;
const escapeHtml=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const base=()=> (localStorage.getItem("sp-api-base")||"").replace(/\/$/,"");
function showPrediction(){
 const ticker=$("#mlTicker").value;
 const p=report?.predictions?.find(x=>x.ticker===ticker);
 $("#mlPrediction").textContent=p?ticker+": "+(p.probability_positive_5d*100).toFixed(1)+"% raw model score for positive next-five-session direction; not calibrated. Research only.":"No published prediction for "+ticker+".";
}
async function loadReport(){
 try{
  const r=await fetch("./data/model.json?ts="+Date.now(),{cache:"no-store"});
  if(!r.ok)throw new Error("Automated model report is not published yet.");
  report=await r.json();
  if(report.status!=="trained"){ $("#mlStatus").textContent=report.message||"Waiting for training.";return; }
  const m=report.metrics||{};
  $("#mlAccuracy").textContent=(m.accuracy*100).toFixed(1)+"%";
  $("#mlPrecision").textContent=(m.precision*100).toFixed(1)+"%";
  $("#mlAuc").textContent=m.roc_auc==null?"N/A":m.roc_auc.toFixed(3);
  $("#mlRows").textContent=report.test_rows;
  $("#mlStatus").textContent="Auto-trained "+new Date(report.trained_at).toLocaleString()+" · "+report.training_rows+" training rows · "+report.symbols+" symbols. "+(m.roc_auc!=null&&m.roc_auc<0.55?"Holdout AUC is near random (0.50); no predictive edge has been demonstrated. ":"")+report.warning;
  $("#modelStatusText").textContent="Model trained · "+report.symbols+" symbols";
  $("#modelProgress").style.width="100%";
  const list=$("#mlPredictions");
  if(list)list.innerHTML=report.predictions.slice(0,8).map(p=>'<div class="activity"><i class="activity-icon blue">◈</i><div><b>'+escapeHtml(p.ticker)+' · '+(p.probability_positive_5d*100).toFixed(1)+'%</b><small>raw model score · RSI '+p.rsi_14+' · '+p.as_of+'</small></div></div>').join("");
  showPrediction();
 }catch(e){$("#mlStatus").textContent=e.message;}
}
async function train(){
 const url=base();
 if(!url){await loadReport();$("#mlStatus").textContent+=" Model retraining runs automatically when market snapshots update; no API key is needed.";return;}
 $("#mlStatus").textContent="Training model…";
 try{
  const r=await fetch(url+"/api/model/train",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({ticker:$("#mlTicker").value,period:$("#mlPeriod").value})});
  const d=await r.json();if(!r.ok)throw new Error(d.detail||"Training failed");
  $("#mlAccuracy").textContent=(d.metrics.accuracy*100).toFixed(1)+"%";
  $("#mlPrecision").textContent=(d.metrics.precision*100).toFixed(1)+"%";
  $("#mlAuc").textContent=d.metrics.roc_auc==null?"N/A":d.metrics.roc_auc.toFixed(3);
  $("#mlRows").textContent=d.test_rows;
  $("#mlStatus").textContent="Trained "+d.ticker+" · "+d.training_rows+" training rows. "+d.warning;
 }catch(e){$("#mlStatus").textContent=e.message;}
}
async function predict(){
 const url=base();
 if(!url){showPrediction();return;}
 try{
  const r=await fetch(url+"/api/model/predict?symbol="+encodeURIComponent($("#mlTicker").value));
  const d=await r.json();if(!r.ok)throw new Error(d.detail||"Prediction unavailable");
  $("#mlPrediction").textContent=d.ticker+": "+(d.probability_positive_5d*100).toFixed(1)+"% raw model score for positive 5-session direction (not calibrated). "+d.interpretation;
 }catch(e){$("#mlPrediction").textContent=e.message;}
}
$("#trainModel").textContent="Refresh model report ↗";
$("#trainModel").onclick=train;
$("#predictModel").onclick=predict;
$("#mlTicker").addEventListener("change",showPrediction);
loadReport();
setInterval(loadReport,10*60*1000);
})();