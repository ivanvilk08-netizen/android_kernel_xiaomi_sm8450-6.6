'use strict';
const el=id=>document.getElementById(id), names=['Battery','Balanced','Performance','Gaming'];
let busy=false, running=false,serial=0;
function run(arg){
 if(!/^rule (del|[0-3]) [A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$/.test(arg)&&!['ram','ramapply','ramreset','audit','sample','info','on','off','sun','manual','status','start','stop','clear','0','1','2','3'].includes(arg))throw Error('Недопустимое действие');
 return new Promise((resolve,reject)=>{
  const cb='marble71_'+Date.now()+'_'+serial++;
  const t=setTimeout(()=>{delete window[cb];reject(Error('Нет ответа. Откройте WebUI заново.'))},20000);
  window[cb]=(code,out,err)=>{
   clearTimeout(t);delete window[cb];
   if(Number(code)!==0)reject(Error(tr(err||out||'Нет доступа к ядру')));
   else resolve(String(out).trim());
  };
  try{window.ksu.exec('/system/bin/sh /data/adb/modules/marble71_profiles/control '+arg,'{}',cb)}
  catch(e){clearTimeout(t);delete window[cb];reject(Error('Откройте WebUI в менеджере Nova KernelSU.'))}
 });
}
const dictionary={
 "Системный язык": [
  "System language",
  "跟随系统"
 ],
 "Профиль ядра": [
  "Kernel profile",
  "内核模式"
 ],
 "Чтение настроек…": [
  "Reading settings…",
  "正在读取设置…"
 ],
 "Оперативная память": [
  "Memory",
  "运行内存"
 ],
 "Тестовая настройка swappiness до перезагрузки. Только для ZRAM без других разделов подкачки. Размер ZRAM не меняется.": [
  "Experimental swappiness until reboot. Requires ZRAM as the only swap device. ZRAM size stays unchanged.",
  "试用 swappiness 参数，重启后失效。仅支持只使用 ZRAM 的设备。不会改变 ZRAM 大小。"
 ],
 "Применить": [
  "Apply",
  "应用"
 ],
 "Вернуть": [
  "Restore",
  "还原"
 ],
 "Что меняют профили": [
  "What profiles change",
  "模式说明"
 ],
 "Первое число — минимальный интервал между ускорениями при касании. Второе — время простоя до снижения частоты GPU на одну ступень. Значения в миллисекундах. Эффект зависит от настроек WALT и регулятора Adreno TZ.": [
  "The first number is the minimum interval between touch boosts. The second is the idle time before the GPU drops one frequency step. Both are in milliseconds. Results depend on WALT and Adreno TZ.",
  "第一个数值是两次触控加速的最短间隔，第二个是 GPU 降一档频率前的空闲时间，单位均为毫秒。实际效果取决于 WALT 和 Adreno TZ。"
 ],
 "Автопрофили": [
  "Automatic profiles",
  "自动切换模式"
 ],
 "Экран выключен — Battery. После пробуждения — Balanced или профиль приложения. Выбор вручную выключает автоматику.": [
  "Screen off selects Battery. Waking up selects Balanced or the app profile. A manual selection turns automation off.",
  "熄屏时使用省电模式，亮屏后切换至均衡或应用指定模式。手动选择将关闭自动切换。"
 ],
 "Включить": [
  "Enable",
  "启用"
 ],
 "Только при включении модуль проверяет экран и активное приложение каждые 6–12 секунд. Данные остаются на устройстве.": [
  "When enabled, the module checks the display and foreground app every 6–12 seconds. Data stays on this device.",
  "启用后，每 6–12 秒检查屏幕状态和前台应用。数据仅保存在本机。"
 ],
 "Сохранить правило ＋": [
  "Save rule ＋",
  "保存规则 ＋"
 ],
 "Яркость экрана": [
  "Display brightness",
  "屏幕亮度"
 ],
 "Автояркость": [
  "Auto brightness",
  "自动亮度"
 ],
 "Вручную": [
  "Manual",
  "手动"
 ],
 "Меняет системную настройку HyperOS. До 1000 нит — паспортный пик. Условия HBM определяет прошивка. Уровень подсветки не измеряет ниты.": [
  "Changes the HyperOS setting. The rated peak is 1000 nits. Firmware controls HBM. Backlight values are not in nits.",
  "更改 HyperOS 系统设置。标称峰值亮度为 1000 尼特，HBM 由系统控制。背光数值不代表尼特。"
 ],
 "Батарея": [
  "Battery",
  "电池"
 ],
 "Температура батареи (зелёный) и ток по модулю (оранжевый), независимые шкалы. Замер каждые 10 с только при открытой панели. Ток включает зарядку.": [
  "Battery temperature (green) and absolute current (orange) use separate scales. Samples every 10 seconds while open. Includes charging current.",
  "电池温度（绿色）与电流绝对值（橙色）使用独立刻度。面板打开时每 10 秒采样一次，包含充电电流。"
 ],
 "Замер сна": [
  "Sleep test",
  "休眠测试"
 ],
 "Отключите зарядку, начните замер и погасите экран. Вернитесь сюда после пробуждения. Во время замера можно закрыть менеджер.": [
  "Unplug the charger, start the test and turn the screen off. Return after waking. You can close the manager during the test.",
  "拔下充电器，开始测试并关闭屏幕。唤醒后返回此处。测试期间可关闭管理器。"
 ],
 "Начать": [
  "Start",
  "开始"
 ],
 "Сбросить": [
  "Reset",
  "重置"
 ],
 "Показаны доступные счётчики. Время сна учитывает все режимы системной приостановки.": [
  "Available counters only. Sleep time includes all system suspend modes.",
  "仅显示可用计数器。休眠时间包括所有系统挂起模式。"
 ],
 "Проверить CPU, GPU и память": [
  "Check CPU, GPU and memory",
  "检查 CPU、GPU 和内存"
 ],
 "Имя пакета, например com.example.game": [
  "Package name, e.g. com.example.game",
  "应用包名，例如 com.example.game"
 ],
 "Активен": [
  "Active",
  "当前模式"
 ],
 "У драйверов разные значения": [
  "Driver settings differ",
  "驱动设置不一致"
 ],
 "После перезагрузки": [
  "After reboot",
  "重启后"
 ],
 "Завершить": [
  "Finish",
  "结束"
 ],
 "Идёт замер": [
  "Test running",
  "测试中"
 ],
 "Обновить": [
  "Refresh",
  "刷新"
 ],
 "Выключить и вернуть Balanced": [
  "Disable and restore Balanced",
  "关闭并恢复均衡模式"
 ],
 "Включить автопрофили": [
  "Enable automatic profiles",
  "启用自动切换"
 ],
 "Запуск автоматики…": [
  "Starting automation…",
  "正在启动自动切换…"
 ],
 "Автопрофили включены": [
  "Automatic profiles enabled",
  "已启用自动切换"
 ],
 "Включена автояркость": [
  "Auto brightness on",
  "自动亮度已开启"
 ],
 "Ручная яркость": [
  "Manual brightness",
  "手动亮度"
 ],
 "Режим недоступен": [
  "Mode unavailable",
  "模式不可用"
 ],
 "Укажите полное имя пакета": [
  "Enter the full package name",
  "请输入完整包名"
 ],
 "Экономия": [
  "Power saving",
  "省电"
 ],
 "Баланс": [
  "Balanced",
  "均衡"
 ],
 "Быстрый отклик": [
  "Fast response",
  "快速响应"
 ],
 "Игры": [
  "Games",
  "游戏"
 ],
 "мс": [
  "ms",
  "毫秒"
 ],
 "мА": [
  "mA",
  "毫安"
 ],
 "экран": [
  "display",
  "屏幕"
 ],
 "Показатели недоступны": [
  "Readings unavailable",
  "无法获取数据"
 ],
 "Интервал, с": [
  "Duration, s",
  "时长（秒）"
 ],
 "Сон, с": [
  "Sleep, s",
  "休眠（秒）"
 ],
 "Расход, мА·ч/ч": [
  "Drain, mAh/h",
  "耗电量（毫安时/小时）"
 ],
 "Засыпаний": [
  "Suspends",
  "挂起次数"
 ],
 "Ошибок сна": [
  "Suspend failures",
  "挂起失败次数"
 ],
 "Диагностика · только чтение": [
  "Diagnostics · read only",
  "诊断 · 只读"
 ],
 "WALT и GPU": [
  "WALT and GPU",
  "WALT 和 GPU"
 ],
 "Экран": [
  "Display",
  "屏幕"
 ],
 "запрос": [
  "requested",
  "请求值"
 ],
 "факт": [
  "actual",
  "实际值"
 ],
 "максимум": [
  "max",
  "最大值"
 ],
 "единицы драйвера": [
  "driver units",
  "驱动单位"
 ],
 "Ожидание": [
  "Stall",
  "等待"
 ],
 "за 10 с": [
  "over 10 s",
  "最近 10 秒"
 ],
 "Сон": [
  "Sleep",
  "休眠"
 ],
 "кГц": [
  "kHz",
  "千赫"
 ],
 "МиБ": [
  "MiB",
  "MiB"
 ],
 "Доступно": [
  "Available",
  "可用"
 ],
 "Последний замер": [
  "Last test",
  "上次测试"
 ],
 "Недопустимое действие": [
  "Invalid action",
  "无效操作"
 ],
 "Нет ответа. Откройте WebUI заново.": [
  "No response. Reopen WebUI.",
  "无响应，请重新打开 WebUI。"
 ],
 "Нет доступа к ядру": [
  "Cannot access the kernel",
  "无法访问内核"
 ],
 "Откройте WebUI в менеджере Nova KernelSU.": [
  "Open WebUI in Nova KernelSU Manager.",
  "请在 Nova KernelSU 管理器中打开 WebUI。"
 ],
 "Нет данных от драйверов": [
  "No driver data",
  "无驱动数据"
 ],
 "Требуется root": [
  "Root required",
  "需要 root 权限"
 ],
 "Модуль отключён": [
  "Module disabled",
  "模块已停用"
 ],
 "Повторите через несколько секунд": [
  "Try again in a few seconds",
  "请稍后重试"
 ],
 "Нужны оба драйвера Marble 72": [
  "Both Marble 72 drivers are required",
  "需要两个 Marble 72 驱动"
 ],
 "Параметры недоступны": [
  "Parameters unavailable",
  "参数不可用"
 ],
 "Неподдерживаемое ядро": [
  "Unsupported kernel",
  "不支持此内核"
 ],
 "Не удалось включить": [
  "Could not enable",
  "无法启用"
 ],
 "Некорректный пакет": [
  "Invalid package",
  "包名无效"
 ],
 "Нужно имя пакета": [
  "Package name required",
  "请输入包名"
 ],
 "Слишком длинное имя": [
  "Name too long",
  "名称过长"
 ],
 "HyperOS отклонила настройку": [
  "HyperOS rejected the setting",
  "HyperOS 拒绝了此设置"
 ],
 "Изменение не подтверждено": [
  "Change not confirmed",
  "未能确认更改"
 ],
 "Замер недействителен. Сбросьте его и начните заново.": [
  "Invalid test. Reset and restart.",
  "测试无效，请重置后重新开始。"
 ],
 "Отчёт недоступен": [
  "Report unavailable",
  "报告不可用"
 ],
 "Ошибка записи": [
  "Write error",
  "写入失败"
 ],
 "Запись запрещена": [
  "Write denied",
  "拒绝写入"
 ],
 "Откат неполный. Перезагрузите телефон.": [
  "Restore incomplete. Reboot your phone.",
  "还原未完成，请重启手机。"
 ],
 "Не удалось применить профиль. Прежние значения восстановлены.": [
  "Profile failed. Previous values restored.",
  "应用模式失败，已恢复原值。"
 ],
 "Не удалось сохранить профиль": [
  "Could not save profile",
  "无法保存模式"
 ],
 "ГБ": [
  "GB",
  "GB"
 ],
 "Объём не распознан": [
  "Unknown capacity",
  "无法识别容量"
 ],
 "Текущее значение": [
  "Current value",
  "当前值"
 ],
 "Пробное значение": [
  "Trial value",
  "试用值"
 ],
 "Смешанная подкачка": [
  "Mixed swap",
  "混合交换空间"
 ],
 "Нет активной ZRAM": [
  "No active ZRAM",
  "ZRAM 未启用"
 ],
 "RAM changed": [
  "Memory setting changed. Refresh the panel.",
  "内存设置已更改，请刷新面板。"
 ],
 "RAM unavailable": [
  "Memory control unavailable",
  "内存控制不可用"
 ],
 "RAM write failed": [
  "Memory setting failed",
  "内存设置失败"
 ]
};
const pattern=new RegExp("Первое число — минимальный интервал между ускорениями при касании\\. Второе — время простоя до снижения частоты GPU на одну ступень\\. Значения в миллисекундах\\. Эффект зависит от настроек WALT и регулятора Adreno TZ\\.|Температура батареи \\(зелёный\\) и ток по модулю \\(оранжевый\\), независимые шкалы\\. Замер каждые 10 с только при открытой панели\\. Ток включает зарядку\\.|Меняет системную настройку HyperOS\\. До 1000 нит — паспортный пик\\. Условия HBM определяет прошивка\\. Уровень подсветки не измеряет ниты\\.|Отключите зарядку, начните замер и погасите экран\\. Вернитесь сюда после пробуждения\\. Во время замера можно закрыть менеджер\\.|Тестовая настройка swappiness до перезагрузки\\. Только для ZRAM без других разделов подкачки\\. Размер ZRAM не меняется\\.|Только при включении модуль проверяет экран и активное приложение каждые 6–12 секунд\\. Данные остаются на устройстве\\.|Экран выключен — Battery\\. После пробуждения — Balanced или профиль приложения\\. Выбор вручную выключает автоматику\\.|Показаны доступные счётчики\\. Время сна учитывает все режимы системной приостановки\\.|Не удалось применить профиль\\. Прежние значения восстановлены\\.|Замер недействителен\\. Сбросьте его и начните заново\\.|Откройте WebUI в менеджере Nova KernelSU\\.|Откат неполный\\. Перезагрузите телефон\\.|Имя пакета, например com\\.example\\.game|Нет ответа\\. Откройте WebUI заново\\.|Повторите через несколько секунд|Выключить и вернуть Balanced|Нужны оба драйвера Marble 72|Не удалось сохранить профиль|Проверить CPU, GPU и память|У драйверов разные значения|Диагностика · только чтение|HyperOS отклонила настройку|Укажите полное имя пакета|Изменение не подтверждено|Нет данных от драйверов|Показатели недоступны|Недопустимое действие|Неподдерживаемое ядро|Включить автопрофили|Автопрофили включены|Включена автояркость|Параметры недоступны|Сохранить правило ＋|Не удалось включить|Слишком длинное имя|Оперативная память|Что меняют профили|После перезагрузки|Запуск автоматики…|Нет доступа к ядру|Некорректный пакет|Объём не распознан|Смешанная подкачка|Нет активной ZRAM|Чтение настроек…|Режим недоступен|единицы драйвера|Нужно имя пакета|Отчёт недоступен|Запись запрещена|Текущее значение|Пробное значение|RAM write failed|Последний замер|Модуль отключён|RAM unavailable|Системный язык|Яркость экрана|Ручная яркость|Быстрый отклик|Расход, мА·ч/ч|Требуется root|Ошибка записи|Профиль ядра|Автопрофили|Автояркость|Интервал, с|RAM changed|Идёт замер|Ошибок сна|WALT и GPU|Применить|Замер сна|Завершить|Засыпаний|Включить|Сбросить|Обновить|Экономия|максимум|Ожидание|Доступно|Вернуть|Вручную|Батарея|Активен|за 10 с|Начать|Баланс|Сон, с|запрос|экран|Экран|Игры|факт|Сон|кГц|МиБ|мс|мА|ГБ",'g');
const picker=el('lang');
let pref='auto';
try{pref=localStorage.getItem('marbleLang')||'auto'}catch{}
if(typeof location!=='undefined' && /^#(auto|ru|en|zh)$/.test(location.hash))pref=location.hash.slice(1);
if(!['auto','ru','en','zh'].includes(pref))pref='auto';
picker.value=pref;
const systemLang=typeof navigator==='undefined'?'ru':navigator.language||'en';
const lang=pref==='auto'?(/^zh/i.test(systemLang)?'zh':/^ru/i.test(systemLang)?'ru':'en'):pref;
const tr=s=>lang==='ru'?({'RAM unavailable':'Настройка памяти недоступна','RAM changed':'Параметр изменился. Обновите панель.','RAM write failed':'Ошибка настройки памяти'}[String(s).trim()]||s):String(s).replace(pattern,k=>dictionary[k][lang==='zh'?1:0]);
picker.onchange=()=>{
 try{localStorage.setItem('marbleLang',picker.value)}catch{}
 location.hash=picker.value;
 location.reload();
};
if(document.documentElement){
 document.documentElement.lang=lang==='zh'?'zh-Hans':lang;
 document.querySelectorAll('[data-t]').forEach(n=>n.textContent=tr(n.textContent));
 el('pkg').placeholder=tr(el('pkg').placeholder);
 if(lang==='zh')Array.from(el('rule').options).forEach(n=>n.textContent=names[n.value]);
}
async function memory(op='ram'){
 const applyButton=el('ramapply'),resetButton=el('ramreset');
 applyButton.disabled=resetButton.disabled=true;
 el('ramerr').textContent='';
 try{
  if(op!=='ram')await run(op);
  const [tier,now,target,swap,old]=(await run('ram')).split(' ');
  const enabled=tier!=='0'&&swap==='zram';
  el('ramtext').textContent=tr([tier==='0'?'Объём не распознан':tier+' ГБ', 'swappiness · Текущее значение '+now,enabled?'Пробное значение '+target:swap==='mixed'?'Смешанная подкачка':swap==='none'?'Нет активной ZRAM':''].filter(Boolean).join('\n'));
  applyButton.disabled=!enabled||now===target;
  resetButton.disabled=old==='-';
 }catch(e){el('ramerr').textContent=tr(e.message)}
}
for(const op of ['ramapply','ramreset'])el(op).onclick=async()=>{
 if(busy||measuring)return;
 busy=true;try{await memory(op)}finally{busy=false}
};

if(lang==='zh')names.splice(0,4,'省电','均衡','性能','游戏');
const buttons=names.map((name,i)=>{
 const b=document.createElement('button'),d=document.createElement('span'),label=document.createElement('strong'),sub=document.createElement('small');
 label.textContent=name;sub.textContent=tr(['Экономия · 200 / 33,3 мс','Баланс · 150 / 50 мс','Быстрый отклик · 100 / 66,7 мс','Игры · 125 / 83,3 мс'][i]).replace(lang==='ru'?'_':',','.');
 d.append(label,sub);b.append(d,document.createElement('i'));el('modes').append(b);b.onclick=()=>refresh(String(i));return b;
});
async function refresh(arg='status'){
 if(busy||measuring)return;
 busy=true;
 const all=[...document.querySelectorAll('button')];all.forEach(b=>b.disabled=true);
 try{
  if(/^[0-3]$/.test(arg)){await run(arg);arg='status'}
  const [line,...report]=(await run(arg)).split('\n');
  const match=line.match(/^([0-3]) ([0-3]) (none|[0-3]) ([01])$/);
  if(!match)throw Error(tr('Нет данных от драйверов'));
  const [,a,b,s,r]=match;running=r==='1';
  buttons.forEach((btn,i)=>btn.setAttribute('aria-pressed',String(a===b && +a===i)));
  el('note').textContent=(a===b?tr('Активен ')+names[a]:tr('У драйверов разные значения'))+tr('\nПосле перезагрузки — ')+(s==='none'?names[1]:names[s]);
  el('sample').textContent=running?tr('Завершить'):tr('Начать');
  el('result').textContent=running?tr('Идёт замер'):tr(report.join('\n'));
  await info();
  all.forEach(b=>b.disabled=false);await memory();
 }catch(e){el('note').textContent=tr(e.message);buttons.forEach(b=>b.removeAttribute('aria-pressed'));el('clear').disabled=false;el('clear').textContent=tr('Обновить')}
 finally{busy=false}
}
el('sample').onclick=()=>refresh(running?'stop':'start');
el('clear').onclick=()=>{const retry=el('clear').textContent===tr('Обновить');el('clear').textContent=tr('Сбросить');refresh(retry?'status':'clear')};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
const valid=/^[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z0-9_]+)+$/;
let automatic=false,measuring=false;
async function info(){
 const [first,...rules]=(await run('info')).split('\n'),[mode,light]=first.split(' ');
 automatic=mode!=='manual';
 el('auto').textContent=automatic?tr('Выключить и вернуть Balanced'):tr('Включить автопрофили');
 if(automatic)el('note').textContent=el('note').textContent.split('\n')[0]+'\n'+(mode==='pending'?tr('Запуск автоматики…'):tr('Автопрофили включены'));
 el('light').textContent=light==='1'?tr('Включена автояркость'):light==='0'?tr('Ручная яркость'):tr('Режим недоступен');
 el('list').replaceChildren();
 for(const row of rules){
  const [pkg,id]=row.split(' ');
  if(!valid.test(pkg)||!Number.isInteger(+id)||!names[id])continue;
  const btn=document.createElement('button');btn.textContent=pkg+' · '+names[id]+' ×';
  btn.onclick=()=>apply('rule del '+pkg);
  el('list').append(btn);
 }
}
async function apply(action){
 if(busy||measuring)return;
 busy=true;
 try{await run(action);el('msg').textContent='';}
 catch(e){el('msg').textContent=el('note').textContent=tr(e.message);return}
 finally{busy=false}
 await refresh();
}
el('auto').onclick=()=>apply(automatic?'off':'on');
el('save').onclick=()=>{
 const pkg=el('pkg').value.trim();
 if(!valid.test(pkg)){el('msg').textContent=tr('Укажите полное имя пакета');return}
 apply('rule '+el('rule').value+' '+pkg);
};
for(const a of ['sun','manual'])el(a).onclick=()=>apply(a);
const series=[[],[]];
async function sample(){
 if(document.hidden||busy||measuring)return;
 measuring=true;
 try{
  const [t,p,i,bl,max]=(await run('sample')).split(' ').map(Number);
  const tc=t/10,ma=Math.abs(i/1000);
  el('values').textContent=[Number.isFinite(tc)?tc.toFixed(1)+' °C':'—',Number.isFinite(p)?p+'%':'—',Number.isFinite(ma)?Math.round(ma)+tr(' мА'):'—'].join(' · ');
  if(max>0&&Number.isFinite(bl))el('values').textContent+=tr(' · экран ')+bl+'/'+max;
  if(automatic){
   const [x,y]=(await run('status')).split(' ');
   buttons.forEach((btn,j)=>btn.setAttribute('aria-pressed',String(x===y&&+x===j)));
   el('note').textContent=(x===y?tr('Активен ')+names[x]:tr('У драйверов разные значения'))+tr('\nАвтопрофили включены');
  }
  const ctx=el('chart').getContext('2d');ctx.clearRect(0,0,600,164);
  [tc,ma].forEach((v,k)=>{
   const a=series[k];if(!Number.isFinite(v))return;
   a.push(v);if(a.length>60)a.shift();
   const lo=k?0:Math.min(...a)-1,hi=Math.max(...a)+1;
   ctx.strokeStyle=k?'#ffb060':'#83e3b5';ctx.lineWidth=4;ctx.beginPath();
   a.forEach((y,j)=>{const x=6+588*j/Math.max(1,a.length-1),h=156-146*(y-lo)/(hi-lo);if(j)ctx.lineTo(x,h);else ctx.moveTo(x,h)});
   ctx.stroke();
  });
 }catch(e){el('values').textContent=tr('Показатели недоступны')}finally{measuring=false}
}
setInterval(sample,10000);
refresh().then(sample);
el('audit').onclick=async()=>{
 if(busy||measuring)return;
 busy=true;
 try{el('metrics').textContent=tr(await run('audit'))}catch(e){el('metrics').textContent=tr(e.message)}finally{busy=false}
};
