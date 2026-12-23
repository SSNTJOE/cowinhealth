import re
import urllib.request

html = urllib.request.urlopen("http://127.0.0.1:8000/").read().decode("utf-8", "replace")
js = urllib.request.urlopen("http://127.0.0.1:8000/static/app.js?v=designer-gates5-mst3").read().decode("utf-8", "replace")
css = urllib.request.urlopen("http://127.0.0.1:8000/static/styles.css?v=designer-gates5-mst3").read().decode("utf-8", "replace")

m = re.search(r'const DESIGNER_EMAIL\s*=\s*"([^"]+)"', js)
assert m, "no DESIGNER_EMAIL"
designer = m.group(1).lower()

def can_show(email: str) -> bool:
    return str(email or "").strip().lower() == designer

print("LIVE tip branch check via served assets")
print("DESIGNER_EMAIL=", designer)
fail = 0

# Exact-email gate: ssnt.joe never allowed
for email, expect in [
    ("ssnt.joe@gmail.com", False),
    ("SSNT.JOE@GMAIL.COM", False),
    ("ssnt.joe@gmail.com ", False),
    ("cowin.parts@gmail.com", True),
    ("cowin.parts@gmail.com ", True),
    ("not.designer@gmail.com", False),
    ("", False),
]:
    got = can_show(email)
    ok = got == expect
    fail += 0 if ok else 1
    print(("OK" if ok else "FAIL"), "canShow(%r)=%s want %s" % (email, got, expect))

ids = [
    "face-detail-fold",
    "tongue-detail-fold",
    "findings-detail-fold",
    "organ-score-detail-fold",
    "backup-detail-fold",
    "mst-deviation-charts-fold",
    "face-grid-wrap",
    "tongue-grid-wrap",
]
style = html.split("<style>", 1)[1].split("</style>", 1)[0]
for i in ids:
    ok = bool(re.search(r'id="%s"[^>]*\bhidden\b' % i, html))
    fail += 0 if ok else 1
    print(("OK" if ok else "FAIL"), "html hidden", i)

# CSS lock block (MST charts fold included with teaching folds)
lock = re.search(
    r"#face-detail-fold,\s*#tongue-detail-fold,\s*#findings-detail-fold,\s*#organ-score-detail-fold,\s*#backup-detail-fold,\s*#mst-deviation-charts-fold,\s*#face-grid-wrap,\s*#tongue-grid-wrap\s*\{\s*display:\s*none\s*!important;",
    css,
)
fail += 0 if lock else 1
print(("OK" if lock else "FAIL"), "css display:none lock for all 8 ids")

inline_lock = re.search(
    r"#backup-detail-fold,\s*#face-grid-wrap,\s*#tongue-grid-wrap\s*\{\s*display:\s*none\s*!important;",
    style,
) or ("#backup-detail-fold" in style and "display: none !important" in style and "#face-grid-wrap" in style)
fail += 0 if inline_lock else 1
print(("OK" if inline_lock else "FAIL"), "inline style lock")

for needle in [
    "body.is-designer-details #backup-detail-fold:not([hidden])",
    "body.is-designer-details #face-grid-wrap:not([hidden])",
    "body.is-designer-details #tongue-grid-wrap:not([hidden])",
    "body.is-designer-details #face-detail-fold:not([hidden])",
]:
    ok = needle in css and needle in style
    fail += 0 if ok else 1
    print(("OK" if ok else "FAIL"), "unlock only with designer class:", needle.split("#", 1)[1][:24])

ok = 'classList.toggle("is-designer-details", allow)' in js
fail += 0 if ok else 1
print(("OK" if ok else "FAIL"), "JS toggles is-designer-details from allow=canShowDetailFold")

for label, pat in [
    ("renderFace requires designer", r"function renderFaceGrid\([\s\S]{0,200}?canShowDetailFold\(\)"),
    ("renderTongue requires designer", r"function renderTongueGrid\([\s\S]{0,200}?canShowDetailFold\(\)"),
    ("loadBackup requires designer", r"function loadBackupStatus\([\s\S]{0,250}?canShowDetailFold\(\)"),
    ("fold list includes backup", r"DESIGNER_DETAIL_FOLD_IDS[\s\S]{0,200}?backup-detail-fold"),
    ("teaching wrap list", r"DESIGNER_TEACHING_WRAP_IDS[\s\S]{0,80}?face-grid-wrap[\s\S]{0,40}?tongue-grid-wrap"),
]:
    ok = bool(re.search(pat, js))
    fail += 0 if ok else 1
    print(("OK" if ok else "FAIL"), label)

# ssnt.joe implication: without is-designer-details class, CSS keeps display:none !important
print("IMPLICATION: logged-in ssnt.joe never gets is-designer-details => expands/grids/Excel stay display:none")
print("RESULT", "PASS" if fail == 0 else "FAIL count=%d" % fail)
raise SystemExit(0 if fail == 0 else 1)
