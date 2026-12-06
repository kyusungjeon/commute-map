#!/usr/bin/env python3
"""초등학교 통학구역(학구도)으로 단지마다 배정 초등학교를 찾아 commute/zones.js 를 만든다. (학군 2차)

- 자료: 공공데이터포털 '초등학교통학구역' SHP (data.go.kr/data/15099520, 매년 3월·9월 갱신, 로그인 없이 내려받기)
- 단지 위치: commute/apts.js, 학교 위치: commute/schools.js (학교 이름을 통학구역 이름과 맞춘다)
- 필요한 패키지: pyshp pyproj shapely
- 포털에서 받기가 안 되면 내려받은 zip 을 `python3 tools/fetch_zones.py --zip 파일.zip` 로 넣는다.
- 공동통학구역(두 학교 중 선택)은 학교를 모두 남긴다.
"""
import os,re,sys,io,json,math,zipfile,tempfile,datetime,urllib.request,urllib.parse

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,'commute','zones.js')
PK='15099520'
UA={'User-Agent':'Mozilla/5.0 (compatible; k-brief-tools)'}

def get(url,data=None,headers=None):
    req=urllib.request.Request(url,data=data,headers={**UA,**(headers or {})})
    with urllib.request.urlopen(req,timeout=180) as r:return r.read()

def download():
    """포털 상세 화면에서 내려받기 정보를 찾아 zip 을 받는다."""
    page=get(f'https://www.data.go.kr/data/{PK}/fileData.do').decode('utf-8','replace')
    m=re.search(r"fn_fileDataDown\('(\d+)',\s*'([^']+)',\s*'([^']*)',\s*'(\d+)'",page)
    if not m:sys.exit('포털 화면에서 내려받기 버튼을 찾지 못했습니다. --zip 으로 직접 넣어 주세요.')
    pk,dpk,atch,sn=m.groups()
    title=(re.search(r'<title>([^|<]+)',page) or [None,''])[1].strip()
    print(f'자료: {title}')
    if not atch:
        body=urllib.parse.urlencode({'publicDataDetailPk':dpk,'publicDataPk':pk,'atchFileId':'','fileDetailSn':sn,'publicDataTyCode':'PR0051'}).encode()
        res=get('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do',body,{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest','Referer':f'https://www.data.go.kr/data/{PK}/fileData.do'}).decode('utf-8','replace')
        try:j=json.loads(res)
        except json.JSONDecodeError:sys.exit('내려받기 응답이 JSON이 아닙니다: '+res[:300])
        def find(o,k):
            if isinstance(o,dict):
                if o.get(k):return o[k]
                for v in o.values():
                    r=find(v,k)
                    if r:return r
            return None
        atch=find(j,'atchFileId');sn=find(j,'fileDetailSn') or sn
        if not atch:sys.exit('내려받기 파일 번호를 찾지 못했습니다. 응답 키: '+', '.join(j.keys() if isinstance(j,dict) else []))
    data=get(f'https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={atch}&fileDetailSn={sn}')
    print(f'내려받음 {len(data)/1e6:.1f}MB')
    return data,title

def load_apts():
    raw=open(os.path.join(ROOT,'commute','apts.js'),encoding='utf-8').read()
    raw=raw[raw.index('`')+1:raw.rindex('`')]
    out=[]
    for l in raw.split('\n'):
        a=l.split('|')
        if len(a)<3:continue
        try:lat,lng=map(float,a[1].split(','))
        except ValueError:continue
        out.append((a[0],a[2],lat,lng))
    return out

def load_schools():
    raw=open(os.path.join(ROOT,'commute','schools.js'),encoding='utf-8').read()
    raw=raw[raw.index('`')+1:raw.rindex('`')]
    out=[]
    for l in raw.split('\n'):
        a=l.split('|')
        if len(a)>=3 and a[2]=='e':
            lat,lng=map(float,a[1].split(','));out.append((a[0],lat,lng))
    return out

def zone_schools(rec,fields):
    """통학구역 이름('남춘천초통학구역', 'OO초,XX초공동통학구역' 등)에서 학교 이름을 뽑아 'OO초등학교' 꼴로 돌려준다."""
    d=dict(zip(fields,rec))
    nm=str(d.get('HAKGUDO_NM') or '')
    if not nm:nm=' '.join(str(v) for v in rec)
    nm=re.sub(r'(공동)?통학구역.*$','',nm)
    out=[]
    for t in re.split(r'[,·/\s]+|및|와|과',nm):
        t=t.strip()
        m=re.match(r'^([가-힣A-Za-z0-9]+?)(초등학교|초)$',t)
        if m:out.append(m.group(1)+'초등학교')
    return sorted(set(out))

def norm(n):return re.sub(r'\s|\(.*?\)','',n)

def km(a,b,c,d):return math.hypot((a-c)*111,(b-d)*88)

def main():
    import shapefile
    from pyproj import CRS,Transformer
    from shapely.geometry import shape,Point
    from shapely.strtree import STRtree
    if '--zip' in sys.argv:
        data=open(sys.argv[sys.argv.index('--zip')+1],'rb').read();title=os.path.basename(sys.argv[sys.argv.index('--zip')+1])
    else:data,title=download()
    tmp=tempfile.mkdtemp()
    def unzip(b,dst):
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            for info in z.infolist():
                name=info.filename
                if not(info.flag_bits & 0x800):   # 한글 파일 이름이 cp949 로 들어 있는 경우
                    try:name=name.encode('cp437').decode('cp949')
                    except Exception:pass
                p=os.path.join(dst,os.path.basename(name))
                if not os.path.basename(name):continue
                body=z.read(info)
                if name.lower().endswith('.zip'):
                    d=os.path.join(dst,os.path.splitext(os.path.basename(name))[0]);os.makedirs(d,exist_ok=True);unzip(body,d)
                else:open(p,'wb').write(body)
    unzip(data,tmp)
    shps=[os.path.join(dp,f) for dp,_,fs in os.walk(tmp) for f in fs if f.lower().endswith('.shp')]
    if not shps:sys.exit('zip 안에 SHP 파일이 없습니다: '+', '.join(f for _,_,fs in os.walk(tmp) for f in fs)[:500])
    schools=load_schools()
    if not schools:sys.exit('schools.js 에 초등학교가 없습니다. 학교 위치 갱신을 먼저 돌려 주세요.')
    by_norm={}
    for s in schools:by_norm.setdefault(norm(s[0]),[]).append(s)
    polys,names=[],[]
    for shp in shps:
        base=os.path.splitext(shp)[0]
        r=None
        for enc in('cp949','utf-8'):
            try:
                r=shapefile.Reader(shp,encoding=enc);r.fields;[rec for rec in r.iterRecords()][:1];break
            except UnicodeDecodeError:r=None
        if r is None:print(f'건너뜀(인코딩): {shp}');continue
        fields=[f[0] for f in r.fields[1:]]
        prj=base+'.prj'
        crs=CRS.from_wkt(open(prj,encoding='utf-8',errors='replace').read()) if os.path.exists(prj) else CRS.from_epsg(5186)
        tf=Transformer.from_crs(CRS.from_epsg(4326),crs,always_xy=True)
        recs=r.records()
        print(f'{os.path.basename(shp)}: {len(recs):,}개, 좌표계 {crs.name}, 항목 {fields}')
        if recs:print('  첫 항목:',dict(zip(fields,recs[0])))
        for sr in r.iterShapeRecords():
            sch=zone_schools(sr.record,fields)
            if not sch:continue
            try:g=shape(sr.shape.__geo_interface__)
            except Exception:continue
            if g.is_empty:continue
            polys.append((g,tf));names.append(sorted(set(sch)))
    if not polys:sys.exit('학교 이름이 든 통학구역을 찾지 못했습니다. 위 항목 목록을 확인해 주세요.')
    print(f'통학구역 {len(polys):,}개')
    # 좌표계가 하나뿐이라고 보고 나무 하나로 묶는다(파일마다 다르면 파일별로 나눠야 함)
    tf=polys[0][1];tree=STRtree([p[0] for p in polys])
    apts=load_apts();out=[];hit=miss=unmatched=0
    cand_cache={}
    for name,area,lat,lng in apts:
        x,y=tf.transform(lng,lat);pt=Point(x,y)
        idx=[i for i in tree.query(pt) if polys[i][0].covers(pt)]
        if not idx:miss+=1;continue
        found=[]
        for i in idx:
            for sn in names[i]:
                key=norm(sn)
                if key not in cand_cache:
                    cand_cache[key]=[s for k,v in by_norm.items() if k==key or k.endswith(key) or key.endswith(k) for s in v]   # '가산초'는 '서울가산초'와도 맞춘다
                cands=cand_cache[key]
                cands=[s for s in cands if km(lat,lng,s[1],s[2])<=5]
                if cands:
                    best=min(cands,key=lambda s:km(lat,lng,s[1],s[2]))[0]
                    if best not in found:found.append(best)
                else:unmatched+=1
        if found:hit+=1;out.append(f'{name}|{area}|'+';'.join(found))
        else:miss+=1
    print(f'단지 {len(apts):,}곳 중 배정 학교 찾음 {hit:,} · 못 찾음 {miss:,} · 이름이 안 맞은 학교 {unmatched:,}')
    if hit<len(apts)*0.5:sys.exit('배정 학교를 찾은 단지가 절반이 안 됩니다. 좌표계나 항목을 확인해야 합니다. (파일은 그대로 둡니다)')
    made=datetime.date.today().isoformat()
    js=('// 단지별 배정 초등학교(통학구역). tools/fetch_zones.py 가 만든다. 출처: 공공데이터포털 초등학교통학구역(학구도)\n'
        '// 형식: 단지명|시군구 동|학교명(공동통학구역이면 ;로 여러 개)\n'
        f'window.ZONES={{src:"{title}",made:"{made}",raw:`'+'\n'.join(sorted(out))+'`};\n')
    open(OUT,'w',encoding='utf-8').write(js)
    print(f'{OUT} 저장 ({len(out):,}곳)')

if __name__=='__main__':main()
