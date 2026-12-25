// Text size, colors, "2 days ago", opened answers beside the map or in a window, and map names that do not
// cover each other. The page holds everything without this script. It comes after the page (defer); first.js, inside
// the page, has set text size and colors by then.
(function(){"use strict";var d=document.documentElement;
function all(s,r){return [].slice.call((r||document).querySelectorAll(s))}
function start(){d.classList.add('js','ready');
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
all('.pin').forEach(function(x){if(x.dataset.open===id||x.dataset.of&&x.dataset.of.split(' ').some(function(i){return document.getElementById(i).dataset.open===id}))x.setAttribute('aria-current','true')});
if(w){if(dlg.open)dlg.close();slot.appendChild(pan);board.classList.add('on')}else{body.appendChild(pan);d.classList.add('shut');if(!dlg.open)dlg.showModal();dlg.scrollTop=0}
if(part){t.focus({preventScroll:true});t.scrollIntoView();return}
document.querySelector(w?'.slot .close':'dialog .close').focus({preventScroll:true});if(w&&board.getBoundingClientRect().top<0)board.scrollIntoView()}
function open(id){history.pushState(null,'','#'+id);route()}
function shut(){if(location.hash)history.pushState(null,'',location.pathname+location.search);route();if(last&&last.getClientRects().length)last.focus({preventScroll:true});else{var v=document.querySelector('main a.row');if(v&&last)v.focus({preventScroll:true})}if(board.getBoundingClientRect().top<0&&wide())scrollTo(0,0)}
/* a window prints only its first page or two: set the answer in the page itself while printing */
/* on paper "2 days ago" and "today" mean nothing later: print the dates */
function dates(on){if(!on)return times();all('[data-upd],[data-when]').forEach(function(x){if(x.dataset.was)x.textContent=x.dataset.was});all('[data-ago],[data-after]').forEach(function(x){x.textContent=''})}
/* the map on paper has a width of its own, whatever the screen was */
function paper(on){all('.map').forEach(function(m){m.classList.toggle('paper',!!on)});labels()}
addEventListener('beforeprint',function(){dates(1);paper(1);/* on paper nothing can be unfolded */all('.guess .det,.big').forEach(function(x){x.dataset.shut=x.open?'':'1';x.open=true});if(dlg.open&&cur){dlg.close();slot.appendChild(cur);board.classList.add('on')}});addEventListener('afterprint',function(){dates(0);paper(0);all('.guess .det,.big').forEach(function(x){if(x.dataset.shut)x.open=false});if(cur&&!wide())route()});
addEventListener('popstate',route);dlg.addEventListener('cancel',function(x){x.preventDefault();shut()});dlg.addEventListener('click',function(x){if(x.target===dlg)shut()});
addEventListener('keydown',function(x){if(x.key==='Escape'&&board.classList.contains('on'))shut()});
/* where the map's markers stand (tests/test_map.py reads from here to "arranged").
P: the single markers {x,y: the point of the country, s: half the marker's size, al: "!"}, G: markers that can stand for several {of: which, at: the one it stands on, if already chosen}, w and h: the map.
The rule: the point of its own country is always under a marker, so it moves by half its size at most. Those that still cover each other become one, first for the
country, then for the region, then for a larger one; "!" and "?" never together. Gives back the markers to show, and whether they had to be smaller. first: those of G to start with. */
function arrange(P,G,w,h,first){
var N=P.map(function(p,i){return {x:p.x,y:p.y,X:p.x,Y:p.y,s:p.s,al:p.al,of:[i]}}),small=false;first=first||[];G=G.slice().sort(function(a,b){return a.of.length-b.of.length});
function over(a,b){return a.s+b.s-Math.max(Math.abs(a.X-b.X),Math.abs(a.Y-b.Y))}
function worst(most){var bad=null;N.forEach(function(a,i){N.slice(0,i).forEach(function(b){var o=over(a,b);if(o>most&&(!bad||o>bad[2]))bad=[a,b,o]})});return bad}
function join(one){N=N.filter(function(x){return !has(one,x.of)});N.push({s:small?12:P[one.of[0]].s,al:P[one.of[0]].al,of:one.of,g:one})}
function has(g,o){return o.every(function(i){return g.of.indexOf(i)>=0})}
function held(){return N.every(function(a){return Math.hypot(a.X-a.x,a.Y-a.y)<=a.s&&a.X>=a.s&&a.Y>=a.s&&a.X<=w-a.s&&a.Y<=h-a.s})}
/* few markers: "!" beside "!", then "?" beside both */
var al=N.filter(function(a){return a.al}),set=al.slice();
al.forEach(function(a,i){al.slice(0,i).forEach(function(b){var dx=a.X-b.X;if(Math.abs(a.Y-b.Y)<34&&Math.abs(dx)<38){var n=(38-Math.abs(dx))/2,g=dx<0?-1:1;a.X+=g*n;b.X-=g*n}})});
N.forEach(function(a){if(a.al)return;var near=set.filter(function(b){return Math.abs(a.Y-b.Y)<a.s+b.s+3}),c=[0];near.forEach(function(b){c.push(b.X-b.s-6-a.s-a.X,b.X+b.s+6+a.s-a.X)});c.sort(function(p,q){return Math.abs(p)-Math.abs(q)});
a.X+=c.find(function(n){return !near.some(function(b){return Math.abs(a.X+n-b.X)<a.s+b.s+3})})||0;set.push(a)});
if(!first.length&&held()&&!worst(3))return {on:N,small:small};
/* many: push apart, each held near its own point */
first.forEach(function(g){if(!N.some(function(x){return has({of:x.of},g.of)}))join(g)});
for(;;){
N.forEach(function(a){if(a.of.length<2)return;var rest=N.filter(function(b){return b!==a}),mx=0,my=0,best=null;a.of.forEach(function(i){mx+=P[i].x/a.of.length;my+=P[i].y/a.of.length});
a.of.forEach(function(i){var p=P[i],room=44;rest.forEach(function(b){room=Math.min(room,Math.max(Math.abs(p.x-b.x),Math.abs(p.y-b.y)))});var f=room*3-Math.hypot(p.x-mx,p.y-my);if(a.of[a.g.at]===i)f=1e9;if(!best||f>best[0])best=[f,p]});a.x=best[1].x;a.y=best[1].y});
N.forEach(function(a){a.X=a.x;a.Y=a.y});
for(var t=0;t<200;t++){N.forEach(function(a,i){N.slice(0,i).forEach(function(b){var ox=a.s+b.s+1-Math.abs(a.X-b.X),oy=a.s+b.s+1-Math.abs(a.Y-b.Y);if(ox<=0||oy<=0)return;
if(ox<=oy){var g=(a.X<b.X?-ox:ox)/2;a.X+=g;b.X-=g}else{var k=(a.Y<b.Y?-oy:oy)/2;a.Y+=k;b.Y-=k}})});
N.forEach(function(a){var f=Math.hypot(a.X-a.x,a.Y-a.y);if(f>a.s-.5){a.X=a.x+(a.X-a.x)*(a.s-.5)/f;a.Y=a.y+(a.Y-a.y)*(a.s-.5)/f}a.X=Math.min(w-a.s,Math.max(a.s,a.X));f=Math.sqrt(Math.max(0,a.s*a.s-(a.X-a.x)*(a.X-a.x)));a.Y=Math.min(h-a.s,Math.max(a.s,Math.min(a.y+f,Math.max(a.y-f,a.Y))))})}
var bad=worst(1);if(!bad)return {on:N,small:small};
var a=bad[0].of,b=bad[1].of,one=G.find(function(g){return has(g,a)&&g.of.length>a.length||has(g,b)&&g.of.length>b.length});
if(one)join(one);
else if(!small){small=true;N.forEach(function(x){x.s=12})}
else{apart();return {on:N,small:small}}}
/* two that cannot become one and still cover each other (pushing settles there): the two try every pair of places within their reach, and take the one where they cover least */
function cover(a,b){return Math.max(0,a.s+b.s-1-Math.max(Math.abs(a.X-b.X),Math.abs(a.Y-b.Y)))}
function apart(){function places(a,o){var r=a.s-.5,out=[{X:a.X,Y:a.Y,s:a.s}];for(var i=-r;i<=r;i+=r/6)for(var j=-r;j<=r;j+=r/6){var X=a.x+i,Y=a.y+j;if(i*i+j*j<=r*r+.01&&X>=a.s&&Y>=a.s&&X<=w-a.s&&Y<=h-a.s)out.push({X:X,Y:Y,s:a.s})}
out.forEach(function(p){p.c=N.reduce(function(t,b){return b===a||b===o?t:t+cover(p,b)},0);p.g=Math.hypot(p.X-a.X,p.Y-a.Y)});return out}
for(var t=0,moved=true;moved&&t<8;t++){moved=false;N.forEach(function(a,i){N.slice(0,i).forEach(function(b){if(!cover(a,b))return;var P=places(a,b),Q=places(b,a),best=null,now=cover(a,b)+P[0].c+Q[0].c;
P.forEach(function(p){Q.forEach(function(q){var o=cover(p,q)+p.c+q.c;if(o<now-.01&&(!best||o<best[0]||o===best[0]&&p.g+q.g<best[1]))best=[o,p.g+q.g,p,q]})});
if(best){a.X=best[2].X;a.Y=best[2].Y;b.X=best[3].X;b.Y=best[3].Y;moved=true}})})}
shake()}
/* three or more in one spot: each in turn tries a small step, kept unless it covers more. The same numbers every time, so the same map every time */
function shake(){var seed=1;function chance(){seed=seed*48271%2147483647;return seed/2147483647}
function sum(a){return N.reduce(function(t,b){var c=b===a?0:Math.max(0,cover(a,b));return t+c*c},0)}
for(var t=0,step=8;t<4000;t++){var bad=N.filter(function(a){return sum(a)>0});if(!bad.length)return;
var near=N.filter(function(a){return bad.some(function(b){return Math.max(Math.abs(a.X-b.X),Math.abs(a.Y-b.Y))<a.s+b.s+6})});
var a=near[chance()*near.length|0],X=a.X,Y=a.Y,was=sum(a),x=X+(chance()-.5)*2*step,y=Y+(chance()-.5)*2*step;
if(Math.hypot(x-a.x,y-a.y)<=a.s-.5&&x>=a.s&&y>=a.s&&x<=w-a.s&&y<=h-a.s){a.X=x;a.Y=y;if(sum(a)>was){a.X=X;a.Y=Y}}
if(t%500===499)step*=.8}}}
/* arranged */
/* room for a name that has none (tests/test_map.py reads from here to "placed").
M: every marker shown {x,y: its middle, s: half its size, w,h: the size of its name, at: where the name stands {x,y}, or null}, W and H: the map.
First touching its own marker, at a corner or slid along a side; then the same after one or two neighbours' names have moved to other such places; then a little farther off, joined by a line.
No name covers a name, a marker or a line. A name without a line is nearer to its own marker than to any other, and clearly so where only another one is lined up with it. Changes "at" and sets "line": the two ends of it. */
function room(M,W,H){
function box(m,p){return {l:p.x,t:p.y,r:p.x+m.w,b:p.y+m.h}}
function mark(m,g){return {l:m.x-m.s-g,t:m.y-m.s-g,r:m.x+m.s+g,b:m.y+m.s+g}}
function hit(a,b){return a.l<b.r&&b.l<a.r&&a.t<b.b&&b.t<a.b}
function pad(b){return {l:b.l-5,t:b.t-5,r:b.r+5,b:b.b+5}}
function near(b,x,y){return {x:Math.max(b.l,Math.min(b.r,x)),y:Math.max(b.t,Math.min(b.b,y))}}
function far(b,m){var p=near(b,m.x,m.y);return Math.hypot(Math.max(0,Math.abs(p.x-m.x)-m.s),Math.max(0,Math.abs(p.y-m.y)-m.s))}
function cuts(l,b){for(var i=0;i<=24;i++){var x=l[0]+(l[2]-l[0])*i/24,y=l[1]+(l[3]-l[1])*i/24;if(x>b.l&&x<b.r&&y>b.t&&y<b.b)return true}return false}
function cross(a,b){function s(px,py,qx,qy,x,y){return (qx-px)*(y-py)-(qy-py)*(x-px)}return s(a[0],a[1],a[2],a[3],b[0],b[1])*s(a[0],a[1],a[2],a[3],b[2],b[3])<0&&s(b[0],b[1],b[2],b[3],a[0],a[1])*s(b[0],b[1],b[2],b[3],a[2],a[3])<0}
/* the places for a name: touching its marker, then off it with a line "l" */
function close(m){var a=[],w=m.w,h=m.h,s=m.s,x=m.x,y=m.y;function add(l,t){a.push({x:l,y:t})}
[0,-4,4,-8,8,-12,12].forEach(function(v){if(Math.abs(v)<h/2){add(x+s+4,y-h/2+v);add(x-s-4-w,y-h/2+v)}});
for(var n=0;n<w/2+s-6;n+=6){[n,-n].forEach(function(v){add(x-w/2+v,y+s+2);add(x-w/2+v,y-s-2-h)})}
[s,s-6].forEach(function(v){add(x+v,y-s-h+4);add(x+v,y+s-4);add(x-v-w,y-s-h+4);add(x-v-w,y+s-4)});
return a.filter(function(p){var b=box(m,p),d=far(b,m);return M.every(function(o){return o===m||far(b,o)>d+(!lined(b,m)&&lined(b,o)?12:4)})})}
/* lined up with a marker: beside, over or under it, not just corner to corner */
function lined(b,o){return Math.max(Math.min(b.r,o.x+o.s)-Math.max(b.l,o.x-o.s),Math.min(b.b,o.y+o.s)-Math.max(b.t,o.y-o.s))>=6}
function off(m){var a=[];[12,18,24,32,40,50,60].forEach(function(d){[0,180,-30,30,-150,150,-60,60,-120,120,-90,90,-15,15,-165,165,-45,45,-135,135,-75,75,-105,105].forEach(function(deg){
var c=Math.cos(deg*Math.PI/180),n=Math.sin(deg*Math.PI/180),x=m.x+(m.s+d)*c,y=m.y+(m.s+d)*n,p={x:c>.3?x:c<-.3?x-m.w:x-m.w/2,y:y-m.h*(n>.6?0:n<-.6?1:.5)};
var e=near(box(m,p),m.x,m.y),len=Math.hypot(e.x-m.x,e.y-m.y),from=m.s/Math.max(Math.abs(e.x-m.x),Math.abs(e.y-m.y));
if(len*(1-from)>=8){var f=m.round?m.s/len:from;p.l=[m.x+(e.x-m.x)*f,m.y+(e.y-m.y)*f,e.x,e.y];a.push(p)}})});return a}
/* what stands in the way of this name here: false if a marker, the edge or a line does (no move cures that), else the markers whose names do */
function way(m,p){var b=box(m,p),l=p.l,by=[];if(b.l<0||b.t<0||b.r>W||b.b>H)return false;
for(var i=0;i<M.length;i++){var o=M[i];if(hit(b,mark(o,o===m?0:2)))return false;if(o===m)continue;
if(o.line&&(cuts(o.line,pad(b))||l&&cross(l,o.line))||l&&cuts(l,mark(o,3)))return false;if(o.at&&(hit(b,box(o,o.at))||l&&cuts(l,pad(box(o,o.at)))))by.push(o)}return by}
function set(m,p){m.at=p&&{x:p.x,y:p.y};m.line=p&&p.l||null}
function free(m,list){var p=list.find(function(p){var by=way(m,p);return by&&!by.length});if(p)set(m,p);return !!p}
/* one or two neighbours' names move to other places so that this one fits */
function swap(m,list){return list.some(function(p){var by=way(m,p);if(!by||!by.length||by.length>2)return false;var was=by.map(function(o){return [o,o.at,o.line]});set(m,p);by.forEach(function(o){o.at=o.line=null});
if(by.every(function(o){return free(o,o.near)||free(o,o.off)}))return true;was.forEach(function(w){w[0].at=w[1];w[0].line=w[2]});set(m,null);return false})}
var left=M.filter(function(m){return !m.at});if(!left.length)return left;M.forEach(function(m){m.near=close(m);m.off=off(m)});
[function(m){return free(m,m.near)},function(m){return swap(m,m.near)},function(m){return free(m,m.off)},function(m){return swap(m,m.off)}]
.forEach(function(step){left=left.filter(function(m){return !step(m)})});
M.forEach(function(m){delete m.near;delete m.off});return left}
/* placed */
function labels(){all('.map').forEach(function(m){spread(m,[],{})})}
function spread(m,first,at){var ps=[],list=all('.names',m.parentNode);list.forEach(function(x){x.classList.remove('on')});
all('.half',m).forEach(function(f){var box=f.getBoundingClientRect(),pins=all('.pin:not(.many)',f),many=all('.many',f);f.classList.remove('tight');pins.concat(many).forEach(function(x){x.classList.remove('in','on');x.style.marginLeft=x.style.marginTop='';all('.lead',x).forEach(function(l){l.remove()});x.querySelector('b').style.cssText=''});if(!box.width)return;
var P=pins.map(function(x){var r=x.querySelector('i').getBoundingClientRect();return {x:r.left-box.left+r.width/2,y:r.top-box.top+r.height/2,s:r.width/2,al:x.classList.contains('al')}}),
G=many.map(function(x){return {el:x,at:at[x.id],of:x.dataset.of.split(' ').map(function(id){return pins.indexOf(document.getElementById(id))})}}),made=arrange(P,G,box.width,box.height,G.filter(function(g){return first.indexOf(g.el)>=0}));
f.classList.toggle('tight',made.small);made.on.forEach(function(n){var x=n.g?n.g.el:pins[n.of[0]];if(n.g){n.of.forEach(function(i){pins[i].classList.add('in')});x.classList.add('on');x.style.left=n.x/box.width*100+'%';x.style.top=n.y/box.height*100+'%';
list.forEach(function(p){if(p.dataset['for']===x.dataset.open)p.classList.add('on')})}
if(Math.abs(n.X-n.x)>.01)x.style.marginLeft=(n.X-n.x-22)+'px';if(Math.abs(n.Y-n.y)>.01)x.style.marginTop=(n.Y-n.y-22)+'px';ps.push(x)})});
/* names: flip or hide one that would cover another; the name of a region first */
var box=m.getBoundingClientRect(),marks=ps.map(function(x){return x.querySelector('i').getBoundingClientRect()}),taken=marks.slice(),strict=false;var nameless=[];function rank(x){return (x.classList.contains('many')?2:0)+(x.classList.contains('al')?1:0)}ps.sort(function(x,y){return rank(y)-rank(x)});
ps.forEach(function(x){name(x)});
/* without a line a name is its marker's: close to it, and clearly nearer to it than to any other (from reads to "read so" in tests/test_map.py) */
function reads(r,own){var d=gap(r,own);return d<=12&&marks.every(function(t){return t.left===own.left&&t.top===own.top||gap(r,t)>d+(!lined(r,own)&&lined(r,t)?12:4)})}
/* lined up: beside, over or under, not just corner to corner */
function lined(r,t){return Math.max(Math.min(r.right,t.right)-Math.max(r.left,t.left),Math.min(r.bottom,t.bottom)-Math.max(r.top,t.top))>=6}
function gap(r,t){return Math.hypot(Math.max(0,t.left-r.right,r.left-t.right),Math.max(0,t.top-r.bottom,r.top-t.bottom))}
/* read so */
function name(x,far){var b=x.querySelector('b'),own=x.querySelector('i').getBoundingClientRect(),first=x.classList.contains('lft');b.style.visibility='';
function ok(g){var r=b.getBoundingClientRect();if(!r.width)return true;return r.left>=box.left&&r.right<=box.right&&r.top>=box.top&&r.bottom<=box.bottom&&(!strict||reads(r,own))&&!taken.some(function(t){return !(t.left===own.left&&t.top===own.top)&&t.left<r.right+g&&r.left<t.right+g&&t.top<r.bottom&&r.top<t.bottom})}
/* beside the marker on its own side, then the other, then under it, then over it; if none fits, the same with less room, then slid sideways under or over it; the name of a region also a little farther off */
function put(w,n,v){x.classList.remove('lft','low','high');if(w)x.classList.add(w);b.style.marginLeft=n?n+'px':'';b.style.marginTop=v?v+'px':'';b.style.marginBottom=v?(w==='low'||w==='high'?v:-v)+'px':''}
var sides=[first?'lft':'',first?'':'lft','low','high'],found=[3,0].some(function(g){return sides.some(function(w){put(w);return ok(g)})})||
[12,-12,24,-24,36,-36,48,-48].some(function(n){return Math.abs(n)<b.offsetWidth/2&&['low','high'].some(function(w){put(w,n);return ok(0)})});
if(!found&&far)found=[4,-4,8,-8,12,-12,16,-16].some(function(v){return sides.slice(0,2).some(function(w){put(w,0,v);return ok(0)})});
if(!found&&(far||x.classList.contains('many')))found=[8,16,24].some(function(v){return [0,12,-12,24,-24,36,-36].some(function(n){return ['low','high'].some(function(w){put(w,n,v);return ok(0)})})});if(!found)put('');
if(!found){x.classList.remove('low','high');x.classList.toggle('lft',first);b.style.visibility='hidden';if(!far)nameless.push(x);return false}if(b.getClientRects().length)taken.push(b.getBoundingClientRect());return true}
/* a "!" and a region always show their name: a region with no room for it stands on its next country; when none has room, and for a "!", the next larger region takes them in */
var next=null;nameless.some(function(x){var many=x.classList.contains('many');if(!many&&!x.classList.contains('al'))return false;var of=(x.dataset.of||x.id).split(' '),n=x.id in at?at[x.id]+1:0;
if(many&&n<of.length){at[x.id]=n;return next=first}
at[x.id]=of.length;var more=all('.many',x.parentNode).filter(function(g){var o=g.dataset.of.split(' ');return o.length>of.length&&of.every(function(i){return o.indexOf(i)>=0})}).sort(function(a,b){return a.dataset.of.length-b.dataset.of.length})[0];
if(more||many&&n===of.length)return next=more?first.concat(more):first});
if(next)return spread(m,next,at);
/* what still has no name: a little higher, lower or farther off; then in words under the map */
var line=m.parentNode.querySelector('.noroom');if(!line)return;line.textContent=line.dataset.say+' ';
/* the markers are settled now. A name that would read as another marker's is taken off and placed again with those that have none */
strict=true;taken=marks.slice();nameless=ps.filter(function(x){var b=x.querySelector('b'),r=b.getBoundingClientRect();if(b.style.visibility!=='hidden'&&(!r.width||reads(r,x.querySelector('i').getBoundingClientRect()))){if(r.width)taken.push(r);return false}b.style.visibility='hidden';return true});
var left=nameless.filter(function(x){return !name(x,true)});
if(left.length){var M=ps.map(function(x){var b=x.querySelector('b'),i=x.querySelector('i').getBoundingClientRect(),r=b.getBoundingClientRect(),hidden=left.indexOf(x)>=0;
return {el:x,round:x.classList.contains('q'),x:i.left-box.left+i.width/2,y:i.top-box.top+i.height/2,s:i.width/2,w:Math.ceil(b.offsetWidth),h:Math.ceil(b.offsetHeight),at:hidden||!r.width?null:{x:r.left-box.left,y:r.top-box.top}}}).filter(function(m){return m.w});
M.forEach(function(m){m.was=m.at});room(M,box.width,box.height);M.forEach(function(m){if(m.at!==m.was)stand(m,box)});left=left.filter(function(x){return !M.some(function(m){return m.el===x&&m.at})})}
left.forEach(function(x){
var a=document.createElement('a'),i=x.querySelector('i').cloneNode(true);a.href=x.getAttribute('href');a.dataset.open=x.dataset.open;i.className='k '+(x.classList.contains('al')?'al':x.classList.contains('up')?'up':'q');var u=document.createElement('span');u.textContent=x.querySelector('b').textContent;a.append(i,u);line.append(a,' ')});line.hidden=!line.querySelector('a')}
function stand(m,box){var x=m.el,o=x.getBoundingClientRect(),l=o.left-box.left,t=o.top-box.top;x.classList.remove('lft','low','high');
x.querySelector('b').style.cssText='left:'+(m.at.x-l)+'px;top:'+(m.at.y-t)+'px;right:auto;bottom:auto;transform:none;margin:0';
if(m.line){var a=m.line,u=document.createElement('span');u.className='lead';u.style.cssText='left:'+(a[0]-l)+'px;top:'+(a[1]-t-1)+'px;width:'+Math.hypot(a[2]-a[0],a[3]-a[1])+'px;transform:rotate('+Math.atan2(a[3]-a[1],a[2]-a[0])+'rad)';x.appendChild(u)}}
labels();var was=wide();function fit(){labels();if(wide()!==was){was=wide();route()}}addEventListener('resize',fit);
document.addEventListener('click',function(x){var b=x.target.closest('button,a');if(!b)return;
if(b.dataset.open){x.preventDefault();if(!cur)last=b;open(b.dataset.open);return}
if(b.classList.contains('close'))return shut();
if(b.classList.contains('more')){var l=b.previousElementSibling,o=l.classList.toggle('open');b.setAttribute('aria-expanded',String(o));b.textContent=o?'Show fewer':b.dataset.more;if(o)l.querySelector('.x').focus({preventScroll:true});else{l.parentNode.scrollIntoView();b.focus({preventScroll:true})}return}
if(b.classList.contains('disp')){b.setAttribute('aria-expanded',String(document.getElementById('ctrl').classList.toggle('show')));return}
if(b.dataset.size||b.dataset.theme){var k=b.dataset.size?'size':'theme';d.dataset[k]=b.dataset[k];try{localStorage.setItem('we-'+k,b.dataset[k])}catch(y){}mark();fit()}});
route();if(location.hash)addEventListener('load',function(){setTimeout(function(){scrollTo(0,0);route()},0)})}
/* Safari can run this before the style file has come, when nothing has its size or place yet: wait for that file */
var went=false;function once(){if(!went){went=true;start()}}
function ready(){if(document.readyState==='complete'||getComputedStyle(d).getPropertyValue('--bg'))return once();document.querySelector('link').addEventListener('load',once);addEventListener('load',once)}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',ready);else ready()})();
