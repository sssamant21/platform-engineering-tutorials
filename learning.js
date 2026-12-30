(()=>{
 const $=s=>document.querySelector(s), guide=$('#guide'), input=$('#controls input'), select=$('#controls select');
 const groups=Array.from(document.querySelectorAll('.group'),group=>({
  group,heading:group.querySelector('h3').textContent+' '+(group.querySelector('.topic')?.textContent||''),
  rows:Array.from(group.querySelectorAll('[data-lesson]'))
 }));
 const contents=guide.querySelector("aside details");
 if(contents){const wide=matchMedia("(min-width:821px)");const adapt=()=>contents.open=wide.matches;wide.addEventListener("change",adapt);adapt()}
 const clean=s=>s.toLowerCase().replace(/\s+/g,' ').trim();
 function filter(){
  const term=clean(input.value);let total=0;
  for(const {group,heading,rows} of groups){
   let found=0;
   for(const row of rows){
    const number=row.querySelector('a').getAttribute('href').match(/[0-9]{3}(?=-)/)?.[0];
    row.hidden=/^[0-9]{1,3}$/.test(term)?Number(number)!==Number(term):!clean(heading+' '+row.textContent).includes(term);
    if(!row.hidden)found++;
   }
   group.hidden=!found;total+=found;
  }
  $('[role=status]').textContent=term?(total?total+' matching chapter'+(total===1?'':'s'):'No matches. Try a chapter number or another topic.'):'';
 }
 function reveal(id){
  const target=document.getElementById(id);
  if(!target)return;
  if(guide.contains(target)){guide.open=true;for(let p=target.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}
  if(target.closest('.group')){input.value='';filter()}
  target.scrollIntoView();
 }
 input.addEventListener('input',filter);
 select.onchange=()=>{if(select.value){location.hash=select.value;reveal(select.value);select.value=''}};
 document.addEventListener('click',event=>{
  const link=event.target.closest('a[href^="#"]');
  if(link)reveal(link.hash.slice(1));
 });
 addEventListener('hashchange',()=>reveal(location.hash.slice(1)));
 $('#controls').hidden=false;
 if(location.hash)reveal(location.hash.slice(1));
})();
