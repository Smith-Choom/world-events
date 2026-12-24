/* Stands in the page itself, so that text size and colors are right and the overview shows before app.js has come.
Until then an answer opens the way it does without a script: the page unfolds and goes there. */
(function(){"use strict";var d=document.documentElement,q=new URLSearchParams(location.search);
function get(k,ok,v){var s=null;try{s=localStorage.getItem('we-'+k)}catch(x){}s=q.get(k)||s;return ok.indexOf(s)<0?v:s}
/* iPhone and iPad: start from the text size chosen in Settings, until one is chosen here */
function device(){if(typeof CSS==='undefined'||!CSS.supports('font','-apple-system-body')||!CSS.supports('-webkit-touch-callout','none'))return '1';var t=document.createElement('i');t.style.font='-apple-system-body';d.appendChild(t);var r=parseFloat(getComputedStyle(t).fontSize)/17;d.removeChild(t);return r>1.6?'3':r>1.2?'2':'1'}
function unfold(){if(!d.classList.contains('ready'))d.classList.remove('js')}
d.classList.add('js');d.dataset.size=get('size',['1','2','3'],device());d.dataset.theme=get('theme',['auto','light','dark'],'auto');
document.addEventListener('click',function(x){if(x.target.closest('a[href^="#"]'))unfold()});
addEventListener('error',function(x){if(x.target&&x.target.tagName==='SCRIPT')unfold()},true);
if(location.hash)setTimeout(function(){if(!d.classList.contains('ready')){unfold();location.replace(location.hash)}},3000)})();
