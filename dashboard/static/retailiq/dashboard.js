"use strict";
const sidebar = document.getElementById("sidebar");
const menu = document.querySelector(".menu-button");
function closeMenu() { sidebar.classList.remove("open"); menu.setAttribute("aria-expanded","false"); }
menu.addEventListener("click", () => {
  const open=sidebar.classList.toggle("open"); menu.setAttribute("aria-expanded",String(open));
});
document.addEventListener("keydown",e=>{if(e.key==="Escape") closeMenu();});
document.addEventListener("click",e=>{if(sidebar.classList.contains("open")&&!sidebar.contains(e.target)&&!menu.contains(e.target)) closeMenu();});

function drawChart(panel) {
  const values=Array.from(panel.querySelectorAll("[data-value]")).map(x=>({label:x.dataset.label,v:Number(x.dataset.value)})).filter(x=>Number.isFinite(x.v));
  const container=panel.querySelector(".line-chart");
  const canvas=container?.querySelector("canvas");
  const ctx=canvas?.getContext("2d");
  if(!ctx||!values.length) return;
  container.classList.add("enabled");
  const rect=container.getBoundingClientRect();
  if(!rect.width) return;
  const ratio=window.devicePixelRatio||1;
  canvas.width=Math.round(rect.width*ratio);canvas.height=Math.round(rect.height*ratio);
  ctx.scale(ratio,ratio);
  const w=rect.width,h=rect.height, pad={left:57,right:14,top:14,bottom:33};
  const width=w-pad.left-pad.right,height=h-pad.top-pad.bottom;
  const min=Math.min(0,...values.map(x=>x.v)), max=Math.max(1,...values.map(x=>x.v));
  const x=i=>pad.left+width*(values.length===1?.5:i/(values.length-1));
  const y=v=>pad.top+height*(1-(v-min)/(max-min));
  const fmt=new Intl.NumberFormat("en-GB",{notation:"compact",maximumFractionDigits:1});
  ctx.font="11px Segoe UI, sans-serif";ctx.textBaseline="middle";ctx.textAlign="right";
  for(let i=0;i<=4;i++) {
    const val=min+(max-min)*i/4, py=y(val);
    ctx.strokeStyle="#dce6e1";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(pad.left,py);ctx.lineTo(w-pad.right,py);ctx.stroke();
    ctx.fillStyle="#647775";ctx.fillText(fmt.format(val),pad.left-7,py);
  }
  ctx.beginPath(); values.forEach((p,i)=>i===0?ctx.moveTo(x(i),y(p.v)):ctx.lineTo(x(i),y(p.v)));
  ctx.strokeStyle="#087f73";ctx.lineWidth=2.5;ctx.lineJoin="round";ctx.stroke();
  for(let i=0;i<values.length;i++){ctx.beginPath();ctx.arc(x(i),y(values[i].v),3,0,Math.PI*2);ctx.fillStyle="#087f73";ctx.fill();}
  ctx.textBaseline="top";ctx.fillStyle="#647775";ctx.textAlign="center";
  const step=Math.max(1,Math.ceil(values.length/Math.max(2,Math.floor(width/75))));
  for(let i=0;i<values.length;i+=step){const label=values[i].label;ctx.fillText(label.length>=10?label.slice(0,7):label,x(i),h-pad.bottom+10);}
}
const panels=Array.from(document.querySelectorAll(".chart-panel")).filter(p=>p.querySelector("canvas"));
for(const panel of panels) {drawChart(panel); const details=panel.querySelector("details"); if(panel.querySelector(".line-chart.enabled")&&details) details.open=false;}
window.addEventListener("resize",()=>panels.forEach(drawChart));
