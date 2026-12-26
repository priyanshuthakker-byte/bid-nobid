/* Bid Desk v26 — layering fix: pop-up sheets, menus and messages always above the top bar and the bottom dock; nothing hides behind the dock */
(function(){const css=document.createElement('style');css.textContent=`
#sheet,.sheet{z-index:70!important;background:rgba(0,0,0,.45)!important;border:none!important;border-radius:0!important;box-shadow:none!important;backdrop-filter:blur(2px)}
.sbody,#sbody{background:var(--card)!important;color:var(--tx)!important;border:1px solid var(--line)!important;border-bottom:none!important;border-radius:24px 24px 0 0!important;max-height:88vh!important;max-height:88dvh!important;overflow-y:auto!important;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;padding:12px 16px calc(env(safe-area-inset-bottom) + 28px)!important;box-shadow:0 -10px 40px rgba(0,0,0,.3)!important}
.sheet.open~#nav,body:has(#sheet.open) #nav{opacity:0;pointer-events:none;transform:translateY(20px)!important;transition:opacity .2s,transform .2s}
#nav{transition:opacity .2s,transform .2s}
#menu{z-index:75!important;background:var(--card)!important;border:1px solid var(--line)!important;color:var(--tx)!important;box-shadow:0 12px 30px rgba(0,0,0,.3)!important}
#toast{z-index:85!important}
#gsearch{position:sticky!important;top:calc(env(safe-area-inset-top) + 58px)!important;z-index:29!important}
#view{padding-bottom:calc(env(safe-area-inset-bottom) + 96px)!important}
body{padding-bottom:0!important}
#view>:last-child{margin-bottom:0!important}
input,select,textarea{scroll-margin-bottom:120px;scroll-margin-top:80px}
`;document.head.appendChild(css);
/* when the keyboard opens on a field in a sheet, keep the field in view */
document.addEventListener('focusin',e=>{const el=e.target;if(!/INPUT|TEXTAREA|SELECT/.test(el.tagName))return;setTimeout(()=>{try{el.scrollIntoView({block:'center',behavior:'smooth'})}catch(x){}},300)});
})();
