// Execute the actual inline dashboard logic against a minimal, isolated DOM fixture.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const html = fs.readFileSync(process.argv[2], "utf8");
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 2);
const ids = [...html.matchAll(/ id="([\w-]+)"/g)].map(m => m[1]);
assert.equal(new Set(ids).size, ids.length);
function run(snapshot) {
  const dom = Object.fromEntries(ids.map(id => [id, {value:"",innerHTML:"",textContent:""}]));
  dom.snapshot.textContent = JSON.stringify(snapshot);
  let prints = 0;
  vm.runInNewContext(scripts[1][1], {
    document:{getElementById:id=>dom[id]},window:{print:()=>prints++}
  },{timeout:60000});
  dom.print.onclick();
  assert.equal(prints,1);
  return dom;
}
const input = JSON.parse(scripts[0][1]);
const d = run(input);
assert.match(d.disks.innerHTML,/80.0%/);
assert.match(d.clean.innerHTML,/10 B/);
assert.doesNotMatch(d.clean.innerHTML,/13 B/);
assert.doesNotMatch(d.rows.innerHTML,/<img/);
assert.doesNotMatch(d.profile.innerHTML,/<img/);
assert.match(d.rows.innerHTML,/&lt;img/);
assert.match(d.rank.innerHTML,/Chrome/);
assert.doesNotMatch(d.rank.innerHTML,/Intel/);
d.query.value = "chrome";
d.query.oninput();
assert.equal(d.count.textContent,"1 / 3 项");
d.query.value = "NO MATCH";
d.query.oninput();
assert.equal(d.empty.hidden,false);
d.reset.onclick();
assert.equal(d.count.textContent,"3 / 3 项");
d.category.value="游戏";
d.category.onchange();
assert.match(d.rows.innerHTML,/Intel/);
d.reset.onclick();
d.volume.value="D:";
d.volume.onchange();
assert.match(d.rows.innerHTML,/QQ/);
assert.doesNotMatch(d.rows.innerHTML,/Intel/);
d.switch.value="D:";
d.switch.onchange();
assert.match(d.rank.innerHTML,/没有/);
d.reset.onclick();
d.sort.value="name";
d.sort.onchange();
assert.equal(d.count.textContent,"3 / 3 项");
const fallback = run({...input,cleanup:input.cleanup.map(row=>row.key==="temp-tree"?{...row,enabled:false}:row)});
assert.match(fallback.clean.innerHTML,/<strong>3 B/);
assert.match(d.volume.innerHTML,/D:/);
const empty = run({...input,disks:[],rows:[],profile:null,cleanup:[]});
assert.equal(empty.empty.hidden,false);
assert.match(empty.clean.innerHTML,/暂无/);
const day = 86400;
const volume = {
  reserve: 10, alerts:["low_free"], rate: 8, delta: 33, days_to_reserve:null,
  points:[{time:day,free:41},{time:4*day,free:8}],
  changes:[{app:"<img>",kind:"缓存",delta:21}]
};
const insights=run({...input, history:{days:30,free_percent:10,recorded:true,volumes:{
 "C:":volume,"D:":{...volume,alerts:[],points:[{time:day,free:77}]}
}},duplicates:{roots:1,minimum:1,group_count:1,extra_bytes:42,errors:0,hardlinks:1,
 skipped:0,hashed:2,groups:[{size:42,count:2,drives:["C:"],paths:["<img>"],extra_bytes:42}]}});
assert.match(insights.trendPanel.innerHTML,/polyline/);
assert.doesNotMatch(insights.trendPanel.innerHTML,/NaN|Infinity|<img>/);
assert.match(insights.signals.innerHTML,/警戒线/);
assert.match(insights.dupes.innerHTML,/42 B/);
assert.doesNotMatch(insights.dupes.innerHTML,/<img>/);
insights.trendDisk.value="D:";
insights.trendDisk.onchange();
assert.match(insights.trendPanel.innerHTML,/本次读数/);
const extra=run({...input,rows:input.rows.map((r,i)=>({...r,risk:i===0?"low":"protected"})),
 projects:{projects:1,skipped:0,errors:0,stale_days:60,rows:[
 {project:"<img>",artifact:"node_modules",tool:"Node.js",bytes:42,age_days:61,stale:true,risk:"high"}]},
 ai:{missing:0,rows:[{app:"Ollama",kind:"模型",bytes:89,files:3,drive:"D:",risk:"high",path:"<img>"}]}});
assert.match(extra.devPanel.innerHTML,/建议复核/);
assert.match(extra.aiPanel.innerHTML,/Ollama/);
assert.doesNotMatch(extra.aiPanel.innerHTML+extra.devPanel.innerHTML,/<img>|NaN/);
extra.riskFilter.value="protected";
extra.riskFilter.onchange();
assert.equal(extra.count.textContent,"2 / 3 项");
extra.reset.onclick();
assert.equal(extra.count.textContent,"3 / 3 项");
const health=run({...input,quarantine:{bytes:90,limit:50,over_limit:true,review:4,interrupted:2,unknown:0},performance:{entries:45,workers:2,incremental:true,reused:24}});
assert.match(health.health.innerHTML,/已达提醒线/);
assert.match(health.health.innerHTML,/复用 24 项/);
const tree=run({...input,tree:{files:4,skipped:1,rows:[
 {name:"Root",parent:-1,size:100,own:3,other:1},
 {name:"<img>",parent:0,size:96,own:96,other:0}
]},comparison:{start:1,end:30,rows:[
 {drive:"C:",matched:true,before:20,after:26,gain:6,changes:[{app:"<img>",kind:"数据",delta:-8}]},
 {drive:"D:",matched:false}
]}});
assert.match(tree.changePanel.innerHTML,/\+6 B/);
assert.match(tree.changePanel.innerHTML,/无法比较/);
assert.doesNotMatch(tree.tiles.innerHTML+tree.changePanel.innerHTML+tree.branches.innerHTML,/<img>|NaN|Infinity/);
assert.match(tree.tiles.innerHTML,/96%/);
tree.branches.onclick({target:{closest:()=>({dataset:{node:"1"}})}});
assert.match(tree.crumb.textContent,/96 B/);
tree.upMap.onclick();
assert.match(tree.crumb.textContent,/100 B/);
tree.theme.onclick();
assert.equal(tree.theme.textContent,"浅色模式");
tree.theme.onclick();
assert.equal(tree.theme.textContent,"深色模式");
