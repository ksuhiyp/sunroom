// node --test plugin/tools/test_verdict_page_js.mjs
// The eye-verdict page's answer state (verdict_page.js), loaded the way the page inlines it: one script, one global.
import test from "node:test";
import assert from "node:assert";
import fs from "node:fs";
import vm from "node:vm";

const source = fs.readFileSync(new URL("./verdict_page.js", import.meta.url), "utf8");

function load() {
  const context = {};
  vm.runInNewContext(source, context);
  return context.VerdictState;
}

// An object made in the script's own realm differs in prototype from this one's: compare plain copies.
const plain = (value) => JSON.parse(JSON.stringify(value));

function memoryStorage(initial = {}) {
  const items = new Map(Object.entries(initial));
  return {
    getItem: (key) => (items.has(key) ? items.get(key) : null),
    setItem: (key, value) => { items.set(key, String(value)); },
    items,
  };
}

const KEY = "sunroom-verdicts:gate-1";

function data(overrides = {}) {
  return {
    run: "gate-1",
    build: "b1",
    pictures: [
      { id: "p1", questions: [{ id: "q1", kind: "looks" }, { id: "q2", kind: "which", choices: ["warm", "cool"] }] },
      { id: "p2", questions: [{ id: "q3", kind: "pair" }] },
      { id: "p3", questions: [{ id: "q4", kind: "looks" }] },
    ],
    ...overrides,
  };
}

test("answers survive a reload", () => {
  const VerdictState = load();
  const storage = memoryStorage();
  const first = VerdictState.create(data(), storage);
  first.answer("q1", "right", "");
  first.answer("q2", "warm", "a little yellow");
  const second = VerdictState.create(data(), storage);
  assert.deepStrictEqual(plain(second.answers()), plain(first.answers()));
  assert.strictEqual(second.answers().q2.choice, "warm");
  assert.strictEqual(second.answers().q2.words, "a little yellow");
  assert.strictEqual(second.dropped, 0);
});

test("a rebuild keeps known ids and drops removed ones", () => {
  const VerdictState = load();
  const storage = memoryStorage();
  const before = VerdictState.create(
    data({ pictures: [{ id: "p1", questions: [{ id: "q1", kind: "looks" }, { id: "q9", kind: "looks" }] }] }), storage);
  before.answer("q1", "off", "");
  before.answer("q9", "right", "");
  const after = VerdictState.create(
    data({ build: "b2", pictures: [{ id: "p1", questions: [{ id: "q1", kind: "looks" }] }] }), storage);
  assert.deepStrictEqual(Object.keys(after.answers()), ["q1"]);
  assert.strictEqual(after.answers().q1.choice, "off");
  assert.strictEqual(after.dropped, 1);
});

test("navigation clamps", () => {
  const VerdictState = load();
  const state = VerdictState.create(data(), memoryStorage());
  assert.strictEqual(state.picture(), 0);
  state.prev();
  assert.strictEqual(state.picture(), 0);
  state.next();
  state.next();
  assert.strictEqual(state.picture(), 2);
  state.next();
  assert.strictEqual(state.picture(), 2);
  state.go(1);
  assert.strictEqual(state.picture(), 1);
  state.go(99);
  assert.strictEqual(state.picture(), 2);
  state.go(-5);
  assert.strictEqual(state.picture(), 0);
});

test("done needs every question", () => {
  const VerdictState = load();
  const state = VerdictState.create(data(), memoryStorage());
  assert.strictEqual(state.done(0), false);
  state.answer("q1", "right", "");
  assert.strictEqual(state.done(0), false);
  state.answer("q2", "cant-see", "");
  assert.strictEqual(state.done(0), true);
  assert.strictEqual(state.done(1), false);
});

test("payload has run, build and answers", () => {
  const VerdictState = load();
  const state = VerdictState.create(data(), memoryStorage(), () => new Date("2026-12-05T10:20:30.000Z"));
  state.answer("q3", "left", "the left one");
  assert.deepStrictEqual(plain(state.payload()), {
    run: "gate-1",
    build: "b1",
    answers: { q3: { choice: "left", words: "the left one", at: "2026-12-05T10:20:30.000Z" } },
  });
});

test("file name is ASCII", () => {
  const VerdictState = load();
  assert.strictEqual(VerdictState.fileName("gate Ω 1"), "answers-gate___1.json");
  assert.strictEqual(VerdictState.fileName("gate-20261203-153937_a.b"), "answers-gate-20261203-153937_a.b.json");
});

test("a choice the question does not offer, or an unknown question, is refused", () => {
  const VerdictState = load();
  const state = VerdictState.create(data(), memoryStorage());
  assert.throws(() => state.answer("q1", "left", ""));     // looks: right, off
  assert.throws(() => state.answer("q3", "off", ""));      // pair: left, right
  assert.throws(() => state.answer("q2", "right", ""));    // which: its own choices
  assert.throws(() => state.answer("nope", "right", ""));
  assert.deepStrictEqual(plain(state.answers()), {});
  for (const choice of ["right", "off", "cant-see", "not-sure"]) state.answer("q1", choice, "");
  for (const choice of ["left", "right", "cant-see", "not-sure"]) state.answer("q3", choice, "");
  for (const choice of ["warm", "cool", "cant-see", "not-sure"]) state.answer("q2", choice, "");
});

test("a corrupt store starts empty", () => {
  const VerdictState = load();
  for (const stored of ["{not json", "42", "null", "[1,2]", "{\"answers\": 7}"]) {
    const state = VerdictState.create(data(), memoryStorage({ [KEY]: stored }));
    assert.deepStrictEqual(plain(state.answers()), {});
    assert.strictEqual(state.dropped, 0);
    state.answer("q1", "right", "");
    assert.strictEqual(state.answers().q1.choice, "right");
  }
});

test("a stored answer the page no longer offers is dropped", () => {
  const VerdictState = load();
  const stored = JSON.stringify({ answers: {
    q1: { choice: "left", words: "", at: "2026-12-05T10:00:00.000Z" },    // looks has no left
    q2: { choice: "warm", words: "ok", at: "2026-12-05T10:00:00.000Z" },
    q4: "right",                                                         // not an answer
  } });
  const state = VerdictState.create(data(), memoryStorage({ [KEY]: stored }));
  assert.deepStrictEqual(Object.keys(state.answers()), ["q2"]);
  assert.strictEqual(state.dropped, 2);
});

test("the picture he was on is kept across a reload", () => {
  const VerdictState = load();
  const storage = memoryStorage();
  VerdictState.create(data(), storage).go(2);
  assert.strictEqual(VerdictState.create(data(), storage).picture(), 2);
  const shorter = data({ pictures: [data().pictures[0]] });
  assert.strictEqual(VerdictState.create(shorter, storage).picture(), 0);
});

test("the answers are kept under the run, not the build", () => {
  const VerdictState = load();
  const storage = memoryStorage();
  VerdictState.create(data(), storage).answer("q1", "right", "");
  assert.deepStrictEqual([...storage.items.keys()], [KEY]);
});

test("a storage that refuses to save does not stop the page", () => {
  const VerdictState = load();
  const storage = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("full"); } };
  const state = VerdictState.create(data(), storage);
  state.answer("q1", "right", "");
  assert.strictEqual(state.answers().q1.choice, "right");
  assert.strictEqual(state.saveFailed, true);
});

test("the script can sit inside a page's <script> element", () => {
  assert.doesNotMatch(source, /<\/|<!--/);
});
