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
  },{timeout:3000});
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
