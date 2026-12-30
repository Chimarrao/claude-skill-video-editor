/* ===== auxiliares (não mexer) ===== */
const RED='#ff4a4a',GRN=OKC,WB='#4aa3ff';
const t=(k,o)=>T[k]+(o||0);
const slide=(d,cx,to,at)=>tl.to(d,{x:to-cx,duration:.5,ease:'power2.inOut',immediateRender:false},at);
const offs=(d,off)=>gsap.set(d,{x:off});
const M=(a,off,b)=>Math.min(T[a]+off,T[b]-.3);
function seqRow(items,tt,te,sp,cy,ar){const n=items.length;cy=cy||290;sp=sp||250;te=Math.min(te,tt[n-1]+(n>3?3.3:3.8));
 const S=n<=3&&sp>=320?190:150,px=(i,c)=>640+(i-(c-1)/2)*sp;
 items.forEach(([lg,lb,col,strike],i)=>{const d=bub(px(i,n),cy,lg,lb,tt[i],te,col||'#fff',{s:S,strike:strike});
  offs(d,px(i,i+1)-px(i,n));for(let k=i+1;k<n;k++)slide(d,px(i,n),px(i,k+1),tt[k]-.15)});
 if(ar===1&&n<=3)for(let i=1;i<n;i++)arr(px(i-1,n)+S/2+17,px(i,n)-S/2-17,cy,tt[n-1]+.35,te,GRN);
 if(ar==='vs'&&n===2){const tv=tt[1]+.35;if(te-tv>.8){const v=mk('ant','VS',null,{position:'absolute',left:600,top:cy-40,width:80,height:80,borderRadius:'50%',background:'rgba(5,11,22,.95)',border:'4px solid #fff',display:'flex',alignItems:'center',justifyContent:'center',fontSize:'38px',color:'#fff',zIndex:6});reg(v,'txt');gsap.set(v,{opacity:0,scale:.5});tl.to(v,{opacity:1,scale:1,duration:.35,ease:'back.out(1.8)',immediateRender:false},tv);tl.to(v,{opacity:0,duration:.3,immediateRender:false},te)}}}
/* chip de texto com ícone (imagem) — sem glifo de seta */
const chip=(icon,txt,col)=>`<span style="display:inline-flex;align-items:center;gap:16px;background:rgba(5,11,22,.92);border:3px solid ${col||'#fff'};border-radius:40px;padding:10px 28px">${icon?`<img src="${L(icon)}" style="width:46px;height:46px">`:''}<span style="font:800 36px Inter,sans-serif;color:#fff">${txt}</span></span>`;
/* cartão de ficha técnica: linhas entram na fala (opaco, sem brilho colorido) */
function spec(t0,t1,logo,title,col,rows,y){t1=Math.min(t1,Math.max(...rows.map(r=>r[1]))+2.4);const f=fitA(t0,t1,'ficha '+title);if(!f)return stubD();[t0,t1]=f;
 const c=mk('',`<div style="display:flex;align-items:center;gap:22px;margin-bottom:14px"><img src="${L(logo)}" style="width:92px;height:92px;border-radius:50%"><span style="font:800 44px Inter,sans-serif;color:#fff">${title}</span></div>`,null,{position:'absolute',left:340,top:y,width:600,padding:'22px 30px',background:'rgba(10,16,30,.95)',border:`3px solid ${col}`,borderRadius:18,zIndex:7});
 reg(c,'card');gsap.set(c,{opacity:0,scale:.9});tl.to(c,{opacity:1,scale:1,duration:.45,ease:'back.out(1.5)',immediateRender:false},t0);ev(t0,'pop');tl.to(c,{opacity:0,duration:.35,immediateRender:false},t1);
 rows.forEach(([tx,tt])=>{if(tt>=t1-.5){DROP.push('DROP linha '+tx);return}const r=mk('',`<span style="width:14px;height:14px;border-radius:50%;background:${col};margin-right:18px;flex:0 0 14px"></span><span>${tx}</span>`,c,{font:'700 36px Inter,sans-serif',color:'#fff',padding:'10px 0',display:'flex',alignItems:'center'});gsap.set(r,{opacity:0});tl.to(r,{opacity:1,duration:.3,immediateRender:false},tt);ev(tt,'tick')});return c}
const rEnd=(a,b)=>Math.min(t(a,3.2),t(b,-.5));

/* ===== cenas do vídeo: um bloco por âncora (exemplos: template/webdoc_engine/engine/scene_body_exemplo_*.js; kits no README) ===== */

/* ===== rodapé obrigatório ===== */
glueScenes();tl.to({},{duration:.001},Math.max(DUR,10));window.DROP=DROP;window.DUR=DUR;window.EV=EV;window.READY=true;window.__seek=async t=>{tl.time(t,false)};
