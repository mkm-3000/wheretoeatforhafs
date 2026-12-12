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

  // 고깃집(소고기·돼지고기 구이집) 여부는 데이터를 만들 때 mohyeon_eats/assess.py 의 is_meat 로 정해 rec.meat 에 넣어 둬요.
  function isMeat(rec) { return !!rec.meat; }
  // '고깃집 먼저 보기'에서 맨 위 묶음에 올릴지: 고깃집이면서 영업 중이거나 영업 추정
  function meatPriority(rec) { return isMeat(rec) && (rec.status.code === "active" || rec.status.code === "likely"); }
  // '먼저 볼 회식 종류'(types: ["meat","chicken","tteok"] 중 고른 것)에 들면서 영업 중·영업 추정인지 (assess.py 의 type_priority)
  // 'mood'는 분위기 단서(rec.mood)가 있는 곳
  function typePriority(rec, types) {
    types = types || [];
    if (!(rec.status.code === "active" || rec.status.code === "likely")) return false;
    return types.indexOf(rec.food_type) >= 0 || (types.indexOf("mood") >= 0 && !!(rec.mood && rec.mood.length));
  }

  // opt.budget: 1인 예상 지출액(원)
  // 인원에 맞는 1인 비용: 2~3명이면 큰 메뉴를 빼고 따로 계산해 둔 값 (assess.py 의 estimate_for)
  // 15시 전에 시작하면 점심 메뉴 값을 써요 (assess.py 의 estimate_for)
  function estimateFor(rec, people, start) {
    var by = rec.estimate_by || {};
    if (start && start < "15:00" && by.lunch) return by.lunch.per_person;
    var alt = by[String(people)];
    return alt ? alt.per_person : rec.estimate.per_person;
  }

  // opt.mode === "bab"(밥약·동팅): 매장 크기는 거의 보지 않고, 술 손님이 많은 곳은 조금 감점 (config.py 의 BAB_*)
  function score(rec, opt, weights) {
    var budget = opt.budget || 15000, w = weights;
    if (opt.mode === "bab") { w = Object.assign({}, weights, { capacity: 3 }); }
    var reasons = [], cautions = [], st = rec.status.code;
    if (["missing", "street", "closed", "paused"].indexOf(st) >= 0) return { score: 0, eligible: false, reasons: [], cautions: [rec.status.label] };
    if (rec.alcohol.level === "focused") return { score: 0, eligible: false, reasons: [], cautions: [rec.alcohol.label] };
    var cap = { confirmed: 1, likely: 0.9, unknown: 0.75, caution: 0.3, unlikely: 0 }[rec.capacity.level];
    reasons.push(rec.capacity.label.replace(/^\d+명/, opt.people + "명"));
    var est = estimateFor(rec, opt.people, opt.start), bud;
    if (est == null) { bud = 0.4; cautions.push("1인 비용을 어림할 수 없어요"); }
    else if (est <= budget) { bud = 1; reasons.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원 안"); }
    else if (est <= budget * 1.25) { bud = 0.5; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출을 조금 넘어요"); }
    else { bud = 0.1; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원을 넘어요"); }
    var ok = openDuring(parseHours(rec.hours), opt.day, mins(opt.start), opt.duration), hrs;
    if (ok === null) { hrs = 0.4; cautions.push(opt.day + "요일 영업시간 정보가 없어요"); }
    else if (ok) { hrs = 1; reasons.push(opt.day + "요일 " + opt.start + "부터 " + Math.floor(opt.duration / 60) + "시간" + (opt.duration % 60 ? " " + (opt.duration % 60) + "분" : "") + " 영업"); }
    else return { score: 0, eligible: false, reasons: [], cautions: [opt.day + "요일 " + opt.start + "~ 시간대에 영업하지 않거나 쉬는 시간이에요"] };
    var walk = rec.walk_min || 99;
    var dist = walk <= 10 ? 1 : walk <= 15 ? 0.8 : walk <= 20 ? 0.5 : 0.2;
    if (rec.walk_source === "kakao") reasons.push("학교에서 걸어서 " + walk + "분 (카카오 도보 길찾기, " + fmtWon(rec.walk_route_m || 0) + "m)");
    else reasons.push("학교에서 걸어서 약 " + walk + "분 (직선거리 " + fmtWon(rec.distance_m || 0) + "m 기준 추정)");
    var r = rec.rating_combined, rep;  // 이미 근거 수만큼 기준 별점으로 끌어당긴 값 (assess.py 의 rate)
    rep = r == null ? 0.4 : Math.min(1, Math.max(0, (r - 3) / 2));
    var stat = { active: 1, likely: 0.6, check: 0.2 }[st];
    if (st !== "active") cautions.push(rec.status.label);
    var total = cap * w.capacity + bud * w.budget + hrs * w.hours + dist * w.distance + rep * w.reputation + stat * w.status;
    total = total / (w.capacity + w.budget + w.hours + w.distance + w.reputation + w.status) * 100;
    if (rec.same_building_adult && rec.same_building_adult.length) cautions.push("같은 건물에 유흥주점이 있어요 (다른 업소)");
    if (rec.alcohol.level === "common") { cautions.push(rec.alcohol.label); if (opt.mode === "bab") total *= 0.9; }
    if (opt.mode === "bab" && rec.food_type === "meat") { total *= 0.85; cautions.push("밥약·동팅엔 고깃집을 잘 가지 않아요"); }
    if (opt.mode === "bab" && rec.mood && rec.mood.length) reasons.push("분위기: " + rec.mood.slice(0, 3).join(", "));
    return { score: Math.round(total * 10) / 10, eligible: true, reasons: reasons, cautions: cautions };
  }

  var api = { parseHours: parseHours, openDuring: openDuring, score: score, mins: mins, isMeat: isMeat, meatPriority: meatPriority, typePriority: typePriority, estimateFor: estimateFor };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MohyeonScore = api;
})(this);
