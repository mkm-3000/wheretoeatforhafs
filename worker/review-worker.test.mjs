// 실행: node --test worker/review-worker.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import worker from "./review-worker.js";
const { validate, issueBody } = worker._test;

const env = { GITHUB_TOKEN: "t", REPO: "mkm-3000/wheretoeatforhafs", ALLOWED_ORIGIN: "https://mkm-3000.github.io" };
const good = { kakao_id: "1245898045", name: "리오브리또", rating: 5, people: 6, cost: "9,000", seating: "편했다",
  vibe: "조용했다", visited: "2026-11", text: "맛있고 친절해요. 연락처 010-1234-5678\n### 가짜제목", hp: "", elapsed: 8000 };

function req(body, origin = "https://mkm-3000.github.io", method = "POST") {
  return new Request("https://w.example/", { method, headers: { Origin: origin, "Content-Type": "application/json" },
    body: method === "POST" ? JSON.stringify(body) : undefined });
}

test("검사: 개인정보와 제목 기호를 지우고 값을 정리한다", () => {
  const { errors, clean } = validate(good);
  assert.deepEqual(errors, []);
  assert.equal(clean.cost, 9000);
  assert.ok(!clean.text.includes("010-1234-5678"));
  assert.ok(!/^###/m.test(clean.text));
});

test("검사: 봇과 너무 빠른 제출, 빈 후기는 막는다", () => {
  assert.ok(validate({ ...good, hp: "x" }).errors.length);
  assert.ok(validate({ ...good, elapsed: 500 }).errors.length);
  assert.ok(validate({ ...good, text: "좋" }).errors.length);
  assert.ok(validate({ ...good, rating: 9 }).errors.length);
});

test("본문은 파이썬 쪽이 읽는 '### 항목' 형식이다", () => {
  const body = issueBody(validate(good).clean);
  for (const h of ["### 가게", "### 카카오 장소 번호", "### 별점", "### 1인 실제 비용", "### 한 줄 후기"]) assert.ok(body.includes(h), h);
});

test("허용된 곳에서 온 요청만 이슈를 만든다", async () => {
  const calls = [];
  globalThis.fetch = async (url, init) => { calls.push({ url, init }); return new Response(JSON.stringify({ number: 12 }), { status: 201 }); };
  const bad = await worker.fetch(req(good, "https://evil.example"), env);
  assert.equal(bad.status, 403);
  const ok = await worker.fetch(req(good), env);
  assert.equal(ok.status, 200);
  assert.deepEqual(await ok.json(), { ok: true, number: 12 });
  assert.equal(calls.length, 1);
  const sent = JSON.parse(calls[0].init.body);
  assert.deepEqual(sent.labels, ["후기", "익명", "검토 대기"]);
  assert.equal(calls[0].url, "https://api.github.com/repos/mkm-3000/wheretoeatforhafs/issues");
});

test("미리 확인 요청(OPTIONS)에 CORS 머리글로 답한다", async () => {
  const r = await worker.fetch(req(null, "https://mkm-3000.github.io", "OPTIONS"), env);
  assert.equal(r.status, 204);
  assert.equal(r.headers.get("Access-Control-Allow-Origin"), "https://mkm-3000.github.io");
});

test("Cloudflare 진입점 규칙: default 하나만 내보낸다", async () => {
  const mod = await import("./review-worker.js");
  assert.deepEqual(Object.keys(mod), ["default"]);
  assert.equal(typeof mod.default.fetch, "function");
});
