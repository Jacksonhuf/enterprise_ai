import { test } from "node:test";
import assert from "node:assert/strict";
import { reactive } from "vue";
import { PagedCollection, type Page } from "./pagedCollection";
type Item={id:string};
const deferred=()=>{let resolve!:(page:Page<Item>)=>void; const promise=new Promise<Page<Item>>(r=>{resolve=r});return {resolve,promise};};
test("Paged collection ignores stale searches and stale completion while used through Vue reactive", async()=>{
  const old=deferred(), latest=deferred();
  const state=reactive(new PagedCollection<Item>(q=>q==="old"?old.promise:latest.promise,x=>x.id));
  const first=state.reset("old"), second=state.reset("new");
  old.resolve({items:[{id:"secret-old"}],next_cursor:"20"}); await first;
  assert.equal(state.loading,true); assert.deepEqual(state.items,[]);
  latest.resolve({items:[{id:"new"}],next_cursor:null}); await second;
  assert.deepEqual(state.items,[{id:"new"}]); assert.equal(state.loading,false);
});
test("Paged collection retries failed pages, suppresses duplicate calls and deduplicates overlapping rows", async()=>{
  let attempts=0; const pending=deferred();
  const state=new PagedCollection<Item>(async(_q,cursor)=>{
    if(cursor===null)return {items:[{id:"1"}],next_cursor:"20"};
    attempts++; if(attempts===1)throw new Error("暂不可用"); return pending.promise;
  },x=>x.id);
  await state.reset(); await state.next();
  assert.equal(state.error,"暂不可用"); assert.equal(state.nextCursor,"20");
  const retry=state.next(); await state.next(); assert.equal(attempts,2);
  pending.resolve({items:[{id:"1"},{id:"2"}],next_cursor:null}); await retry;
  assert.deepEqual(state.items.map(x=>x.id),["1","2"]); assert.equal(state.error,"");
  await state.next(); assert.equal(attempts,2);
});
test("Paged collection rejects nonadvancing cursors without losing existing rows",async()=>{
  const state=new PagedCollection<Item>(async(_q,cursor)=>({items:[{id:cursor??"first"}],next_cursor:"20"}),x=>x.id);
  await state.reset(); await state.next(); assert.match(state.error,/未前进/);
  assert.deepEqual(state.items,[{id:"first"}]);
});

test("Paged collections clear previously displayed resources on authorization loss",async()=>{
  const { APIError } = await import("./api");
  let calls=0;
  const state=new PagedCollection<Item>(async()=>{if(++calls===1)return {items:[{id:"restricted"}],next_cursor:"20"};throw new APIError(403,"AUTHORIZATION_DENIED","授权已撤销","trace_1");},x=>x.id);
  await state.reset();await state.next();
  assert.deepEqual(state.items,[]);assert.equal(state.nextCursor,null);assert.match(state.error,/trace_1/);
});
test("Paged collection invalidation suppresses a detached next page",async()=>{
  const pending=deferred();let calls=0;
  const state=new PagedCollection<Item>(async(_q,cursor)=>++calls===1?{items:[{id:"1"}],next_cursor:"20"}:pending.promise,x=>x.id);
  await state.reset();const load=state.next();state.invalidate();
  pending.resolve({items:[{id:"old"}],next_cursor:null});await load;
  assert.deepEqual(state.items,[{id:"1"}]);assert.equal(state.nextCursor,"20");assert.equal(state.loading,false);assert.equal(state.error,"");
});
