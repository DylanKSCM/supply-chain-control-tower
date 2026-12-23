/* ============================================================================
   Single-file dashboard kit: motion
   Paste into a script tag at the end of the page body, then call DashMotion.init().
   Plain JS, no libraries, works from file://. Respects prefers-reduced-motion
   and html.dash-lite.

   DashMotion.init(opts)          ambient light, entrance stagger, count-ups, typed
                                  titles, stretchy ink under every [data-ink] group
   DashMotion.swap(el, html, dir) blur-through content change (tabs / views / pages)
   DashMotion.enter(root)         staggered blur-in of the blocks inside root
   DashMotion.countUp(root)       animate every [data-count="1234"] from 0
   DashMotion.bars(root)          fill every .pf[data-w="83"] from 0
   DashMotion.typeIn(el, text)    type a title in
   DashMotion.ink(group)          stretchy highlight that follows the .active/.on child
   DashMotion.punch(root,{selector}) big-page entrance after load (adapter @punch; see 6.)
   ============================================================================ */
(function(){
"use strict";
const RM=matchMedia("(prefers-reduced-motion: reduce)").matches;
const lite=()=>document.documentElement.classList.contains("dash-lite");
const EASE="cubic-bezier(.16,1,.3,1)",SPRING="cubic-bezier(.34,1.56,.64,1)";
const LEAD="cubic-bezier(.22,.9,.3,1)",TRAIL="cubic-bezier(.6,0,.2,1)";
/* Blocks that arrive one after another. Containers only — never table rows. */
const BLOCKS=".hdr,.fbar,.stit,.c4g>.cd,.kg>.cd,.cd,.glass,.tw,.tbl-search";

/* 1. Staggered blur-in: top to bottom, 42ms apart, capped so long pages don't drag. */
function enter(root,opts){
  root=root||document;opts=opts||{};
  if(RM)return;
  const seen=new Set(),list=[];
  root.querySelectorAll(opts.selector||BLOCKS).forEach(el=>{
    if(seen.has(el))return;
    for(let p=el.parentElement;p&&p!==root;p=p.parentElement)if(seen.has(p))return; /* parent already animates */
    seen.add(el);list.push(el);
  });
  const blur=!lite(),big=!!opts.big;
  list.forEach((el,i)=>{
    const d=(opts.delay||0)+Math.min(i,big?14:16)*(big?60:42);el._dashD=d;
    if(el.getBoundingClientRect().top>innerHeight*1.5)return;   /* off-screen: just show it */
    const b=blur&&!(big&&el.classList.contains("dash-heavy"));          /* big pages: no blur on giant table panels */
    el.animate([{opacity:0,transform:big?"translateY(28px) scale(.985)":"translateY(16px)",filter:b?"blur(10px)":"blur(0px)"},{opacity:1,transform:"none",filter:"blur(0px)"}],
      {duration:big?700:blur?680:460,delay:d,easing:EASE,fill:"backwards"});
  });
}

/* 2. Count-ups: <span data-count="602">602</span> — final value stays in the markup. */
function countUp(root,animate){
  (root||document).querySelectorAll("[data-count]").forEach(el=>{
    const to=parseFloat(el.dataset.count)||0,dec=+(el.dataset.dec||0),pre=el.dataset.prefix||"",suf=el.dataset.suffix||"";
    const fmt=n=>pre+n.toLocaleString(undefined,{minimumFractionDigits:dec,maximumFractionDigits:dec})+suf;
    if(RM||animate===false||!to){el.textContent=fmt(to);return}
    const blk=el.closest(".cd,.hdr,.glass"),t0=performance.now()+((blk&&blk._dashD)||0)+140,dur=1200;
    let last=el.textContent=fmt(0);
    const tick=t=>{
      if(el.textContent!==last)return;                                          /* the page wrote a new value: stop */
      const p=Math.min(1,Math.max(0,(t-t0)/dur)),e=p>=1?1:1-Math.pow(2,-10*p);last=el.textContent=fmt(to*e);if(p<1)requestAnimationFrame(tick)};
    requestAnimationFrame(tick);
  });
}

/* 3. Typed titles: <h1 data-type>Title</h1> types itself in. */
/* Only bare data-type on a heading or plain text element: pages use data-type="X" as a data attribute
   (e.g. on tbody filter groups), and typing those would wipe their rows. */
const TYPE_SEL=":is(h1,h2,h3,h4,h5,h6,p,span,b,strong)[data-type=\"\"]";
function typeIn(el,text,delay){
  if(!el)return;text=text==null?el.textContent:text;
  if(RM){el.textContent=text;return}
  const n=text.length,d=Math.min(520,90+n*24),t0=performance.now()+(delay||0);
  el.setAttribute("aria-label",text);el.textContent="\u200b";
  const tick=t=>{const p=Math.min(1,Math.max(0,(t-t0)/d)),k=Math.round(n*(1-Math.pow(1-p,2)));el.textContent=text.slice(0,k)||"\u200b";if(p<1)requestAnimationFrame(tick)};
  requestAnimationFrame(tick);
}

/* 4. Blur-through change: old content blurs out (170ms), new content blurs in, staggered. */
/* The sequence number is per element, so swapping two containers at once never drops one of them. */
function swap(el,html,dir,after){
  dir=dir||0;const seq=el._dashSeq=(el._dashSeq||0)+1;
  const commit=out=>{
    if(seq!==el._dashSeq)return;
    if(typeof html==="function")html(el);else el.innerHTML=html;
    enter(el);countUp(el);bars(el);
    el.querySelectorAll(TYPE_SEL).forEach(t=>typeIn(t));
    if(after)after(el);
    if(out)out.cancel();
  };
  el.getAnimations().forEach(a=>a.cancel());
  if(RM||!el.firstElementChild){commit();return}
  const out=el.animate([{opacity:1,filter:"blur(0px)",transform:"none"},{opacity:0,filter:lite()?"blur(0px)":"blur(12px)",transform:`translateX(${-dir*14}px) scale(.99)`}],
    {duration:170,easing:"cubic-bezier(.4,0,1,1)",fill:"forwards"});
  out.onfinish=()=>commit(out);
}

/* Fill-in progress bars: <div class="pf pg" style="width:83%" data-w="83">. The inline width is what
   shows if script never runs or motion is reduced. */
function bars(root){
  if(RM)return;
  (root||document).querySelectorAll(".pf[data-w]").forEach(p=>{p.style.width="0";setTimeout(()=>p.style.width=p.dataset.w+"%",280)});
}

/* 5. Stretchy highlight: a full-size layer cut with clip-path; the edge facing the move
      travels in .36s, the trailing edge in .66s, so it stretches, then catches up. */
function stretch(ink,host,target,instant){
  const vertical=host.scrollHeight>host.clientHeight+4||getComputedStyle(host).flexDirection==="column";
  ink.style.width=host.scrollWidth+"px";ink.style.height=host.scrollHeight+"px";
  const W=host.scrollWidth,H=host.scrollHeight;
  const v={"--pt":target.offsetTop,"--pb":H-target.offsetTop-target.offsetHeight,"--pl":target.offsetLeft,"--pr":W-target.offsetLeft-target.offsetWidth};
  const prev=ink._dashPrev;
  if(instant||RM||!prev){ink.style.transition="none";for(const k in v)ink.style.setProperty(k,v[k]+"px");void ink.offsetWidth;ink.style.transition=""}
  else{
    const fwd=vertical?v["--pt"]>=prev["--pt"]:v["--pl"]>=prev["--pl"];
    const [a,b]=vertical?["--pt","--pb"]:["--pl","--pr"],[c,d]=vertical?["--pl","--pr"]:["--pt","--pb"];
    const lead=fwd?b:a,trail=fwd?a:b;
    ink.style.transition=`${lead} .36s ${LEAD}, ${trail} .66s ${TRAIL}, ${c} .36s ${LEAD}, ${d} .36s ${LEAD}`;
    for(const k in v)ink.style.setProperty(k,v[k]+"px");
  }
  ink._dashPrev=v;
}
function ink(host){
  if(!host||host._dashInk)return;
  host.classList.add("dash-ink-host");
  const el=document.createElement("span");el.className="dash-ink";el.setAttribute("aria-hidden","true");
  const r=getComputedStyle(host.querySelector("button,a")||host).borderRadius;if(r&&r!=="0px")el.style.setProperty("--ink-r",r.split(" ")[0]);
  host.prepend(el);host._dashInk=el;
  const active=()=>host.querySelector(":scope>.active,:scope>.on,:scope>[aria-selected=true]");
  const move=instant=>{const t=active();el.style.opacity=t?1:0;if(t)stretch(el,host,t,instant)};
  move(true);
  new MutationObserver(()=>move(false)).observe(host,{subtree:true,attributes:true,attributeFilter:["class","aria-selected"]});
  addEventListener("resize",()=>move(true));
}

/* 6. Big-page entrance (opt-in; the skin's @punch). On multi-MB pages the normal entrance plays out
      while the page is still loading, so nobody sees it. The skin's CSS keeps the blocks (until html.dash-ready)
      hidden; once the page has loaded and painted, they slide in, the big numbers on screen count up
      (ending on their exact original text), and small cards get a hover lift. */
const NUM=/^(\s*[^\d\s-]{0,2}\s*)(-?\d{1,3}(?:,\d{3})+|-?\d+)(\.\d+)?(\s*(?:%|[KMB]|pts?|x)?\s*)$/;
function bigNums(list){
  const out=[];
  for(const blk of list){
    if(blk.getBoundingClientRect().top>innerHeight*1.2)continue;
    const w=document.createTreeWalker(blk,NodeFilter.SHOW_TEXT);let n,c=0;
    while((n=w.nextNode())&&c++<400){
      const el=n.parentElement;if(!el||el.childElementCount||out.includes(el))continue;
      const m=NUM.exec(el.textContent);if(!m)continue;
      const v=+m[2].replace(/,/g,"");if(!m[3]&&!m[2].includes(",")&&v>=1990&&v<=2100)continue;   /* years */
      if(parseFloat(getComputedStyle(el).fontSize)<20)continue;
      const r=el.getBoundingClientRect();if(!r.width||r.top>innerHeight)continue;
      out.push(el);if(out.length>=24)return out;
    }
  }
  return out;
}
function tickNum(el,delay){
  const orig=el.textContent,m=NUM.exec(orig);if(!m)return;
  const pre=m[1],int=m[2],dec=m[3]||"",suf=m[4],commas=int.includes(","),dp=dec?dec.length-1:0;
  const to=parseFloat(int.replace(/,/g,"")+dec);if(!isFinite(to)||!to)return;
  const fmt=v=>{let[a,b]=Math.abs(v).toFixed(dp).split(".");if(commas)a=a.replace(/\B(?=(\d{3})+(?!\d))/g,",");return pre+(v<0?"-":"")+a+(b?"."+b:"")+suf};
  const fv=el.style.fontVariantNumeric;el.style.fontVariantNumeric="tabular-nums";
  let last=el.textContent=fmt(0);const t0=performance.now()+delay,dur=1100;
  const tick=t=>{
    if(el.textContent!==last){el.style.fontVariantNumeric=fv;return}            /* the page changed it: stop */
    const p=Math.min(1,Math.max(0,(t-t0)/dur));
    if(p>=1){el.textContent=orig;el.style.fontVariantNumeric=fv;return}         /* exact original text */
    last=el.textContent=fmt(to*(1-Math.pow(2,-10*p)));requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
/* frosted glass on small cards whose surface is a plain neutral colour (white/grey/dark slate);
   coloured status tiles are left alone. Re-read on theme change so dark mode gets its own tint. */
/* A pinned (sticky/fixed) bar is either frosted or solid, never see-through without blur: rows scroll under it
   and would show through crisp, which makes the filters unreadable. So any pinned bar that has no live blur and
   an alpha below 1 is painted in its OWN colour at 100%. Runs after glassy(), and again when the theme changes. */
function solidBars(els){
  if(!els||!els.length)return;
  const apply=()=>els.forEach(el=>{
    if(el._dashS){el.style.removeProperty("background-color");el._dashS=0}
    const cs=getComputedStyle(el),bf=cs.backdropFilter||cs.webkitBackdropFilter||"none";
    if(bf!=="none")return;                                            /* live blur: frosted by design */
    const m=/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)/.exec(cs.backgroundColor);
    if(!m||m[4]==null)return;const a=+m[4];if(a<=0||a>=1)return;
    el.style.setProperty("background-color",`rgb(${m[1]},${m[2]},${m[3]})`,"important");el._dashS=1});
  apply();
  let q=0;const mo=new MutationObserver(()=>{cancelAnimationFrame(q);q=requestAnimationFrame(apply)});
  mo.observe(document.documentElement,{attributes:true,attributeFilter:["class","data-theme"]});
  if(document.body)mo.observe(document.body,{attributes:true,attributeFilter:["class","data-theme"]});
}
function glassy(els,dense){
  const apply=()=>els.forEach(el=>{
    if(el._dashG){el.style.removeProperty("background-color");el.style.removeProperty("background-image");el.classList.remove("dash-glassy");el._dashG=0}
    else if(el.style.backgroundColor||el.style.backgroundImage||el.style.background)return;   /* the page sets its own inline: leave it */
    const cs=getComputedStyle(el),RX=/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)/g,img=cs.backgroundImage;
    if(img.includes("url("))return;
    /* blur cost scales with blurred AREA: on dense pages, full-width panels and sticky/fixed bars keep their
       own surface. Cards get the glass. */
    if(dense&&(el.getBoundingClientRect().width>innerWidth*.6||cs.position==="sticky"||cs.position==="fixed"))return;
    const neutral=(r,g,b)=>Math.max(r,g,b)-Math.min(r,g,b)<=18,alpha=(r,g,b)=>(r+g+b)/3>128?.58:.52;
    const m=/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)/.exec(cs.backgroundColor);
    let done=false;
    if(m&&(m[4]==null||+m[4]>=.5)){                                   /* flat surface colour */
      const r=+m[1],g=+m[2],b=+m[3];if(!neutral(r,g,b))return;          /* coloured tile: leave it */
      el.style.setProperty("background-color",`rgba(${r},${g},${b},${alpha(r,g,b)})`,"important");done=true;
    }
    if(img!=="none"&&/gradient/.test(img)){                             /* surface drawn as a gradient (sheens) */
      let ok=true,solid=false;
      const out=img.replace(RX,(s,r,g,b,a)=>{r=+r;g=+g;b=+b;a=a==null?1:+a;if(a>=.5){solid=true;if(!neutral(r,g,b))ok=false;return `rgba(${r},${g},${b},${Math.min(a,alpha(r,g,b))})`}return s});
      if(!ok){if(done)el.style.removeProperty("background-color");return}
      if(solid){el.style.setProperty("background-image",out,"important");done=true}
    }
    if(!done)return;
    el.classList.add("dash-glassy");el._dashG=1;
  });
  apply();
  let q=0;const re=()=>{cancelAnimationFrame(q);q=requestAnimationFrame(apply)};
  const mo=new MutationObserver(re);mo.observe(document.documentElement,{attributes:true,attributeFilter:["class","data-theme"]});
  if(document.body)mo.observe(document.body,{attributes:true,attributeFilter:["class","data-theme"]});
}
/* tab / view switches: when one of these panels becomes visible (class, hidden or style change),
   its children slide and blur in top to bottom instead of just appearing. Rows are never animated. */
function views(sel){
  document.querySelectorAll(sel).forEach(v=>{
    let shown=!!v.offsetParent,q=0;
    new MutationObserver(()=>{cancelAnimationFrame(q);q=requestAnimationFrame(()=>{
      const now=!!v.offsetParent;
      if(now&&!shown&&!RM)enter(v,{selector:":scope > *",big:true});
      shown=now;
    })}).observe(v,{attributes:true,attributeFilter:["class","hidden","style"]});
  });
}
function punch(root,opts){
  opts=opts||{};const H=document.documentElement,sel=opts.selector||BLOCKS;
  const go=()=>{
    const r=(typeof root==="string"?document.querySelector(root):root)||document.body;
    const timedOut=performance.now()>8800;                        /* the 9 s CSS safety reveal already showed them */
    H.classList.add("dash-ready");
    const list=[...r.querySelectorAll(sel)];
    /* giant panels (big tables) keep the look but skip the frosted blur and hover lift: those are what make a very large page stutter */
    list.forEach(el=>{if(el.getElementsByTagName("*").length>2500)el.classList.add("dash-heavy")});
    document.querySelectorAll("table").forEach(tb=>{if(tb.rows.length<150)return;
      for(let p=tb.parentElement;p&&p!==document.body;p=p.parentElement){const f=getComputedStyle(p);if(f.backdropFilter!=="none"||f.webkitBackdropFilter&&f.webkitBackdropFilter!=="none")p.classList.add("dash-heavy")}});
    /* dense pages: live backdrop blur on full-width panels and sticky/fixed bars makes scrolling stutter,
       so there they keep their glass tint without the blur (.dash-flat).
       Cards and KPI tiles keep full blur, and the entrance blur still plays. Small pages keep blur everywhere. */
    const dense=document.getElementsByTagName("*").length>4000||list.length>30;
    const bars=[];
    r.querySelectorAll(sel+",.cd,.tw,.fbar,.glass").forEach(el=>{const cs=getComputedStyle(el),pin=cs.position==="sticky"||cs.position==="fixed";
      if(dense&&(el.getBoundingClientRect().width>innerWidth*.6||pin))el.classList.add("dash-flat");
      if(pin)bars.push(el)});
    window.__dashPunch={at:Math.round(performance.now()),blocks:list.length,timedOut,dense};   /* for checks: when the entrance began */
    glassy(list.filter(el=>!el.classList.contains("dash-heavy")&&el.getElementsByTagName("*").length<1500),dense);   /* glass is not motion */
    solidBars(bars);   /* after glassy: reads the tint glassy just set; its theme observer runs after glassy's too */
    if(RM)return;
    if(!timedOut)enter(r,{selector:sel,big:true});
    list.forEach(el=>{const cs=getComputedStyle(el);
      if(el.getElementsByTagName("*").length<300&&cs.position!=="sticky"&&cs.position!=="fixed"&&el.getBoundingClientRect().width<innerWidth*.6)el.classList.add("dash-lift")});
    if(!timedOut)bigNums(list).forEach(el=>{const b=list.find(x=>x.contains(el));tickNum(el,((b&&b._dashD)||0)+180)});
    if(opts.views)views(opts.views);
  };
  const later=()=>requestAnimationFrame(()=>requestAnimationFrame(()=>"requestIdleCallback" in window?requestIdleCallback(go,{timeout:400}):setTimeout(go,60)));
  if(document.readyState==="complete")later();else addEventListener("load",later,{once:true});
}

/* init: ambient light + first-load entrance + count-ups + typed titles + inks */
function init(opts){
  opts=opts||{};
  if(!document.querySelector(".dash-amb")&&!lite()){const a=document.createElement("div");a.className="dash-amb";a.setAttribute("aria-hidden","true");a.innerHTML="<i></i><i></i><i></i>";document.body.prepend(a)}
  document.querySelectorAll(opts.inks||"[data-ink],.rev-ctrl .tog").forEach(ink);
  if(opts.enter!==false)enter(document.querySelector(opts.root||".ctr")||document.body);
  countUp(document,opts.enter!==false);
  document.querySelectorAll(TYPE_SEL).forEach(t=>typeIn(t,null,120));
  bars(document);
}

window.DashMotion={init,enter,countUp,bars,typeIn,swap,ink,stretch,punch,EASE,SPRING};
})();
