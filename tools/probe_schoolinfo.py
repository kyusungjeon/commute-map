#!/usr/bin/env python3
"""학교알리미 OpenAPI 응답 형식 확인용(키는 출력하지 않는다)."""
import os,json,urllib.request,urllib.parse
key=os.environ['SCHOOLINFO_KEY'].strip()
for yr,at,kind,extra in[(2025,'52','03',{'sidoCode':'11','sggCode':'11680'}),(2024,'52','03',{'sidoCode':'11','sggCode':'11680'}),(2025,'52','03',{'sidoCode':'41','sggCode':'41135'}),(2025,'52','03',{'sidoCode':'41','sggCode':'41130'}),(2025,'52','03',{'sidoCode':'28','sggCode':'28185'})]:
    q=urllib.parse.urlencode({'apiKey':key,'apiType':at,'pbanYr':yr,'schulKndCode':kind,**extra})
    print('---',yr,at,kind,extra)
    try:
        with urllib.request.urlopen('https://www.schoolinfo.go.kr/openApi.do?'+q,timeout=60) as r:txt=r.read().decode('utf-8','replace')
    except Exception as e:
        print(yr,'요청 실패',type(e).__name__,str(e).replace(key,'***'));continue
    try:d=json.loads(txt)
    except Exception:print(yr,'JSON 아님',txt[:300].replace(key,'***'));continue
    print(yr,'resultCode',d.get('resultCode'),d.get('resultMsg'))
    lst=d.get('list') or []
    print(yr,'항목 수',len(lst))
    if lst:
        print('키:',list(lst[0].keys()))
        for it in lst[:2]:print(json.dumps(it,ensure_ascii=False))
