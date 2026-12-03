const $ = (id) => document.getElementById(id);
let allMenu = [], activeCategory = "All", adminToken = null;

$("year").textContent = new Date().getFullYear();
$("menuToggle").addEventListener("click", () => $("mainNav").classList.toggle("open"));
document.querySelectorAll("#mainNav a").forEach(a => a.addEventListener("click",()=> $("mainNav").classList.remove("open")));

async function loadMenu(){
  try{
    const r=await fetch("/api/menu"); allMenu=await r.json();
    $("dashMenuCount").textContent=allMenu.length;
    const cats=["All",...new Set(allMenu.map(x=>x.category))];
    $("categoryTabs").innerHTML=cats.map(c=>`<button data-cat="${escapeHtml(c)}" class="${c==="All"?"active":""}">${c==="All"?"All items":escapeHtml(c)}</button>`).join("");
    $("categoryTabs").querySelectorAll("button").forEach(b=>b.addEventListener("click",()=>{
      activeCategory=b.dataset.cat;
      $("categoryTabs").querySelectorAll("button").forEach(x=>x.classList.toggle("active",x===b));
      renderMenu();
    }));
    $("entryProduct").innerHTML=allMenu.map(p=>`<option value="${escapeHtml(p.name)}">${escapeHtml(p.name)} · ₹${p.price}</option>`).join("");
    renderMenu();
  }catch(e){$("menuGrid").innerHTML="<p>Menu is temporarily unavailable. Please call the cafe.</p>";}
}
function renderMenu(){
  const q=$("menuSearch").value.trim().toLowerCase();
  const filtered=allMenu.filter(p=>(activeCategory==="All"||p.category===activeCategory)&&(`${p.name} ${p.category}`).toLowerCase().includes(q));
  $("menuCount").textContent=`${filtered.length} menu items`;
  $("menuGrid").innerHTML=filtered.map(p=>`<article class="menu-card"><div class="menu-card-top"><h3>${escapeHtml(p.name)}</h3><span class="price">₹${p.price}</span></div><small>${escapeHtml(p.category)}</small><div style="margin-top:13px"><span class="tag">${escapeHtml(p.type)}</span></div></article>`).join("") || "<p>No matching menu items. Try another search.</p>";
}
$("menuSearch").addEventListener("input",renderMenu);
function escapeHtml(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}

function openModal(){ $("ownerModal").classList.add("open"); $("ownerModal").setAttribute("aria-hidden","false");}
function closeModal(){ $("ownerModal").classList.remove("open"); $("ownerModal").setAttribute("aria-hidden","true");}
$("ownerOpen").addEventListener("click",openModal);
$("ownerClose").addEventListener("click",closeModal);
$("ownerModal").addEventListener("click",e=>{if(e.target===$("ownerModal"))closeModal();});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeModal();});
$("entryDate").value=new Date().toISOString().slice(0,10);

$("loginBtn").addEventListener("click",async()=>{
  $("loginMessage").textContent="Signing in…";
  try{
    const r=await fetch("/api/admin/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:$("adminPassword").value})});
    const d=await r.json(); if(!r.ok)throw new Error(d.detail||"Unable to sign in.");
    adminToken=d.token; $("loginPanel").hidden=true; $("dashboardPanel").hidden=false; await loadRecords();
  }catch(e){$("loginMessage").textContent=e.message;}
});
$("logoutBtn").addEventListener("click",()=>{adminToken=null;$("dashboardPanel").hidden=true;$("loginPanel").hidden=false;$("adminPassword").value="";$("loginMessage").textContent="You have signed out.";});
function authHeaders(){return {"Content-Type":"application/json","Authorization":`Bearer ${adminToken}`};}
$("saveEntry").addEventListener("click",async()=>{
  const body={business_date:$("entryDate").value,product_name:$("entryProduct").value,orders:Number($("entryOrders").value),stock_on_hand:$("entryStock").value===""?null:Number($("entryStock").value),notes:$("entryNotes").value};
  $("entryMessage").textContent="Saving…";
  try{
    const r=await fetch("/api/admin/daily-input",{method:"POST",headers:authHeaders(),body:JSON.stringify(body)});
    const d=await r.json();if(!r.ok)throw new Error(d.detail||"Could not save.");
    $("entryMessage").textContent="Saved. This record is now available to the operations assistant.";
    $("entryOrders").value=0;$("entryStock").value="";$("entryNotes").value="";await loadRecords();
  }catch(e){$("entryMessage").textContent=e.message;}
});
async function loadRecords(){
  const r=await fetch("/api/admin/summary",{headers:authHeaders()});
  const d=await r.json();if(!r.ok)throw new Error(d.detail||"Unable to load records.");
  const rows=d.daily_inputs||[];
  $("recordsTable").innerHTML=rows.length?`<table><thead><tr><th>DATE</th><th>PRODUCT</th><th>ORDERS</th><th>STOCK ON HAND</th></tr></thead><tbody>${rows.slice(0,25).map(x=>`<tr><td>${escapeHtml(x.business_date)}</td><td>${escapeHtml(x.product_name)}</td><td>${x.orders}</td><td>${x.stock_on_hand??"Not entered"}</td></tr>`).join("")}</tbody></table>`:"No daily observations have been entered yet.";
}
$("refreshRecords").addEventListener("click",()=>loadRecords().catch(e=>$("recordsTable").textContent=e.message));
$("saveStock").addEventListener("click",async()=>{
  const body={ingredient:$("stockIngredient").value.trim(),quantity:Number($("stockQuantity").value),unit:$("stockUnit").value.trim()};
  $("stockMessage").textContent="Saving…";
  try{
    if(!body.ingredient||!$("stockQuantity").value||!body.unit)throw new Error("Enter ingredient, quantity and unit.");
    const r=await fetch("/api/admin/stock",{method:"POST",headers:authHeaders(),body:JSON.stringify(body)});
    const d=await r.json();if(!r.ok)throw new Error(d.detail||"Could not save stock.");
    $("stockMessage").textContent="Stock count saved.";$("stockIngredient").value="";$("stockQuantity").value="";$("stockUnit").value="";await loadRecords();
  }catch(e){$("stockMessage").textContent=e.message;}
});
function addBubble(text,who){const el=document.createElement("div");el.className=`chat-bubble ${who}`;el.textContent=text;$("chatLog").appendChild(el);$("chatLog").scrollTop=$("chatLog").scrollHeight;}
$("chatForm").addEventListener("submit",async e=>{
  e.preventDefault();const message=$("chatInput").value.trim();if(!message)return;
  addBubble(message,"user");$("chatInput").value="";$("chatMessage").textContent="Checking verified records…";
  try{
    const r=await fetch("/api/admin/chat",{method:"POST",headers:authHeaders(),body:JSON.stringify({message})});
    const d=await r.json();if(!r.ok)throw new Error(d.detail||"Assistant unavailable.");
    addBubble(d.reply,"bot");$("chatMessage").textContent="";
  }catch(err){addBubble(err.message,"bot");$("chatMessage").textContent="";}
});
loadMenu();

// Recipe/BOM and transparent seven-day baseline forecasting
function renderRecipes(rows){
  const el=$("recipeList");
  el.innerHTML=rows&&rows.length?`<table><thead><tr><th>PRODUCT</th><th>INGREDIENT</th><th>QTY / UNIT</th><th>STATUS</th></tr></thead><tbody>${rows.map(x=>`<tr><td>${escapeHtml(x.product_name)}</td><td>${escapeHtml(x.ingredient)}</td><td>${x.quantity} ${escapeHtml(x.unit)}</td><td>${x.verified?"Verified":"Unverified"}</td></tr>`).join("")}</tbody></table>`:"No recipe entries yet.";
}
const originalLoadRecords=loadRecords;
loadRecords=async function(){
  await originalLoadRecords();
  const r=await fetch("/api/admin/summary",{headers:authHeaders()});
  const d=await r.json();if(!r.ok)throw new Error(d.detail||"Unable to load dashboard records.");
  $("stockList").innerHTML=d.stock&&d.stock.length?d.stock.map(x=>`<div>${escapeHtml(x.ingredient)}: <b>${x.quantity} ${escapeHtml(x.unit)}</b></div>`).join(""):"No stock counts entered yet.";
  renderRecipes(d.recipes||[]);
};
$("recipeProduct").innerHTML="";
// Menu may load asynchronously; populate both recipe and sales selectors together.
const previousLoadMenu=loadMenu;
loadMenu=async function(){await previousLoadMenu();if($("recipeProduct"))$("recipeProduct").innerHTML=allMenu.map(p=>`<option value="${escapeHtml(p.name)}">${escapeHtml(p.name)}</option>`).join("");};
$("saveRecipe").addEventListener("click",async()=>{
  const body={product_name:$("recipeProduct").value,ingredient:$("recipeIngredient").value.trim(),quantity:Number($("recipeQuantity").value),unit:$("recipeUnit").value.trim(),verified:$("recipeVerified").checked};
  $("recipeMessage").textContent="Saving…";
  try{if(!body.ingredient||!$("recipeQuantity").value||!body.unit)throw new Error("Enter ingredient, quantity and unit.");const r=await fetch("/api/admin/recipe",{method:"POST",headers:authHeaders(),body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.detail||"Could not save recipe.");$("recipeMessage").textContent="Recipe ingredient saved.";$("recipeIngredient").value="";$("recipeQuantity").value="";$("recipeUnit").value="";$("recipeVerified").checked=false;await loadRecords();}catch(e){$("recipeMessage").textContent=e.message;}
});
$("runForecast").addEventListener("click",async()=>{
  $("forecastMessage").textContent="Calculating from owner-entered POS records…";
  try{const r=await fetch("/api/admin/forecast",{headers:authHeaders()});const d=await r.json();if(!r.ok)throw new Error(d.detail||"Forecast unavailable.");
    if(!d.ready){$("forecastResults").textContent=d.message;$("forecastMessage").textContent=`Sales dates available: ${d.dates_with_sales}`;return;}
    let html=`<div class="forecast-note"><b>Method:</b> ${escapeHtml(d.method)}<br><b>Coverage:</b> ${escapeHtml(d.date_range.from)} to ${escapeHtml(d.date_range.to)} (${d.dates_with_sales} dates)</div>`;
    html+='<b>Estimated product demand for 7 days</b><table><thead><tr><th>PRODUCT</th><th>AVG / DAY</th><th>7-DAY UNITS</th></tr></thead><tbody>'+d.products.map(x=>`<tr><td>${escapeHtml(x.product)}</td><td>${x.average_daily_units}</td><td>${x.estimated_7_day_units}</td></tr>`).join('')+'</tbody></table>';
    html+='<b>Ingredient purchase estimate</b>';
    html+=d.purchase_plan.length?'<table><thead><tr><th>INGREDIENT</th><th>EST. NEED</th><th>STOCK</th><th>EST. BUY</th></tr></thead><tbody>'+d.purchase_plan.map(x=>`<tr><td>${escapeHtml(x.ingredient)}</td><td>${x.estimated_7_day_need} ${escapeHtml(x.unit)}</td><td>${x.current_stock} ${escapeHtml(x.unit)}</td><td><b>${x.estimated_purchase_quantity} ${escapeHtml(x.unit)}</b></td></tr>`).join('')+'</tbody></table>':'<p>No purchase quantities can be calculated yet. Add verified recipes and matching current stock counts.</p>';
    if(d.blockers.length)html+=`<div class="forecast-note warning"><b>Items not calculated:</b><br>${d.blockers.map(escapeHtml).join('<br>')}</div>`;
    html+=`<div class="forecast-note warning">${escapeHtml(d.warning)}</div>`;
    $("forecastResults").innerHTML=html;$("forecastMessage").textContent="Estimate generated. Review all warnings before acting.";
  }catch(e){$("forecastMessage").textContent=e.message;}
});
// Re-run menu hydration after wiring the extended recipe selector.
loadMenu();
