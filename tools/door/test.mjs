// The page must answer exactly as `meow inspect` does.
// usage: node tools/door/test.mjs path/to/meow
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { runInNewContext } from "node:vm";

const here = import.meta.dirname, root = resolve(here,"../.."), meow = resolve(process.argv[2]);
const script = readFileSync(join(here,"index.html"),"utf8").match(/<script>([\s\S]*?)<\/script>/)[1];
const { inspect, encode, CATS } = runInNewContext(script+"\n({inspect,encode,CATS})",{TextDecoder,TextEncoder});

const sources = Object.values(CATS);
for (const dir of ["MEOW","probes","hairball","tools/inspector"])
  for (const f of readdirSync(join(root,dir))) if (f.endsWith(".meow")) sources.push(readFileSync(join(root,dir,f),"utf8"));
sources.push("","\n\n","woof","meo","meoww","MeOw\r\n\r\nmeow","MeOw\u2028mEOW","MeOw\u3000","\ufeffMeOw","MeOw 🐈",
  "meow "+"MEOW ".repeat(15),"meow mEOW "+"MEOW ".repeat(15),"meow MeOw "+"meow ".repeat(15),"meoW "+"MMMM",
  "meoW MEOW MEOW","meoW MEoW meOw","mEOw meow\nmEOw meow meow","MEOW MEOW","MEOW MEOW meow","MEOW MEOW meow meow");

// Small random programs: a few labels, so jumps both hit and miss.
let seed = 2027;
const roll = n => (seed = (seed*1103515245+12345)%2147483648)%n;
for (let i=0;i<1500;i++) {
  const lines = [];
  for (let j=1+roll(6);j>0;j--) {
    const op = roll(4) ? roll(31) : 6+roll(4);
    const d = op<15 ? [op] : [15,op-15];
    if (op===1) for (let k=roll(3);k>0;k--) d.push(roll(8),roll(16));
    else if (op<10) d.push(roll(3));
    if (!roll(12)) d.push(roll(16));
    lines.push(d.map(encode).join(" "));
  }
  sources.push(lines.join(roll(8) ? "\n" : "\r\n"));
}

const work = mkdtempSync(join(tmpdir(),"door-"));
try {
  const names = sources.map((s,i)=>{ writeFileSync(join(work,"c"+i),s); return "c"+i; });
  const run = spawnSync(meow,["inspect",...names],{cwd:work,encoding:"utf8",maxBuffer:1<<24});
  assert.equal(run.stderr,"");
  const answers = run.stdout.trimEnd().split("\n");
  assert.equal(answers.length,sources.length);
  const seen = {in:0,out:0};
  sources.forEach((s,i)=>{
    const why = inspect(s);
    seen[why ? "out" : "in"]++;
    assert.equal(`c${i}: ${why ? "🫳 pushed off the table. "+why : "🐈 may come in"}`,answers[i],JSON.stringify(s));
  });
  assert(seen.in>100 && seen.out>100,JSON.stringify(seen));
  console.log(`PASS door: ${sources.length} cats, ${seen.in} came in`);
} finally { rmSync(work,{recursive:true}); }
