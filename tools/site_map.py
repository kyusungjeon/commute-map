"""단지 리포트용 입지 지도(WebP·PNG)를 만든다. 단지를 가운데 두고 반경 원, 번호 붙은 역·학교, 오른쪽 범례를 그린다.

사용: python3 tools/site_map.py "목동신시가지12" --area "양천구 신정동" --title "목동신시가지12단지" --out map.webp
  - 자료는 이 저장소의 commute/apts.js, stations.js, schools.js 만 쓴다(수도권만).
  - 표준 출력은 JSON: 단지 위치, 번호별 이름·직선거리, alt, caption.
끝난 상태: 0 성공 / 2 같은 이름이 여럿(후보를 stderr 로) / 3 단지 없음 또는 위치가 대략값이라 그리지 않음
"""
import argparse
import json
import math
import pathlib
import re
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent / "commute"
FONTS = [
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]
KIND = {
    "역": ("지하철역", "#1f5fa8"),
    "e": ("초등학교", "#1f7a55"),
    "m": ("중학교", "#a85a12"),
    "h": ("고등학교", "#7a3f96"),
}
LIMIT = {"역": (1500, 4), "e": (1000, 3), "m": (1000, 3), "h": (1000, 2)}  # (반경 m, 최대 개수)
S = 2  # 그림을 두 배로 그려 또렷하게 저장
W, H, MAP = 1200, 800, 800
INK, SOFT, HOT = "#14231f", "#5b6965", "#d9432f"


def rows(name):
    raw = (ROOT / name).read_text(encoding="utf-8")
    return [line.split("|") for line in raw.split("`")[1].strip().split("\n")]


def norm(s):
    return re.sub(r"[\s()]|아파트|단지", "", s)


def find(name, area):
    hits = [r for r in rows("apts.js") if norm(name) in norm(r[0]) and all(a in r[2] for a in area.split())]
    exact = [r for r in hits if norm(r[0]) == norm(name)]
    hits = exact or hits
    if not hits:
        print("단지를 찾지 못했습니다.", file=sys.stderr)
        sys.exit(3)
    if len(hits) > 1:
        print("여러 단지가 걸립니다. --area 를 더 자세히 적으세요:", file=sys.stderr)
        for r in hits[:20]:
            print(f"  {r[0]} | {r[2]} | {r[3]}년", file=sys.stderr)
        sys.exit(2)
    if hits[0][-1] == "a":
        print("이 단지의 위치는 동 중심으로 잡은 대략값이라 지도를 만들지 않습니다.", file=sys.stderr)
        sys.exit(3)
    return hits[0]


def station(s):
    m = re.match(r"(.+?)(\(.+\))?$", s)
    return (m[1] if m[1].endswith("역") else m[1] + "역") + (m[2] or "")


def offset(lat0, lng0, coord):
    """단지에서 동쪽·북쪽으로 몇 m 떨어졌는지."""
    lat, lng = map(float, coord.split(","))
    return (lng - lng0) * 111320 * math.cos(math.radians(lat0)), (lat - lat0) * 110950


def nearby(lat, lng):
    found = {k: [] for k in KIND}
    for r in rows("stations.js"):
        found["역"].append((station(r[0]), r[2].replace(",", "·"), offset(lat, lng, r[1])))
    for r in rows("schools.js"):
        found[r[2]].append((r[0], "", offset(lat, lng, r[1])))
    out = []
    for kind, items in found.items():
        reach, most = LIMIT[kind]
        items = sorted((math.hypot(*i[2]), *i) for i in items)
        out += [
            {"kind": kind, "name": n, "line": ln, "m": round(d, -1), "xy": xy}
            for d, n, ln, xy in items[:most]
            if d <= reach
        ]
    for i, p in enumerate(out, 1):
        p["no"] = i
    return out


def spread(pts, gap, fixed):
    """겹치는 번호를 조금씩 밀어낸다. 원래 자리는 선으로 이어 준다."""
    pos = [list(p) for p in pts]
    for _ in range(300):
        moved = False
        for i, a in enumerate(pos):
            for j, b in enumerate(pos + [fixed]):
                if i == j:
                    continue
                dx, dy = a[0] - b[0], a[1] - b[1]
                d = math.hypot(dx, dy) or 0.01
                if d < gap:
                    push = (gap - d) / 2 + 0.2
                    a[0] += (dx / d or 1) * push
                    a[1] += dy / d * push
                    moved = True
        if not moved:
            break
    return pos


def draw(apt, pts, lat, lng, out):
    path = next((f for f in FONTS if pathlib.Path(f).exists()), None)
    if not path:
        sys.exit("한글 글꼴이 없습니다: " + ", ".join(FONTS))
    font = lambda size: ImageFont.truetype(path, size * S)
    im = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(im)
    far = max([1000] + [max(abs(c) for c in p["xy"]) for p in pts])
    scale = (MAP / 2 - 34) * S / far
    cx = cy = MAP / 2 * S
    at = lambda xy: (cx + xy[0] * scale, cy - xy[1] * scale)

    d.rectangle([0, 0, MAP * S, H * S], fill="#f3f6f4")
    for r in rows("apts.js"):
        x, y = at(offset(lat, lng, r[1]))
        if r[-1] != "a" and 0 < x < MAP * S and 0 < y < H * S:
            d.ellipse([x - 3 * S, y - 3 * S, x + 3 * S, y + 3 * S], fill="#c5cfca")
    for m in (500, 1000):
        r = m * scale
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#8a9a94", width=2 * S)
        text = "반경 500m" if m == 500 else "반경 1km"
        w = d.textlength(text, font=font(15))
        d.rectangle([cx - w / 2 - 6 * S, cy - r - 11 * S, cx + w / 2 + 6 * S, cy - r + 11 * S], fill="#f3f6f4")
        d.text((cx, cy - r), text, font=font(15), fill=SOFT, anchor="mm")

    true = [at(p["xy"]) for p in pts]
    show = spread(true, 33 * S, (cx, cy))
    for t, s in zip(true, show):
        if math.hypot(t[0] - s[0], t[1] - s[1]) > 4 * S:
            d.line([*t, *s], fill=INK, width=S)
            d.ellipse([t[0] - 3 * S, t[1] - 3 * S, t[0] + 3 * S, t[1] + 3 * S], fill=INK)

    def badge(x, y, p):
        d.ellipse([x - 15 * S, y - 15 * S, x + 15 * S, y + 15 * S], fill=KIND[p["kind"]][1], outline="#ffffff", width=2 * S)
        d.text((x, y), str(p["no"]), font=font(17), fill="#ffffff", anchor="mm")

    for s, p in zip(show, pts):
        badge(*s, p)
    q = 13 * S
    d.rectangle([cx - q, cy - q, cx + q, cy + q], fill=HOT, outline="#ffffff", width=3 * S)
    d.line([30 * S, 62 * S, 30 * S, 34 * S], fill=INK, width=2 * S)
    d.polygon([(30 * S, 24 * S), (24 * S, 38 * S), (36 * S, 38 * S)], fill=INK)
    d.text((30 * S, 76 * S), "북", font=font(15), fill=INK, anchor="mm")

    x, y = (MAP + 32) * S, 46 * S
    size = 26
    while size > 15 and d.textlength(apt[0], font=font(size)) > (W - MAP - 64 - 34) * S:
        size -= 1
    d.rectangle([x, y - 10 * S, x + 20 * S, y + 10 * S], fill=HOT)
    d.text((x + 34 * S, y), apt[0], font=font(size), fill=INK, anchor="lm")
    d.text((x, y + 34 * S), apt[2], font=font(16), fill=SOFT, anchor="lm")
    y += 82 * S
    for kind, (label, color) in KIND.items():
        group = [p for p in pts if p["kind"] == kind]
        if not group:
            continue
        d.text((x, y), label, font=font(16), fill=color, anchor="lm")
        y += 32 * S
        for p in group:
            badge(x + 15 * S, y, p)
            d.text((x + 42 * S, y), p["name"], font=font(18), fill=INK, anchor="lm")
            d.text(((W - 32) * S, y), dist(p["m"]), font=font(17), fill=INK, anchor="rm")
            y += 36 * S
        y += 14 * S
    d.ellipse([x + 5 * S, (H - 60) * S - 3 * S, x + 11 * S, (H - 60) * S + 3 * S], fill="#c5cfca")
    d.text((x + 22 * S, (H - 60) * S), "주변 아파트 단지", font=font(14), fill=SOFT, anchor="lm")
    d.text((x, (H - 34) * S), "거리는 대표 좌표 사이 직선거리(약)", font=font(14), fill=SOFT, anchor="lm")
    # 워드프레스에 base64 로 올릴 수 있게 색 수를 줄여 무손실로 작게 저장한다
    im = im.resize((W, H), Image.LANCZOS).quantize(palette=palette(), dither=Image.Dither.NONE)
    if str(out).endswith(".webp"):
        im.convert("RGB").save(out, lossless=True, quality=100, method=6)
    else:
        im.save(out, optimize=True)


def palette():
    """쓰는 색과 그 중간색만 담은 팔레트. 자동으로 고르면 종류별 색이 뭉개진다."""
    base = ["#ffffff", "#f3f6f4", INK, SOFT, HOT, "#8a9a94", "#c5cfca", *(c for _, c in KIND.values())]
    rgb = [tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in base]
    rgb += [tuple((v + 255) // 2 for v in c) for c in rgb[2:5] + rgb[7:]]
    im = Image.new("P", (1, 1))
    im.putpalette([v for c in rgb + [rgb[0]] * (256 - len(rgb)) for v in c])
    return im


def dist(m):
    return f"{m / 1000:.1f}km" if m >= 1000 else f"{m:.0f}m"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--area", default="", help='시군구·동 일부, 예: "양천구 신정동"')
    ap.add_argument("--title", help="지도에 쓸 단지 이름(자료의 이름이 '주공5'처럼 짧을 때)")
    ap.add_argument("--out", required=True, help=".webp(작음) 또는 .png")
    a = ap.parse_args()
    apt = find(a.name, a.area)
    apt[0] = a.title or apt[0]
    lat, lng = map(float, apt[1].split(","))
    pts = nearby(lat, lng)
    draw(apt, pts, lat, lng, a.out)
    ref = re.search(r'ref:"([\d-]+)"', (ROOT / "schools.js").read_text(encoding="utf-8")[:600])
    json.dump(
        {
            "단지": apt[0],
            "지역": apt[2],
            "준공": apt[3],
            "좌표": apt[1],
            "표시": [{"번호": p["no"], "종류": KIND[p["kind"]][0], "이름": p["name"], "노선": p["line"], "직선거리": dist(p["m"])} for p in pts],
            "alt": f"{apt[0]} 반경 1km 입지 지도. " + ", ".join(f"{p['name']} {dist(p['m'])}" for p in pts),
            "caption": "단지 대표 좌표에서 잰 직선거리(약)이며 실제 걷는 거리와 다릅니다. 가까운 학교일 뿐 배정 학교를 뜻하지 않습니다. "
            f"출처: 서울 열린데이터광장 역사마스터, 전국초중등학교위치표준데이터({ref[1] if ref else '기준일 미상'} 기준).",
        },
        sys.stdout,
        ensure_ascii=False,
        indent=1,
    )


if __name__ == "__main__":
    main()
