global.localStorage={getItem(){return 'ru'}};
const {execFileSync}=require('child_process'),assert=require('assert');
global.setInterval=()=>{};let all=[];
function make(){let n={append(){},replaceChildren(){},setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]}};all.push(n);return n}
const ids={};
global.document={createElement:make,querySelectorAll:()=>all,getElementById:id=>ids[id]??=make(),addEventListener(){}};
global.window={ksu:{exec(cmd,o,cb){window[cb](0,execFileSync("sh",[process.argv[2],...cmd.split(" ").slice(2)]).toString(),"")}}};
const code=require("fs").readFileSync("m72/webroot/app.js","utf8");
eval(code+`
;(async()=>{
await new Promise(r=>setTimeout(r,2));
await apply('rule 3 org.demo.game');assert((await run('info')).includes('org.demo.game 3'));
await apply('rule del org.demo.game');assert(!(await run('info')).includes('org.demo.game'));
for(let i=0;i<4;i++){await buttons[i].onclick();assert.equal(buttons[i]['aria-pressed'],'true')}
await ids.sample.onclick();assert.equal(ids.sample.textContent,'Завершить');
await new Promise(r=>setTimeout(r,1200));await ids.sample.onclick();
assert(ids.result.textContent.includes('Интервал'),ids.note.textContent);
console.log(ids.note.textContent,ids.result.textContent);
})()`)
