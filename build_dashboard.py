#!/usr/bin/env python3
from __future__ import annotations
import json, math, re, time, html
from pathlib import Path
from urllib import request, parse

HOME = {"label":"Foster City / 94404 center", "lat":37.5585, "lon":-122.2711}
RADIUS_M = 16093
OUT = Path('/root/kids-park-dashboard')
DATA = OUT/'data'

SOURCES = [
  {"name":"OpenStreetMap / Overpass", "type":"open data", "url":"https://www.openstreetmap.org/", "use":"Base park/playground inventory, coordinates, amenity tags"},
  {"name":"Google Maps links", "type":"navigation", "url":"https://www.google.com/maps", "use":"Tap-to-navigate and manual review link for each park"},
  {"name":"Foster City Parks & Recreation", "type":"official", "url":"https://www.fostercity.org/parksrec", "use":"Local park facilities and family programming reference"},
  {"name":"San Mateo County Parks", "type":"official", "url":"https://www.smcgov.org/parks", "use":"County parks, trails, beaches, preserves"},
  {"name":"City of San Mateo Parks", "type":"official", "url":"https://www.cityofsanmateo.org/3319/Parks", "use":"Peninsula city parks and facilities"},
  {"name":"Redwood City Parks", "type":"official", "url":"https://www.redwoodcity.org/departments/parks-recreation-and-community-services/parks", "use":"Nearby parks/facility confirmation"},
  {"name":"Palo Alto Open Space, Parks & Golf", "type":"official", "url":"https://www.cityofpaloalto.org/Departments/Community-Services/Open-Space-Parks-Golf", "use":"Baylands, playgrounds, open-space context"},
  {"name":"Burlingame Parks & Recreation", "type":"official", "url":"https://www.burlingame.org/departments/parks_and_recreation/index.php", "use":"Burlingame park facility reference"},
  {"name":"Menlo Park Parks and Recreation", "type":"official", "url":"https://www.menlopark.gov/Government/Departments/Parks-and-Recreation", "use":"Menlo Park family park context"},
]

OFFICIAL_HINTS = [
  ("San Francisco", "https://sfrecpark.org/"),
  ("Foster City", "https://www.fostercity.org/parksrec"),
  ("San Mateo County", "https://www.smcgov.org/parks"),
  ("San Mateo", "https://www.cityofsanmateo.org/3319/Parks"),
  ("Redwood City", "https://www.redwoodcity.org/departments/parks-recreation-and-community-services/parks"),
  ("Palo Alto", "https://www.cityofpaloalto.org/Departments/Community-Services/Open-Space-Parks-Golf"),
  ("Burlingame", "https://www.burlingame.org/departments/parks_and_recreation/index.php"),
  ("Menlo Park", "https://www.menlopark.gov/Government/Departments/Parks-and-Recreation"),
  ("Belmont", "https://www.belmont.gov/departments/parks-recreation"),
  ("San Carlos", "https://www.cityofsancarlos.org/city_hall/departments_and_divisions/parks_and_recreation"),
  ("Half Moon Bay", "https://www.half-moon-bay.ca.us/parksrec"),
  ("Mountain View", "https://www.mountainview.gov/our-city/departments/community-services/parks"),
  ("Hayward", "https://www.haywardrec.org/"),
]


def fetch(url, data=None, timeout=90):
    req = request.Request(url, data=data, headers={'User-Agent':'Scout-David-Kids-Park-Dashboard/1.0'})
    with request.urlopen(req, timeout=timeout) as r:
        return r.read()


def haversine(lat1, lon1, lat2, lon2):
    R=6371000
    p1=math.radians(lat1); p2=math.radians(lat2)
    dphi=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dphi/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.atan2(math.sqrt(a), math.sqrt(1-a))


def overpass_query():
    lat, lon = HOME['lat'], HOME['lon']
    q=f"""
[out:json][timeout:120];
(
  nwr(around:{RADIUS_M},{lat},{lon})[leisure~"^(park|playground|nature_reserve)$"][name];
  nwr(around:{RADIUS_M},{lat},{lon})[boundary=protected_area][name];
  nwr(around:{RADIUS_M},{lat},{lon})[tourism~"^(zoo|theme_park)$"][name];
);
out center tags;
"""
    mirrors=['https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter']
    last=None
    for u in mirrors:
        try:
            return json.loads(fetch(u, parse.urlencode({'data':q}).encode(), timeout=150))
        except Exception as e:
            last=e; time.sleep(2)
    raise last


def normalize(raw):
    items={}
    for el in raw.get('elements',[]):
        tags=el.get('tags') or {}
        name=(tags.get('name') or '').strip()
        if not name: continue
        if 'center' in el:
            lat=el['center']['lat']; lon=el['center']['lon']
        else:
            lat=el.get('lat'); lon=el.get('lon')
        if lat is None or lon is None: continue
        dist=haversine(HOME['lat'], HOME['lon'], lat, lon)
        if dist>RADIUS_M+800: continue
        key=re.sub(r'[^a-z0-9]+',' ',name.lower()).strip()
        # merge duplicate node/way/relation names near each other; keep richest tags
        existing=None
        for k,v in items.items():
            if k==key and abs(v['distance_m']-dist)<1200:
                existing=k; break
        if existing:
            v=items[existing]
            v['osm_types']=sorted(set(v.get('osm_types',[])+[el['type']]))
            v['osm_ids']=sorted(set(v.get('osm_ids',[])+[str(el['id'])]))
            v['tags'].update({k:vv for k,vv in tags.items() if vv and k not in v['tags']})
            # prefer closer coordinate if duplicate playground node inside park
            if tags.get('leisure')=='park' and v['tags'].get('leisure')!='park':
                v.update({'lat':lat,'lon':lon,'distance_m':dist})
            continue
        items[key]={
            'id': key.replace(' ','-')[:80], 'name': name, 'lat': lat, 'lon': lon,
            'distance_m': dist, 'distance_miles': round(dist/1609.344,1),
            'tags': tags, 'osm_types':[el['type']], 'osm_ids':[str(el['id'])]
        }
    return list(items.values())


def infer_city(p):
    tags=p['tags']
    city = tags.get('addr:city') or tags.get('is_in:city') or tags.get('operator') or ''
    name=p['name']
    text=' '.join([city,name,tags.get('addr:street',''),tags.get('operator',''),tags.get('website',''),tags.get('url','')])
    if 'sfrecpark.org' in text.lower() or 'san francisco' in text.lower(): return 'San Francisco'
    for c,_ in OFFICIAL_HINTS:
        if c.lower() in text.lower(): return c
    # rough geographic buckets
    lat,lon=p['lat'],p['lon']
    if lon < -122.43: return 'Coast / Half Moon Bay area'
    if lat > 37.62 and lon < -122.32: return 'Burlingame / Millbrae area'
    if lat > 37.55 and lon < -122.25: return 'San Mateo / Foster City area'
    if lat < 37.50 and lon < -122.22: return 'Redwood City / Menlo Park area'
    if lat < 37.45 and lon < -122.05: return 'Palo Alto / Mountain View area'
    if lon > -122.12: return 'East Bay / Hayward area'
    return 'Peninsula'


def official_url_for(city):
    for c,u in OFFICIAL_HINTS:
        if c.lower() in city.lower(): return u
    return ''


def score(p):
    t={k.lower():str(v).lower() for k,v in p['tags'].items()}
    name=p['name'].lower()
    s=0; reasons=[]; flags=[]; amen=[]
    def add(points,label):
        nonlocal s; s+=points; reasons.append(label)
    def has(k, vals=('yes','designated')):
        return any(t.get(k,'')==v for v in vals)
    leisure=t.get('leisure','')
    if leisure=='playground': add(32,'playground mapped')
    if leisure=='park': add(16,'park/open space')
    if 'playground' in name: add(18,'playground in name')
    if 'water' in name or 'splash' in name: add(7,'possible water/splash interest')
    for k,label,pts in [
        ('toilets','restrooms mapped',10),('drinking_water','drinking water mapped',5),('picnic_table','picnic tables mapped',6),('bench','benches mapped',3),('parking','parking mapped',4),('fenced','fenced area mapped',7),('shade','shade mapped',5),('wheelchair','wheelchair/accessibility tag',4)
    ]:
        if k in t and t[k] not in ('no','none','private'): add(pts,label); amen.append(label.replace(' mapped',''))
    if t.get('surface') in ('sand','rubber','woodchips','artificial_turf'): add(3,'play surface mapped'); amen.append('play surface')
    for sport in ['baseball','soccer','basketball','tennis','skateboard','swimming']:
        if sport in str(t): add(2, sport)
    if any(x in name for x in ['bay','shore','marina','beach','lagoon','creek','lake']):
        add(4,'scenic/waterfront interest'); flags.append('watch water edges')
    if any(x in name for x in ['preserve','open space','trail','nature reserve','regional']):
        add(5,'bigger nature/trail outing'); flags.append('better for stroller walk/hike than quick playground unless playground confirmed')
    # distance penalty but keep destinations possible
    miles=p['distance_miles']
    if miles<=3: add(18,'very close')
    elif miles<=7: add(13,'nearby')
    elif miles<=12: add(8,'short drive')
    elif miles<=18: add(3,'destination drive')
    else: s-=4; flags.append('longer drive from Foster City')
    if leisure=='nature_reserve' and 'playground' not in name: s-=7
    if any(x in name for x in ['school','elementary','kindergarten','preschool','child care','childcare','academy','montessori']):
        s-=24; flags.append('may be school/childcare property, verify public access')
    if t.get('access') in ('private','customers','permit'): s-=35; flags.append('access may be restricted')
    # confidence
    conf=48
    if leisure in ('park','playground'): conf+=15
    if any(k in t for k in ['toilets','picnic_table','parking','website','operator','addr:city','fenced']): conf+=18
    if p['distance_miles']<10: conf+=7
    conf=max(25,min(92,conf))
    # categories
    if s>=70: tier='A+ best bets'
    elif s>=55: tier='A strong kid option'
    elif s>=42: tier='B useful local option'
    elif s>=28: tier='C maybe, verify first'
    else: tier='D low-confidence / not kid-first'
    if p['distance_miles']<=4: drive='Very close'
    elif p['distance_miles']<=10: drive='Short drive'
    elif p['distance_miles']<=17: drive='Planned outing'
    else: drive='Destination / long drive'
    return s,tier,conf,sorted(set(reasons), key=reasons.index), sorted(set(flags), key=flags.index), sorted(set(amen), key=amen.index), drive


def build():
    OUT.mkdir(exist_ok=True); DATA.mkdir(exist_ok=True)
    raw_path=DATA/'overpass_raw.json'
    if raw_path.exists() and time.time()-raw_path.stat().st_mtime < 86400:
        raw=json.loads(raw_path.read_text())
    else:
        raw=overpass_query(); raw_path.write_text(json.dumps(raw))
    parks=normalize(raw)
    for p in parks:
        city=infer_city(p); p['city_area']=city; p['official_source_url']=official_url_for(city)
        sc,tier,conf,reasons,flags,amen,drive=score(p)
        p.update({'score': round(sc,1), 'tier':tier, 'confidence':conf, 'reasons':reasons[:8], 'flags':flags[:5], 'amenities':amen[:10], 'drive_bucket':drive,
                  'google_maps_url': f"https://www.google.com/maps/search/?api=1&query={parse.quote(p['name'])}%20{p['lat']},{p['lon']}",
                  'directions_url': f"https://www.google.com/maps/dir/?api=1&origin={HOME['lat']},{HOME['lon']}&destination={p['lat']},{p['lon']}&travelmode=driving",
                  'osm_url': f"https://www.openstreetmap.org/search?query={parse.quote(p['name']+' '+str(p['lat'])+' '+str(p['lon']))}"})
    parks.sort(key=lambda x:(-x['score'], x['distance_miles'], x['name']))
    for i,p in enumerate(parks,1): p['rank']=i
    meta={'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'home':HOME, 'radius_miles':10, 'count':len(parks), 'sources':SOURCES,
          'methodology': {'inventory':'OpenStreetMap/Overpass park/playground/nature reserve/tourism features within 10 miles of Foster City center.', 'score':'Weighted for mapped playground/kid amenities, proximity, open-space value, and access risk. Official municipal/county pages are linked as verification sources where geography indicates a likely owner.', 'caveat':'OSM amenity tags are incomplete. Treat scores as a decision aid, not a guarantee of bathrooms, shade, fencing, current hours, or equipment condition.'}}
    payload={'meta':meta,'parks':parks}
    (DATA/'parks.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    build_html(payload)
    print(json.dumps({'out':str(OUT/'index.html'),'count':len(parks),'top':[p['name'] for p in parks[:10]]}, indent=2))


def esc(s): return html.escape(str(s or ''))

def build_html(payload):
    data_json=json.dumps(payload, ensure_ascii=False).replace('</script>','<\/script>')
    html_doc=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Foster City Kids Park Finder</title>
<link rel="preconnect" href="https://unpkg.com"><link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
:root{{--bg:#f7f9f6;--panel:#fff;--ink:#17211b;--muted:#66756d;--line:#dfe7df;--green:#1b7f4b;--lime:#e7f7d9;--gold:#f4b740;--red:#d95d39;--shadow:0 18px 45px rgba(27,52,38,.10);}}
*{{box-sizing:border-box}}body{{margin:0;background:linear-gradient(135deg,#f8fbf5,#eef6ef 45%,#f7faf9);color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif}}a{{color:inherit}}.app{{display:grid;grid-template-columns:320px 1fr;min-height:100vh}}.side{{position:sticky;top:0;height:100vh;padding:22px;background:rgba(255,255,255,.84);backdrop-filter:blur(18px);border-right:1px solid var(--line);overflow:auto}}.brand{{display:flex;gap:12px;align-items:center;margin-bottom:22px}}.logo{{width:42px;height:42px;border-radius:14px;background:linear-gradient(135deg,#123d2c,#27a267);box-shadow:var(--shadow)}}h1{{font-size:24px;line-height:1.05;margin:0}}.sub{{color:var(--muted);font-size:13px;line-height:1.45}}.main{{padding:26px;display:grid;gap:18px}}.hero{{display:grid;grid-template-columns:1.1fr .9fr;gap:18px;align-items:stretch}}.card{{background:rgba(255,255,255,.9);border:1px solid var(--line);border-radius:24px;box-shadow:var(--shadow)}}.intro{{padding:24px}}.intro h2{{font-size:42px;line-height:1;margin:0 0 12px;letter-spacing:-1.6px}}.grid{{display:grid;gap:12px}}.kpis{{grid-template-columns:repeat(4,1fr)}}.kpi{{padding:16px;border-radius:20px;background:#fff;border:1px solid var(--line)}}.kpi b{{font-size:25px;display:block}}.controls{{display:grid;gap:12px;margin:18px 0}}input,select{{width:100%;border:1px solid var(--line);border-radius:14px;padding:12px 13px;background:#fff;color:var(--ink);font:inherit}}.chips{{display:flex;flex-wrap:wrap;gap:8px}}.chip{{border:1px solid var(--line);background:#fff;border-radius:999px;padding:8px 11px;font-size:12px;cursor:pointer}}.chip.active{{background:#183d2b;color:white;border-color:#183d2b}}#map{{height:380px;border-radius:24px;overflow:hidden;border:1px solid var(--line)}}.content{{display:grid;grid-template-columns:minmax(360px,520px) 1fr;gap:18px;align-items:start}}.list{{padding:12px;max-height:760px;overflow:auto}}.row{{display:grid;grid-template-columns:48px 1fr auto;gap:12px;padding:13px;border-radius:18px;border:1px solid transparent;cursor:pointer;background:transparent;text-align:left;width:100%;color:inherit;margin-bottom:8px}}.row:hover,.row.active{{background:#fff;border-color:#cfded0;box-shadow:0 10px 24px rgba(29,76,50,.08)}}.rank{{width:40px;height:40px;border-radius:14px;background:var(--lime);display:grid;place-items:center;font-weight:800;color:#185a38}}.name{{font-weight:760}}.meta{{color:var(--muted);font-size:12px;line-height:1.45}}.score{{font-weight:800;border-radius:999px;padding:7px 9px;background:#f4f7f1;white-space:nowrap}}.detail{{padding:22px;position:sticky;top:18px}}.detail h2{{font-size:30px;margin:0 0 8px;letter-spacing:-.6px}}.badge{{display:inline-flex;align-items:center;border:1px solid var(--line);background:#fff;border-radius:999px;padding:7px 10px;margin:4px 4px 4px 0;font-size:12px;color:#43534b}}.badge.good{{background:#edf9e6;color:#1d6b42;border-color:#cce8c8}}.badge.warn{{background:#fff6dd;color:#8a5c00;border-color:#f1dc93}}.section{{border-top:1px solid var(--line);margin-top:16px;padding-top:16px}}.section h3{{margin:0 0 9px;font-size:14px;text-transform:uppercase;letter-spacing:.12em;color:#607066}}.actions{{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}}.btn{{display:inline-flex;text-decoration:none;border-radius:14px;padding:10px 12px;background:#183d2b;color:white;font-weight:700;font-size:13px}}.btn.secondary{{background:#fff;color:#183d2b;border:1px solid var(--line)}}.method{{padding:20px;display:grid;grid-template-columns:1fr 1fr;gap:18px}}.sourceList{{display:grid;gap:8px}}.source{{padding:11px;border:1px solid var(--line);border-radius:15px;background:#fff}}.small{{font-size:12px;color:var(--muted)}}@media(max-width:1000px){{.app{{grid-template-columns:1fr}}.side{{position:relative;height:auto}}.hero,.content,.method{{grid-template-columns:1fr}}.kpis{{grid-template-columns:repeat(2,1fr)}}.detail{{position:relative;top:0}}}}@media(max-width:560px){{.main{{padding:14px}}.intro h2{{font-size:32px}}.kpis{{grid-template-columns:1fr 1fr}}.row{{grid-template-columns:42px 1fr}}.score{{grid-column:2}}}}
</style></head><body><script id="park-data" type="application/json">{data_json}</script><div class="app"><aside class="side"><div class="brand"><div class="logo"></div><div><h1>Kids Park Finder</h1><div class="sub">10-mile family park control center from Foster City</div></div></div><div class="controls"><input id="search" placeholder="Search park, city, amenity..."><select id="tier"><option value="">All score tiers</option><option>A+ best bets</option><option>A strong kid option</option><option>B useful local option</option><option>C maybe, verify first</option><option>D low-confidence / not kid-first</option></select><select id="drive"><option value="">Any drive distance</option><option>Very close</option><option>Short drive</option><option>Planned outing</option><option>Destination / long drive</option></select><select id="sort"><option value="rank">Sort by kid score</option><option value="distance">Sort by distance</option><option value="confidence">Sort by confidence</option></select></div><div class="chips"><button class="chip active" data-filter="all">All</button><button class="chip" data-filter="playground">Playground-first</button><button class="chip" data-filter="restroom">Restrooms tagged</button><button class="chip" data-filter="nature">Nature/trails</button><button class="chip" data-filter="water">Waterfront</button></div><p class="sub">Scoring favors playgrounds, mapped family amenities, proximity, and evidence quality. Always verify current hours/restrooms before a long drive.</p></aside><main class="main"><section class="hero"><div class="card intro"><div class="sub">Generated {esc(payload['meta']['generated_at'])} · public/open-data research</div><h2>Ranked parks for kid-friendly outings near Foster City.</h2><p class="sub">Built for David/Jennifer with toddler practicality in mind: short drives, playground evidence, bathrooms/picnic tags where available, scenic options, and quick links for navigation and official verification.</p><div class="grid kpis"><div class="kpi"><b id="kCount">{payload['meta']['count']}</b><span class="sub">parks / playgrounds</span></div><div class="kpi"><b id="kA"></b><span class="sub">A-tier options</span></div><div class="kpi"><b>10 mi</b><span class="sub">radius from 94404</span></div><div class="kpi"><b id="kClose"></b><span class="sub">within 7 miles</span></div></div></div><div id="map" class="card"></div></section><section class="content"><div class="card list" id="list"></div><div class="card detail" id="detail"></div></section><section class="card method"><div><h3>Scoring methodology</h3><p class="sub">Each listing starts at 0 and earns/loses points from observable signals. The dashboard shows the triggered reasons on every park detail card.</p><div class="sourceList"><div class="source"><b>Play value</b><div class="small">+32 playground mapped, +18 playground in name, +16 park/open space, +5 nature/trail outing, +4 waterfront/scenic interest.</div></div><div class="source"><b>Parent practicality</b><div class="small">+10 restrooms, +7 fenced, +6 picnic tables, +5 drinking water, +5 shade, +4 parking, +4 accessibility, +3 benches/surface, +2 sports features.</div></div><div class="source"><b>Distance from Foster City</b><div class="small">+18 within 3 mi, +13 within 7 mi, +8 within 10 mi. The dataset is now capped at 10 miles.</div></div><div class="source"><b>Penalties and confidence</b><div class="small">-24 likely school/childcare property, -35 restricted/private access, -7 nature reserve without confirmed playground. Confidence rises when OSM has amenity/operator/address tags.</div></div></div></div><div><h3>Sources</h3><p class="sub">Inventory comes from OpenStreetMap/Overpass, with Google Maps links and official city/county park pages for manual verification. OSM amenity tags are incomplete, so verify bathrooms, shade, fencing, hours, and condition before relying on them.</p><div class="sourceList" id="sources"></div></div></section></main></div><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script><script>
const DATA=JSON.parse(document.getElementById('park-data').textContent);let parks=[...DATA.parks], filtered=[...parks], selected=null, map, markers=[];const $=s=>document.querySelector(s);const ENT=new Map([['&','&amp;'],['<','&lt;'],['>','&gt;'],['\"','&quot;'],["'",'&#39;']]);const esc=s=>(s??'').toString().replace(/[&<>"']/g,m=>ENT.get(m));function tagsText(p){{return [p.tier,p.city_area,p.drive_bucket,...(p.amenities||[]),...(p.reasons||[])].join(' ').toLowerCase()}}function apply(){{const q=$('#search').value.toLowerCase();const tier=$('#tier').value;const drive=$('#drive').value;const sort=$('#sort').value;const active=document.querySelector('.chip.active')?.dataset.filter||'all';filtered=parks.filter(p=>{{if(q&&!(`${{p.name}} ${{tagsText(p)}}`).toLowerCase().includes(q))return false;if(tier&&p.tier!==tier)return false;if(drive&&p.drive_bucket!==drive)return false;const tx=tagsText(p);if(active==='playground'&&!/playground/.test(tx))return false;if(active==='restroom'&&!/restroom|toilet/.test(tx))return false;if(active==='nature'&&!/nature|trail|preserve|open space/.test(tx))return false;if(active==='water'&&!/water|bay|shore|beach|lagoon|marina|creek|lake/.test(tx))return false;return true}});if(sort==='distance')filtered.sort((a,b)=>a.distance_m-b.distance_m);else if(sort==='confidence')filtered.sort((a,b)=>b.confidence-a.confidence);else filtered.sort((a,b)=>a.rank-b.rank);renderList();renderMap();if(!selected||!filtered.find(p=>p.id===selected.id)) selected=filtered[0]||parks[0];renderDetail(selected)}}function renderList(){{$('#kCount').textContent=filtered.length;$('#kA').textContent=parks.filter(p=>p.tier.startsWith('A')).length;$('#kClose').textContent=parks.filter(p=>p.distance_miles<=7).length;$('#list').innerHTML=filtered.map(p=>`<button class="row ${{selected&&selected.id===p.id?'active':''}}" onclick="pick('${{p.id}}')"><div class="rank">${{p.rank}}</div><div><div class="name">${{esc(p.name)}}</div><div class="meta">${{esc(p.city_area)}} · ${{p.distance_miles}} mi · ${{esc(p.drive_bucket)}}</div><div class="meta">${{esc((p.reasons||[]).slice(0,2).join(' · '))}}</div></div><div class="score">${{Math.round(p.score)}}</div></button>`).join('')||'<p class="sub">No parks match this filter.</p>'}}function markerColor(p){{return p.tier.startsWith('A+')?'#1b7f4b':p.tier.startsWith('A')?'#4f9e3b':p.tier.startsWith('B')?'#f4b740':p.tier.startsWith('C')?'#e0823d':'#8b948e'}}function renderMap(){{if(!map){{map=L.map('map').setView([DATA.meta.home.lat,DATA.meta.home.lon],10);L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',{{maxZoom:19,attribution:'&copy; OpenStreetMap'}}).addTo(map);L.circleMarker([DATA.meta.home.lat,DATA.meta.home.lon],{{radius:9,color:'#10291d',fillColor:'#10291d',fillOpacity:1}}).addTo(map).bindPopup('Foster City / 94404 center')}}markers.forEach(m=>m.remove());markers=[];filtered.slice(0,250).forEach(p=>{{const m=L.circleMarker([p.lat,p.lon],{{radius:7,color:'#fff',weight:2,fillColor:markerColor(p),fillOpacity:.95}}).addTo(map).bindPopup(`<b>${{esc(p.name)}}</b><br>#${{p.rank}} · score ${{Math.round(p.score)}} · ${{p.distance_miles}} mi<br>${{esc(p.tier)}}`);m.on('click',()=>pick(p.id));markers.push(m)}})}}function pick(id){{selected=parks.find(p=>p.id===id);renderList();renderDetail(selected);if(map&&selected)map.setView([selected.lat,selected.lon],13)}}function badge(x,cls=''){{return `<span class="badge ${{cls}}">${{esc(x)}}</span>`}}function renderDetail(p){{if(!p){{$('#detail').innerHTML='<p class="sub">No park selected.</p>';return}}const good=(p.reasons||[]).map(x=>badge(x,'good')).join('');const flags=(p.flags||[]).map(x=>badge(x,'warn')).join('');const amenities=(p.amenities||[]).map(x=>badge(x)).join('')||'<span class="small">No specific amenities mapped. Verify before relying on bathrooms/shade/fencing.</span>';$('#detail').innerHTML=`<div class="sub">Rank #${{p.rank}} · score ${{Math.round(p.score)}} · confidence ${{p.confidence}}%</div><h2>${{esc(p.name)}}</h2><div>${{badge(p.tier,'good')}}${{badge(p.distance_miles+' mi from Foster City')}}${{badge(p.city_area)}}${{badge(p.drive_bucket)}}</div><div class="section"><h3>Why it ranks here</h3><div>${{good||'<span class="small">Mostly proximity/open-space signal. Verify kid amenities.</span>'}}</div>${{flags?`<div style="margin-top:8px">${{flags}}</div>`:''}}</div><div class="section"><h3>Mapped amenities</h3><div>${{amenities}}</div></div><div class="section"><h3>Parent check before going</h3><p class="sub">Confirm bathrooms, shade, fencing, parking, and current playground condition if this is more than a quick local stop. OSM data can miss these details.</p></div><div class="actions"><a class="btn" target="_blank" href="${{p.directions_url}}">Directions</a><a class="btn secondary" target="_blank" href="${{p.google_maps_url}}">Google Maps</a><a class="btn secondary" target="_blank" href="${{p.osm_url}}">OSM source</a>${{p.official_source_url?`<a class="btn secondary" target="_blank" href="${{p.official_source_url}}">Official area source</a>`:''}}</div>`}}
function initSources(){{$('#sources').innerHTML=DATA.meta.sources.map(s=>`<a class="source" target="_blank" href="${{s.url}}"><b>${{esc(s.name)}}</b><div class="small">${{esc(s.use)}}</div></a>`).join('')}}document.querySelectorAll('input,select').forEach(el=>el.addEventListener('input',apply));document.querySelectorAll('.chip').forEach(c=>c.addEventListener('click',()=>{{document.querySelectorAll('.chip').forEach(x=>x.classList.remove('active'));c.classList.add('active');apply()}}));initSources();selected=parks[0];apply();setTimeout(()=>map.invalidateSize(),250);
</script></body></html>'''
    (OUT/'index.html').write_text(html_doc)

if __name__=='__main__': build()
