# 读取公司的公开招聘接口，写成 jobs.json。读取失败的公司保留上一次的数据。
# 职位全文不保存也不公开：网页在学生点开时，直接从公司的接口（api 字段）读取。
import html, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

COMPANIES = [  # 系统, 接口里的名字, 显示名
    ('gh', 'bitpanda', 'Bitpanda'), ('gh', 'bitmovin', 'Bitmovin'), ('gh', 'planradar', 'PlanRadar'),
    ('gh', 'gostudent', 'GoStudent'), ('gh', 'kununu', 'kununu'), ('gh', 'fiskaly', 'fiskaly'),
    ('gh', 'wolt', 'Wolt'), ('gh', 'sumup', 'SumUp'), ('gh', 'datadog', 'Datadog'),
    # 主要为了全球远程职位
    ('gh', 'roblox', 'Roblox'), ('gh', 'dropbox', 'Dropbox'), ('gh', 'labelbox', 'Labelbox'), ('gh', 'instacart', 'Instacart'),
    ('gh', 'pinterest', 'Pinterest'), ('gh', 'gitlab', 'GitLab'), ('gh', 'canonical', 'Canonical'), ('gh', 'grafanalabs', 'Grafana Labs'),
    ('gh', 'remotecom', 'Remote'), ('gh', 'mozilla', 'Mozilla'),
    ('sr', 'BoschGroup', 'Bosch'), ('sr', 'RedBull', 'Red Bull'), ('sr', 'Continental', 'Continental'),
    ('sr', 'SIXT', 'SIXT'), ('sr', 'Sportradar', 'Sportradar'), ('sr', 'Eurofins', 'Eurofins'),
    ('sr', 'DeliveryHero', 'Delivery Hero'), ('sr', 'AccorHotel', 'Accor'), ('sr', 'NielsenIQ', 'NielsenIQ'),
    ('sr', 'HMGroup', 'H&M'), ('sr', 'AbbVie', 'AbbVie'),
    # 门店、酒店、保安等普通兼职
    ('sr', 'JYSK', 'JYSK'), ('sr', 'MotelOne', 'Motel One'), ('sr', 'Securitas', 'Securitas'), ('ld', 'karriere.lidl.at', 'Lidl'),
    # 远程工作网站，官方接口：https://himalayas.app/terms#api（标明来源，申请只能用它给的链接）
    ('hi', 'himalayas.app', 'Himalayas'),
]
AUSTRIA = re.compile(r'\b(vienna|wien|austria|österreich|graz|linz|salzburg|innsbruck|klagenfurt)\b', re.I)
VIENNA = re.compile(r'\b(wien|vienna|wiener neudorf|schwechat|vösendorf|klosterneuburg|mödling|brunn am gebirge)\b', re.I)
# shortcut: 只看 Greenhouse 的地点和标题；SmartRecruiters 的 remote 标记不可靠（门店工作也会标），等它可靠了再接
REMOTE = re.compile(r'\bremote\b|home.?based', re.I)
def no_country(title, place):  # 公司没有限定国家或地区
    rest = re.sub(r'remote|home.?based|worldwide|anywhere|global|[^a-z]', '', place, flags=re.I)
    return not rest and not re.search(r'\b(LATAM|USA?|UK|EMEA|APAC|Canada|India)\b', title)

PLZ = json.load(open('plz.json'))
CITIES = {'wien|vienna': '1010', 'graz': '8010', 'linz': '4020', 'salzburg': '5020', 'innsbruck': '6020', 'klagenfurt': '9020'}
def points(place, loc):  # 坐标：公司给的优先，其次邮编，最后城市中心
    if loc.get('latitude'): return [[round(float(loc['latitude']), 3), round(float(loc['longitude']), 3)]]
    if loc.get('postalCode') in PLZ: return [PLZ[loc['postalCode']]]
    return [PLZ[z] for rx, z in CITIES.items() if re.search(rf'\b({rx})\b', place, re.I)]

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

def get(url, raw=False):
    req = urllib.request.Request(url, headers={'User-Agent': 'student-job-feed'})
    for wait in (2, 6, None):  # 偶尔会断线或被限速，重试两次
        try:
            with urllib.request.urlopen(req, timeout=20) as r: return r.read().decode('utf-8', 'replace') if raw else json.load(r)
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
    years = [int(y) for y in re.findall(r'\b202[4-9]\b|\b20[3-9]\d\b', title)]  # 更小的数字是邮编，例如 2000 Stockerau
    return bool(kind(title, employment)) and not NOT_FOR_STUDENTS.search(title) and not (years and max(years) < year)

def lang(text):
    w = re.findall(r'[a-zäöüß]+', text.lower())
    return 'de' if sum(x in ('und', 'der', 'die', 'mit', 'für', 'wir') for x in w) > sum(x in ('and', 'the', 'with', 'for', 'we', 'you') for x in w) else 'en'

def pay_quote(text):
    # 找到公司写薪资的那句话
    for line in text.split('\n'):
        for m in re.finditer(r'(?:€|EUR)\s?\d[\d.,]*|\d[\d.,]*\s?(?:€|EUR)', line):
            around = line[max(0, m.start() - 110):m.end() + 60]
            if re.search(r'gehalt|salary|entgelt|beträgt', around, re.I) and re.search(r'brutto|gross', around, re.I) and not re.search(r'prämie|bonus von|voucher|gutschein', line[max(0, m.start() - 40):m.start()], re.I):
                a = max([x.end() for x in re.finditer(r'[.!?] (?=[A-ZÄÖÜ])', line[:m.start()])] or [0])
                e = re.search(r'(?<!Std)(?<!zzgl)[.!?)](?= [A-ZÄÖÜ]|$)', line[m.end():])
                return line[a:m.end() + (e.end() if e else 999)].strip('- ')
    return ''

NUM = r'\d[\d.,]*'
USD = re.compile(r'\$\s?\d[\d,.]*(?:\s?[-–—]\s?\$\s?\d[\d,.]*)?(?: USD\b| monthly\b| per (?:hour|month|year)\b)+')
def pay(text):
    # 金额、按月/年/小时、按多少工时算；公司没写的就留空，不猜
    q = pay_quote(text)
    found = []
    for m in re.finditer(rf'(?:€|EUR)\s?({NUM})|({NUM})\s?(?:€|EUR)', q):
        near = q[max(0, m.start() - 22):m.start()] + '|' + q[m.end():m.end() + 24]
        per = next((k for k, rx in (('month', r'monat|month'), ('hour', r'pro stunde|per hour'), ('year', r'jahr|year|annual')) if re.search(rx, near, re.I)), '')
        found.append((re.sub(r'(,00|[.,])$', '', m[1] or m[2]), per))
    if not found:
        usd = list(dict.fromkeys(USD.findall(text)))
        return {'text': usd[0] + (' …' if len(usd) > 1 else '')} if usd else None
    amount, per = next((f for f in found if f[1] == 'month'), found[0]) if found[0][1] == 'year' else found[0]
    h = re.search(r'(\d+(?:[.,]\d)?)\s?(?:h\b|Std|Stunden)', q)
    return {'amount': amount, 'per': per, 'base': h[1] if h else 'full' if re.search(r'vollzeit|full.?time', q, re.I) else ''}

MONTH = 'Jänner|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|January|February|March|May|June|July|October|December'
DATE = rf'(?:(?:[Mm]id |Mitte |Anfang |Ende )?(?:\d{{1,2}}(?:st|nd|rd|th|\.) )?(?:{MONTH}|{MONTH.upper()})\b(?: \d{{1,2}}(?:st|nd|rd|th)?\b)?(?:,? 20\d\d)?)'
def start(title, text):
    t = title + '\n' + text
    for rx in (rf'\b(?:[Ss]tart|START|Beginn|Eintritt)\w*(?: TIME| time| date)?(?: in| on| ab|:)+ (?:ab )?(?:\w+day )?({DATE})',
               rf'\b(?:[Aa]b|AB|[Aa]s of)(?: dem)? ({DATE}|sofort)\b', rf'\b({DATE}) (?:for|für) ', rf'months in ({DATE})'):
        m = re.search(rx, t)
        if m: return m[1].title() if m[1].isupper() else m[1]
    return ''

def deadline(text):  # 申请截止日期，只认德语写法 日.月.年
    m = re.search(r'Bewerbungs(?:schluss|frist|ende)\b[^\n\d]{0,20}(\d{1,2})\.(\d{1,2})\.(20\d\d)', text, re.I)
    return f'{m[3]}-{int(m[2]):02}-{int(m[1]):02}' if m else ''

WORDS = {'three': '3', 'drei': '3', 'six': '6', 'sechs': '6', 'eight': '8', 'twelve': '12', 'zwölf': '12'}
def duration(text):  # 几个月
    for m in re.finditer(rf'(?:(mindestens|at least|min\.) )?(?<![\d.,$€])\b(\d+|{"|".join(WORDS)})(?:\s?[-–]\s?(\d+))?[ -](?:Monat|months?\b)', text, re.I):
        around = text[max(0, m.start() - 30):m.start()] + '|' + text[m.end():m.end() + 45]
        if re.search(r"nach |with us|previous|experience|erfahrung|probezeit|letzten|last ", around, re.I): continue
        n = WORDS.get(m[2].lower(), m[2])
        return ('≥ ' if m[1] else '') + n + ('–' + m[3] if m[3] else '')
    return ''

def hours(title, text):  # 每周几小时；薪资计算用的全职工时不算
    n = r'(\d{1,2}(?:[.,]\d)?)(?:\s?[-–]\s?(\d{1,2}(?:[.,]\d)?))?\s?'
    tries = [(title, n + r'(?:Wochenstunden|Std|Stunden|h\b)'), (text, n + r'(?:h/Woche|(?:Stunden|Std\.?|hours)(?: pro| die| in der| per| a)? (?:Woche|week))'),
             (text, r'pro Woche[^.\n]{0,25}? ' + n + r'Stunden'), (text, r'\(' + n + r'Std\.?\)')]
    for src, rx in tries:
        for m in re.finditer(rx, src, re.I):
            if src is text and not rx.startswith(r'\(') and re.search(r'brutto|gross|gehalt|basis|salary', src[max(0, m.start() - 45):m.start()], re.I): continue
            return m[1] + ('–' + m[2] if m[2] else '')
    return ''

def slots(title, text, hrs):  # sat 周六，ger 低于社保门槛的小时工，h20 每周 20 小时以内
    ger = bool(re.search(r'geringfügig', title + ' ' + text, re.I))
    low = float(re.match(r'[\d,.]+', hrs)[0].replace(',', '.')) if hrs else 99
    return [k for k, on in (('sat', re.search(r'samstag|saturday', title, re.I)), ('ger', ger), ('h20', ger or low <= 20)) if on]

def needs(text):  # 语言要求，引用公司原文
    for line in re.split(r'\n|(?<=[.!?]) ', text):
        if re.search(r'\b(Deutsch(?!land)|German(?!y)|Englisch|English)', line) and re.search(r'kenntnis|fluen|fließend|skills|command|sicher|proficien|professional|written|language', line, re.I):
            q = re.sub(r'^[- ]*(?:(?:Sprachen|Languages): ?)?(?:Du (?:verfügst über|hast|bringst) )?', '', line).strip(' .')
            q = q[:1].upper() + q[1:]
            return q if len(q) <= 95 else q[:95].rsplit(' ', 1)[0] + ' …'
    return ''

# 卡片上的关键词：只取原文里真的出现的词，照原样显示。没认出来不代表公司没写
KEYWORDS = {
    'tasks': r'Kass[ae]\b|Kassier\w*|Kundenservice|Kundenberatung|Verkaufsberatung|Kundenkontakt|Kundenbetreuung|customer (?:support|service|success)|Warenpräsentation|Warenverräumung|Regal\w*|Lager\w*|Inventur\w*|Reinigung\w*|Backwaren|Frühstück\w*|Rezeption|Front Office|Kontrollgänge|Zutrittskontroll\w*|Recherche\w*|(?:market |user )?research|Datenanalyse\w*|data analys[ie]s|Reporting\w*|Präsentation(?:en|sunterlagen)|presentations|Buchhaltung|accounting|Rechnungs\w+|Budget\w*|Social[- ]Media|content creation|Newsletter|SEO|Kampagnen|campaigns|Marktanalyse\w*|Eventmanagement|Event(?:organisation|planung)|Softwareentwicklung|software development|(?:test )?automation|Testing|Dokumentation|documentation|Projektmanagement|project management|Recruiting|Vertrieb|lead generation|Übersetzung\w*|Nachhilfe|tutoring|Prototyp\w*|dashboards?|Prozessoptimierung',
    'skills': r'Excel|PowerPoint|(?:MS|Microsoft)[- ]?(?:Office|365)|Power BI|Tableau|SQL|Python|Java(?:Script)?|TypeScript|React|C\+\+|C#|Kotlin|Swift|Docker|Kubernetes|Git|Linux|AWS|Jira|Confluence|SAP|Salesforce|HubSpot|CRM|Figma|Canva|Photoshop|InDesign|Adobe \w+|AutoCAD|CAD|MATLAB|HTML|CSS|Google (?:Analytics|Ads|Sheets|Workspace)|Machine Learning|LLMs?|Führerschein(?: B)?',
    'offer': r'Home[- ]?Office|hybrid(?:es)? (?:Arbeiten|work)|Gleitzeit|flexible Arbeitszeit\w*|flexible (?:working )?hours|Weiterbildung\w*|(?:training|learning) budget|Mentoring|Mentorship|\w*[Rr]abatte?|discounts?|Team-?[Ee]vents|team events|Bonus\w*|Mensa|Kantine|canteen|Verpflegung|Essens\w+|free lunch|Klimaticket|Jobticket|Öffi\w*|Jobrad|Obst|snacks|Parkplatz|Unfallversicherung|Gesundheits(?:angebote|programm\w*)|Urlaubsgeld|Weihnachtsgeld',
}
TASKS_HEAD = re.compile(r"aufgaben|was du machst|you.ll|the role|your impact|responsibilit|mission|erwartet|you will|about the job|role (?:overview|description)", re.I)
OTHER_HEAD = re.compile(r"bieten|angebot|we offer|in it for you|benefits|salary|qualifi|profil|mitbring|bringst du|voraussetz|who you are|about you|you have|you bring|looking for|requirement|skills$|anforderung|nice to have|bewerb|apply|interesse|über uns|who we are|^about ", re.I)
def keywords(title, text):
    tasks, on = [title], False
    for l in text.split('\n'):
        h = l.strip()
        if h and len(h) < 65 and h[0] not in '-+•' and h[-1] not in '.,':
            on = not OTHER_HEAD.search(h) and (on or bool(TASKS_HEAD.search(h)))
        if on: tasks.append(l)
    out = {}
    for k, rx in KEYWORDS.items():
        src, found = '\n'.join(tasks) if k == 'tasks' else text, {}
        for m in re.finditer(rf'(?<![\w-])(?:{rx})(?![\w+#])', src, re.I if k != 'skills' else 0):
            if not re.search(r'\b(kein\w*|no|ohne|without)\s*$', src[max(0, m.start() - 12):m.start()], re.I): found.setdefault(m[0].lower(), m[0])
        # Rabatte 和 Mitarbeiterrabatt 只留长的；软件名不合并，Java 不是 JavaScript
        out[k] = [w for l, w in found.items() if k == 'skills' or not any(len(x) > len(l) and l[:-1] in x for x in found)][:5]
    return out

def job(jid, title, place, url, api, posted, text, employment='', loc={}):
    street = loc.get('address') or ''
    return {'geo': points(place, loc), 'addr': f"{street}, {loc.get('postalCode') or ''} {place}".replace('  ', ' ') if street else '', 'id': jid, 'title': title.strip(), 'place': place, 'near': bool(VIENNA.search(place)), 'remote': not loc and not AUSTRIA.search(place), 'open': no_country(title, place), 'url': url, 'api': api, 'posted': (posted or '')[:10], 'pay': pay(text), 'start': start(title, text), 'end': deadline(text), 'dur': duration(text), 'hrs': hours(title, text), 'needs': needs(text), 'time': slots(title, text, hours(title, text)),
            'kind': kind(title, employment), 'lang': lang(text), **keywords(title, text), 'areas': [a for a, rx in AREAS if re.search(rx, title, re.I)]}

def greenhouse(slug, year):
    base = f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs'
    out = []
    for j in get(base)['jobs']:
        place = j['location']['name']
        if (AUSTRIA.search(place) or REMOTE.search(f"{place} {j['title']}")) and wanted(j['title'], '', year):
            d = get(f"{base}/{j['id']}")
            out.append(job(f"{slug}-{j['id']}", j['title'], place, j['absolute_url'], f"{base}/{j['id']}", j.get('first_published'), plain(html.unescape(d['content']))))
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
        out.append(job(f"{slug}-{p['id']}", p['name'], p['location'].get('city', ''), d.get('postingUrl') or f"https://jobs.smartrecruiters.com/{slug}/{p['id']}", f"{base}/{p['id']}", p.get('releasedDate'), text, emp, p['location']))
    return out

def low_hours(url):  # 网址里写着工时，例如 7-4-std（7,4 小时）或 15-30-std（15 到 30 小时）
    m = re.search(r'-(\d+)(?:-\d+)*-std', url)
    return bool(m) and int(m[1]) <= 20 and not re.search(r'fuehrung|lehrling|leitung|trainee', url)

def lidl(host, year):
    # 公司公开的职位目录加每页的标准数据（schema.org JobPosting）；robots.txt 允许
    urls = [html.unescape(u) for u in re.findall(r'<loc>([^<]+)', get(f'https://{host}/sitemap-jobs.xml', raw=True))]
    if not urls: raise ValueError('empty list')
    out = []
    for u in filter(low_hours, urls):
        try: page = get(u, raw=True)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410): continue  # 目录里还有，但职位刚下架
            raise
        found = [d for d in (json.loads(m, strict=False) for m in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', page, re.S)) if d.get('@type') == 'JobPosting']
        if not found: continue
        d = found[0]
        loc = d['jobLocation'][0] if isinstance(d['jobLocation'], list) else d['jobLocation']
        a = loc['address']
        out.append(job(f"lidl-{u.rsplit('-', 1)[1]}", html.unescape(d['title']), a.get('addressLocality') or '', u, '', d.get('datePosted'), plain(html.unescape(d['description'])), 'part-time',
                       {'address': a.get('streetAddress'), 'postalCode': a.get('postalCode'), **{k: v for k, v in (loc.get('geo') or {}).items() if k in ('latitude', 'longitude')}}))
    if not out: raise ValueError('no readable jobs')
    return out

RISKY = re.compile(r'\b(crypto|forex|trad(er|ers|ing)|commission|dropship\w*|unpaid)\b', re.I)
def remote_job(j, now):  # 远程网站上的一个职位；不适合学生、过期或看起来像炒币拉人的返回 None
    places, kinds = j.get('locationRestrictions') or [], {'Intern': 'intern', 'Part Time': 'part_time'}
    title = j['title'].strip()
    if j['employmentType'] not in kinds or places and 'Austria' not in places or j['expiryDate'] < now: return
    if RISKY.search(f"{title} {j['companyName']}") or NOT_FOR_STUDENTS.search(title) or not j['applicationLink'].startswith('https://himalayas.app/'): return
    text = plain(j['description'])
    if re.search(r'\bunpaid\b.{0,20}\bintern|\binternship\W{0,3}unpaid\b|\bno stipend\b', text, re.I): return
    out = job('himalayas-' + j['guid'].split('/companies/')[1].replace('/jobs/', '-'), title, 'Remote', j['applicationLink'], '', datetime.fromtimestamp(j['pubDate'], timezone.utc).isoformat(), text, kinds[j['employmentType']])
    lo, hi = j.get('minSalary'), j.get('maxSalary')
    if lo and j.get('currency') and not (j['salaryPeriod'] == 'annual' and lo < 5000):  # 用网站给的薪资；“一年 14 欧”是它标错了周期，不显示
        out['pay'] = {'text': f"{j['currency']} {lo:g}{f'–{hi:g}' if hi and hi != lo else ''} / {j['salaryPeriod']}"}
    return {**out, 'company': j['companyName'], 'text': text, 'at': bool(places), 'open': not places, 'via': 'Himalayas'}

def himalayas(host, year):
    now, found = time.time(), {}
    for q in ('employment_type=Intern', 'employment_type=Part+Time&seniority=Entry-level'):
        for page in range(1, 6):
            d = get(f'https://{host}/jobs/api/search?country=AT&ai_training=hide&sort=recent&page={page}&{q}')
            for j in d['jobs']:
                o = remote_job(j, now)
                # 有的公司同一份工作发几十遍，每家最多留 3 个
                same = [x['title'] for x in found.values() if o and x['company'] == o['company']]
                if o and len(same) < 3 and o['title'] not in same: found[o['id']] = o
            if len(d['jobs']) < 20: break
            time.sleep(1)
    if not found: raise ValueError('empty list')
    return list(found.values())

def company(c):
    system, slug, name = c
    now = datetime.now(timezone.utc)
    try:
        jobs = {'gh': greenhouse, 'sr': smartrecruiters, 'ld': lidl, 'hi': himalayas}[system](slug, now.year)
        for j in jobs: assert j['url'].startswith('https://'), j['id']
        return {'company': name, 'checked': now.isoformat(timespec='seconds'), 'jobs': jobs}
    except Exception as e:
        print(f'{name}: {type(e).__name__}: {e}'[:160])

def merge(old, new):
    before = {c['company']: c for c in old}
    return [n or before[c[2]] for c, n in zip(COMPANIES, new) if n or c[2] in before]

def selftest():
    w = keywords('Praktikum Recruiting', 'Über uns\nReporting für alle\nDeine Aufgaben\n- Recherche und Dokumentation\nDein Profil\n- Excel, kein Python, Excellent, JavaScript\nWir bieten\n- Weiterbildungsmöglichkeiten, Weiterbildung, kein Homeoffice')
    assert w == {'tasks': ['Recruiting', 'Recherche', 'Dokumentation'], 'skills': ['Excel', 'JavaScript'], 'offer': ['Weiterbildungsmöglichkeiten']}, w
    h = {'title': 'Werkstudent Sales', 'employmentType': 'Intern', 'companyName': 'X', 'applicationLink': 'https://himalayas.app/companies/x/jobs/a?utm_source=api', 'guid': 'https://himalayas.app/companies/x/jobs/a', 'description': '<p>Wir suchen dich und mehr</p>', 'pubDate': 1, 'expiryDate': 9, 'minSalary': 19, 'maxSalary': 19, 'salaryPeriod': 'hourly', 'currency': 'EUR', 'locationRestrictions': ['Austria', 'Germany']}
    r = remote_job(h, 5)
    assert (r['id'], r['remote'], r['at'], r['open'], r['kind'], r['pay']) == ('himalayas-x-a', True, True, False, '学生工', {'text': 'EUR 19 / hourly'}), r
    assert remote_job({**h, 'locationRestrictions': []}, 5)['open']
    assert not remote_job({**h, 'salaryPeriod': 'annual'}, 5)['pay']
    for bad in ({'locationRestrictions': ['Germany']}, {'expiryDate': 4}, {'title': 'Part-Time Traders'}, {'title': 'Unpaid Intern'}, {'description': 'This is an unpaid internship.'}, {'employmentType': 'Full Time'}, {'applicationLink': 'javascript:x'}): assert not remote_job({**h, **bad}, 5), bad
    global get
    real, page = get, '<script type="application/ld+json">{"@type":"JobPosting","title":"Verkauf","description":"x","jobLocation":{"address":{"addressLocality":"Wien"}}}</script>'
    def get(u, raw=False):
        if 'sitemap' in u: return '<loc>https://x.at/a-20-std-1</loc><loc>https://x.at/b-20-std-2</loc>'
        if u.endswith('1'): raise urllib.error.HTTPError(u, 404, '', {}, None)
        return page
    low, globals()['low_hours'] = low_hours, bool
    try: assert [j['id'] for j in lidl('x.at', 2027)] == ['lidl-2']
    finally: get = real; globals()['low_hours'] = low
    assert deadline('x\nBewerbungsschluss: 29.1.2027\n') == '2027-01-29' and deadline('meets various deadlines') == ''
    assert wanted('Praktikum Audit (m/w/d)', '', 2027) and wanted('Assistenz', 'part_time', 2027)
    assert not wanted('Ferialpraktikum HTL Wien', '', 2027) and not wanted('Praktikum ab Februar 2026', '', 2027)
    assert wanted('Intern - Summer 2027', '', 2027) and not wanted('International Sales Manager', '', 2027)
    assert not wanted('Internal Auditor', '', 2027)
    assert plain('<p>A &amp; B</p><ul><li>x</li><li>y</li></ul>') == 'A & B\n- x\n- y'
    assert pay_quote('Deine Prämie von EUR 1.500,- brutto als Gehalt') == ''
    assert pay_quote('Wir sind toll. Das Gehalt liegt bei € 1.204,- pro Monat brutto (20 Std.). Mehr dazu.') == 'Das Gehalt liegt bei € 1.204,- pro Monat brutto (20 Std.).'
    assert pay_quote('Ein Grundgehalt von EUR 1.075,- brutto (Basis 20h, zzgl. Zuschläge). Mehr.').endswith('Zuschläge).')
    assert pay('Das Jahresbruttogehalt liegt bei € 16.856 pro Jahr / € 1.204,- pro Monat (20 Std.).') == {'amount': '1.204', 'per': 'month', 'base': '20'}
    assert pay('Das Mindestgehalt liegt bei monatlich € 2.221,00 brutto.') == {'amount': '2.221', 'per': 'month', 'base': ''} and pay('Obst') is None
    assert pay('Grundgehalt von EUR 1.075,- brutto (Basis 20h/Woche) und einen monatlich auf EUR 140,- brutto festgelegten Bonus.')['amount'] == '1.075'
    assert start('', 'starting on February 1, 2027') == 'February 1, 2027'
    assert start('Praktikum ab Februar 2027', '') == 'Februar 2027' and start('', 'You may start whenever') == '' and start('', 'STARTING TIME: June 28th') == 'June 28th'
    assert duration('at least six months, starting') == '≥ 6' and duration('nach 6 Monaten im Team') == '' and duration('a 3–6 month full-time') == '3–6'
    assert hours('Sales (20-25 Wochenstunden)', '') == '20–25' and hours('', '2.000 € brutto pro Monat für 38,5h/Woche') == '' and hours('', 'ab 20h/Woche') == '20'
    assert needs('Wir sind in Deutschland.\n- Sprachen: gute Deutsch- und Englischkenntnisse') == 'Gute Deutsch- und Englischkenntnisse'
    assert points('Vienna; Klagenfurt; Berlin', {}) == [PLZ['1010'], PLZ['9020']] and points('Hallein', {'postalCode': '5400'}) == [PLZ['5400']] and points('Austria', {}) == []
    assert duration('between $7,000 - $9,500 monthly') == '' and duration('Dauer: 6 Monate') == '6'
    assert pay('$40—$45 USD\n$38—$42 USD') == {'text': '$40—$45 USD …'} and pay('is $7,000 - $9,500 monthly.') == {'text': '$7,000 - $9,500 monthly'}
    assert no_country('Intern', 'Remote') and no_country('Intern', 'Home based - Worldwide') and not no_country('Intern', 'Remote - Ireland') and not no_country('Rep - LATAM', 'Remote')
    assert wanted('VERKÄUFER:IN TEILZEIT (30 Std) – 2000  STOCKERAU', 'part-time', 2027)
    assert slots('SAMSTAGSAUSHILFE (7,5 Std)', '', '7,5') == ['sat', 'h20'] and slots('Security - Geringfügig', '', '') == ['ger', 'h20'] and slots('Verkauf', '', '30') == []
    assert low_hours('x-w-m-d-7-4-std.-woche-wien-1') and low_hours('x-15-30-std.-woche-graz-1') and not low_hours('x-24-30-std.-woche-graz-1') and not low_hours('lehrling-wien-1')
    assert pay('*Brutto-Monatsgehalt von € 1.277,- für 20 Stunden/Woche bzw. von € 1.526,- für 24 Stunden/Woche; auf Vollzeitbasis entspricht dies einem Jahresbruttogehalt von € 34.300,-; mit der Bereitschaft zur Überzahlung je nach Berufserfahrung') == {'amount': '1.277', 'per': 'month', 'base': '20'}
    assert hours('Samstagsjob Verkauf 6-7,4 Std./Woche', '') == '6–7,4'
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
    print(f'{len(ok)}/{len(new)} companies, {len(jobs)} jobs, {sum(j["near"] for j in jobs)} near Vienna, {sum(j["remote"] for j in jobs)} remote worldwide')
