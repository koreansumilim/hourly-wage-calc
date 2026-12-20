/* ==========================================================================
   2027 최저시급·주휴수당·4대보험 실수령액 계산기 — 사이트 설정
   --------------------------------------------------------------------------
   이 파일만 수정하면 사이트에 바로 반영됩니다. (빌드 과정 없음)

   1) siteUrl — 배포 주소 (canonical · og:url · og:image · 공유 링크)
   2) paidKit — 결과 하단 AI 부수익 1분 진단기 배너 (2026-12-21 첫 배포부터 활성)
   3) coupangMidBanner — 입력 폼 바로 아래 첫 화면 상시 노출 '에디터 추천 팁' 카드
      · 본문 파스텔 톤에 녹아든 네이티브 카드 · 카드 전체가 링크
      · 쿠팡 파트너스 대가성 문구는 카드 하단 11px 회색 캡션
      · 1팀 쿠팡 파트너스 단축 링크를 받으면 url 입력 후 enabled: true 로 변경
   4) coupangBanner — 페이지 하단 배너 슬롯 (기본 enabled: false)
   5) 계산 기준(최저임금·4대보험 요율)은 app.js 상단 POLICY 객체에 정리
   ========================================================================== */

window.HOURLY_WAGE_CONFIG = {
  siteName: '2027 최저시급·주휴수당·4대보험 실수령액 계산기',
  publisherName: '시급계산소',

  /* 배포 주소 */
  siteUrl: 'https://koreansumilim.github.io/hourly-wage-calc/',

  /* AI 부수익 1분 진단기 연결 배너 슬롯 (결과 하단 · 2026-12-21 라이브 활성) */
  paidKit: {
    enabled: true,
    badge: '시급 올리는 것 말고도',
    title: '알바·퇴근 후 하루 1시간, 나에게 맞는 AI 부수익 루트 1분 진단',
    description: '얼굴·인스타 공개 없이 집에서 시작할 수 있는 AI 부업 유형을 6문항 1분 진단으로 확인해 보세요.',
    bullets: [],
    priceLabel: '',
    priceNote: '',
    ctaLabel: '1분 무료 진단 해보기',
    url: 'https://koreansumilim.github.io/ai-income-finder/',
    note: '무료 · 회원가입 없음 · 답변은 브라우저에만 저장',
    rel: 'noopener'
  },

  /* 쿠팡 파트너스 중간 추천 카드 (입력 폼 바로 아래 · 첫 화면 상시 노출 · 네이티브 팁 카드)
     ※ 1팀 쿠팡 파트너스 단축 링크 발급 후 url 입력 + enabled: true 로 활성화 */
  coupangMidBanner: {
    enabled: false,
    kicker: '💡 출퇴근·근무할 때 같이 챙기는 것',
    title: '하루 종일 서서 일한다면, 발 편한 신발 한 켤레가 급여만큼 중요해요',
    description: '장시간 근무·알바에 편한 쿠션 인솔과 미끄럼 방지 안전화 — 발이 편해야 일이 오래가요.',
    ctaLabel: '편한 신발 살펴보기',
    url: '',
    disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  },

  /* 쿠팡 파트너스 하단 배너 슬롯 (페이지 하단 · 기본 비활성) */
  coupangBanner: {
    enabled: false,
    badge: '쿠팡 파트너스',
    title: '알바·직장인 급여 관리에 도움 되는 책',
    description: '첫 월급부터 시작하는 가계부와 재테크 입문서를 모아 두었어요.',
    imageUrl: '',
    ctaLabel: '쿠팡에서 보기',
    url: '',
    disclosure: '이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.'
  }
};
