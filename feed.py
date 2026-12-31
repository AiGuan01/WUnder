# 读取公司的公开招聘接口，写成 jobs.json。读取失败的公司保留上一次的数据。
# 职位全文不保存也不公开：网页在学生点开时，直接从公司的接口（api 字段）读取。
import html, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

COMPANIES = [  # 系统, 接口里的名字, 显示名
    ('gh', 'bitpanda', 'Bitpanda'), ('gh', 'bitmovin', 'Bitmovin'), ('gh', 'planradar', 'PlanRadar'),
    ('gh', 'gostudent', 'GoStudent'), ('gh', 'kununu', 'kununu'), ('gh', 'fiskaly', 'fiskaly'),
    ('gh', 'wolt', 'Wolt'), ('gh', 'sumup', 'SumUp'), ('gh', 'datadog', 'Datadog'),
    ('sr', 'BoschGroup', 'Bosch'), ('sr', 'RedBull', 'Red Bull'), ('sr', 'Continental', 'Continental'),
    ('sr', 'SIXT', 'SIXT'), ('sr', 'Sportradar', 'Sportradar'), ('sr', 'Eurofins', 'Eurofins'),
    ('sr', 'DeliveryHero', 'Delivery Hero'), ('sr', 'AccorHotel', 'Accor'), ('sr', 'NielsenIQ', 'NielsenIQ'),
    ('sr', 'HMGroup', 'H&M'), ('sr', 'AbbVie', 'AbbVie'),
]
AUSTRIA = re.compile(r'\b(vienna|wien|austria|österreich|graz|linz|salzburg|innsbruck|klagenfurt)\b', re.I)
VIENNA = re.compile(r'\b(wien|vienna|wiener neudorf|schwechat|vösendorf|klosterneuburg|mödling|brunn am gebirge)\b', re.I)
KINDS = [('实习', r'praktik|\bintern(ship)?s?\b'), ('学生工', r'werkstud|working student|student'),
         ('兼职', r'geringf|teilzeit|part.?time|aushilfe|nebenjob')]
# HTL/HAK/Lehre 是给中学生的；Trainee、Lead 等是全职岗位
NOT_FOR_STUDENTS = re.compile(r'\b(HTL|HAK|HLW|Schüler\w*|Lehre|Lehrling\w*|Trainee|Director|Head of|(Team|Store|Filial)\w*leit\w*|Manager:in)\b', re.I)
AREAS = [('数据和 IT', r'data|daten|software|\bIT\b|\bAI\b|\bKI\b|engineer|developer|entwickl|automation|process mining|informati'),
         ('市场和传播', r'market|kommunik|communicat|brand|content|social|media|partnership|\bPR\b|event'),
         ('财务和审计', r'financ|finanz|account|buchhalt|controlling|audit|\btax\b|steuer|treasury|revenue|procure|einkauf'),
         ('人事', r'people|human res|\bHR\b|recruit|personal|talent acq'),
         ('销售和客服', r'sales|verkauf|verkäuf|kundenber|customer|support|e?-?commerce|category|store|rezeption|service'),
         ('项目和运营', r'proje[ck]t|portfolio|operations|prozess|process|qualit|supply|logisti|manufactur|knowledge'),
         ('产品和设计', r'product\b|produkt|design|\bUX\b'), ('法律', r'legal|recht|compliance')]

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'student-job-feed'})
    for wait in (2, 6, None):  # 偶尔会断线或被限速，重试两次
        try:
            with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)
        except Exception as e:
            if wait is None or getattr(e, 'code', 500) not in (429, 500, 502, 503, 504): raise
            time.sleep(wait)

def plain(s):
    s = re.sub(r'(?is)<(script|style).*?</\1>', '', s)
    s = re.sub(r'(?i)<li[^>]*>', '\n- ', re.sub(r'(?i)<br\s*/?>|</(p|div|h\d|ul|ol)>', '\n', s))
    s = html.unescape(re.sub(r'<[^>]+>', '', s)).replace('\xa0', ' ')
    s = re.sub(r'[ \t]*\n\s*', '\n', re.sub(r'[ \t]+', ' ', s))
    return re.sub(r'\n- *\n', '\n- ', s).strip()

def kind(title, employment=''):
    for k, rx in KINDS:
        if re.search(rx, title, re.I): return k
    return {'intern': '实习', 'part_time': '兼职', 'part-time': '兼职'}.get(employment)

def wanted(title, employment, year):
    years = [int(y) for y in re.findall(r'\b20\d\d\b', title)]
    return bool(kind(title, employment)) and not NOT_FOR_STUDENTS.search(title) and not (years and max(years) < year)

def lang(text):
    w = re.findall(r'[a-zäöüß]+', text.lower())
    return 'de' if sum(x in ('und', 'der', 'die', 'mit', 'für', 'wir') for x in w) > sum(x in ('and', 'the', 'with', 'for', 'we', 'you') for x in w) else 'en'

def job(jid, title, place, url, api, text, employment=''):
    return {'id': jid, 'title': title.strip(), 'place': place, 'near': bool(VIENNA.search(place)), 'url': url, 'api': api,
            'kind': kind(title, employment), 'lang': lang(text), 'areas': [a for a, rx in AREAS if re.search(rx, title, re.I)]}

def greenhouse(slug, year):
    base = f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs'
    out = []
    for j in get(base)['jobs']:
        place = j['location']['name']
        if AUSTRIA.search(place) and wanted(j['title'], '', year):
            d = get(f"{base}/{j['id']}")
            out.append(job(f"{slug}-{j['id']}", j['title'], place, j['absolute_url'], f"{base}/{j['id']}", plain(html.unescape(d['content']))))
    return out

def smartrecruiters(slug, year):
    base = f'https://api.smartrecruiters.com/v1/companies/{slug}/postings'
    posts, total = [], 1
    while len(posts) < total:
        d = get(f'{base}?country=at&limit=100&offset={len(posts)}')
        total = d['totalFound']
        # 名字不存在时接口也返回空列表，所以空的一律当作读取失败
        if not d['content']: raise ValueError('empty list')
        posts += d['content']
    out = []
    for p in posts:
        emp = p.get('typeOfEmployment', {}).get('id', '')
        if not wanted(p['name'], emp, year): continue
        d = get(f"{base}/{p['id']}")
        s = d['jobAd']['sections']
        text = '\n\n'.join(filter(None, (plain(f"{s[k].get('title') or ''}\n{s[k].get('text') or ''}") for k in ('companyDescription', 'jobDescription', 'qualifications', 'additionalInformation') if k in s)))
        out.append(job(f"{slug}-{p['id']}", p['name'], p['location'].get('city', ''), d.get('postingUrl') or f"https://jobs.smartrecruiters.com/{slug}/{p['id']}", f"{base}/{p['id']}", text, emp))
    return out

def company(c):
    system, slug, name = c
    now = datetime.now(timezone.utc)
    try:
        jobs = {'gh': greenhouse, 'sr': smartrecruiters}[system](slug, now.year)
        for j in jobs: assert j['url'].startswith('https://'), j['id']
        return {'company': name, 'checked': now.isoformat(timespec='seconds'), 'jobs': jobs}
    except Exception as e:
        print(f'{name}: {type(e).__name__}: {e}'[:160])

def merge(old, new):
    before = {c['company']: c for c in old}
    return [n or before[c[2]] for c, n in zip(COMPANIES, new) if n or c[2] in before]

def selftest():
    assert wanted('Praktikum Audit (m/w/d)', '', 2027) and wanted('Assistenz', 'part_time', 2027)
    assert not wanted('Ferialpraktikum HTL Wien', '', 2027) and not wanted('Praktikum ab Februar 2026', '', 2027)
    assert wanted('Intern - Summer 2027', '', 2027) and not wanted('International Sales Manager', '', 2027)
    assert not wanted('Internal Auditor', '', 2027)
    assert plain('<p>A &amp; B</p><ul><li>x</li><li>y</li></ul>') == 'A & B\n- x\n- y'
    old = [{'company': 'Bitpanda', 'checked': 'gestern'}]
    assert merge(old, [None] * len(COMPANIES)) == old
    assert merge(old, [{'company': 'Bitpanda', 'checked': 'heute'}] + [None] * (len(COMPANIES) - 1))[0]['checked'] == 'heute'

if __name__ == '__main__':
    selftest()
    old = json.load(open('jobs.json')) if os.path.exists('jobs.json') else []
    with ThreadPoolExecutor(8) as ex: new = list(ex.map(company, COMPANIES))
    ok = [c for c in new if c]
    if not ok: sys.exit('no company could be read, jobs.json unchanged')
    with open('jobs.json', 'w') as f: json.dump(merge(old, new), f, ensure_ascii=False, indent=1)
    jobs = [j for c in ok for j in c['jobs']]
    print(f'{len(ok)}/{len(new)} companies, {len(jobs)} jobs, {sum(j["near"] for j in jobs)} near Vienna')
