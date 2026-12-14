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

  // 시작 시각에 들어갈 수 있으면 언제까지 있을 수 있는지 (hours.py 의 Schedule.room)
  function room(s, day, start) {
    var ok = openDuring(s, day, start, 0);
    if (ok === null) return null;
    if (!ok) return { until: null };
    var h = s.days[day], until = h.close, why = "close";
    for (var i = 0; i < s.breaks.length; i++) { var b0 = s.breaks[i][0]; if (start < b0 && b0 < until) { until = b0; why = "break"; } }
    var lo = null;
    if (s.lastOrder != null) { lo = s.lastOrder >= h.open ? s.lastOrder : s.lastOrder + 1440; if (lo < start || lo > until) lo = null; }
    return { until: until, why: why, last_order: lo };
  }
  function fmtTime(m) {  // hours.py 의 fmt
    var nxt = m >= 1440; m %= 1440;
    var t = String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
    return nxt && m ? "다음 날 " + t : (nxt ? "24:00" : t);
  }
  function dur(m) {  // assess.py 의 _dur
    var h = Math.floor(m / 60), mm = m % 60;
    return (h ? h + "시간" : "") + (h && mm ? " " : "") + (mm || !h ? mm + "분" : "");
  }

  // 공휴일 영업 여부를 예년 후기로 판단 (holidays.py 의 judge 와 같음)
  var KIND_LABELS = { seollal: "설 연휴", chuseok: "추석 연휴", christmas: "성탄절", holiday: "공휴일" };
  function srcText(ev, key) {  // holidays.py 의 _src_text
    var parts = [], src = ev.src || {};
    for (var name in src) if (src[name][key]) parts.push(name + " " + src[name][key]);
    return parts.length > 1 ? "(" + parts.join(" · ") + ")" : (parts.length ? "(" + parts[0].split(" ")[0] + ")" : "");
  }
  // 공휴일 이름을 하나로 맞춰요 (holidays.py 의 canon)
  var NAMED = { "신정": ["신정", "1월1일", "새해"], "삼일절": ["삼일절", "3·1절", "3.1절"], "노동절": ["노동절", "근로자의날"],
    "어린이날": ["어린이날"], "부처님오신날": ["부처님오신날", "석가탄신일"], "현충일": ["현충일"], "제헌절": ["제헌절"],
    "광복절": ["광복절"], "개천절": ["개천절"], "한글날": ["한글날"] };
  function canon(name) {
    var n = (name || "").replace(/ /g, "");
    if (n.indexOf("대체") >= 0) return null;
    for (var k in NAMED) for (var i = 0; i < NAMED[k].length; i++) if (n.indexOf(NAMED[k][i].replace(/ /g, "")) >= 0) return k;
    return null;
  }
  function holidayJudge(rec, kind, name) {
    var label = KIND_LABELS[kind] || "공휴일", rules = rec.holiday_rule || {}, c = name ? canon(name) : null;
    var rule = (c && rules["name:" + c]) || rules[kind];
    if (rule) {  // 가게가 직접 밝힌 영업 안내가 후기보다 우선
      if (rule.state === "closed") return { factor: 0.3, reason: null, caution: "⚠ 영업 안내(" + rule.src + ")에 '" + rule.note + "'라고 나와 있어요" };
      return { factor: 1, reason: "영업 안내(" + rule.src + "): " + rule.note, caution: null };
    }
    var ev = (rec.holiday_open || {})[kind] || {}, op = ev.open || 0, cl = ev.closed || 0;
    if (cl && cl === op) return { factor: 0.8, reason: null, caution: "⚠ 예년 " + label + " 영업 후기가 엇갈려요(영업 " + op + "건 · 휴무 " + cl + "건). 전화로 확인하세요" };
    if (cl && cl > op) return { factor: 0.5, reason: null, caution: "⚠ 예년 " + label + "에 쉬었다는 후기가 " + cl + "건" + srcText(ev, "closed") + " 있어요. 꼭 전화로 확인하세요" };
    if (op) return { factor: 1, reason: "예년 " + label + "에도 영업한 후기 " + op + "건" + srcText(ev, "open"), caution: null };
    return { factor: 1, reason: null, caution: null };  // 예년 후기가 없으면 카드에 적지 않아요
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
    var budget = Math.max(opt.budget || 15000, 10000), w = weights;
    var duration = opt.duration || (opt.mode === "bab" ? 60 : 120);
    if (opt.mode === "bab") { w = Object.assign({}, weights, { capacity: 3 }); }
    var reasons = [], cautions = [], st = rec.status.code;
    if (["missing", "street", "closed", "paused"].indexOf(st) >= 0) return { score: 0, eligible: false, reasons: [], cautions: [rec.status.label] };
    if (rec.alcohol.level === "focused") return { score: 0, eligible: false, reasons: [], cautions: [rec.alcohol.label] };
    var cap = { confirmed: 1, likely: 0.9, unknown: 0.75, caution: opt.people <= 6 ? 0.6 : opt.people <= 11 ? 0.3 : 0.1, unlikely: 0 }[rec.capacity.level];
    reasons.push(rec.capacity.label.replace(/^\d+명/, opt.people + "명"));
    var est = estimateFor(rec, opt.people, opt.start), bud;
    if (est == null) { bud = 0.4; cautions.push("1인 비용을 어림할 수 없어요"); }
    else if (est <= budget) { bud = 1; reasons.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원 안"); }
    else if (est <= budget * 1.25) { bud = 0.5; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출을 조금 넘어요"); }
    else { bud = 0.1; cautions.push("1인 약 " + fmtWon(est) + "원 · 예상 지출 " + fmtWon(budget) + "원을 넘어요"); }
    // 시작 시각에 들어갈 수 있는지만 걸러 내고, 마감까지 여유는 점수와 안내 문구로 알려 줘요 (assess.py 와 같음)
    var t0 = mins(opt.start), rm = room(parseHours(rec.hours), opt.day, t0), hrs;
    if (rm === null) { hrs = 0.4; cautions.push(opt.day + "요일 영업시간 정보가 없어요"); }
    else if (rm.until === null) return { score: 0, eligible: false, reasons: [], cautions: [opt.day + "요일 " + opt.start + "에 문을 닫았거나 쉬는 시간·주문 마감 뒤예요"] };
    else {
      var left = rm.until - t0, endTxt = fmtTime(rm.until) + (rm.why === "break" ? " 쉬는 시간 시작" : " 마감");
      if (left >= duration) { hrs = 1; reasons.push(endTxt + "까지 " + dur(left) + " 여유"); }
      else if (opt.mode === "bab" && left < 30) { hrs = 0; cautions.push("⚠ " + endTxt + "까지 " + dur(left) + "뿐이에요. 다른 곳을 추천해요"); }
      else { hrs = left >= duration / 2 ? 0.5 : 0.2; cautions.push("⚠ " + endTxt + "이라 " + dur(left) + " 안에 끝내야 해요"); }
      if (rm.last_order !== null && rm.last_order - t0 <= 60) cautions.push("주문 마감이 " + fmtTime(rm.last_order) + "이에요. 도착하면 바로 주문하세요");
    }
    var walk = rec.walk_min || 99;
    var dist = walk <= 5 ? 1 : walk <= 10 ? 0.85 : walk <= 15 ? 0.65 : walk <= 20 ? 0.4 : 0.15;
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
    if (opt.mode !== "bab" && rec.solo_meal) total *= 0.88;  // config.SOLO_MEAL_FACTOR
    if (opt.mode === "bab" && rec.food_type === "meat") { total *= 0.85; cautions.push("밥약·동팅엔 고깃집을 잘 가지 않아요"); }
    var hj = null;
    if (opt.holiday) { hj = holidayJudge(rec, opt.holiday, opt.holidayName); total *= hj.factor; if (hj.reason) reasons.push(hj.reason); if (hj.caution) cautions.push(hj.caution); }
    if (opt.mode === "bab" && rec.mood && rec.mood.length) reasons.push("분위기: " + rec.mood.slice(0, 3).join(", "));
    var fit = hrs === 1 && (!hj || hj.factor >= 1) && !(opt.mode !== "bab" && opt.people > 6 && rec.capacity.level === "caution");
    return { score: Math.round(total * 10) / 10, eligible: true, reasons: reasons, cautions: cautions, fit: fit };
  }

  var api = { holidayJudge: holidayJudge, parseHours: parseHours, openDuring: openDuring, room: room, fmtTime: fmtTime, dur: dur, score: score, mins: mins, isMeat: isMeat, meatPriority: meatPriority, typePriority: typePriority, estimateFor: estimateFor };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MohyeonScore = api;
})(this);
