'use strict';
// Browser interaction model. No board connection, sensors or remote requests.
const el=id=>document.getElementById(id);
const chapters={clock:['时钟','CLOCK','抬头看时间','示例时钟从 08:35 开始，本地计时不依赖联网。'],weather:['天气','WEATHER','出门前看天气','联网时展示一份固定天气样例；断网不会伪造新的天气。'],room:['室内','INDOOR','看一眼室内环境','示例温湿度来自固定输入，不是浏览器传感器读数。'],focus:['专注','FOCUS','留出一段专注时间','按 # 开始或暂停。暂停时按 2 / 8 调整分钟数；切换页面和模拟断网不会打断计时。'],audio:['声音','AUDIO','试听一段原创短曲','播放器直接使用公开资源包第一首 ADPCM 曲目的解码样本。不是扬声器实录。'],travel:['旅行','TRAVEL','切换像素旅行场景','按 3 切换场景，# 暂停或继续。下方链接展示四组真实固件像素动画；面板文字仅演示操作。'],forecast:['预报','FORECAST','三日预报','温度为固定演示输入。'],alarm:['闹钟','ALARM','设定桌面提醒','按 # 编辑四位 HHMM，再按 # 保存；编辑时 C 清空，D 在非编辑状态开关闹钟。'],history:['趋势','HISTORY','回看环境','仅展示示例范围，不记录你的环境。'],lan:['局域网','LOCAL WEB','无需云端账号','本页不连接实体设备，也不显示你的设备地址。'],menu:['菜单','MENU','选择功能','用上方场景标签体验六种桌面操作。']};
const order=Object.keys(chapters).slice(0,6), labels=['DAWN','COAST','RIDGE','NIGHT'];
const mapped={'1':'clock','2':'weather','3':'forecast','4':'room','5':'focus','6':'alarm','7':'history','8':'travel','9':'lan','0':'menu','A':'audio'};
let page='clock',online=true,ring=true,mode=0,mins=25,left=1500,end=0,alarm='07:10',editing=false,digits='',armed=true,place=0,paused=false;
const start=performance.now(),remaining=()=>end?Math.max(0,Math.ceil((end-performance.now())/1000)):left;
function show(k){page=k;editing=false;el('notice').textContent='';paint(true)}
function paint(build=false){
 const [name,title,heading,story]=chapters[page]; let value='',detail='';
 if(page==='clock'){const m=515+Math.floor((performance.now()-start)/60000);value=String(Math.floor(m/60)%24).padStart(2,'0')+':'+String(m%60).padStart(2,'0');detail='LOCAL RTC / FACE 0'+(mode+1)}
 if(page==='weather'||page==='forecast'){value=online?(page==='weather'?'22 °C':'21–24 °C'):'-- °C';detail=online?'DEMO FORECAST':'OFFLINE / NO UPDATE'}
 if(page==='room'){value='23 °C';detail='48% RH / EXAMPLE'}
 if(page==='focus'){let s=remaining();if(end&&!s){end=0;left=0}value=String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');detail=end?'RUNNING':s?'PAUSED':'COMPLETE'}
 if(page==='audio'){value='01 / 06';detail='ADPCM / ORIGINAL'}
 if(page==='travel'){value=labels[place];detail=paused?'PAUSED':'EXPLORING'}
 if(page==='alarm'){value=editing?(digits+'____').slice(0,4):alarm;detail=editing?'EDIT / HHMM':armed?'ARMED':'OFF'}
 if(page==='history'){value='21–23 °C';detail='EXAMPLE RANGE'}
 if(page==='lan'){value=online?'LAN':'OFFLINE';detail='SIMULATED LINK'}
 if(page==='menu'){value='MENU';detail='SELECT A SCENE ABOVE'}
 el('screenTitle').textContent=title;el('screenValue').textContent=value;el('screenDetail').textContent=detail;
 if(!build)return;
 el('sceneTitle').textContent=heading;el('story').textContent=story;
 el('status').classList.toggle('off',!online);el('linkState').textContent=online?'ONLINE':'OFFLINE';
 el('network').textContent=online?'模拟断网':'恢复联网';el('network').setAttribute('aria-pressed',String(online));
 document.querySelectorAll('[data-page]').forEach(b=>b.setAttribute('aria-pressed',String(page===b.dataset.page)));
 [...el('lamps').children].forEach(b=>{b.className=ring?(online?'lit':'lit warm'):''});
 const bar=el('actions');bar.replaceChildren();
 const buttons={clock:[['#','切换表盘']],focus:[['#',end?'暂停计时':'开始 / 继续'],['2','增加一分钟'],['8','减少一分钟']],weather:[['3','三日预报']],travel:[['3','下一处'],['#',paused?'继续':'暂停']],alarm:[['#',editing?'保存':'编辑时间'],['D','开关提醒']]}[page]||[];
 for(const [k,t] of buttons){let b=document.createElement('button');b.textContent=t;b.onclick=()=>{press(k);bar.firstElementChild?.focus()};bar.append(b)}
 if(page==='travel'){let a=document.createElement('a');a.href='media/scene-preview.gif';a.textContent='查看固件渲染动画';bar.append(a)}
 el('sample').hidden=page!=='audio';if(page!=='audio')el('sample').pause()
}
function press(k){
 if(k==='*')return show('clock');
 if(k==='B'){ring=!ring;return paint(true)}
 if(page==='focus'&&['#','2','8'].includes(k)){if(k==='#'){if(end){left=remaining();end=0}else end=performance.now()+(left||mins*60)*1000}else if(!end){mins=Math.max(1,Math.min(60,mins+(k==='2'?1:-1)));left=mins*60}return paint(true)}
 if(page==='clock'&&k==='#'){mode=(mode+1)%4;return paint(true)}
 if(page==='travel'&&['3','#'].includes(k)){if(k==='3')place=(place+1)%4;else paused=!paused;return paint(true)}
 if(page==='alarm'){if(editing&&/^\d$/.test(k)){digits=(digits+k).slice(0,4);return paint(true)}if(k==='C'&&editing){digits='';return paint(true)}if(k==='#'){if(!editing){digits='';editing=true}else if(/^([01]\d|2[0-3])[0-5]\d$/.test(digits)){alarm=digits.slice(0,2)+':'+digits.slice(2);editing=false;el('notice').textContent='示例提醒已保存。'}else el('notice').textContent='请输入有效的四位 24 小时时间；C 清空。';return paint(true)}if(k==='D'&&!editing){armed=!armed;return paint(true)}}
 if(mapped[k])show(mapped[k]);
}
for(const [i,k] of order.entries()){const b=document.createElement('button');b.dataset.page=k;b.innerHTML='<span class="idx">0'+(i+1)+'</span><span>'+chapters[k][0]+'</span><span class="arrow">↗</span>';b.onclick=()=>show(k);el('scenes').append(b)}
for(const k of '123A456B789C*0#D'){const b=document.createElement('button');b.dataset.key=k;b.textContent=k;b.onclick=()=>press(k);el('keypad').append(b)}
for(let i=0;i<8;i++){let a=document.createElement('i');a.style.setProperty('--i',i);el('lamps').append(a)}
el('network').onclick=()=>{online=!online;paint(true)};
window.addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey||e.repeat||e.target.tagName==='AUDIO')return;let k=e.key.toUpperCase();if('0123456789ABCD*#'.includes(k)&&k.length===1){e.preventDefault();press(k)}});
paint(true);setInterval(()=>paint(),250);
