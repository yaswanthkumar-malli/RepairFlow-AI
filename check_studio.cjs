// Exercise the UI handlers without browser dependencies or an authenticated session.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const source = fs.readFileSync('index.html','utf8').replace('/*algorithmExamples*/[]',fs.readFileSync('algorithm_examples.json','utf8'))
const part = (start,end)=>source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start)))
const fields = {}
function $(id){
  return fields[id] ||= {options:[{},{},{}],add(x){this.options.push(x)},addEventListener(){},replaceChildren(){}}
}
$('language').value='python'
$('mode').value='rules'
const ctx = { $, val:id=>$(id).value, Option:class {}, panels:[],renderRows(){},modeUI(){},reset(){},
  location:{hash:''},document:{querySelectorAll(){return []}},window:{scrollTo(){}},
  pages:{studio:1,repository:2,projects:3,agents:4,research:5,evidence:6}}
vm.runInNewContext(part('function route(){',"window.addEventListener('hashchange'")+
  part('const examples=[','function reset(){')+part('function syntaxHint(){', "$('file').onchange="),ctx)
for(const id of Object.keys(ctx.pages)){
  ctx.location.hash='#'+id
  ctx.route()
  assert.deepEqual(Object.keys(ctx.pages).filter(k=>!$(k).hidden),[id])
}
for(let i=0;i<3;i++){
  $('example').selectedIndex=i
  for(const lang of ['java','javascript','python']){
    $('language').value=lang
    $('language').onchange()
    assert.ok($('code').value.startsWith({java:'public static',javascript:'function',python:'def'}[lang]))
    assert.equal($('example').selectedIndex,i)
  }
}
$('example').selectedIndex=-1
$('code').value='custom source'
$('language').value='java'
$('language').onchange()
assert.equal($('code').value,'custom source')
console.log('6 views, 9 example switches and custom source preservation passed')

for (let i=4;i<=10;i++){
  const lang=i===10?'sql':'python'
  $('language').value=lang
  ctx.chooseExample(i,lang)
  assert.equal($('example').selectedIndex,i)
  assert.ok(JSON.parse($('tests').value).length>0)
  assert.equal($('language').value,lang)
}
console.log('7 extended examples loaded')
