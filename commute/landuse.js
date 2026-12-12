// 지도 위 '지적도' 켜기와 '토지 이용 규제' 조회.
// 필지를 누르면 브이월드 연속지적도에서 필지 고유번호(PNU)·경계를 받고,
// 그 번호로 토지이용계획 속성(용도지역·지구·구역 등)을 조회해 패널에 보여 준다.
// 브이월드 키는 도메인에 묶여 있어 방문자 브라우저가 직접 부른다(JSONP).
(function(){
  "use strict";
  var C=window.CONFIG||{},KEY=C.VWORLD_KEY||"",DOMAIN=C.VWORLD_DOMAIN||location.hostname;
  var map=null,cad=null,on=false,poly=null,panel=null,seq=0,cbn=0;

  function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
  function esc(s){return String(s==null?"":s)}

  // JSONP: 브이월드는 callback 파라미터로 감싼 응답을 준다
  function jsonp(url,ms){
    return new Promise(function(ok,no){
      var name="__vw"+Date.now().toString(36)+(cbn++),s=document.createElement("script"),t;
      function done(){clearTimeout(t);try{delete window[name]}catch(e){window[name]=undefined}s.remove()}
      window[name]=function(d){done();ok(d)};
      s.onerror=function(){done();no(new Error("load"))};
      t=setTimeout(function(){done();no(new Error("timeout"))},ms||8000);
      s.src=url+(url.indexOf("?")<0?"?":"&")+"callback="+name;document.head.appendChild(s);
    });
  }
  function qs(o){return Object.keys(o).map(function(k){return k+"="+encodeURIComponent(o[k])}).join("&")}

  // 1) 누른 점의 필지
  function parcelAt(lat,lng){
    var u="https://api.vworld.kr/req/data?"+qs({service:"data",request:"GetFeature",data:"LP_PA_CBND_BUBUN",key:KEY,domain:DOMAIN,
      geomFilter:"POINT("+lng+" "+lat+")",crs:"EPSG:4326",format:"json",geometry:"true",attribute:"true",size:"1"});
    return jsonp(u).then(function(d){
      var r=d&&d.response;if(!r||r.status!=="OK")throw new Error(r&&r.status==="NOT_FOUND"?"nofeature":"api:"+(r&&r.error&&r.error.text||"?"));
      var f=r.result.featureCollection.features[0];if(!f)throw new Error("nofeature");return f;
    });
  }
  // 2) 토지이용계획 속성
  function landUse(pnu){
    var u="https://api.vworld.kr/ned/data/getLandUseAttr?"+qs({pnu:pnu,key:KEY,domain:DOMAIN,format:"json",numOfRows:"100",pageNo:"1"});
    return jsonp(u).then(function(d){
      var f=d&&d.landUses&&d.landUses.field;if(!f)return [];return Array.isArray(f)?f:[f];
    });
  }
  // 저촉 구분: 포함 > 저촉 > 접함 순으로 보여 준다
  var RANK={"1":0,"2":1,"3":2};
  var CNF={"1":"포함","2":"저촉","3":"접함"};
  function group(rows){
    var seen={},out=[];
    rows.forEach(function(x){var nm=x.prposAreaDstrcCodeNm;if(!nm)return;var k=nm+"|"+x.cnflcAt;if(seen[k])return;seen[k]=1;
      out.push({nm:nm,cnf:CNF[x.cnflcAt]||"",r:RANK[x.cnflcAt]==null?3:RANK[x.cnflcAt],zone:/지역$/.test(nm)&&!/구역|지구/.test(nm)})});
    out.sort(function(a,b){return (b.zone-a.zone)||(a.r-b.r)||a.nm.localeCompare(b.nm,"ko")});
    return out;
  }

  // 패널
  function ensurePanel(){
    if(panel)return panel;
    panel=el("div","lu-panel");panel.hidden=true;
    document.getElementById("map").appendChild(panel);return panel;
  }
  function showPanel(head,body){
    var p=ensurePanel();p.innerHTML="";p.hidden=false;
    var h=el("div","lu-h");h.appendChild(el("b","",head));
    var x=el("button","x","×");x.type="button";x.setAttribute("aria-label","토지 정보 닫기");x.addEventListener("click",clear);h.appendChild(x);
    p.appendChild(h);var b=el("div","lu-b");body(b);p.appendChild(b);
  }
  function clear(){if(panel)panel.hidden=true;if(poly){poly.setMap(null);poly=null}}

  function drawParcel(f){
    if(poly){poly.setMap(null);poly=null}
    var g=f.geometry;if(!g)return;var polys=g.type==="MultiPolygon"?g.coordinates:[g.coordinates];
    var paths=[];polys.forEach(function(pg){pg.forEach(function(ring){paths.push(ring.map(function(c){return new naver.maps.LatLng(c[1],c[0])}))})});
    poly=new naver.maps.Polygon({map:map,paths:paths,strokeColor:"#0369a1",strokeWeight:2.5,fillColor:"#38bdf8",fillOpacity:.25,clickable:false});
  }

  function query(lat,lng){
    if(!KEY){showPanel("토지 이용 규제 정보",function(b){b.appendChild(el("p","note","브이월드 인증키가 아직 설정되지 않았습니다. config.js의 VWORLD_KEY에 키를 넣으면 필지별 용도지역·지구·구역을 볼 수 있습니다."))});return}
    var my=++seq;
    showPanel("토지 이용 규제 정보",function(b){b.appendChild(el("p","note","필지를 찾는 중…"))});
    parcelAt(lat,lng).then(function(f){
      if(my!==seq)return;var pr=f.properties||{};drawParcel(f);
      var addr=esc(pr.addr||""),pnu=pr.pnu;
      showPanel(addr||"선택한 필지",function(b){b.appendChild(el("p","note","토지 이용 규제를 불러오는 중…"))});
      return landUse(pnu).then(function(rows){
        if(my!==seq)return;var g=group(rows);
        showPanel(addr||"선택한 필지",function(b){
          if(pr.jiga)b.appendChild(el("p","lu-meta","개별공시지가 "+Number(pr.jiga).toLocaleString("ko-KR")+"원/㎡"+(pr.gosi_year?" ("+pr.gosi_year+"년)":"")));
          if(!g.length){b.appendChild(el("p","note","이 필지의 토지이용계획 정보가 없습니다."));}
          else{
            var zs=g.filter(function(x){return x.zone&&x.cnf!=="접함"});
            if(zs.length){var z=el("div","lu-zone");zs.forEach(function(x){z.appendChild(el("span","lu-chip main",x.nm))});b.appendChild(z)}
            var ul=el("ul","lu-list");
            g.filter(function(x){return zs.indexOf(x)<0}).forEach(function(x){var li=el("li");li.appendChild(el("span","",x.nm));if(x.cnf)li.appendChild(el("span","lu-cnf c"+x.r,x.cnf));ul.appendChild(li)});
            if(ul.children.length)b.appendChild(ul);
          }
          var a=el("a","lu-link","토지이음에서 원문 보기");a.href="https://www.eum.go.kr/web/ar/lu/luLandDet.jsp?pnu="+encodeURIComponent(pnu)+"&mode=search&isNoScr=script";a.target="_blank";a.rel="noopener";b.appendChild(a);
          b.appendChild(el("p","note","국토교통부 토지이용계획(브이월드) 자료를 그대로 옮긴 참고 정보입니다. 개발 가능 여부·행위 제한은 토지이음 원문과 관할 지자체에서 확인하세요."));
        });
      });
    }).catch(function(e){
      if(my!==seq)return;var m=e&&e.message||"";
      showPanel("토지 이용 규제 정보",function(b){b.appendChild(el("p","note",m==="nofeature"?"이 위치에서 필지를 찾지 못했습니다. 조금 더 확대해서 눌러 주세요.":"브이월드 조회에 실패했습니다"+(m.indexOf("api:")===0?" ("+m.slice(4)+")":"")+". 잠시 후 다시 눌러 주세요."))});
    });
  }

  function setOn(v,btn){
    on=v;btn.classList.toggle("on",v);btn.setAttribute("aria-pressed",v?"true":"false");
    if(cad)cad.setMap(v?map:null);
    if(!v)clear();
    if(v&&map.getZoom()<16)map.setZoom(17,true);
  }

  function init(m){
    map=m;try{cad=new naver.maps.CadastralLayer()}catch(e){cad=null}
    var box=el("div","lu-ctl");
    var btn=el("button","lu-btn","지적도·토지 정보");btn.type="button";btn.setAttribute("aria-pressed","false");
    btn.title="지적도를 켜고, 필지를 누르면 용도지역·지구·구역을 보여 줍니다";
    btn.addEventListener("click",function(){setOn(!on,btn)});box.appendChild(btn);
    document.getElementById("map").appendChild(box);ensurePanel();
  }

  window.LandUse={init:init,isOn:function(){return on},query:query,clear:clear};
})();
