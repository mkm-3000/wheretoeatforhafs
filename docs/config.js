// 익명 후기 중계 서버 주소. Cloudflare Worker를 배포한 뒤 주소를 넣으면 웹페이지에서 익명 후기를 받을 수 있어요.
// 비워 두면 GitHub 이슈 양식(로그인 필요)으로 안내해요.
window.MOHYEON_CONFIG = {
  reviewEndpoint: "https://wheretoeatforhafs-review.minjack0628.workers.dev/",
  repo: "mkm-3000/wheretoeatforhafs",
  // 카카오맵 JavaScript 키 (웹페이지에 공개되는 키예요. 카카오디벨로퍼스에 등록한 도메인에서만 작동해요).
  // 비우거나 지도를 불러오지 못하면 직접 그린 거리 지도로 보여 줘요.
  kakaoMapKey: "232e137cb22d4d66e4bfd18442063c8f"
};
