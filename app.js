/* ==========================================================================
   2027 최저시급·주휴수당·4대보험 실수령액 계산기 — 계산 로직 + UI
   --------------------------------------------------------------------------
   기준일: 2026-12-21
   - 고용노동부 고시 제2026-60호 「2027년 적용 최저임금 고시」(2026.8.5.)
     시간급 10,700원 (월 환산 2,236,300원, 209시간 기준) / 2026년 10,320원
   - 근로기준법 제55조 · 시행령 제18조: 주휴수당 (주 15시간 이상, 개근,
     다음 주 근무 예정 / (주 소정근로시간 ÷ 40) × 8시간 × 시급, 최대 8시간)
   - 2027년 4대보험 근로자 부담
     · 국민연금 5.0% (총 10%, 확정) / 기준소득월액 410,000~6,590,000원(2026.7~2027.6)
     · 건강보험 3.595% (7.19% 동결, 확정)
     · 장기요양 건강보험료 × 13.90% (소득 대비 0.9994%, 의결·시행령 공포 전)
     · 고용보험 0.9% (현행 1.8% 기준) / 정부안 1.0% (시행령 공포 전)
     · 산재보험은 사업주 전액 부담
   - 비과세 식대 월 20만원 (소득세법 제12조 제3호)
   - 각 보험료는 10원 미만 절사 / 국민연금 기준소득월액은 천원 미만 절사
   ※ 소득세·지방소득세(근로소득 간이세액표)는 이 계산에 포함하지 않습니다.
   ========================================================================== */
(function () {
  'use strict';

  var CFG = window.HOURLY_WAGE_CONFIG || {};

  var POLICY = {
    standardDate: '2026-12-21',
    minWage: { 2026: 10320, 2027: 10700 },
    minWageMonthly: { 2026: 2156880, 2027: 2236300 },
    currentMinWage: 10700,
    fullTimeMonthlyHours: 209,
    fullTimeWorkHours: 174,
    fullTimeHolidayHours: 35,
    holiday: { minWeeklyHours: 15, divisor: 40, maxHours: 8 },
    insurance: {
      pensionRate: 0.05,
      pensionMinBase: 410000,
      pensionMaxBase: 6590000,
      healthRate: 0.03595,
      ltcRatio: 0.1390,
      employmentRate: 0.009,
      employmentRateProposed: 0.010,
      mealTaxFreeMax: 200000
    },
    standardDisclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  };

  /* ------------------------------------------------------------------ *
   *  유틸
   * ------------------------------------------------------------------ */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  function numOf(v) {
    var n = Number(String(v == null ? '' : v).replace(/[^0-9.\-]/g, ''));
    return isFinite(n) ? n : 0;
  }
  function clamp(v, min, max) {
    v = Number(v);
    if (!isFinite(v)) return min;
    return Math.max(min, Math.min(max, v));
  }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtWon(n) { return Math.round(Number(n) || 0).toLocaleString('ko-KR') + '원'; }
  function fmtNum(n, d) {
    var v = Number(n) || 0;
    if (d == null) return Math.round(v).toLocaleString('ko-KR');
    return v.toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function floor10(x) { return Math.floor(x / 10 + 1e-7) * 10; }
  function floor1000(x) { return Math.floor(x / 1000 + 1e-9) * 1000; }
  function pctStr(x) { return (Math.round(x * 100000) / 1000).toFixed(3).replace(/\.?0+$/, '') + '%'; }

  /* ------------------------------------------------------------------ *
   *  순수 계산 로직
   * ------------------------------------------------------------------ */
  function normalize(raw) {
    raw = raw || {};
    return {
      wage: Math.max(0, Math.round(numOf(raw.wage))),
      dayHours: clamp(numOf(raw.dayHours), 1, 12),
      workDays: Math.round(clamp(numOf(raw.workDays), 1, 7)),
      meal: clamp(numOf(raw.meal), 0, POLICY.insurance.mealTaxFreeMax),
      employmentRate: (String(raw.employmentRate) === '0.010' || Number(raw.employmentRate) === 0.01) ? POLICY.insurance.employmentRateProposed : POLICY.insurance.employmentRate,
      applyInsurance: raw.applyInsurance !== false
    };
  }

  /* 주 소정근로시간 기준 핵심 계산 */
  function calcCore(wage, weekly, mealInput, applyInsurance, empRate) {
    wage = Math.max(0, Math.round(wage));
    weekly = Math.max(0, weekly);
    var holidayEligible = weekly >= POLICY.holiday.minWeeklyHours;
    var capped = Math.min(weekly, POLICY.holiday.divisor);
    var holidayHours = holidayEligible ? (capped / POLICY.holiday.divisor) * POLICY.holiday.maxHours : 0;
    var holidayPay = Math.round(holidayHours * wage);
    var weeklyWorkPay = Math.round(wage * weekly);
    var weeklyPay = weeklyWorkPay + holidayPay;

    var fullTime = weekly >= 40;
    var monthWorkHours, monthHolidayHours, monthHours;
    if (fullTime) {
      monthWorkHours = POLICY.fullTimeWorkHours;
      monthHolidayHours = POLICY.fullTimeHolidayHours;
      monthHours = POLICY.fullTimeMonthlyHours;
    } else {
      monthWorkHours = weekly * 365 / 84;
      monthHolidayHours = holidayHours * 365 / 84;
      monthHours = monthWorkHours + monthHolidayHours;
    }
    var monthlyBasic = Math.round(wage * monthWorkHours);
    var monthlyHoliday = Math.round(wage * monthHolidayHours);
    var monthlyGross = monthlyBasic + monthlyHoliday;
    var annualGross = monthlyGross * 12;
    var effectiveHourly = weekly > 0 ? Math.round(weeklyPay / weekly) : 0;

    var meal = Math.min(Math.max(0, Math.round(mealInput || 0)), POLICY.insurance.mealTaxFreeMax, monthlyGross);
    var taxable = Math.max(0, monthlyGross - meal);

    var ins = { applied: !!applyInsurance, pension: 0, health: 0, ltc: 0, employment: 0, total: 0, pensionBase: 0 };
    if (applyInsurance) {
      var pensionBase = Math.min(POLICY.insurance.pensionMaxBase, Math.max(POLICY.insurance.pensionMinBase, floor1000(taxable)));
      ins.pensionBase = pensionBase;
      ins.pension = floor10(pensionBase * POLICY.insurance.pensionRate);
      ins.health = floor10(taxable * POLICY.insurance.healthRate);
      ins.ltc = floor10(ins.health * POLICY.insurance.ltcRatio);
      ins.employment = floor10(taxable * empRate);
      ins.total = ins.pension + ins.health + ins.ltc + ins.employment;
    }
    var netAfterInsurance = monthlyGross - ins.total;

    return {
      wage: wage, weekly: weekly, holidayEligible: holidayEligible, holidayHours: holidayHours,
      holidayPay: holidayPay, weeklyWorkPay: weeklyWorkPay, weeklyPay: weeklyPay,
      fullTime: fullTime, monthWorkHours: monthWorkHours, monthHolidayHours: monthHolidayHours,
      monthHours: monthHours, monthlyBasic: monthlyBasic, monthlyHoliday: monthlyHoliday,
      monthlyGross: monthlyGross, annualGross: annualGross, effectiveHourly: effectiveHourly,
      meal: meal, taxable: taxable, empRate: empRate, insurance: ins, netAfterInsurance: netAfterInsurance,
      isMinWage: wage === POLICY.currentMinWage, belowMinWage: wage < POLICY.currentMinWage,
      minWageDiff: wage - POLICY.currentMinWage
    };
  }

  function calcWage(raw) {
    var n = normalize(raw);
    var weekly = n.dayHours * n.workDays;
    var r = calcCore(n.wage, weekly, n.meal, n.applyInsurance, n.employmentRate);
    r.dayHours = n.dayHours;
    r.workDays = n.workDays;
    r.dailyPay = Math.round(n.wage * n.dayHours);
    r.overForty = weekly > 40;
    r.weeklyRaw = weekly;
    return r;
  }

  /* 월급 → 실질 시급 점검 */
  function calcMonthlyCheck(raw) {
    raw = raw || {};
    var monthly = Math.max(0, Math.round(numOf(raw.monthly)));
    var weekly = clamp(numOf(raw.weeklyHours), 1, 68);
    var holidayEligible = weekly >= POLICY.holiday.minWeeklyHours;
    var holidayHours = holidayEligible ? (Math.min(weekly, 40) / 40) * 8 : 0;
    var monthHours = weekly >= 40 ? POLICY.fullTimeMonthlyHours : (weekly + holidayHours) * 365 / 84;
    var hourly = monthHours > 0 ? monthly / monthHours : 0;
    var diff = hourly - POLICY.currentMinWage;
    return {
      monthly: monthly, weekly: weekly, monthHours: monthHours, hourly: hourly,
      minWage: POLICY.currentMinWage, diff: diff,
      pass: hourly >= POLICY.currentMinWage - 0.5,
      requiredMonthly: Math.round(POLICY.currentMinWage * monthHours)
    };
  }

  /* ------------------------------------------------------------------ *
   *  DOM
   * ------------------------------------------------------------------ */
  function readForm() {
    return {
      wage: $('#hourly-wage') ? $('#hourly-wage').value : 10700,
      dayHours: $('#day-hours') ? $('#day-hours').value : 8,
      workDays: $('#work-days') ? $('#work-days').value : 5,
      meal: $('#meal-allowance') ? $('#meal-allowance').value : 0,
      employmentRate: $('#employment-rate') ? $('#employment-rate').value : '0.009',
      applyInsurance: $('#insurance-apply') ? $('#insurance-apply').checked : true,
      monthly: $('#check-monthly') ? $('#check-monthly').value : 2236300,
      weeklyHours: $('#check-weekly-hours') ? $('#check-weekly-hours').value : 40
    };
  }

  function lastResult() { return calcWage(readForm()); }

  function setText(sel, text) { var el = $(sel); if (el) el.textContent = text; }

  function renderSlip(r) {
    var badge = $('#min-wage-badge');
    if (badge) {
      badge.classList.remove('is-bad', 'is-good', 'is-plus');
      if (r.belowMinWage) {
        badge.textContent = '최저임금 미달 −' + fmtWon(Math.abs(r.minWageDiff));
        badge.classList.add('is-bad');
      } else if (r.isMinWage) {
        badge.textContent = '2027 최저임금 기준';
        badge.classList.add('is-good');
      } else {
        badge.textContent = '최저임금 +' + fmtWon(r.minWageDiff);
        badge.classList.add('is-plus');
      }
    }

    var totalEl = $('#slip-total');
    if (totalEl) {
      totalEl.setAttribute('data-won', String(r.netAfterInsurance));
      totalEl.textContent = fmtWon(r.netAfterInsurance);
    }
    var sub = $('#slip-sub');
    if (sub) {
      sub.innerHTML = '세전 월급 <strong>' + esc(fmtWon(r.monthlyGross)) + '</strong> − 4대보험 <strong>' + esc(fmtWon(r.insurance.total)) + '</strong>' +
        (r.insurance.applied ? '' : ' (4대보험 공제 미적용)') +
        ' · 월 유급 ' + (r.fullTime ? '209시간' : fmtNum(r.monthHours, 2) + '시간');
    }

    var lines = [];
    lines.push('<div class="slip-line" data-line="basic"><dt>기본급 <span>(월 소정근로 ' + (r.fullTime ? '174' : fmtNum(r.monthWorkHours, 2)) + '시간)</span></dt><dd id="slip-basic">' + esc(fmtWon(r.monthlyBasic)) + '</dd></div>');
    lines.push('<div class="slip-line" data-line="holiday"><dt>주휴수당 <span>(월 ' + (r.fullTime ? '35' : fmtNum(r.monthHolidayHours, 2)) + '시간)</span></dt><dd id="slip-holiday-month">' + esc(fmtWon(r.monthlyHoliday)) + '</dd></div>');
    lines.push('<div class="slip-line slip-line-sum" data-line="gross"><dt>세전 월급 합계</dt><dd id="slip-gross">' + esc(fmtWon(r.monthlyGross)) + '</dd></div>');
    if (r.meal > 0) {
      lines.push('<div class="slip-line slip-line-sub" data-line="meal"><dt>비과세 식대 <span>(과세 제외)</span></dt><dd id="slip-meal">−' + esc(fmtWon(r.meal)) + '</dd></div>');
      lines.push('<div class="slip-line slip-line-sub" data-line="taxable"><dt>과세 월급</dt><dd id="slip-taxable">' + esc(fmtWon(r.taxable)) + '</dd></div>');
    }
    if (r.insurance.applied) {
      lines.push('<div class="slip-line" data-line="pension"><dt>국민연금 <span>(5.0%)</span></dt><dd id="slip-pension">−' + esc(fmtWon(r.insurance.pension)) + '</dd></div>');
      lines.push('<div class="slip-line" data-line="health"><dt>건강보험 <span>(3.595%)</span></dt><dd id="slip-health">−' + esc(fmtWon(r.insurance.health)) + '</dd></div>');
      lines.push('<div class="slip-line" data-line="ltc"><dt>장기요양 <span>(건보료 × 13.90%)</span></dt><dd id="slip-ltc">−' + esc(fmtWon(r.insurance.ltc)) + '</dd></div>');
      lines.push('<div class="slip-line" data-line="employment"><dt>고용보험 <span>(' + pctStr(r.empRate * 100) + ')</span></dt><dd id="slip-employment">−' + esc(fmtWon(r.insurance.employment)) + '</dd></div>');
      lines.push('<div class="slip-line slip-line-sum" data-line="ins-total"><dt>4대보험 합계</dt><dd id="slip-ins-total">−' + esc(fmtWon(r.insurance.total)) + '</dd></div>');
    } else {
      lines.push('<div class="slip-line slip-line-sub" data-line="no-ins"><dt>4대보험</dt><dd id="slip-ins-total">미적용</dd></div>');
    }
    lines.push('<div class="slip-line slip-line-net" data-line="net"><dt>4대보험 공제 후 실수령액</dt><dd id="slip-net">' + esc(fmtWon(r.netAfterInsurance)) + '</dd></div>');
    var host = $('#slip-lines');
    if (host) host.innerHTML = lines.join('');

    var note = $('#slip-note');
    if (note) {
      var notes = ['소득세·지방소득세는 근로소득 간이세액표에 따라 별도로 공제돼요.'];
      if (!r.holidayEligible) notes.push('주 15시간 미만이라 주휴수당이 발생하지 않아요.');
      if (r.overForty) notes.push('주 40시간을 넘는 근무는 연장근로 가산수당이 별도로 붙어요(계산 미포함).');
      if (!r.insurance.applied) notes.push('4대보험 공제를 끈 상태예요(주 15시간 미만 등).');
      if (r.insurance.applied && r.taxable > 0 && r.insurance.pensionBase === POLICY.insurance.pensionMaxBase) notes.push('국민연금은 기준소득월액 상한(659만원) 적용을 받았어요.');
      if (r.insurance.applied && r.taxable > 0 && r.taxable < POLICY.insurance.pensionMinBase) notes.push('국민연금은 기준소득월액 하한(41만원) 기준으로 계산했어요.');
      note.textContent = notes.join(' ');
    }

    /* 요약 카드 */
    var daily = $('#stat-daily');
    if (daily) { daily.setAttribute('data-won', String(r.dailyPay)); daily.textContent = fmtWon(r.dailyPay); }
    var hol = $('#stat-holiday');
    if (hol) { hol.setAttribute('data-won', String(r.holidayPay)); hol.textContent = fmtWon(r.holidayPay); }
    setText('#stat-holiday-desc', r.holidayEligible ? '주휴시간 ' + fmtNum(r.holidayHours, 2).replace(/\.00$/, '') + '시간 × 시급' : '주 15시간 미만 · 미발생');
    var weeklyEl = $('#stat-weekly');
    if (weeklyEl) { weeklyEl.setAttribute('data-won', String(r.weeklyPay)); weeklyEl.textContent = fmtWon(r.weeklyPay); }
    setText('#stat-weekly-desc', '주 소정근로 ' + fmtNum(r.weeklyRaw, 2).replace(/\.00$/, '') + '시간 + 주휴');
    var eff = $('#stat-effective');
    if (eff) { eff.setAttribute('data-won', String(r.effectiveHourly)); eff.textContent = fmtWon(r.effectiveHourly); }
    setText('#stat-annual-desc', '연봉(세전) ' + fmtWon(r.annualGross));

    setText('#weekly-hours-hint', '주 소정근로시간 ' + fmtNum(r.weeklyRaw, 2).replace(/\.00$/, '') + '시간' + (r.overForty ? ' (주 40시간 초과분은 연장근로 수당 별도)' : (r.weeklyRaw >= 15 ? ' · 주휴수당 대상' : ' · 주 15시간 미만은 주휴수당 없음')));
  }

  function renderCheck() {
    var raw = readForm();
    var c = calcMonthlyCheck(raw);
    var el = $('#check-value');
    if (el) { el.setAttribute('data-won', String(Math.round(c.hourly))); el.textContent = fmtWon(Math.round(c.hourly)); }
    var res = $('#check-result');
    if (res) {
      res.classList.remove('is-pass', 'is-fail');
      res.classList.add(c.pass ? 'is-pass' : 'is-fail');
    }
    var note = $('#check-note');
    if (note) {
      if (c.pass) {
        note.innerHTML = '2027 최저시급 <strong>10,700원</strong> 이상이에요(여유 +' + esc(fmtWon(Math.max(0, Math.round(c.diff)))) + '). 월 유급시간 ' + (c.weekly >= 40 ? '209시간' : fmtNum(c.monthHours, 2) + '시간') + ' 기준.';
      } else {
        note.innerHTML = '2027 최저시급 <strong>10,700원</strong>보다 ' + esc(fmtWon(Math.abs(Math.round(c.diff)))) + ' 낮아요. 최저임금을 받으려면 월급이 최소 <strong>' + esc(fmtWon(c.requiredMonthly)) + '</strong> 이상이어야 해요.';
      }
    }
  }

  function renderTable() {
    var body = $('#wage-table-body');
    if (!body) return;
    var hoursList = [14, 15, 16, 18, 20, 25, 30, 35, 40];
    body.innerHTML = hoursList.map(function (h) {
      var apply = h >= 15;
      var r = calcCore(POLICY.currentMinWage, h, 0, apply, POLICY.insurance.employmentRate);
      var mh = h >= 40 ? '209시간' : fmtNum(r.monthHours, 2) + '시간';
      return '<tr data-hours="' + h + '">' +
        '<th scope="row">주 ' + h + '시간</th>' +
        '<td class="num">' + (r.holidayEligible ? esc(fmtWon(r.holidayPay)) : '–') + '</td>' +
        '<td class="num">' + esc(mh) + '</td>' +
        '<td class="num">' + esc(fmtWon(r.monthlyGross)) + '</td>' +
        '<td class="num">' + (apply ? '−' + esc(fmtWon(r.insurance.total)) : '제외') + '</td>' +
        '<td class="num"><strong>' + esc(fmtWon(r.netAfterInsurance)) + '</strong></td>' +
      '</tr>';
    }).join('');
  }

  function render() {
    var r = lastResult();
    renderSlip(r);
    renderCheck();
  }

  /* 공유 링크 */
  function setUrlQuery() {
    if (!history.replaceState) return;
    var raw = readForm();
    var n = normalize(raw);
    var q = [
      'w=' + n.wage,
      'dh=' + n.dayHours,
      'wd=' + n.workDays,
      'meal=' + Math.round(n.meal),
      'emp=' + (n.employmentRate === POLICY.insurance.employmentRateProposed ? '0.010' : '0.009'),
      'ins=' + (n.applyInsurance ? 1 : 0),
      'cm=' + Math.round(numOf(raw.monthly)),
      'cwh=' + numOf(raw.weeklyHours)
    ].join('&');
    try { history.replaceState(null, '', '?' + q + location.hash); } catch (e) { /* ignore */ }
  }

  function applyQuery() {
    var p = new URLSearchParams(location.search);
    if (!p.toString()) return;
    if (p.has('w') && $('#hourly-wage')) $('#hourly-wage').value = p.get('w');
    if (p.has('dh') && $('#day-hours')) $('#day-hours').value = p.get('dh');
    if (p.has('wd') && $('#work-days')) $('#work-days').value = p.get('wd');
    if (p.has('meal') && $('#meal-allowance')) $('#meal-allowance').value = p.get('meal');
    if (p.has('emp') && $('#employment-rate')) $('#employment-rate').value = p.get('emp') === '0.010' ? '0.010' : '0.009';
    if (p.has('ins') && $('#insurance-apply')) $('#insurance-apply').checked = p.get('ins') === '1';
    if (p.has('cm') && $('#check-monthly')) $('#check-monthly').value = p.get('cm');
    if (p.has('cwh') && $('#check-weekly-hours')) $('#check-weekly-hours').value = p.get('cwh');
  }

  function resetForm() {
    if ($('#hourly-wage')) $('#hourly-wage').value = 10700;
    if ($('#day-hours')) $('#day-hours').value = 8;
    if ($('#work-days')) $('#work-days').value = 5;
    if ($('#meal-allowance')) $('#meal-allowance').value = 0;
    if ($('#employment-rate')) $('#employment-rate').value = '0.009';
    if ($('#insurance-apply')) $('#insurance-apply').checked = true;
    if ($('#check-monthly')) $('#check-monthly').value = 2236300;
    if ($('#check-weekly-hours')) $('#check-weekly-hours').value = 40;
    render();
    setUrlQuery();
  }

  function toast(msg) {
    var el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.hidden = true; }, 2200);
  }

  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast(done); }, function () { fallbackCopy(text, done); });
    } else { fallbackCopy(text, done); }
  }
  function fallbackCopy(text, done) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      document.execCommand('copy'); document.body.removeChild(ta);
      toast(done);
    } catch (e) { toast('복사에 실패했어요. 직접 선택해 복사해 주세요.'); }
  }

  function summaryText() {
    var r = lastResult();
    return [
      '2027 최저시급·4대보험 계산 — 시급계산소',
      '시급 ' + fmtWon(r.wage) + ' · 하루 ' + r.dayHours + '시간 × 주 ' + r.workDays + '일 = 주 ' + r.weekly + '시간',
      '일급 ' + fmtWon(r.dailyPay) + ' · 주휴수당(주) ' + fmtWon(r.holidayPay) + ' · 주급 ' + fmtWon(r.weeklyPay),
      '세전 월급 ' + fmtWon(r.monthlyGross) + ' · 4대보험 ' + fmtWon(r.insurance.total),
      '4대보험 공제 후 실수령액 ' + fmtWon(r.netAfterInsurance) + ' (소득세 별도)',
      '실질 시급(주휴 포함) ' + fmtWon(r.effectiveHourly) + ' · 연봉(세전) ' + fmtWon(r.annualGross)
    ].join('\n');
  }

  /* 배너 슬롯 */
  function renderSlots() {
    /* 함께 보면 좋은 실전 가이드 — 2팀 전자책 (결과 영역 아래 · 자사 전자책 안내 카드) */
    var eg = CFG.ebookGuide || {};
    var egSlot = document.getElementById('ebook-guide-slot');
    if (egSlot) {
      var egUrl = String(eg.url || '');
      if (eg.enabled && /^https?:\/\//.test(egUrl)) {
        egSlot.hidden = false;
        egSlot.setAttribute('data-slot-state', 'active');
        var egPoints = Array.isArray(eg.points) && eg.points.length
          ? '<ul class="book-guide-points" aria-label="핵심 구성">' + eg.points.map(function (pt) { return '<li>' + esc(pt) + '</li>'; }).join('') + '</ul>'
          : '';
        egSlot.innerHTML =
          '<article class="book-guide" id="ebook-guide-card" aria-labelledby="ebook-guide-title">' +
            '<div class="book-guide-cover" aria-hidden="true">' +
              (eg.coverKicker ? '<span class="book-guide-cover-kicker">' + esc(eg.coverKicker) + '</span>' : '') +
              '<strong class="book-guide-cover-title">' + esc(eg.coverTitle || eg.title || '') + '</strong>' +
              (eg.coverAuthor ? '<span class="book-guide-cover-author">' + esc(eg.coverAuthor) + '</span>' : '') +
            '</div>' +
            '<div class="book-guide-body">' +
              '<span class="book-guide-kicker">' + esc(eg.kicker || '함께 보면 좋은 실전 가이드') + '</span>' +
              '<h2 class="book-guide-title" id="ebook-guide-title">' + esc(eg.title || '') + '</h2>' +
              '<p class="book-guide-desc">' + esc(eg.description || '') + '</p>' +
              egPoints +
              '<div class="book-guide-foot">' +
                '<p class="book-guide-meta">' +
                  (eg.price ? '<strong class="book-guide-price">' + esc(eg.price) + '</strong>' : '') +
                  (eg.priceNote ? '<span class="book-guide-note">' + esc(eg.priceNote) + '</span>' : '') +
                '</p>' +
                '<a class="btn btn-primary" id="ebook-guide-cta" href="' + esc(egUrl) + '" target="_blank" rel="' + esc(eg.rel || 'noopener') + '">' +
                  esc(eg.ctaLabel || '살펴보기') +
                '</a>' +
              '</div>' +
            '</div>' +
          '</article>';
      } else {
        egSlot.hidden = true;
        egSlot.setAttribute('data-slot-state', 'off');
        egSlot.innerHTML = '';
      }
    }

    var kit = CFG.paidKit || {};
    var kitSlot = document.getElementById('paid-kit-slot');
    if (kitSlot) {
      if (kit.enabled && kit.url) {
        kitSlot.hidden = false; kitSlot.setAttribute('data-slot-state', 'active');
        var bullets = Array.isArray(kit.bullets) && kit.bullets.length
          ? '<ul class="promo-bullets">' + kit.bullets.map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>' : '';
        kitSlot.innerHTML =
          '<aside class="promo-card promo-kit" id="paid-kit-card" aria-label="' + esc(kit.title || '연결 배너') + '">' +
            '<div class="promo-body">' +
              '<span class="promo-badge">' + esc(kit.badge || '추천') + '</span>' +
              '<h3 class="promo-title">' + esc(kit.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(kit.description || '') + '</p>' + bullets +
              (kit.note ? '<p class="promo-note">' + esc(kit.note) + '</p>' : '') +
            '</div>' +
            '<div class="promo-action">' +
              (kit.priceLabel ? '<p class="promo-price"><span>' + esc(kit.priceLabel) + '</span></p>' : '') +
              (kit.priceNote ? '<p class="promo-price-note">' + esc(kit.priceNote) + '</p>' : '') +
              '<a class="btn btn-primary" id="paid-kit-cta" href="' + esc(kit.url) + '" target="_blank" rel="' + esc(kit.rel || 'noopener') + '">' + esc(kit.ctaLabel || '보러 가기') + '</a>' +
            '</div>' +
          '</aside>';
      } else {
        kitSlot.hidden = true; kitSlot.setAttribute('data-slot-state', 'off'); kitSlot.innerHTML = '';
      }
    }

    var cp = CFG.coupangBanner || {};
    var cpSlot = document.getElementById('coupang-banner-slot');
    if (cpSlot) {
      if (cp.enabled && cp.url) {
        cpSlot.hidden = false; cpSlot.setAttribute('data-slot-state', 'active');
        cpSlot.innerHTML =
          '<aside class="promo-card promo-coupang" id="coupang-banner" aria-label="' + esc(cp.title || '쿠팡 파트너스 배너') + '">' +
            (cp.imageUrl ? '<img class="promo-image" src="' + esc(cp.imageUrl) + '" alt="" loading="lazy">' : '') +
            '<div class="promo-body">' +
              '<span class="promo-badge promo-badge-coupang">' + esc(cp.badge || '쿠팡 파트너스') + '</span>' +
              '<h3 class="promo-title">' + esc(cp.title || '') + '</h3>' +
              '<p class="promo-desc">' + esc(cp.description || '') + '</p>' +
              '<p class="promo-disclosure" id="coupang-disclosure">' + esc(cp.disclosure || '') + '</p>' +
            '</div>' +
            '<div class="promo-action"><a class="btn btn-primary" id="coupang-cta" href="' + esc(cp.url) + '" target="_blank" rel="noopener sponsored">' + esc(cp.ctaLabel || '보러 가기') + '</a></div>' +
          '</aside>';
      } else {
        cpSlot.hidden = true; cpSlot.setAttribute('data-slot-state', 'off'); cpSlot.innerHTML = '';
      }
    }

    var cm = CFG.coupangMidBanner || {};
    var cmSlot = document.getElementById('coupang-mid-slot');
    if (cmSlot) {
      if (cm.enabled && cm.url) {
        cmSlot.hidden = false; cmSlot.setAttribute('data-slot-state', 'active');
        cmSlot.innerHTML =
          '<a class="tip-pick" id="coupang-mid-card" href="' + esc(cm.url) + '" target="_blank" rel="noopener sponsored">' +
            (cm.kicker ? '<span class="tip-pick-kicker">' + esc(cm.kicker) + '</span>' : '') +
            '<span class="tip-pick-title">' + esc(cm.title || '') + '</span>' +
            '<span class="tip-pick-desc">' + esc(cm.description || '') + '</span>' +
            '<span class="tip-pick-more" id="coupang-mid-cta">' + esc(cm.ctaLabel || '자세히 보기') + ' <span aria-hidden="true">→</span></span>' +
            '<span class="tip-pick-foot"><span class="tip-pick-partner">쿠팡 파트너스</span><span id="coupang-mid-disclosure">' + esc(cm.disclosure || '') + '</span></span>' +
          '</a>';
      } else {
        cmSlot.hidden = true; cmSlot.setAttribute('data-slot-state', 'off'); cmSlot.innerHTML = '';
      }
    }
  }

  function init() {
    if (!$('#calc-form')) return;
    applyQuery();

    var form = $('#calc-form');
    form.addEventListener('submit', function (e) { e.preventDefault(); render(); setUrlQuery(); });
    form.addEventListener('input', function () { render(); setUrlQuery(); });
    form.addEventListener('change', function () { render(); setUrlQuery(); });

    var reset = $('#calc-reset');
    if (reset) reset.addEventListener('click', resetForm);

    $all('.chip[data-wage]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var el = $('#hourly-wage');
        if (el) { el.value = btn.getAttribute('data-wage'); render(); setUrlQuery(); }
      });
    });

    ['#check-monthly', '#check-weekly-hours'].forEach(function (sel) {
      var el = $(sel);
      if (el) el.addEventListener('input', function () { renderCheck(); setUrlQuery(); });
    });

    var copyBtn = $('#copy-result');
    if (copyBtn) copyBtn.addEventListener('click', function () { copyText(summaryText(), '결과를 복사했어요.'); });
    var linkBtn = $('#copy-link');
    if (linkBtn) linkBtn.addEventListener('click', function () { copyText(location.href.split('#')[0] + location.search, '링크를 복사했어요.'); });

    renderSlots();
    renderTable();
    render();
  }

  window.HourlyWageCalc = {
    POLICY: POLICY,
    normalize: normalize,
    calcCore: calcCore,
    calcWage: calcWage,
    calcMonthlyCheck: calcMonthlyCheck,
    fmtWon: fmtWon
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
