"""수집 결과를 걸러 보고 정렬하는 단일 HTML 파일(인터넷 연결 없이 열림)을 만든다."""
from __future__ import annotations

import json
from pathlib import Path

FIELDS = ("id", "color_class", "brand", "material", "product", "color_name", "hex", "td", "td_source",
          "kind_guess", "min_price_krw", "min_price_per_kg", "min_price_mall", "min_price_url",
          "offer_count", "domestic_stock", "stock_code", "ships_to_kr", "korea_brand",
          "overseas_links", "last_checked", "offers")


def write(rows: list[dict], meta: dict, path: Path):
    slim = [{k: r.get(k) for k in FIELDS} for r in rows]
    data = json.dumps({"meta": meta, "rows": slim}, ensure_ascii=False).replace("</", "<\\/")
    path.write_text(TEMPLATE.replace("/*__DATA__*/null", data), encoding="utf-8")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>필라멘트 탐색기</title>
<style>
:root{--bg:#fafaf8;--panel:#fff;--ink:#1d1d1b;--ink2:#5e5d58;--line:#e4e3de;--grid:#eeede8;--accent:#2f5bd3;--ring:#9a988f}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--panel:#1f1f1d;--ink:#ecebe6;--ink2:#a5a39b;--line:#34332f;--grid:#2a2926;--accent:#7f9cff;--ring:#77756d}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,"Malgun Gothic","Apple SD Gothic Neo",sans-serif;background:var(--bg);color:var(--ink)}
header{padding:18px 22px 6px}h1{font-size:20px;margin:0 0 2px}.sub{color:var(--ink2);font-size:12.5px}
.filters{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center;padding:10px 22px;position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);z-index:5}
.filters label{font-size:12.5px;color:var(--ink2);display:flex;gap:6px;align-items:center}
input,select{font:inherit;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 7px}
input[type=number]{width:72px}
.chips{display:flex;gap:4px}.chip{border:1px solid var(--line);background:var(--panel);border-radius:999px;padding:3px 9px;cursor:pointer;display:flex;gap:5px;align-items:center;font-size:12.5px;color:var(--ink)}
.chip[aria-pressed=true]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.sw{width:12px;height:12px;border-radius:50%;display:inline-block;box-shadow:0 0 0 1px var(--ring)}
main{padding:14px 22px 40px;display:grid;gap:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card h2{font-size:14.5px;margin:0 0 2px}.card .note{color:var(--ink2);font-size:12px;margin:0 0 8px}
.stats{display:flex;gap:28px;flex-wrap:wrap}.stat b{display:block;font-size:22px;font-weight:600}.stat span{color:var(--ink2);font-size:12px}
svg text{fill:var(--ink2);font-size:11px}
#tip{position:fixed;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:12.5px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;z-index:20;max-width:300px}
table{border-collapse:collapse;width:100%;font-size:12.8px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{cursor:pointer;user-select:none;white-space:nowrap;color:var(--ink2);font-weight:600;position:sticky;top:0;background:var(--panel)}
th[aria-sort=ascending]::after{content:" ▲"}th[aria-sort=descending]::after{content:" ▼"}
td.num{text-align:right;font-variant-numeric:tabular-nums}a{color:var(--accent)}
.tablewrap{max-height:70vh;overflow:auto}.muted{color:var(--ink2)}
details summary{cursor:pointer;color:var(--accent);font-size:12px}
</style></head><body>
<header><h1>필라멘트 탐색기</h1><div class="sub" id="meta"></div></header>
<div class="filters" role="search">
  <div class="chips" id="classChips" aria-label="색 분류"></div>
  <label>검색 <input id="q" type="search" placeholder="브랜드, 색 이름…"></label>
  <label>소재 <select id="mat"><option value="">전체</option></select></label>
  <label>TD <input id="tdMin" type="number" step="0.1" placeholder="최소"> ~ <input id="tdMax" type="number" step="0.1" placeholder="최대"></label>
  <label><input id="tdOnly" type="checkbox" checked> TD 있는 것만</label>
  <label>재고 <select id="stock"><option value="">전체</option><option value="buyable">국내 구매 가능</option><option value="anyprice">가격 있음(직구 포함)</option><option value="in_stock">재고있음(확인)</option><option value="listed">판매중(추정)</option><option value="out_of_stock">품절</option><option value="overseas">해외 직구만</option><option value="overseas_oos">해외 직구 품절</option><option value="none">판매처 없음</option><option value="unchecked">미조사</option></select></label>
  <label><input id="pricedOnly" type="checkbox"> 가격 있는 것만</label>
  <label>최대 가격/kg <input id="pMax" type="number" step="1000" placeholder="원"></label>
</div>
<main>
  <div class="card stats" id="stats"></div>
  <div class="card"><h2>색 분류별 TD 분포</h2><p class="note">세로축은 TD(mm, 로그 눈금)입니다. 점 색은 필라멘트의 HEX 색이고, <b>속이 찬 점</b>은 가격을 찾은 필라멘트, <b>빈 점</b>은 아직 판매처가 없는 필라멘트입니다. 점에 마우스를 올리면 정보가, 누르면 표에서 그 줄이 보입니다.</p><div id="strip"></div></div>
  <div class="card"><h2>TD 와 kg당 가격</h2><p class="note">가격을 찾은 필라멘트만 보입니다. 왼쪽 아래일수록 더 불투명하고 쌉니다. 해외 직구 가격은 설정한 환율로 원화 환산한 값입니다.</p><div id="chart"></div></div>
  <div class="card"><h2>필라멘트 목록 <span class="muted" id="cnt"></span></h2><p class="note">열 제목을 누르면 정렬됩니다.</p><div class="tablewrap"><table id="tbl"><thead></thead><tbody></tbody></table></div></div>
</main>
<div id="tip" role="tooltip"></div>
<script>
const DATA=/*__DATA__*/null;
const CLS=["C","M","Y","K","W","R","G","B"],CLS_KO={C:"시안",M:"마젠타",Y:"노랑",K:"검정",W:"흰색",R:"빨강",G:"초록",B:"파랑"};
const CLS_SW={C:"#00A0E0",M:"#D6007E",Y:"#F5D000",K:"#1A1A1A",W:"#FFFFFF",R:"#D52B1E",G:"#2E9E44",B:"#1F4FB4"};
const rows=DATA.rows,$=s=>document.querySelector(s),won=v=>v==null?"":v.toLocaleString("ko-KR")+"원";
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const safeUrl=u=>/^https?:\/\//.test(u||"")?u:"#";
$("#meta").textContent=`생성 ${DATA.meta.generated_at} · 필라멘트 ${rows.length}개 · 출처: ${Object.values(DATA.meta.sources).join(", ")}`;
const sel=new Set(CLS);
CLS.forEach(c=>{const b=document.createElement("button");b.className="chip";b.setAttribute("aria-pressed","true");b.innerHTML=`<span class="sw" style="background:${CLS_SW[c]}"></span>${c} ${CLS_KO[c]}`;b.onclick=()=>{sel.has(c)?sel.delete(c):sel.add(c);b.setAttribute("aria-pressed",sel.has(c));render()};$("#classChips").appendChild(b)});
[...new Set(rows.map(r=>r.material).filter(Boolean))].sort().forEach(m=>$("#mat").insertAdjacentHTML("beforeend",`<option>${esc(m)}</option>`));
["q","mat","tdMin","tdMax","tdOnly","pricedOnly","stock","pMax"].forEach(id=>$("#"+id).addEventListener("input",render));
const COLS=[["color_class","분류"],["hex","색"],["brand","브랜드"],["material","소재"],["product","제품"],["color_name","색 이름"],["td","TD"],["td_source","TD 출처"],["min_price_krw","최저가"],["min_price_per_kg","kg당"],["min_price_mall","판매처"],["domestic_stock","국내 재고"],["offer_count","판매처 수"]];
let sortKey="td",sortDir=1;
function filtered(){const q=$("#q").value.trim().toLowerCase(),mat=$("#mat").value,a=parseFloat($("#tdMin").value),b=parseFloat($("#tdMax").value),only=$("#tdOnly").checked,po=$("#pricedOnly").checked,st=$("#stock").value,pm=parseFloat($("#pMax").value);
 return rows.filter(r=>sel.has(r.color_class)&&(!mat||r.material===mat)&&(!only||r.td!=null)&&(!po||r.min_price_per_kg!=null)&&(isNaN(a)||(r.td!=null&&r.td>=a))&&(isNaN(b)||(r.td!=null&&r.td<=b))
  &&(!st||(st==="buyable"?["in_stock","listed"].includes(r.stock_code):st==="anyprice"?r.min_price_per_kg!=null:r.stock_code===st))&&(isNaN(pm)||(r.min_price_per_kg!=null&&r.min_price_per_kg<=pm))
  &&(!q||[r.brand,r.product,r.color_name,r.material,r.hex].join(" ").toLowerCase().includes(q)))}
function render(){const f=filtered();stats(f);chart(f);table(f)}
function stats(f){const td=f.filter(r=>r.td!=null).length,buy=f.filter(r=>["in_stock","listed"].includes(r.stock_code)).length,ins=f.filter(r=>r.stock_code==="in_stock").length,pr=f.map(r=>r.min_price_per_kg).filter(v=>v!=null).sort((x,y)=>x-y);
 const med=pr.length?pr[Math.floor(pr.length/2)]:null;
 $("#stats").innerHTML=[[f.length,"조건에 맞는 필라멘트"],[td,"TD 값 있음"],[buy,"국내 구매 가능"],[ins,"재고 확인됨"],[med?won(med):"–","kg당 가격 중앙값"]].map(([v,l])=>`<div class="stat"><b>${v}</b><span>${l}</span></div>`).join("")}
const TDT=[0.1,0.3,1,3,10,30,100],lg=v=>Math.log10(Math.max(0.1,Math.min(100,v)));
function hashJ(id){let h=0;for(const c of id)h=(h*31+c.charCodeAt(0))|0;return((h>>>0)%1000)/1000-0.5}
function dotSvg(r,x,y){const filled=r.min_price_per_kg!=null,c=esc(r.hex||"#999");
 return `<g class="pt" data-id="${esc(r.id)}"><circle cx="${x}" cy="${y}" r="9" fill="transparent"/>`+(filled?`<circle cx="${x}" cy="${y}" r="5" fill="${c}" stroke="var(--ring)" stroke-width="1.2"/>`:`<circle cx="${x}" cy="${y}" r="5.4" fill="var(--panel)" stroke="var(--ring)" stroke-width="0.7"/><circle cx="${x}" cy="${y}" r="3.8" fill="none" stroke="${c}" stroke-width="2"/>`)+`</g>`}
function tipHtml(r){return `<b>${esc(r.brand)} ${esc(r.product)} ${esc(r.color_name)}</b><br><span class="sw" style="background:${esc(r.hex)}"></span> ${esc(r.hex)} · ${r.color_class} ${CLS_KO[r.color_class]}<br>TD ${r.td??"없음"}${r.td_source?" ("+esc(r.td_source)+")":""}<br>${r.min_price_per_kg!=null?"kg당 "+won(r.min_price_per_kg)+" · "+esc(r.min_price_mall):"가격 없음"}<br>${esc(r.domestic_stock)}`}
function bindDots(el,f){const tip=$("#tip"),byId=Object.fromEntries(f.map(r=>[r.id,r]));
 el.querySelectorAll(".pt").forEach(g=>{const r=byId[g.dataset.id];
  g.onmousemove=e=>{tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-310)+"px";tip.style.top=(e.clientY+14)+"px";tip.innerHTML=tipHtml(r)};
  g.onmouseleave=()=>tip.style.display="none";
  g.onclick=()=>{const tr=document.getElementById("row-"+r.id);if(tr){tr.scrollIntoView({block:"center"});tr.style.outline="2px solid var(--accent)";setTimeout(()=>tr.style.outline="",1500)}else{$("#q").value=r.color_name;render()}}})}
function chart(f){strip(f);scatter(f)}
function strip(f){const el=$("#strip"),W=Math.max(520,el.clientWidth||900),H=360,m={l:54,r:12,t:12,b:34},pw=W-m.l-m.r,ph=H-m.t-m.b;
 const cls=CLS.filter(c=>sel.has(c)),cw=pw/Math.max(1,cls.length),ys=v=>m.t+ph-(lg(v)+1)/3*ph;
 const pts=f.filter(r=>r.td!=null);let s=`<svg width="${W}" height="${H}" role="img" aria-label="색 분류별 TD 분포">`;
 TDT.forEach(v=>{const y=ys(v);s+=`<line x1="${m.l}" x2="${W-m.r}" y1="${y}" y2="${y}" stroke="var(--grid)"/><text x="${m.l-8}" y="${y+4}" text-anchor="end">${v}</text>`});
 s+=`<text x="12" y="${m.t+ph/2}" transform="rotate(-90 12 ${m.t+ph/2})" text-anchor="middle">TD (mm)</text>`;
 cls.forEach((c,i)=>{const cx=m.l+cw*(i+.5),n=pts.filter(r=>r.color_class===c).length,np=pts.filter(r=>r.color_class===c&&r.min_price_per_kg!=null).length;
  s+=`<text x="${cx}" y="${H-14}" text-anchor="middle" style="fill:var(--ink)">${c} ${CLS_KO[c]}</text><text x="${cx}" y="${H-2}" text-anchor="middle">${n}개 · 가격 ${np}</text>`;
  if(i>0)s+=`<line x1="${m.l+cw*i}" x2="${m.l+cw*i}" y1="${m.t}" y2="${m.t+ph}" stroke="var(--grid)"/>`});
 const order=[...pts].sort((a,b)=>(a.min_price_per_kg!=null)-(b.min_price_per_kg!=null));
 order.forEach(r=>{const i=cls.indexOf(r.color_class);if(i<0)return;s+=dotSvg(r,m.l+cw*(i+.5)+hashJ(r.id)*cw*0.7,ys(r.td))});
 s+="</svg>";el.innerHTML=s;bindDots(el,f)}
function scatter(f){const el=$("#chart"),W=Math.max(520,el.clientWidth||900),H=320,m={l:64,r:16,t:10,b:40},pw=W-m.l-m.r,ph=H-m.t-m.b;
 const pts=f.filter(r=>r.td!=null&&r.min_price_per_kg!=null);
 if(!pts.length){el.innerHTML=`<p class="muted">조건에 맞는 필라멘트 중 TD와 가격이 모두 있는 것이 없습니다.</p>`;return}
 const xs=v=>m.l+(lg(v)+1)/3*pw,pv=pts.map(r=>r.min_price_per_kg).sort((a,b)=>a-b),cap=pv[Math.floor(pv.length*0.97)]||pv[pv.length-1];
 const top=Math.max(10000,Math.ceil(cap*1.1/10000)*10000),ys=v=>m.t+ph-(Math.min(v,top)/top)*ph;
 let s=`<svg width="${W}" height="${H}" role="img" aria-label="TD와 kg당 가격 산점도">`;
 for(let i=0;i<=4;i++){const v=top*i/4,y=ys(v);s+=`<line x1="${m.l}" x2="${W-m.r}" y1="${y}" y2="${y}" stroke="var(--grid)"/><text x="${m.l-8}" y="${y+4}" text-anchor="end">${(v/10000).toLocaleString()}만</text>`}
 TDT.forEach(v=>s+=`<text x="${xs(v)}" y="${m.t+ph+16}" text-anchor="middle">${v}</text>`);
 s+=`<text x="${m.l+pw/2}" y="${H-4}" text-anchor="middle">TD (mm, 로그 눈금)</text><text x="14" y="${m.t+ph/2}" transform="rotate(-90 14 ${m.t+ph/2})" text-anchor="middle">kg당 가격 (원)</text>`;
 pts.forEach(r=>s+=dotSvg(r,xs(r.td),ys(r.min_price_per_kg)));
 if(pv[pv.length-1]>top)s+=`<text x="${W-m.r}" y="${m.t+10}" text-anchor="end">${won(top)} 넘는 점은 맨 위에 표시</text>`;
 s+="</svg>";el.innerHTML=s;bindDots(el,f)}
function table(f){const k=sortKey;f=[...f].sort((a,b)=>{const x=a[k],y=b[k];if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;return(typeof x==="number"?x-y:String(x).localeCompare(String(y),"ko"))*sortDir});
 $("#cnt").textContent=`${f.length}개`;
 $("#tbl thead").innerHTML="<tr>"+COLS.map(([c,l])=>`<th data-k="${c}" aria-sort="${c===k?(sortDir>0?"ascending":"descending"):"none"}">${l}</th>`).join("")+"</tr>";
 $("#tbl thead").querySelectorAll("th").forEach(th=>th.onclick=()=>{const c=th.dataset.k;sortDir=(c===sortKey)?-sortDir:1;sortKey=c;table(filtered())});
 $("#tbl tbody").innerHTML=f.slice(0,1500).map(r=>`<tr id="row-${esc(r.id)}"><td>${r.color_class}</td><td style="white-space:nowrap"><span class="sw" style="background:${esc(r.hex)}"></span> <span class="muted">${esc(r.hex)}</span></td><td>${esc(r.brand)}</td><td>${esc(r.material)}</td><td>${esc(r.product)}</td><td>${esc(r.color_name)}</td><td class="num">${r.td??""}</td><td class="muted">${esc(r.td_source)}</td><td class="num">${r.min_price_url?`<a href="${esc(safeUrl(r.min_price_url))}" target="_blank" rel="noopener">${won(r.min_price_krw)}</a>`:""}</td><td class="num">${won(r.min_price_per_kg)}</td><td>${esc(r.min_price_mall)}</td><td>${esc(r.domestic_stock)}</td><td class="num">${r.offer_count||""}${r.offers&&r.offers.length?`<details><summary>보기</summary>${r.offers.map(o=>`<div><a href="${esc(safeUrl(o.url))}" target="_blank" rel="noopener">${esc(o.mall)}</a> ${won(o.price_krw)} · ${esc(o.stock)}</div>`).join("")}</details>`:""}</td></tr>`).join("")+(f.length>1500?`<tr><td colspan="13" class="muted">처음 1,500개만 보여 줍니다. 조건을 좁혀 보세요.</td></tr>`:"")}
render();addEventListener("resize",()=>chart(filtered()));
</script></body></html>
"""
