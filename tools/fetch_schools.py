#!/usr/bin/env python3
"""수도권 초·중·고등학교 위치를 받아 commute/schools.js 를 만든다. (학군 1차: 가까운 학교 표시)

- 자료: 공공데이터포털 '전국초중등학교위치표준데이터' (한국교육시설안전원, data.go.kr/data/15021148)
- 필요한 환경변수: MOLIT_KEY (공공데이터포털 인증키. 같은 키로 위 자료의 '활용신청'을 해 두어야 한다)
- API를 쓸 수 없을 때: 포털에서 CSV를 내려받아 `python3 tools/fetch_schools.py --csv 파일.csv` 로 만든다.
- 운영 중인 학교만, 수도권(서울·인천·경기) 좌표 범위 안만 남긴다.
"""
import os,sys,csv,json,time,datetime,urllib.request,urllib.parse,urllib.error

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,'commute','schools.js')
API='https://api.data.go.kr/openapi/tn_pubr_public_elesch_mskul_lc_api'
REGION=('서울','인천','경기')
BOX=(36.85,38.35,126.3,127.9)   # 위도·경도 범위(수도권 + 여유)

# 응답 항목 이름 후보 (영문 API 필드 / CSV 한글 머리글)
F={'name':['schoolNm','학교명'],'level':['schoolSe','학교급구분'],'fond':['fondType','설립형태'],
   'branch':['bnhhSe','본교분교구분'],'status':['operSttus','운영상태'],'edu':['ctpvEduOfcNm','시도교육청명','eduOfcNm'],
   'lat':['latitude','위도'],'lng':['longitude','경도'],'addr':['rdnmadr','소재지도로명주소','lnmadr','소재지지번주소'],
   'ref':['referenceDate','데이터기준일자']}
LEVEL={'초등학교':'e','중학교':'m','고등학교':'h'}

def pick(it,k):
    for c in F[k]:
        v=it.get(c)
        if v not in(None,''):return str(v).strip()
    return ''

def http(url,tries=3):
    last=None
    for k in range(tries):
        try:
            with urllib.request.urlopen(url,timeout=60) as r:return r.read().decode('utf-8','replace')
        except urllib.error.HTTPError as e:
            if e.code in(401,403):sys.exit(f'인증 실패 HTTP {e.code}: MOLIT_KEY로 전국초중등학교위치표준데이터 활용신청을 했는지 확인하세요.')
            last=e
        except Exception as e:last=e
        time.sleep(3*(k+1))
    sys.exit(f'요청 실패: {last}')

def from_api(key):
    rows,page,total=[],1,None
    while True:
        q=urllib.parse.urlencode({'pageNo':page,'numOfRows':1000,'type':'json'})
        txt=http(f'{API}?serviceKey={key}&{q}')   # 키는 이미 인코딩된 값일 수 있어 그대로 붙인다
        try:d=json.loads(txt)
        except json.JSONDecodeError:sys.exit('JSON 아님: '+txt[:300])
        r=d.get('response',d);h=r.get('header',{});b=r.get('body',{})
        if str(h.get('resultCode','00')) not in('00','0','000'):
            if str(h.get('resultCode'))=='03':break   # 자료 없음 = 마지막 쪽
            sys.exit(f"API 오류 {h.get('resultCode')}: {h.get('resultMsg')}")
        items=b.get('items') or []
        if isinstance(items,dict):items=items.get('item') or []
        if isinstance(items,dict):items=[items]
        if total is None:
            total=int(b.get('totalCount') or 0);print(f'전체 {total:,}건')
            if items and not pick(items[0],'lat'):sys.exit('좌표 항목을 찾지 못했습니다. 첫 항목의 키: '+', '.join(items[0].keys()))
        rows+=items
        if not items or len(rows)>=total:break
        page+=1;time.sleep(0.3)
    return rows

def from_csv(path):
    for enc in('utf-8-sig','cp949'):
        try:
            with open(path,encoding=enc,newline='') as f:return list(csv.DictReader(f))
        except UnicodeDecodeError:continue
    sys.exit('CSV 인코딩을 읽지 못했습니다.')

def main():
    if '--csv' in sys.argv:rows=from_csv(sys.argv[sys.argv.index('--csv')+1])
    else:
        key=os.environ.get('MOLIT_KEY','').strip()
        if not key:sys.exit('MOLIT_KEY 환경변수가 없습니다.')
        rows=from_api(key)
    out,ref,skip={},'',{'운영 아님':0,'다른 학교급':0,'수도권 밖':0,'좌표 없음':0}
    for it in rows:
        lv=LEVEL.get(pick(it,'level'))
        if not lv:skip['다른 학교급']+=1;continue
        st=pick(it,'status')
        if st and st!='운영':skip['운영 아님']+=1;continue
        edu=pick(it,'edu')
        try:lat,lng=float(pick(it,'lat')),float(pick(it,'lng'))
        except ValueError:skip['좌표 없음']+=1;continue
        if edu and not edu.startswith(REGION):skip['수도권 밖']+=1;continue
        if not(BOX[0]<=lat<=BOX[1] and BOX[2]<=lng<=BOX[3]):skip['수도권 밖']+=1;continue
        name=pick(it,'name').replace('|',' ').replace('`',"'")
        if pick(it,'branch')=='분교':name+='(분교)'
        pub='1' if pick(it,'fond') in('공립','국립') else '0'
        ref=max(ref,pick(it,'ref'))
        out[(name,lv)]=f'{name}|{lat:.5f},{lng:.5f}|{lv}|{pub}'
    lines=sorted(out.values())
    cnt={k:sum(1 for l in lines if l.split('|')[2]==k) for k in 'emh'}
    print(f"수도권 운영 중: 초 {cnt['e']:,} · 중 {cnt['m']:,} · 고 {cnt['h']:,} / 제외 {skip}")
    if cnt['e']<500:sys.exit('초등학교가 너무 적습니다. 자료 형식이 바뀌었는지 확인하세요. (파일은 그대로 둡니다)')
    made=datetime.date.today().isoformat()
    js=('// 수도권 초·중·고등학교 위치. tools/fetch_schools.py 가 만든다. 출처: 교육부·한국교육시설안전원 전국초중등학교위치표준데이터\n'
        '// 형식: 학교명|위도,경도|학교급(e초 m중 h고)|공립·국립이면 1\n'
        f'window.SCHOOLS={{ref:"{ref}",made:"{made}",raw:`'+'\n'.join(lines)+'`};\n')
    with open(OUT,'w',encoding='utf-8') as f:f.write(js)
    print(f'{OUT} 저장 ({len(lines):,}곳, 기준일 {ref or "?"})')

if __name__=='__main__':main()
