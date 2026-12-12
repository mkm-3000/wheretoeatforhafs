/* 회식 점수 계산 (mohyeon_eats/assess.py 의 score() 와 같은 규칙). 브라우저와 node 둘 다에서 동작합니다. */
(function (root) {
  var DAYS = "월화수목금토일";
  function mins(t) { var p = t.split(":"); return (+p[0]) * 60 + (+p[1]); }

  function parseHours(text) {
    var s = { days: {}, breaks: [], lastOrder: null, registered: false };
    if (!text) return s;
    text.split(";").forEach(function (raw) {
      var part = raw.trim();
      if (!part || part.charAt(0) === "※") return;
      if (part.indexOf("BT ") === 0) {
        part.slice(3).split(",").forEach(function (r) {
          var m = r.trim().match(/^(\d{1,2}:\d{2})-(\d{1,2}:\d{2})$/);
          if (m) s.breaks.push([mins(m[1]), mins(m[2])]);
        });
        return;
      }
      if (part.indexOf("LO ") === 0) { s.lastOrder = mins(part.slice(3).split(",")[0].trim()); return; }
      var sp = part.indexOf(" "), days = part.slice(0, sp), val = part.slice(sp + 1).trim();
      if (!days || days.split("").some(function (c) { return DAYS.indexOf(c) < 0; })) return;
      days.split("").forEach(function (d) {
        if (val === "휴무") s.days[d] = { closed: true };
        else if (val === "?") s.days[d] = { unknown: true };
        else {
          var m = val.match(/^(\d{1,2}:\d{2})-(\d{1,2}:\d{2})$/);
          if (!m) { s.days[d] = { unknown: true }; return; }
          var o = mins(m[1]), c = mins(m[2]);
          if (c <= o) c += 1440;
          s.days[d] = { open: o, close: c };
        }
      });
    });
    s.registered = Object.keys(s.days).some(function (d) { return !s.days[d].unknown; });
    return s;
  }

  function openDuring(s, day, start, minutes) {
    var h = s.days[day] || { unknown: true };
    if (h.unknown) return null;
    if (h.closed || h.open == null) return false;
    var end = start + minutes;
    if (start < h.open || end > h.close) return false;
    for (var i = 0; i < s.breaks.length; i++) if (start < s.breaks[i][1] && end > s.breaks[i][0]) return false;
    if (s.lastOrder != null) {
      var lo = s.lastOrder >= h.open ? s.lastOrder : s.lastOrder + 1440;
      if (start > lo) return false;
    }
    return true;
  }

  function fmtWon(n) { return n.toLocaleString("ko-KR"); }

  // 고깃집: 카카오맵 업종이 육류·고기·갈비이거나 가이드 분류가 '고깃집' (mohyeon_eats/assess.py 의 is_meat 와 같음)
  function isMeat(rec) {
    if (rec.meat !== undefined) return !!rec.meat;
    var cat = rec.category || "", sec = (rec.guide && rec.guide.section) || "";
    return /육류|고기|갈비/.test(cat) || sec === "고깃집";
  }
  // '고깃집 먼저 보기'에서 맨 위 묶음에 올릴지: 고깃집이면서 영업 중이거나 영업 추정
  function meatPriority(rec) { return isMeat(rec) && (rec.status.code === "active" || rec.status.code === "likely"); }

  // opt.budget: 1인 예상 지출액(원)
  function score(rec, opt, weights) {
    var budget = opt.budget || 15000, w = weights;
    var reasons = [], cautions = [], st = rec.status.code;
    if (["missing", "street", "closed", "paused"].indexOf(st) >= 0) return { score: 0, eligible: false, reasons: [], cautions: [rec.status.label] };
    if (rec.alcohol.level === "focused") return { score: 0, eligible: false, reasons: [], cautions: [rec.alcohol.label] };
    var cap = { confirmed: 1, likely: 0.7, unknown: 0.4, caution: 0.25, unlikely: 0 }[rec.capacity.level];
    reasons.push(rec.capacity.label.replace(/^\d+명/, opt.people + "명"));
    var est = rec.estimate.per_person, bud;
    if (est == null) { bud = 0.4; cautions.push("1인 비용을 어림할 수 없어요"); }
    else if (est <= budget) { bud = 1; reasons.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원 안"); }
    else if (est <= budget * 1.25) { bud = 0.5; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출을 조금 넘어요"); }
    else { bud = 0.1; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원을 넘어요"); }
    var ok = openDuring(parseHours(rec.hours), opt.day, mins(opt.start), opt.duration), hrs;
    if (ok === null) { hrs = 0.4; cautions.push(opt.day + "요일 영업시간 정보가 없어요"); }
    else if (ok) { hrs = 1; reasons.push(opt.day + "요일 " + opt.start + "부터 " + Math.floor(opt.duration / 60) + "시간 영업"); }
    else return { score: 0, eligible: false, reasons: [], cautions: [opt.day + "요일 " + opt.start + "~ 시간대에 영업하지 않거나 쉬는 시간이에요"] };
    var walk = rec.walk_min || 99;
    var dist = walk <= 10 ? 1 : walk <= 15 ? 0.8 : walk <= 20 ? 0.5 : 0.2;
    if (rec.walk_source === "kakao") reasons.push("학교에서 걸어서 " + walk + "분 (카카오 도보 길찾기, " + fmtWon(rec.walk_route_m || 0) + "m)");
    else reasons.push("학교에서 걸어서 약 " + walk + "분 (직선거리 " + fmtWon(rec.distance_m || 0) + "m 기준 추정)");
    var r = rec.rating_combined !== undefined ? rec.rating_combined : rec.rating;
    var n = (rec.rating_count_combined !== undefined ? rec.rating_count_combined : rec.rating_count) || 0, rep;
    if (r == null) rep = 0.4;
    else { var sh = (r * n + 3.8 * 5) / (n + 5); rep = Math.min(1, Math.max(0, (sh - 3) / 2)); }
    var stat = { active: 1, likely: 0.6, check: 0.2 }[st];
    if (st !== "active") cautions.push(rec.status.label);
    var total = cap * w.capacity + bud * w.budget + hrs * w.hours + dist * w.distance + rep * w.reputation + stat * w.status;
    total = total / (w.capacity + w.budget + w.hours + w.distance + w.reputation + w.status) * 100;
    if (rec.same_building_adult && rec.same_building_adult.length) cautions.push("같은 건물에 유흥주점이 있어요 (다른 업소)");
    if (rec.alcohol.level === "common") cautions.push(rec.alcohol.label);
    return { score: Math.round(total * 10) / 10, eligible: true, reasons: reasons, cautions: cautions };
  }

  var api = { parseHours: parseHours, openDuring: openDuring, score: score, mins: mins, isMeat: isMeat, meatPriority: meatPriority };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MohyeonScore = api;
})(this);
