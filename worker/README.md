# 익명 후기 중계 서버

웹페이지(GitHub Pages)는 글을 저장할 수 없어서, 익명 후기를 받아 저장소 이슈로 옮겨 주는 작은 서버가 필요해요.
Cloudflare Workers 무료 요금제로 충분해요(하루 10만 번 요청까지).

## 흐름

1. 웹페이지 '후기 남기기'에서 로그인 없이 후기를 보내요.
2. 이 서버가 내용을 검사해요. 전화번호·이메일·인터넷 주소는 지우고, 자동 입력과 30초 안의 연속 제출은 막아요.
3. 저장소에 `후기 · 익명 · 검토 대기` 라벨이 붙은 이슈를 만들어요. 글쓴이의 IP나 기기 정보는 남기지 않아요.
4. 관리자가 이슈에 `승인` 라벨을 붙이면 `.github/workflows/community.yml`이 데이터에 반영하고 웹페이지를 다시 만들어요.

이슈는 토큰을 만든 계정(관리자) 이름으로 만들어져요. 공개 저장소라 승인 전에도 이슈 목록에서는 보이니, 부적절한 글은 라벨 없이 닫거나 지워 주세요.

## 배포하기 (대시보드, 10분 정도)

1. **GitHub 토큰 만들기**: GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token
   - Repository access: `Only select repositories` → `wheretoeatforhafs`
   - Permissions → Repository permissions → **Issues: Read and write** (다른 권한은 주지 마세요)
   - 만료일을 정하고 만든 뒤 토큰을 복사해 둬요.
2. **Worker 만들기**: https://dash.cloudflare.com 가입·로그인 → Workers & Pages → Create → Create Worker → 이름 `wheretoeatforhafs-review` → Deploy
3. **코드 넣기**: Edit code → 기본 코드를 지우고 `review-worker.js` 내용을 붙여 넣기 → Deploy
4. **설정 값 넣기**: Worker → Settings → Variables and Secrets
   - `REPO` (Text): `mkm-3000/wheretoeatforhafs`
   - `ALLOWED_ORIGIN` (Text): `https://mkm-3000.github.io`
   - `GITHUB_TOKEN` (Secret): 1번에서 복사한 토큰
5. **주소 알려 주기**: Worker 주소(`https://wheretoeatforhafs-review.<내 이름>.workers.dev`)를 `docs/config.js`의 `reviewEndpoint`에 넣어 저장소에 올려요.

## 테스트

```bash
node --test worker/review-worker.test.mjs
```
