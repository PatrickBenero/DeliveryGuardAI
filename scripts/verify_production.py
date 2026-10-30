import urllib.request
import urllib.error

endpoints = [
    ('/', 'text/html'),
    ('/api/health', 'application/json'),
    ('/api/analytics/overview', 'application/json'),
    ('/api/analytics/by-category?min_n=100&sort_by=late_rate', 'application/json'),
    ('/api/analytics/by-region?dimension=customer_state&min_n=100', 'application/json'),
    ('/api/analytics/by-shipping?proxy_type=same_state', 'application/json'),
    ('/api/analytics/factors', 'application/json'),
    ('/api/analytics/model-evaluation', 'application/json'),
    ('/api/analytics/recommendations?type=all', 'application/json'),
    ('/static/css/style.css', 'text/css'),
    ('/static/js/app.js', 'javascript'),
    ('/favicon.ico', None)
]

base = 'https://delivery-guard-ai.vercel.app'

print(f"| {'Endpoint':<62} | {'Status':<6} | {'Content-Type':<32} | {'Size':<10} | {'Outcome':<10} |")
print("|" + "-"*64 + "|" + "-"*8 + "|" + "-"*34 + "|" + "-"*12 + "|" + "-"*12 + "|")

for path, expected_ct in endpoints:
    url = base + path
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = resp.status
            ct = resp.headers.get('content-type', '')
            data = resp.read()
            size = f"{len(data)} B"
            outcome = "VERIFIED"
            print(f"| {path:<62} | {status:<6} | {ct[:30]:<32} | {size:<10} | {outcome:<10} |")
    except urllib.error.HTTPError as e:
        print(f"| {path:<62} | {e.code:<6} | {'-':<32} | {'-':<10} | {'FAILED':<10} |")
    except Exception as e:
        print(f"| {path:<62} | {'ERR':<6} | {'-':<32} | {'-':<10} | {'FAILED':<10} |")
