// Text size, colors, "2 days ago", opened answers beside the map or in a window, and map names that do not
// cover each other. The page holds everything without this script.
(function(){"use strict";var d=document.documentElement,q=new URLSearchParams(location.search);d.classList.add('js');
function all(s,r){return [].slice.call((r||document).querySelectorAll(s))}
function get(k,ok,v){var s=null;try{s=localStorage.getItem('we-'+k)}catch(x){}s=q.get(k)||s;return ok.indexOf(s)<0?v:s}
/* before the page is drawn, so that a remembered choice does not flash */
/* iPhone and iPad: start from the text size chosen in Settings, until one is chosen here */
function device(){if(typeof CSS==='undefined'||!CSS.supports('font','-apple-system-body')||!CSS.supports('-webkit-touch-callout','none'))return '1';var t=document.createElement('i');t.style.font='-apple-system-body';d.appendChild(t);var r=parseFloat(getComputedStyle(t).fontSize)/17;d.removeChild(t);return r>1.6?'3':r>1.2?'2':'1'}
d.dataset.size=get('size',['1','2','3'],device());d.dataset.theme=get('theme',['auto','light','dark'],'auto');
function start(){
function mark(){all('button[data-size],button[data-theme]').forEach(function(b){var k=b.dataset.size?'size':'theme';b.setAttribute('aria-pressed',String(d.dataset[k]===b.dataset[k]))})}mark();
/* times: the page holds dates, the words "2 days ago" are worked out here, on the Eastern calendar */
var now,ET=new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}),HM=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit'});
function days(s){return Math.round((Date.parse(ET.format(now))-Date.parse(s.length===10?s:ET.format(new Date(s))))/864e5)}
function ago(s){var n=days(s),m=Math.floor((now-new Date(s))/6e4);if(s.length>10&&m<60)return m<1?'just now':m===1?'1 minute ago':m+' minutes ago';if(s.length>10&&n===0){var h=Math.round(m/60);return h===1?'1 hour ago':h+' hours ago'}return n<=0?'today':n===1?'yesterday':n+' days ago'}
function times(){now=new Date();all('[data-ago]').forEach(function(x){x.textContent=ago(x.dataset.ago)+', '});all('[data-after]').forEach(function(x){x.textContent=', '+ago(x.dataset.after)});all('[data-when]').forEach(function(x){x.dataset.was=x.dataset.was||x.textContent;x.textContent=ago(x.dataset.when)});
all('[data-upd]').forEach(function(x){x.dataset.was=x.dataset.was||x.textContent;x.textContent=days(x.dataset.upd)?x.dataset.was:(x.dataset.pre||'')+'today at '+HM.format(new Date(x.dataset.upd)).replace(/\u202f/g,' ')+' Eastern'});
all('[data-old]').forEach(function(x){if(now-new Date(x.dataset.old)>x.dataset.hours*36e5){x.hidden=false;d.classList.add('old')}})}
all('.band[data-old]').forEach(function(x){var b=document.createElement('button');b.type='button';b.textContent='Load the newest page';b.onclick=function(){location.reload()};x.append(' ',b)});
times();setInterval(times,60000);document.addEventListener('visibilitychange',times);
/* opened answers: beside the map on wide screens, in a window on narrow ones */
if(!document.querySelector('dialog'))return; /* the page "How to read this page" */
var store=document.getElementById('store'),dlg=document.querySelector('dialog'),body=dlg.querySelector('.in'),board=document.querySelector('.board'),slot=document.querySelector('.slot .in'),last=null,cur=null;
/* Safari before 15.4 cannot open the window: leave the page unfolded, as it is without this script */
if(!dlg.showModal){d.classList.remove('js');return}
function wide(){return getComputedStyle(board).getPropertyValue('--wide').trim()==='1'}
function put(){if(cur){store.appendChild(cur);cur.classList.remove('solo');cur=null}board.classList.remove('on');all('.pin[aria-current]').forEach(function(x){x.removeAttribute('aria-current')});d.classList.remove('shut')}
function route(){var id=location.hash.slice(1),t=id?document.getElementById(id):null,pan=t&&t.closest('.panel');put();if(!pan){if(dlg.open)dlg.close();return}
cur=pan;var hd=(t.classList.contains('item')?t:pan).querySelector('h2,h3,.t');[dlg,slot.parentNode].forEach(function(x){x.setAttribute('aria-label','Full answer'+(hd?': '+hd.textContent:''))});var one=t.classList.contains('item'),part=t!==pan&&!one,w=wide();if(one){all('.item',pan).forEach(function(i){i.classList.toggle('on',i===t)});if(t.tagName==='DETAILS')t.open=true;pan.classList.add('solo')}
all('.topic').forEach(function(x){x.hidden=!one||!pan.dataset.topic;x.textContent=pan.dataset.topic||'';x.href='#'+pan.id+'-all';x.dataset.open=pan.id+'-all'});
all('.pin').forEach(function(x){if(x.dataset.open===id)x.setAttribute('aria-current','true')});
if(w){if(dlg.open)dlg.close();slot.appendChild(pan);board.classList.add('on')}else{body.appendChild(pan);d.classList.add('shut');if(!dlg.open)dlg.showModal();dlg.scrollTop=0}
if(part){t.focus({preventScroll:true});t.scrollIntoView();return}
document.querySelector(w?'.slot .close':'dialog .close').focus({preventScroll:true});if(w&&board.getBoundingClientRect().top<0)board.scrollIntoView()}
function open(id){history.pushState(null,'','#'+id);route()}
function shut(){if(location.hash)history.pushState(null,'',location.pathname+location.search);route();if(last&&last.getClientRects().length)last.focus({preventScroll:true});else{var v=document.querySelector('main a.row');if(v&&last)v.focus({preventScroll:true})}if(board.getBoundingClientRect().top<0&&wide())scrollTo(0,0)}
/* a window prints only its first page or two: set the answer in the page itself while printing */
/* on paper "2 days ago" and "today" mean nothing later: print the dates */
function dates(on){if(!on)return times();all('[data-upd],[data-when]').forEach(function(x){if(x.dataset.was)x.textContent=x.dataset.was});all('[data-ago],[data-after]').forEach(function(x){x.textContent=''})}
addEventListener('beforeprint',function(){dates(1);/* on paper nothing can be unfolded */all('.guess .det').forEach(function(x){x.dataset.shut=x.open?'':'1';x.open=true});if(dlg.open&&cur){dlg.close();slot.appendChild(cur);board.classList.add('on')}});addEventListener('afterprint',function(){dates(0);all('.guess .det').forEach(function(x){if(x.dataset.shut)x.open=false});if(cur&&!wide())route()});
addEventListener('popstate',route);dlg.addEventListener('cancel',function(x){x.preventDefault();shut()});dlg.addEventListener('click',function(x){if(x.target===dlg)shut()});
addEventListener('keydown',function(x){if(x.key==='Escape'&&board.classList.contains('on'))shut()});
/* map labels: flip or hide a name that would cover another; move "!" off "!" and "?" off "!" */
function labels(){all('.map').forEach(function(m){m.classList.remove('tight');spread(m,0)})}
function spread(m,step){var ps=all('.pin',m);ps.forEach(function(x){x.style.marginLeft=x.style.marginTop=''});
function at(x){return x.querySelector('i').getBoundingClientRect()}function by(x,n){x.style.marginLeft=((parseFloat(x.style.marginLeft)||-22)+n)+'px'}
var al=ps.filter(function(x){return x.classList.contains('al')});
al.forEach(function(x,i){al.slice(0,i).forEach(function(y){var o=at(x),t=at(y),dx=o.left-t.left;if(Math.abs(o.top-t.top)<34&&Math.abs(dx)<38){var n=(38-Math.abs(dx))/2,g=dx<0?-1:1;by(x,g*n);by(y,-g*n)}})});
var set=al.map(at);ps.forEach(function(x){if(al.indexOf(x)>=0)return;var o=at(x),near=set.filter(function(t){return t.top<o.bottom+3&&o.top<t.bottom+3}),c=[0];
near.forEach(function(t){c.push(t.left-6-o.right,t.right+6-o.left)});c.sort(function(p,q){return Math.abs(p)-Math.abs(q)});
var n=c.find(function(n){return !near.some(function(t){return t.left<o.right+n+3&&o.left+n<t.right+3})});if(n)by(x,n);set.push(at(x))});
/* still covered, pushed off the map or far from its place: the nearest free spot, in any direction. Twice, as a move can make room */
ps.concat(ps).forEach(function(x){var r=at(x),h=x.closest('.half').getBoundingClientRect(),rest=ps.filter(function(y){return y!==x}).map(at);
function free(l,t,g){var R=l+r.width,B=t+r.height;return l>=h.left&&R<=h.right&&t>=h.top&&B<=h.bottom&&!rest.some(function(o){return l<o.right+g&&o.left<R+g&&t<o.bottom+g&&o.top<B+g})}
var was=x.style.marginLeft,ok=free(r.left,r.top,-3);if(!r.width||ok&&(step>1||Math.abs((parseFloat(was)||-22)+22)<=45))return;x.style.marginLeft='';var o=at(x);
(al.indexOf(x)<0?[8,3,-2]:[3,-2]).some(function(g){var best=null;for(var X=h.left;X<=h.right-r.width;X+=3)for(var Y=h.top;Y<=h.bottom-r.height;Y+=3){var f=Math.hypot(X-o.left,Y-o.top);if((!best||f<best[0])&&free(X,Y,g))best=[f,X-o.left,Y-o.top]}
if(best){x.style.marginLeft=(best[1]-22)+'px';x.style.marginTop=(best[2]-22)+'px'}return best})||ok&&(x.style.marginLeft=was)});
/* no room for all of them on a small map: once more with smaller markers, then also further from their place */
if(step<2&&ps.some(function(x){var r=at(x),h=x.closest('.half').getBoundingClientRect();return r.width&&(r.left<h.left-1||r.right>h.right+1||r.top<h.top-1||r.bottom>h.bottom+1||ps.some(function(y){var o=at(y);return y!==x&&r.left<o.right-3&&o.left<r.right-3&&r.top<o.bottom-3&&o.top<r.bottom-3}))})){m.classList.add('tight');return spread(m,step+1)}
var box=m.getBoundingClientRect(),taken=ps.map(function(x){return x.querySelector('i').getBoundingClientRect()});ps.sort(function(x,y){return y.classList.contains('al')-x.classList.contains('al')});
ps.forEach(function(x){var b=x.querySelector('b'),own=x.querySelector('i').getBoundingClientRect(),first=x.classList.contains('lft');b.style.visibility='';
function ok(g){var r=b.getBoundingClientRect();if(!r.width)return true;return r.left>=box.left&&r.right<=box.right&&r.top>=box.top&&r.bottom<=box.bottom&&!taken.some(function(t){return !(t.left===own.left&&t.top===own.top)&&t.left<r.right+g&&r.left<t.right+g&&t.top<r.bottom&&r.top<t.bottom})}
/* beside the marker on its own side, then the other, then under it, then over it; if none fits, the same with less room, then slid sideways under or over it */
function put(w,n){x.classList.remove('lft','low','high');if(w)x.classList.add(w);b.style.marginLeft=n?n+'px':''}
var sides=[first?'lft':'',first?'':'lft','low','high'],found=[3,0].some(function(g){return sides.some(function(w){put(w);return ok(g)})})||
[12,-12,24,-24,36,-36,48,-48].some(function(n){return Math.abs(n)<b.offsetWidth/2&&['low','high'].some(function(w){put(w,n);return ok(0)})});if(!found)put('');
if(!found){x.classList.remove('low','high');x.classList.toggle('lft',first);b.style.visibility='hidden';return}if(b.getClientRects().length)taken.push(b.getBoundingClientRect())})}
labels();var was=wide();function fit(){labels();if(wide()!==was){was=wide();route()}}addEventListener('resize',fit);
document.addEventListener('click',function(x){var b=x.target.closest('button,a');if(!b)return;
if(b.dataset.open){x.preventDefault();if(!cur)last=b;open(b.dataset.open);return}
if(b.classList.contains('close'))return shut();
if(b.classList.contains('more')){var l=b.previousElementSibling,o=l.classList.toggle('open');b.setAttribute('aria-expanded',String(o));b.textContent=o?'Show fewer':b.dataset.more;if(o)l.querySelector('.x').focus({preventScroll:true});else{l.parentNode.scrollIntoView();b.focus({preventScroll:true})}return}
if(b.classList.contains('disp')){b.setAttribute('aria-expanded',String(document.getElementById('ctrl').classList.toggle('show')));return}
if(b.dataset.size||b.dataset.theme){var k=b.dataset.size?'size':'theme';d.dataset[k]=b.dataset[k];try{localStorage.setItem('we-'+k,b.dataset[k])}catch(y){}mark();fit()}});
route();if(location.hash)addEventListener('load',function(){setTimeout(function(){scrollTo(0,0);route()},0)})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start()})();
