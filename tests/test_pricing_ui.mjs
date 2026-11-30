import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../web/app.js',import.meta.url),'utf8');
function pricing(user,language=0){
 const context=vm.createContext({
  studioLabels:{},adminLabels:{},user,language,
  config:{prices:{plus:50,mentor:150,center:300},ai_limits:{free:5,plus:15,mentor:35,center:50},
   ai_routes:{free:{provider:'deepseek'},plus:{provider:'openai'},mentor:{provider:'openai'},center:{provider:'openai'}}},
  heading:(title,subtitle)=>`<h1>${title}</h1><p>${subtitle}</p>`,icon:()=>'',
  button:(label,action)=>`<button data-action="${action}">${label}</button>`
 });
 vm.runInContext(source.slice(0,source.indexOf('let lang=')),context);
 vm.runInContext('function t(k){return translations[k]?.[language]||k}',context);
 vm.runInContext(source.slice(source.indexOf('function adminAccessNotice'),source.indexOf('async function renderSupport')),context);
 const area={innerHTML:''};context.renderPlans(area);return area.innerHTML;
}

test('admin pricing has no purchase actions in all three languages',()=>{
 for(let language=0;language<3;language++){
  const html=pricing({plan:'center',admin_access:true},language);
  assert.doesNotMatch(html,/data-action="buy:/);
  assert.equal((html.match(/class="price">0 /g)||[]).length,4);
  assert.match(html,/role="status"/);
  assert.match(html,/Plus, AI Mentor/);
  assert.match(html,/50 /);
 }
});
test('ordinary free users see the three real upgrade options',()=>{
 const html=pricing({plan:'free',admin_access:false});
 assert.equal((html.match(/data-action="buy:/g)||[]).length,3);
 for(const amount of [50,150,300])assert.ok(html.includes(`class="price">${amount} `));
 assert.doesNotMatch(html,/admin-access-notice/);
});
test('Plus users can only buy the higher plans',()=>{
 const html=pricing({plan:'plus',admin_access:false});
 assert.doesNotMatch(html,/data-action="buy:plus"/);
 assert.match(html,/data-action="buy:mentor"/);
 assert.match(html,/data-action="buy:center"/);
});
test('paid Center users retain paid membership display',()=>{
 const html=pricing({plan:'center',admin_access:false});
 assert.doesNotMatch(html,/data-action="buy:/);
 assert.doesNotMatch(html,/admin-access-notice/);
 assert.match(html,/class="price">300 /);
});
