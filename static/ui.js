"use strict";
const main = document.querySelector("#main");
const nav = document.querySelector("#nav");
const message = document.querySelector("#message");
const statuses = ["Received", "Preparing", "Out for delivery", "Delivered"];
let me = {};
let paintId = 0;
let noticeTimer;
let paymentQuote;
const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[ch]);
const dollars = cents => new Intl.NumberFormat("en-US", {style:"currency",currency:"USD"}).format(cents/100);
const timestamp = seconds => new Date(seconds*1000).toLocaleString([], {dateStyle:"medium",timeStyle:"short"});
const clock = seconds => new Date(seconds*1000).toLocaleTimeString([], {hour:"numeric",minute:"2-digit"});
const page = () => location.hash.slice(1) || "menu";
const go = target => {
  if (page()===target) return render();
  location.hash=target;
};
const btn = (title, action, id="", extra="") => `<button type="button" data-action="${action}" data-id="${esc(id)}" ${extra}>${esc(title)}</button>`;
const link = (title, target) => `<a class="button secondary" href="#${target}">${title}</a>`;
const input = (label,name,value="",attributes="required") =>
  `<label>${label}<input name="${name}" value="${esc(value)}" ${attributes}></label>`;
const checked = (label,name,value) => `<label><input type="checkbox" name="${name}" ${value?"checked":""}> ${label}</label>`;
const form = (kind,body,button,id="") => `<form data-form="${kind}" data-id="${esc(id)}">${body}<button>${button}</button></form>`;
const panel = content => `<section class="panel">${content}</section>`;
const moneyInput = (label,name,value="",required=true) =>
  input(label,name,value,`type="number" inputmode="decimal" min="0" max="1000000" step=".01" ${required?"required":""}`);
const cents = value => value==="" || value===null ? null : Math.round(Number(value)*100);
const formData = node => new FormData(node);
const values = node => Object.fromEntries(formData(node));
const empty = text => `<p class="muted">${text}</p>`;

function notice(text) {
  clearTimeout(noticeTimer);
  message.textContent=text;
  noticeTimer=setTimeout(()=>message.textContent="",5500);
}

async function api(path, data) {
  const response=await fetch("/api"+path, data===undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)
  });
  const result=await response.json();
  if (!response.ok) throw new Error(result.error || "The request failed.");
  return result;
}

function navigation(current) {
  let items=[["Menu","menu"]];
  if (!me.id) items.push(["Sign in","login"],["Create account","register"]);
  if (me.role==="customer") items.push(["Cart","cart"],["My orders","orders"]);
  if (me.role==="kitchen") items=[["Kitchen tickets","orders"]];
  if (me.role==="delivery") items=[["My deliveries","orders"]];
  if (me.role==="manager") items=[["Manage menu","manage-menu"],["Coupons","coupons"]];
  if (me.role==="administrator") items=[["Staff accounts","staff"],["Audit log","audit"]];
  nav.innerHTML=items.map(([title,target])=>`<a href="#${target}" ${current===target?'aria-current="page"':""}>${title}</a>`).join("")
    +(me.id?btn("Sign out","logout","","class=secondary"):"");
}

async function menuView() {
  const items=await api("/menu");
  const card=item=>`<article class="card menu-card" data-reveal>
    <div class="menu-photo"><img src="${esc(item.image)}" alt="${esc(item.name)}" loading="lazy" decoding="async" width="1040" height="1040"></div>
    <div class="inside">
      <div class="menu-card-title"><h3>${esc(item.name)}</h3><span class="price">${dollars(item.price)}</span></div>
      <p class="menu-description">${esc(item.description)}</p>
      <details><summary>Ingredients &amp; allergen notes</summary>
        <p>${esc(item.ingredients)}</p><p class="muted">${esc(item.allergens)}</p>
      </details>
      <details><summary>Reviews (${item.reviews.length})</summary>
        ${item.reviews.map(r=>`<p><strong>${r.rating}/5</strong> ${esc(r.comment)}</p>`).join("")||empty("No reviews yet.")}
      </details>
      ${!me.id || me.role==="customer"?btn("Add to cart","add",item.id,'class="menu-add"'):""}
    </div></article>`;
  const section=(category,id,title)=>`<section class="menu-section" id="${id}" aria-labelledby="${id}-heading">
    <div class="menu-section-heading"><h2 id="${id}-heading" tabindex="-1">${title}</h2></div>
    <div class="grid menu-grid">${items.filter(item=>item.category===category).map(card).join("")||empty("No items available.")}</div></section>`;
  return `<section class="menu-hero" aria-labelledby="hero-heading">
    <img class="hero-photo" src="/static/menu-hero.jpg" width="1448" height="1086" alt="" fetchpriority="high">
    <div class="hero-content"><h1 id="hero-heading">Taste the<br><em>extraordinary.</em></h1>
      <p>Mutant-inspired dishes and drinks, freshly prepared and delivered to your door.</p>
      <div class="hero-actions">
        <a class="button" href="#dishes" data-action="jump" data-id="dishes">Explore dishes <span aria-hidden="true">↓</span></a>
        <a class="button secondary" href="#drinks" data-action="jump" data-id="drinks">Explore drinks <span aria-hidden="true">↓</span></a>
      </div>
    </div>
  </section>
  <nav class="menu-sections" aria-label="Menu sections">
    <a href="#dishes" data-action="jump" data-id="dishes">Dishes</a>
    <a href="#drinks" data-action="jump" data-id="drinks">Drinks</a>
  </nav>
  <p class="allergen-context">Allergen notes are based on the listed ingredients. Check with the kitchen for complete details and cross-contact information.</p>
  ${section("dish","dishes","Monster dishes")}
  ${section("drink","drinks","Mutant drinks")}`;
}

let revealObserver;
function observeMenuCards() {
  revealObserver?.disconnect();
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  revealObserver = new IntersectionObserver(entries=>{
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("arrived");
      revealObserver.unobserve(entry.target);
    }
  }, {threshold:0.14});
  main.querySelectorAll("[data-reveal]").forEach(card=>revealObserver.observe(card));
}

function authView(register) {
  const body=register?input("Full name","name","",'maxlength="100" autocomplete="name" required'):"";
  return `<div class="narrow"><h1>${register?"Create an account":"Sign in"}</h1>${panel(form(register?"register":"login",
    body+input(register?"Phone number":"Phone number or staff username","login","",'autocomplete="username" required')+
    (register?input("Delivery address","address","",'maxlength="300" autocomplete="street-address" required'):"")+
    input("Password","password","",`type="password" autocomplete="${register?"new-password":"current-password"}" required`),
    register?"Create account":"Sign in"))}</div>`;
}

function checkoutFields(order={}) {
  const method=order.method;
  const address=order.address ?? me.address;
  return input("Delivery address","address",address,'maxlength="300" required')+
    input("Coupon code","coupon",order.coupon,'maxlength="32" placeholder="Optional"')+
    (method? "" : '<label>Payment method<select name="method"><option value="cash">Cash on delivery</option><option value="online">Online payment (sandbox)</option></select></label>')+
    (method==="online"?"":`<div id="cash-field">${moneyInput("Cash you will hand over","cash",order.cash==null?"":order.cash/100,false)}</div>`);
}

const quantities = items => items.map(i=>`<div class="row line"><span>${esc(i.name)} × ${i.qty}</span><span>${dollars(i.price*i.qty)}</span></div>`).join("");

function quoteCard(quote,action,id="") {
  return `<h2>Review order</h2>${quantities(quote.items)}
    <p>Delivery address <strong>${esc(quote.address)}</strong></p>
    <p>Payment <strong>${quote.method==="cash"?"Cash on delivery":"Online payment (sandbox)"}</strong></p>
    <p>Subtotal ${dollars(quote.subtotal)} · Discount ${dollars(quote.discount)}</p>
    <p class="price">Total ${dollars(quote.total)}</p>
    ${quote.cash!==null?`<p>Cash ${dollars(quote.cash)} · Change due ${dollars(quote.change_due)}</p>`:""}
    ${quote.method==="cash"&&quote.cash===null?empty("Enter the amount you will hand over, then review again.") :
      btn(action==="edit-confirm"?"Confirm changes":quote.method==="cash"?"Confirm order":"Continue to sandbox payment",action,id)}`;
}

async function cartView() {
  const items=await api("/cart");
  if (!items.length) return `<h1>Your cart</h1>${panel(empty("Your cart is empty.")+link("Browse menu","menu"))}`;
  const lines=items.map(item=>`<div class="line"><div class="row"><strong>${esc(item.name)}</strong>
    <span>${dollars(item.price*item.qty)}</span></div>${item.available?"":empty("Currently unavailable")}
    <div class="row">${form("cart",`<label>Quantity<input class="qty" type="number" name="qty" min="1" max="99" value="${item.qty}" required></label>`,
    "Update",item.item_id)}${btn("Remove","remove",item.item_id,"class=secondary")}</div></div>`).join("");
  return `<h1>Your cart</h1><div class="split">${panel(lines)}${panel(form("quote",checkoutFields(),"Review order")+'<div id="quote"></div>')}</div>`;
}

function orderCard(order) {
  const id=order.id;
  const role=me.role;
  let controls="";
  if (role==="customer" && order.status==="Received") {
    controls=`<div class="row">${link("Edit order","edit/"+id)}${btn("Cancel order","cancel",id,"class=secondary")}</div>`;
  }
  if (role==="customer" && !["Received","Cancelled","Delivered"].includes(order.status)) {
    controls=empty("Changes are unavailable after the kitchen accepts the order.");
  }
  if (role==="customer" && order.status==="Delivered") {
    controls=order.items.map(i=>i.rating ? `<p>${esc(i.name)} · Your rating ${i.rating}/5</p>` :
      `<details><summary>Review ${esc(i.name)}</summary>${form("review",
        `<input type="hidden" name="item" value="${i.item_id}"><label>Rating<select name="rating">${[5,4,3,2,1].map(n=>`<option>${n}</option>`).join("")}</select></label>
        <label>Comment<textarea name="comment" maxlength="1000" required></textarea></label>`,"Submit review",id)}</details>`).join("");
  }
  if (role==="kitchen") controls=order.accepted?btn("Complete ticket","complete",id):btn("Accept ticket","accept",id);
  if (role==="delivery") {
    controls=order.status==="Preparing"?btn("Mark out for delivery","dispatch",id):
      `<div class="row">${btn("Share current location","gps",id,"class=secondary")}${btn("Mark delivered","deliver",id,`data-cash="${order.method==="cash"}"`)}</div>`;
  }
  const track=role==="customer"&&order.status!=="Cancelled"?
    `<ol class="timeline">${statuses.map(s=>`<li ${s===order.status?'aria-current="step"':""}>${s}</li>`).join("")}</ol>`:"";
  const address=role!=="kitchen"?`<p>Delivery address <strong>${esc(order.address)}</strong></p>`:"";
  const eta=role!=="kitchen"&&!["Delivered","Cancelled"].includes(order.status)?`<p>Estimated arrival <strong>${clock(order.eta)}</strong></p>`:"";
  const cash=role!=="kitchen"&&order.cash!==null?`<p>Cash ${dollars(order.cash)} · Change due ${dollars(order.change_due)}</p>`:"";
  const activity=role==="customer"?`<details><summary>Order activity</summary>${order.notifications.map(n=>
    `<p>${esc(n.event)} <small>${timestamp(n.created)}</small></p>`).join("")}</details>`:"";
  return panel(`<div class="row"><h3>Order #${id}</h3><span class="status">${esc(order.status)}</span></div>
    ${track}${quantities(order.items)}${address}${eta}${cash}
    ${role!=="kitchen"?`<p class="price">${dollars(order.total)} <small>· ${esc(order.payment_status)}</small></p>`:""}
    ${order.accepted&&role==="kitchen"?`<p>Accepted ${timestamp(order.accepted)}</p>`:""}${activity}${controls}`);
}

async function orderView() {
  const title={customer:"My orders", kitchen:"Kitchen tickets", delivery:"My deliveries"}[me.role];
  const orders=await api("/orders");
  return `<div class="row"><h1>${title}</h1>${btn("Refresh","refresh","","class=secondary")}</div>${orders.map(orderCard).join("")||empty("There are no orders in this view.")}`;
}

async function editView(id) {
  const [orders,menu]=await Promise.all([api("/orders"),api("/menu")]);
  const order=orders.find(o=>o.id===Number(id));
  if (!order || order.status!=="Received") return `<h1>Order unavailable for editing</h1>${link("My orders","orders")}`;
  const items=new Map(menu.map(m=>[m.id,{item_id:m.id,name:m.name,price:m.price,qty:0}]));
  for (const item of order.items) items.set(item.item_id,item);
  const fields=[...items.values()].map(i=>`<label class="row line"><span>${esc(i.name)} · ${dollars(i.price)}</span>
    <input aria-label="Quantity for ${esc(i.name)}" class="qty" type="number" name="item-${i.item_id}" min="0" max="99" value="${i.qty}" required></label>`).join("");
  return `<h1>Edit order #${order.id}</h1><div class="split">${panel(form("edit-quote",fields+checkoutFields(order),"Review changes",order.id))}
    <section class="panel" id="quote">${empty("Review the updated items, total, and payment details here.")}</section></div>`;
}

async function sandboxView(token) {
  const checkout=await api("/sandbox/"+token);
  const body=checkout.status==="Pending"?
    `<p>Test total <strong>${dollars(checkout.total)}</strong></p><p>Choose a simulated payment result. No card details are required.</p>
    <div class="row">${btn("Approve test payment","approve",token)}${btn("Decline test payment","decline",token,"class=secondary")}</div>`:
    `<p>${checkout.status==="Declined"?"The test payment was declined. Your cart is available to retry.":"The sandbox payment was approved."}</p>
    ${checkout.order_id?link("Track order","orders"):link("Back to cart","cart")}`;
  return `<div class="narrow"><h1>Sandbox checkout</h1>${panel(body)}</div>`;
}

function disclosure(title,body) {
  return panel(`<details><summary>${esc(title)}</summary>${body}</details>`);
}

async function manageMenu() {
  const [items,images]=await Promise.all([api("/manage/menu"),api("/manage/menu-images")]);
  const editor=item=>form("menu-manage",
    input("Dish name","name",item.name)+input("Description","description",item.description)+
    moneyInput("Price in USD","price",item.price?item.price/100:"")+
    input("Ingredients","ingredients",item.ingredients)+input("Allergens","allergens",item.allergens)+
    `<label>Category<select name="category">
      <option value="dish" ${item.category==="dish"?"selected":""}>Dishes</option>
      <option value="drink" ${item.category==="drink"?"selected":""}>Drinks</option>
    </select></label>
    <label>Image<select name="image">${images.map(asset=>`<option value="${esc(asset.image)}"
      ${asset.image===item.image?"selected":""}>${esc(asset.name)}</option>`).join("")}</select></label>`+
    checked("Available on the menu","available",item.available),"Save menu item",item.id||0);
  return `<h1>Manage menu</h1><div class="narrow">${disclosure("Add a menu item",editor({available:true}))}
    ${items.map(i=>disclosure(i.name+(i.available?"":" · Hidden"),editor(i))).join("")}</div>`;
}

async function manageCoupons() {
  const coupons=await api("/manage/coupons");
  const editor=c=>form("coupon-manage",
    input("Code","code",c.code,c.code?"readonly":"required maxlength=32")+
    input("Discount percentage","percent",c.percent,'type="number" min="1" max="100" required')+
    input("Expiry date","expires",c.expires,'type="date" required')+
    checked("Active","active",c.active),"Save coupon",c.code||"");
  return `<h1>Discount coupons</h1><div class="narrow">${disclosure("Create a coupon",editor({active:true}))}
    ${coupons.map(c=>disclosure(c.code+(c.active?"":" · Inactive"),editor(c))).join("")}</div>`;
}

async function manageStaff() {
  const staff=await api("/admin/staff");
  const editor=s=>form("staff-manage",
    input("Name","name",s.name)+input("Username","login",s.login)+
    `<label>Role<select name="role">${["kitchen","delivery","manager","administrator"].map(r=>`<option ${s.role===r?"selected":""}>${r}</option>`).join("")}</select></label>`+
    input(s.id?"New password (optional)":"Password","password","",`type="password" minlength="8" autocomplete="new-password" ${s.id?"":"required"}`)+
    checked("Active","active",s.active),"Save staff account",s.id||0);
  return `<h1>Staff accounts</h1><div class="narrow">${disclosure("Create a staff account",editor({active:true}))}
    ${staff.map(s=>disclosure(s.name+" · "+s.role+(s.active?"":" · Inactive"),editor(s))).join("")}</div>`;
}

async function auditView() {
  const log=await api("/admin/audit");
  return `<h1>Audit log</h1>${panel(log.map(a=>`<div class="line"><strong>${esc(a.action)}</strong> · ${esc(a.target)}<br>
    <small>${esc(a.actor)} · ${timestamp(a.occurred)}</small></div>`).join("")||empty("No staff actions recorded."))}`;
}

async function render() {
  const generation=++paintId;
  const current=page();
  try {
    me=await api("/me");
    if (generation!==paintId) return;
    navigation(current);
    const [route,id]=current.split("/");
    const views={
      menu:menuView, dishes:menuView, drinks:menuView, login:()=>authView(false), register:()=>authView(true),
      cart:cartView, orders:orderView, edit:()=>editView(id), sandbox:()=>sandboxView(id),
      "manage-menu":manageMenu,coupons:manageCoupons,staff:manageStaff,audit:auditView
    };
    const html=await (views[route]||menuView)();
    if (generation!==paintId) return;
    main.innerHTML=html;
    revealObserver?.disconnect();
    if (route==="menu" || route==="dishes" || route==="drinks") {
      observeMenuCards();
      document.getElementById(route)?.scrollIntoView();
    }
  } catch (error) {
    if (generation===paintId) main.innerHTML=`<h1>Unable to open this page</h1><p>${esc(error.message)}</p>${link("Return to menu","menu")}`;
  }
}

main.addEventListener("input",event=>{
  const target=event.target.closest('form[data-form="quote"],form[data-form="edit-quote"]');
  if (target) {
    paymentQuote=undefined;
    document.querySelector("#quote").textContent="";
    const cash=target.querySelector("#cash-field");
    if (cash && target.elements.method) cash.hidden=target.elements.method.value==="online";
  }
});

function orderPayload(node) {
  const data=values(node);
  return {...data, cash:cents(data.cash??null),items:Object.entries(data)
    .filter(([key,value])=>key.startsWith("item-")&&Number(value)>0)
    .map(([key,value])=>({item_id:Number(key.slice(5)),qty:Number(value)}))};
}

document.addEventListener("submit",async event=>{
  const node=event.target.closest("form[data-form]");
  if (!node) return;
  event.preventDefault();
  const button=event.submitter || node.querySelector("button");
  button.disabled=true;
  const kind=node.dataset.form;
  const id=node.dataset.id;
  const data=values(node);
  try {
    if (kind==="login"||kind==="register") {
      const user=await api("/"+kind,data);
      return go(({customer:"menu",manager:"manage-menu",administrator:"staff"})[user.role]||"orders");
    }
    if (kind==="quote"||kind==="edit-quote") {
      const payload=orderPayload(node);
      const quote=await api(kind==="quote"?"/quote":`/orders/${id}/quote`,payload);
      const quoteTarget=document.querySelector("#quote");
      if (!quoteTarget || !node.isConnected || JSON.stringify(payload)!==JSON.stringify(orderPayload(node))) return;
      paymentQuote={payload,quote,key:globalThis.crypto?.randomUUID?.()||Date.now()+"-"+Math.random()};
      quoteTarget.innerHTML=quoteCard(quote,kind==="quote"?"checkout":"edit-confirm",id);
      return;
    }
    if (kind==="cart") await api("/cart",{item:Number(id),qty:Number(data.qty)});
    if (kind==="review") await api(`/orders/${id}/review`,{...data,rating:Number(data.rating),item:Number(data.item)});
    if (kind==="menu-manage") await api("/manage/menu",{...data,id:Number(id),price:cents(data.price),available:data.available==="on"});
    if (kind==="coupon-manage") await api("/manage/coupons",{...data,editing:!!id,percent:Number(data.percent),active:data.active==="on"});
    if (kind==="staff-manage") await api("/admin/staff",{...data,id:Number(id),active:data.active==="on"});
    notice("Changes saved.");
    await render();
  } catch(error) {
    notice(error.message);
  } finally {
    button.disabled=false;
  }
});

function getLocation() {
  return new Promise((resolve,reject)=>{
    if (!navigator.geolocation) return reject(new Error("Device location is unavailable."));
    navigator.geolocation.getCurrentPosition(resolve,()=>reject(new Error("Location is unavailable. The current ETA remains visible.")),
      {timeout:8000,maximumAge:0});
  });
}

document.addEventListener("click",async event=>{
  const target=event.target.closest("[data-action]");
  if (!target) return;
  event.preventDefault();
  const {action,id}=target.dataset;
  if (action==="jump") {
    const section=document.getElementById(id);
    section?.querySelector("h2")?.focus({preventScroll:true});
    section?.scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
    return;
  }
  target.disabled=true;
  try {
    if (action==="logout") {
      await api("/logout",{});
      paymentQuote=undefined;
      return go("menu");
    }
    if (action==="add") {
      if (!me.id) return go("login");
      await api("/cart",{item:Number(id),increment:true});
      target.classList.remove("added");
      void target.offsetWidth;
      target.classList.add("added");
      return notice("Added to your cart.");
    }
    if (action==="remove") await api("/cart",{item:Number(id),qty:0});
    if (action==="checkout"||action==="edit-confirm") {
      if (!paymentQuote) return notice("Review the order first.");
      const {payload,quote,key}=paymentQuote;
      if (action==="edit-confirm") {
        const result=await api(`/orders/${id}/edit`,{...payload,approved_quote:quote,key});
        if (result.checkout) return go("sandbox/"+result.checkout);
        notice("Your order has been updated.");
        return go("orders");
      }
      const result=await api("/checkout",{...payload,approved_quote:quote,key});
      if (result.checkout) return go("sandbox/"+result.checkout);
      notice("Your order was received.");
      return go("orders");
    }
    if (action==="approve"||action==="decline") {
      const result=await api("/sandbox/"+id,{decision:action});
      if (result.order_id) return go("orders");
    }
    if (action==="gps") {
      const {coords}=await getLocation();
      await api(`/orders/${id}/location`,{latitude:coords.latitude,longitude:coords.longitude});
      notice("Location sent.");
    }
    if (["cancel","accept","complete","dispatch","deliver"].includes(action)) {
      if (action==="cancel"&&!window.confirm("Cancel this order?")) return;
      const cash=target.dataset.cash==="true";
      if (action==="deliver"&&cash&&!window.confirm("Confirm cash collected and correct change returned?")) return;
      await api(`/orders/${id}/${action}`,{collected:cash});
      notice(action==="cancel"?"Your order has been cancelled.":"Order updated.");
    }
    await render();
  } catch(error) {
    notice(error.message);
  } finally {
    target.disabled=false;
  }
});

window.addEventListener("hashchange",()=>{
  paymentQuote=undefined;
  window.scrollTo(0,0);
  render();
});
setInterval(()=>{
  if (page()==="orders" && !document.hidden && !main.querySelector("details[open],button:disabled")) render();
},8000);
render();
