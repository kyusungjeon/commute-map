// 발급받은 키를 넣어 주세요. 이 파일은 방문자 브라우저에 그대로 노출됩니다.
window.CONFIG = {
  // 네이버 클라우드 플랫폼 > Maps > Application 의 Client ID (Web Dynamic Map, Geocoding 선택)
  NAVER_KEY_ID: "ilonzzf42u",
  // ODsay 웹(URI 등록형) 키. 서버 키만 발급된다면 비워 두고 아래 ODSAY_PROXY를 쓰세요.
  ODSAY_KEY: "XoUomCecxCUz5XFs3ZkRnA",
  // 서버 키를 쓸 때: 키를 숨기고 ODsay로 전달해 주는 내 서버 주소 (예: "https://api.example.com/route")
  ODSAY_PROXY: "",
  // 브이월드(vworld.kr) 인증키. 서비스 URL을 tools.k-brief.com 으로 발급. 비어 있으면 토지 정보 조회는 안내만 보여 줌
  VWORLD_KEY: "3DFDF4CD-CC23-4DC0-99E7-F9907192ED4D",  // 개발키, 만료 2027-06-12 (운영키로 바꾸거나 연장 필요)
  VWORLD_DOMAIN: "tools.k-brief.com"
};
