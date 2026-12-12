// 익명 후기 중계 서버 주소. Cloudflare Worker를 배포한 뒤 주소를 넣으면 웹페이지에서 익명 후기를 받을 수 있어요.
// 비워 두면 GitHub 이슈 양식(로그인 필요)으로 안내해요.
window.MOHYEON_CONFIG = {
  reviewEndpoint: "https://wheretoeatforhafs-review.minjack0628.workers.dev/",
  repo: "mkm-3000/wheretoeatforhafs"
};
