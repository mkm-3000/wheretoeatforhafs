// 익명 후기 중계 서버 (Cloudflare Workers)
//
// 웹페이지에서 보낸 후기를 검사한 뒤, 저장소에 '후기 · 익명 · 검토 대기' 이슈로 만듭니다.
// 글쓴이의 IP나 기기 정보는 이슈에 남기지 않아요. 연속 제출만 막으려고 IP를 해시해 30초 동안 기억합니다.
// 관리자가 이슈에 '승인' 라벨을 붙여야 웹페이지에 반영돼요(.github/workflows/community.yml).
//
// 환경 변수(Cloudflare 대시보드 → Worker → Settings → Variables and Secrets):
//   GITHUB_TOKEN    (Secret) 이 저장소에만 Issues 쓰기 권한이 있는 fine-grained 토큰
//   REPO            예: mkm-3000/wheretoeatforhafs
//   ALLOWED_ORIGIN  예: https://mkm-3000.github.io

const SEATING = ["편했다", "보통", "어려웠다", "모름"];
const VIBE = ["조용했다", "보통", "술손님 많았다", "모름"];
const PRIVATE = /(?:https?:\/\/|www\.)\S+|[\w.+-]+@[\w-]+\.\w+|01[016789][-\s]?\d{3,4}[-\s]?\d{4}|0\d{1,2}[-\s]?\d{3,4}[-\s]?\d{4}/g;

function cors(env, origin) {
  const allowed = (env.ALLOWED_ORIGIN || "").split(",").map((s) => s.trim()).filter(Boolean);
  const ok = allowed.includes(origin);
  return {
    "Access-Control-Allow-Origin": ok ? origin : allowed[0] || "null",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Vary": "Origin",
    "_ok": ok,
  };
}

function json(body, status, headers) {
  const h = { ...headers, "Content-Type": "application/json; charset=utf-8" };
  delete h._ok;
  return new Response(JSON.stringify(body), { status, headers: h });
}

function validate(d) {
  const errors = [];
  if (!d || typeof d !== "object") return { errors: ["형식이 올바르지 않아요."] };
  if (d.hp) errors.push("자동 입력으로 보여요.");
  if (!(Number(d.elapsed) >= 3000)) errors.push("너무 빨리 제출했어요. 잠시 뒤 다시 시도해 주세요.");
  const kakaoId = String(d.kakao_id || "");
  const name = String(d.name || "").trim().slice(0, 40);
  if (!/^\d{4,12}$/.test(kakaoId) || !name) errors.push("가게를 골라 주세요.");
  const rating = Number(d.rating);
  if (!Number.isInteger(rating) || rating < 1 || rating > 5) errors.push("별점을 골라 주세요.");
  const people = d.people === "" || d.people == null ? null : Number(d.people);
  if (people !== null && !(Number.isInteger(people) && people >= 1 && people <= 60)) errors.push("인원은 1~60명으로 적어 주세요.");
  const cost = d.cost === "" || d.cost == null ? null : Number(String(d.cost).replace(/[^\d]/g, ""));
  if (cost !== null && !(cost >= 1000 && cost <= 200000)) errors.push("1인 비용은 1,000~200,000원 사이로 적어 주세요.");
  const seating = SEATING.includes(d.seating) ? d.seating : "모름";
  const vibe = VIBE.includes(d.vibe) ? d.vibe : "모름";
  const visited = /^20\d\d-(0[1-9]|1[0-2])$/.test(d.visited || "") ? d.visited : "";
  let text = String(d.text || "").replace(/\r/g, "").trim();
  if (text.length < 5) errors.push("후기를 다섯 글자 이상 적어 주세요.");
  if (text.length > 300) errors.push("후기는 300자까지예요.");
  text = text.replace(PRIVATE, "[지움]").replace(/[<>]/g, "").replace(/^#+\s*/gm, "");
  return { errors, clean: { kakaoId, name, rating, people, cost, seating, vibe, visited, text } };
}

function issueBody(c) {
  const stars = "★".repeat(c.rating);
  return [
    "### 가게", "", c.name, "",
    "### 카카오 장소 번호", "", c.kakaoId, "",
    "### 별점", "", `${stars} (${c.rating})`, "",
    "### 함께 간 인원", "", c.people ?? "_No response_", "",
    "### 1인 실제 비용", "", c.cost ?? "_No response_", "",
    "### 여럿이 앉기", "", c.seating, "",
    "### 저녁 분위기", "", c.vibe, "",
    "### 방문 시기", "", c.visited || "_No response_", "",
    "### 한 줄 후기", "", c.text, "",
    "---",
    "웹페이지 익명 후기로 들어왔어요. 내용이 괜찮으면 '승인' 라벨을 붙여 주세요. 부적절하면 라벨 없이 닫거나 지워 주세요.",
  ].join("\n");
}

async function hashIp(ip) {
  const day = new Date().toISOString().slice(0, 10);
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ip + day));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

// Cloudflare Workers는 이 파일에서 내보낸(export) 것을 Worker 진입점으로 해석해요.
// 그래서 default 하나만 내보내고, 테스트용 함수는 함수가 아닌 객체(_test) 안에 넣어 둡니다.
export default {
  _test: { validate, issueBody },
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const h = cors(env, origin);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: (({ _ok, ...x }) => x)(h) });
    if (request.method !== "POST") return json({ ok: false, error: "POST로 보내 주세요." }, 405, h);
    if (!h._ok) return json({ ok: false, error: "허용되지 않은 곳에서 온 요청이에요." }, 403, h);

    let data;
    try { data = await request.json(); } catch { return json({ ok: false, error: "형식이 올바르지 않아요." }, 400, h); }
    const { errors, clean } = validate(data);
    if (errors.length) return json({ ok: false, error: errors[0] }, 400, h);

    // 같은 곳에서 30초 안에 다시 보내면 막습니다 (IP 원문은 저장하지 않아요)
    const cache = typeof caches !== "undefined" ? caches.default : null;
    const ip = request.headers.get("CF-Connecting-IP") || "";
    if (cache && ip) {
      const key = new Request(`https://rate-limit.invalid/${await hashIp(ip)}`);
      if (await cache.match(key)) return json({ ok: false, error: "조금 뒤에 다시 보내 주세요." }, 429, h);
      await cache.put(key, new Response("1", { headers: { "Cache-Control": "max-age=30" } }));
    }

    // 대시보드에 값을 붙여 넣을 때 앞뒤 빈칸·줄바꿈이 섞여도 동작하도록 정리해요.
    const repo = String(env.REPO || "").trim();
    const token = String(env.GITHUB_TOKEN || "").trim();
    const res = await fetch(`https://api.github.com/repos/${repo}/issues`, {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${token}`,
        "Accept": "application/vnd.github+json",
        "User-Agent": "wheretoeatforhafs-review-worker",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ title: `[익명 후기] ${clean.name}`, body: issueBody(clean), labels: ["후기", "익명", "검토 대기"] }),
    });
    if (!res.ok) {
      // 원인 확인용: Cloudflare 로그(Observability)에만 남고 글쓴이에게는 보이지 않아요. 토큰 값은 남기지 않습니다.
      const detail = (await res.text()).slice(0, 300);
      console.error(`GitHub 이슈 생성 실패: ${res.status} ${detail}`);
    }
    // github_status는 원인 확인용 숫자(401 토큰 오류, 403 권한 없음, 404 저장소 못 찾음, 422 내용 오류)만 알려 주고 토큰은 드러내지 않아요.
    if (!res.ok) return json({ ok: false, error: "저장하지 못했어요. 잠시 뒤 다시 시도해 주세요.", github_status: res.status, repo_checked: JSON.stringify(env.REPO ?? null), token_set: Boolean(token) }, 502, h);
    const issue = await res.json();
    return json({ ok: true, number: issue.number }, 200, h);
  },
};
