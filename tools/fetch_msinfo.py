#!/usr/bin/env python3
"""수도권 중학교의 전입·전출 순유입률과 학급당 학생수를 받아 commute/mschools.js 를 만든다. (학군 2차)

- 자료: 학교알리미 OpenAPI (www.schoolinfo.go.kr/openApi.do)
  apiType 0 학교기본정보(좌표), 10 전·출입 및 학업중단 학생 수, 09 학년별·학급별 학생수
- 필요한 환경변수: SCHOOLINFO_KEY (학교알리미에서 발급. GitHub Secrets 에만 둔다)
- 시군구 코드는 학교알리미가 공개한 sido_sggCode.xlsx 를 그때그때 받아 쓴다(행정구역 개편 대응).
- 순유입률 = (전입 - 전출) / 재학생 × 100. 학군 수요가 높은 학교일수록 전입이 많다.
"""
import os,sys,io,re,json,time,zipfile,datetime,urllib.request,urllib.parse
import xml.etree.ElementTree as ET

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,'commute','mschools.js')
BASE='https://www.schoolinfo.go.kr'
SIDO=('11','28','41')
KEY=os.environ.get('SCHOOLINFO_KEY','').strip()

def get(url,tries=3):
    last=None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=60) as r:return r.read()
        except Exception as e:last=e;time.sleep(3*(k+1))
    raise RuntimeError(str(last).replace(KEY,'***'))

def sgg_codes():
    z=zipfile.ZipFile(io.BytesIO(get(BASE+'/download/sido_sggCode.xlsx')))
    ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    ss=[''.join(t.text or '' for t in si.iter('{%s}t'%ns['m'])) for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',ns)]
    out=[]
    for row in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).iter('{%s}row'%ns['m']):
        vals=[]
        for c in row.findall('m:c',ns):
            v=c.find('m:v',ns);t=v.text if v is not None else ''
            vals.append(ss[int(t)] if c.get('t')=='s' and t else t)
        if len(vals)>=4 and vals[1] in SIDO and re.fullmatch(r'\d{5}',vals[3] or ''):out.append((vals[1],vals[3],vals[0]+' '+vals[2]))
    return out

def call(api,yr,sido,sgg):
    q=urllib.parse.urlencode({'apiKey':KEY,'apiType':api,'pbanYr':yr,'sidoCode':sido,'sggCode':sgg,'schulKndCode':'03'})
    d=json.loads(get(BASE+'/openApi.do?'+q).decode('utf-8','replace'))
    if d.get('resultCode')!='success':
        msg=str(d.get('resultMsg',''))
        if '존재하지' in msg:return []
        raise RuntimeError(f'{api}/{yr}/{sgg}: {msg}')
    return d.get('list') or []

def num(v):
    try:return float(str(v).strip())
    except Exception:return None

def main():
    if not KEY:sys.exit('SCHOOLINFO_KEY 환경변수가 없습니다.')
    codes=sgg_codes();print(f'수도권 시군구 {len(codes)}곳')
    if len(codes)<60:sys.exit('시군구 코드가 너무 적습니다. sido_sggCode.xlsx 형식을 확인하세요.')
    this=datetime.date.today().year
    yr=None
    for y in(this,this-1):
        if call('10',y,'11','11680'):yr=y;break
    if not yr:sys.exit('최근 2년 전출입 자료가 없습니다.')
    print(f'공시연도 {yr}')
    rows={}
    for sido,sgg,nm in codes:
        base={x['SCHUL_CODE']:x for x in call('0',yr,sido,sgg)}
        mv={x['SCHUL_CODE']:x for x in call('10',yr,sido,sgg)}
        cl={x['SCHUL_CODE']:x for x in call('09',yr,sido,sgg)}
        for code,b in base.items():
            if b.get('CLOSE_YN')=='Y':continue
            lat,lng=num(b.get('LTTUD')),num(b.get('LGTUD'))
            m=mv.get(code);c=cl.get(code)
            if not lat or not lng or not m:continue
            st=num(m.get('STDNT_SUM')) or 0;vin=num(m.get('MVIN_SUM')) or 0;vout=num(m.get('MVT_SUM')) or 0
            if st<30:continue
            per=num(c.get('COL_SUM')) if c else None
            name=str(b.get('SCHUL_NM','')).replace('|',' ')
            rows[code]=f"{name}|{lat:.5f},{lng:.5f}|{(vin-vout)/st*100:.1f}|{'' if per is None else f'{per:.1f}'}|{int(st)}|{int(vin)}|{int(vout)}"
        time.sleep(0.2)
    print(f'중학교 {len(rows):,}곳')
    if len(rows)<500:sys.exit('중학교가 너무 적습니다. 응답 형식을 확인하세요. (파일은 그대로 둡니다)')
    js=('// 수도권 중학교 전입·전출과 학급당 학생수. tools/fetch_msinfo.py 가 만든다. 출처: 학교알리미(교육부·한국교육학술정보원)\n'
        '// 형식: 학교명|위도,경도|순유입률%((전입-전출)/재학생)|학급당 학생수|재학생|전입|전출\n'
        f'window.MSCHOOLS={{yr:{yr},made:"{datetime.date.today().isoformat()}",raw:`'+'\n'.join(sorted(rows.values()))+'`};\n')
    open(OUT,'w',encoding='utf-8').write(js);print(f'{OUT} 저장')

if __name__=='__main__':main()
