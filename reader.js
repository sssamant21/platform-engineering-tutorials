(()=>{
 const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
 const mast=$('.reading'),course=mast.dataset.course;
 const title=$('h1');
 $('#lesson-title').append(title);
 const prev=$('body > header')||$('body > nav:not(.bottom)');
 const extra=document.createElement('details');
 extra.className='resources';
 extra.innerHTML='<summary>Course links</summary>';
 if(prev)extra.append(prev);
 if($('.path'))extra.append($('.path'));
 if(course==='OpenShift'){
  const layout=document.createElement('div'), main=document.createElement('main'), aside=document.createElement('aside');
  layout.className='layout';
  for(const el of [...document.body.children])if(el!==mast&&!el.matches('.bottom,script'))main.append(el);
  layout.append(main,aside);$('.bottom').before(layout);
  const toc=document.createElement('details');toc.innerHTML='<summary>On this page</summary>';
  for(const h of all('main h2[id]')){
   const a=document.createElement('a');a.href='#'+h.id;a.textContent=h.textContent;toc.append(a);
  }
  aside.append(toc);
 }
 const rail=$('.layout > aside');
 if(!rail.querySelector('details')){
  const d=document.createElement('details');d.innerHTML='<summary>On this page</summary>';
  for(const child of [...rail.children])if(child.tagName!=='B')d.append(child);else child.hidden=true;
  rail.append(d);
 }
 if(course!=='Python'){
  const mq=matchMedia('(min-width: 820px)'),toc=rail.querySelector('details');
  function resize(){toc.open=mq.matches}
  mq.addEventListener('change',resize);resize();
 }
 rail.append(extra);
 const rights = document.createElement('footer');
 rights.className = 'tutorial-rights';
 const link = document.createElement('a');
 link.dataset.rights = '';
 link.href = new URL('copyright.html', mast.querySelector('.home').href).href;
 link.textContent = 'Copyright and licensing';
 rights.append(link);
 document.body.append(rights);
 for(const table of all('main table')){
  const box=document.createElement('div');box.className='tablebox';box.tabIndex=0;
  box.setAttribute('role','region');box.setAttribute('aria-label',table.querySelector('caption')?.textContent||'Scrollable table');
  table.before(box);box.append(table);
 }
 for(const pre of all('main pre')){
  const el=pre.querySelector('code')||pre;
  const lang=([...el.classList,...pre.classList].find(t=>!['sourceCode','numberSource','lineAnchors'].includes(t))||'Text').replace(/^language-/,'');
  const wrap=document.createElement('div'), bar=document.createElement('div'),btn=document.createElement('button');
  wrap.className='snippet';bar.className='codebar';bar.textContent=lang;
  btn.type='button';btn.textContent='Copy code';btn.setAttribute('aria-live','polite');bar.append(btn);
  pre.tabIndex=0;pre.before(wrap);wrap.append(bar,pre);
  btn.addEventListener('click',async()=>{
   try{await navigator.clipboard.writeText(el.textContent);btn.textContent='Copied!'}
   catch{
    const range=document.createRange();range.selectNodeContents(el);
    const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
    btn.textContent='Selected · copy manually';
   }
   setTimeout(()=>btn.textContent='Copy code',2400);
  });
 }
 if(location.hash){
  const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if(target)requestAnimationFrame(()=>target.scrollIntoView());
 }
})();
