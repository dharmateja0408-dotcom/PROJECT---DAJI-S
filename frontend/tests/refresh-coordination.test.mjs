import assert from "node:assert/strict";
import test from "node:test";

test("separate tabs serialize refreshes using the shared browser lock", async () => {
  let tail = Promise.resolve();
  const locks = {
    request(name, callback) {
      assert.equal(name, "dajis-refresh-session");
      const result = tail.then(callback);
      tail = result.catch(() => {});
      return result;
    },
  };
  Object.defineProperty(globalThis, "navigator", { value: { locks }, configurable: true });
  const first = await import("../src/lib/api.ts?tab=first");
  const second = await import("../src/lib/api.ts?tab=second");
  let rotating = false;
  let generation = 0;
  const post = async () => {
    assert.equal(rotating, false, "refresh requests must not overlap");
    rotating = true;
    await new Promise(resolve => setTimeout(resolve, 5));
    generation++;
    rotating = false;
    return { data: { access_token: `access-${generation}` } };
  };
  first.api.post = post;
  second.api.post = post;
  const responses = await Promise.all([
    first.refreshAccessToken(), second.refreshAccessToken(), first.refreshAccessToken(),
  ]);
  assert.deepEqual(responses.map(r => r.access_token), ["access-1", "access-2", "access-1"]);
  assert.equal(generation, 2);
});
