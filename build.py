#!/usr/bin/env python3
"""Build the Vietnamese-English bilingual static blog from translated posts.

- Source: translations/<pid>.json (metadata) + translations/<pid>.en.html / .vi.html (bodies).
- Output: site/index.html (English home), site/vi/index.html (Vietnamese home),
  site/<pid>.html + site/vi/<pid>.html (articles), site/style.css, README.md.
- Articles carry a self-referential canonical (vien.wangshengfeng.dpdns.org),
  hreflang alternates, OpenGraph tags and NewsArticle JSON-LD (SEO pass 2026-11-11).
Idempotent: regenerates everything from translations/ each run.
"""
import base64
import glob
import html as htmlmod
import html.parser
import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "site")
TRANS_DIR = os.path.join(BASE, "translations")
# Binary post images are stored in the repo as base64 text (push tooling is
# UTF-8 only): translations/img/<pid>/<n>.<ext>.b64 -> site/img/<pid>/<n>.<ext>
IMG_SRC_DIR = os.path.join(TRANS_DIR, "img")
PAGES_DIR = os.path.join(BASE, "pages")
PERSONAL_INDEX = os.path.expanduser("~/workspace/personal-site/index.html")
BJ = ZoneInfo("Asia/Shanghai")

SITE_NAME_EN = "Daily News Digest"
SITE_NAME_VI = "Điểm Tin Hằng Ngày"
SITE_DESC_EN = ("Daily digest of global and China finance and current-affairs headlines, "
                "translated into English and Vietnamese.")
SITE_DESC_VI = ("Điểm tin hằng ngày về tài chính và thời sự toàn cầu cùng Trung Quốc, "
                "bằng tiếng Anh và tiếng Việt.")


def fmt_date(pub, lang):
    try:
        dt = datetime.fromisoformat(pub).astimezone(BJ)
        if lang == "vi":
            return f"Ngày {dt.day} tháng {dt.month} năm {dt.year}"
        return dt.strftime("%B %d, %Y")
    except Exception:
        return pub[:10]


def fmt_date_short(pub):
    try:
        dt = datetime.fromisoformat(pub).astimezone(BJ)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return pub[:10]


def sanitize(content):
    s = re.sub(r"<script\b[^>]*>.*?</script\s*>", "", content, flags=re.I | re.S)
    s = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s, flags=re.I)
    s = re.sub(r"href\s*=\s*(\"|')\s*javascript:[^\"']*\1", 'href="#"', s, flags=re.I)
    return s


def shared_css():
    with open(PERSONAL_INDEX, encoding="utf-8") as f:
        page = f.read()
    m = re.search(r"<style>(.*?)</style>", page, flags=re.S)
    base = m.group(1) if m else ""
    extra = """
  .article{padding:clamp(40px,7vw,72px) 0}
  .article .kicker{font-size:13px;letter-spacing:.28em;color:var(--muted);margin-bottom:18px}
  .article h1{font-size:clamp(26px,5vw,38px);line-height:1.35;font-weight:800;letter-spacing:.01em}
  .article .meta{margin-top:14px;font-size:13px;color:var(--muted)}
  .article .meta a{color:var(--muted)}
  .post-body{margin-top:34px;font-size:16px;color:var(--fg);overflow-wrap:break-word}
  .post-body p{margin:1em 0}
  .post-body img{max-width:100%;height:auto;border-radius:10px;margin:1.2em 0}
  .post-body a{color:var(--fg);text-underline-offset:4px}
  .post-body blockquote{border-left:3px solid var(--hair);margin:1.2em 0;padding:.4em 0 .4em 1em;color:var(--muted)}
  .post-body table{border-collapse:collapse;width:100%;margin:1.2em 0;font-size:14px}
  .post-body th,.post-body td{border:1px solid var(--hair);padding:8px 10px;text-align:left}
  .post-body h2,.post-body h3{margin:1.4em 0 .6em;line-height:1.4}
  .back{margin-top:44px;font-size:14px}
  .back a{color:var(--muted);text-decoration:none}
  .back a:hover{color:var(--fg)}
  .hero{padding:clamp(48px,8vw,84px) 0 8px}
  .hero h1{font-size:clamp(30px,6vw,44px);font-weight:800;letter-spacing:.02em}
  .hero p{margin-top:12px;color:var(--muted);font-size:15px;max-width:38em;line-height:1.8}
  .lang-sw{display:flex;gap:10px;align-items:center;font-size:14px}
  .lang-sw a{color:var(--muted);text-decoration:none}
  .lang-sw a.active{color:var(--fg);font-weight:700}
"""
    return base + extra


def nav_html(lang, prefix):
    if lang == "en":
        brand, home = SITE_NAME_EN, "Home"
        sw = (f'<span class="lang-sw"><a class="active" href="{prefix}index.html">EN</a>'
              f'<a href="{prefix}vi/index.html">VI</a></span>')
        home_href = f"{prefix}index.html"
    else:
        brand, home = SITE_NAME_VI, "Trang chủ"
        sw = (f'<span class="lang-sw"><a href="{prefix}index.html">EN</a>'
              f'<a class="active" href="{prefix}vi/index.html">VI</a></span>')
        home_href = f"{prefix}vi/index.html"
    return f"""<nav>
  <div class="wrap">
    <a class="brand" href="{home_href}">{brand}</a>
    <div class="links">
      <a href="{home_href}">{home}</a>
      {sw}
      <button id="themeBtn" aria-label="toggle theme" title="toggle theme">◐</button>
    </div>
  </div>
</nav>"""


def footer_html(lang, prefix):
    if lang == "en":
        links = (f'<a href="{prefix}about.html">About</a> · '
                 f'<a href="{prefix}privacy.html">Privacy Policy</a> · '
                 f'<a href="{prefix}contact.html">Contact</a>')
    else:
        links = (f'<a href="{prefix}vi/about.html">Giới thiệu</a> · '
                 f'<a href="{prefix}vi/privacy.html">Chính sách bảo mật</a> · '
                 f'<a href="{prefix}vi/contact.html">Liên hệ</a>')
    return f"""<footer>
  <div class="wrap">
    <span>© 2026 Shengfeng Wang · Daily News Digest</span>
    <span>{links}</span>
    <span>Translated from <a href="https://blog.ltshijie.dpdns.org" target="_blank" rel="noopener">每日要闻综述</a></span>
  </div>
</footer>"""

THEME_JS = """<script>
(function(){
  var root=document.documentElement, btn=document.getElementById('themeBtn');
  try{
    var saved=localStorage.getItem('theme');
    if(saved==='light'||saved==='dark') root.setAttribute('data-theme',saved);
  }catch(e){}
  function syncIcon(){
    var t=root.getAttribute('data-theme');
    var dark = t==='dark' || (t==='auto' && matchMedia('(prefers-color-scheme: dark)').matches);
    btn.textContent = dark ? '◑' : '◐';
  }
  btn.addEventListener('click',function(){
    var t=root.getAttribute('data-theme');
    var dark = t==='dark' || (t==='auto' && matchMedia('(prefers-color-scheme: dark)').matches);
    var next = dark ? 'light' : 'dark';
    root.setAttribute('data-theme',next);
    try{localStorage.setItem('theme',next);}catch(e){}
    syncIcon();
  });
  syncIcon();
})();
</script>"""


GSC_META = '<meta name="google-site-verification" content="6CYDOi02qpe34esfZv_u8o-ZGSgHrve36DCVfzcuHqQ" />'


def hreflang_links(pairs, default_loc):
    tags = [f'<link rel="alternate" hreflang="{hl}" href="{htmlmod.escape(href, quote=True)}">'
            for hl, href in pairs]
    tags.append(f'<link rel="alternate" hreflang="x-default" href="{htmlmod.escape(default_loc, quote=True)}">')
    return "\n".join(tags)


def og_tags(title, desc, url, site_name, og_type="website", published=None):
    tags = [
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:title" content="{htmlmod.escape(title, quote=True)}">',
        f'<meta property="og:description" content="{htmlmod.escape(desc, quote=True)}">',
        f'<meta property="og:url" content="{htmlmod.escape(url, quote=True)}">',
        f'<meta property="og:site_name" content="{htmlmod.escape(site_name, quote=True)}">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{htmlmod.escape(title, quote=True)}">',
        f'<meta name="twitter:description" content="{htmlmod.escape(desc, quote=True)}">',
    ]
    if published:
        tags.append(f'<meta property="article:published_time" content="{htmlmod.escape(published, quote=True)}">')
    return "\n".join(tags)


FAVICON = '<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>📰</text></svg>">'


def page_shell(lang, title, desc, body_html, canonical="", prefix="", html_lang="en", head_extra=""):
    canon = (f'<link rel="canonical" href="{htmlmod.escape(canonical, quote=True)}">'
             if canonical else "")
    return f"""<!DOCTYPE html>
<html lang="{html_lang}" data-theme="auto">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{htmlmod.escape(title)}</title>
<meta name="description" content="{htmlmod.escape(desc)}">
{GSC_META}
{canon}
{head_extra}
{FAVICON}
<link rel="stylesheet" href="{prefix}style.css">
</head>
<body>
{nav_html(lang, prefix)}
<main class="wrap">
{body_html}
</main>
{footer_html(lang, prefix)}
{THEME_JS}
</body>
</html>
"""


def load_posts():
    posts = []
    for jf in glob.glob(os.path.join(TRANS_DIR, "*.json")):
        with open(jf, encoding="utf-8") as f:
            meta = json.load(f)
        pid = meta["pid"]
        bodies = {}
        for lang in ("en", "vi"):
            bf = os.path.join(TRANS_DIR, f"{pid}.{lang}.html")
            if os.path.exists(bf):
                with open(bf, encoding="utf-8") as f:
                    bodies[lang] = f.read()
        meta["bodies"] = bodies
        posts.append(meta)
    posts.sort(key=lambda p: p["published"], reverse=True)
    return posts


def write_article(post, lang, out_path, prefix, html_lang):
    title = post[f"title_{lang}"]
    kicker = "FINANCE HEADLINES｜GLOBAL ECONOMY" if lang == "en" else "TIN TÀI CHÍNH｜KINH TẾ TOÀN CẦU"
    back = "← Back to home" if lang == "en" else "← Về trang chủ"
    read_orig = ("Read the original (Chinese)" if lang == "en"
                 else "Đọc bản gốc (tiếng Trung)")
    body_html = sanitize(post['bodies'][lang])
    if lang == "vi":
        # Article lives under /vi/, but images live under site/img/:
        # without the ../ prefix every VI image resolved to /vi/img/ (404).
        body_html = body_html.replace('src="img/', 'src="../img/')
    body = f"""<article class="article">
  <div class="kicker">{kicker}</div>
  <h1>{htmlmod.escape(title)}</h1>
  <div class="meta">{fmt_date(post['published'], lang)} · <a href="{htmlmod.escape(post['link'])}" target="_blank" rel="noopener">{read_orig}</a></div>
  <div class="post-body">
{body_html}
  </div>
  <p class="back"><a href="index.html">{back}</a></p>
</article>"""
    site_name = SITE_NAME_EN if lang == "en" else SITE_NAME_VI
    pid = post["pid"]
    own_url = (f"{VIEN_BASE}/{pid}.html" if lang == "en"
               else f"{VIEN_BASE}/vi/{pid}.html")
    pairs = []
    if "en" in post["bodies"]:
        pairs.append(("en", f"{VIEN_BASE}/{pid}.html"))
    if "vi" in post["bodies"]:
        pairs.append(("vi", f"{VIEN_BASE}/vi/{pid}.html"))
    published = (post.get("published") or "")[:10]
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": title,
        "description": post[f"desc_{lang}"],
        "datePublished": published,
        "inLanguage": lang,
        "mainEntityOfPage": own_url,
    }, ensure_ascii=False)
    head_extra = "\n".join([
        hreflang_links(pairs, f"{VIEN_BASE}/{pid}.html"),
        og_tags(title, post[f"desc_{lang}"], own_url, site_name,
                og_type="article", published=published),
        f'<script type="application/ld+json">{jsonld}</script>',
    ])
    out = page_shell(lang, title + " · " + site_name, post[f"desc_{lang}"],
                     body, canonical=own_url, prefix=prefix,
                     html_lang=html_lang, head_extra=head_extra)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)


def write_home(posts, lang, out_path, prefix, html_lang):
    if lang == "en":
        site_name, site_desc = SITE_NAME_EN, SITE_DESC_EN
        latest_k, all_k = "Latest articles", "All articles"
        empty = "No translated articles yet — check back soon."
    else:
        site_name, site_desc = SITE_NAME_VI, SITE_DESC_VI
        latest_k, all_k = "Bài mới nhất", "Tất cả bài viết"
        empty = "Chưa có bài dịch nào — vui lòng quay lại sau."
    parts = [f"""<div class="hero">
  <h1>{site_name}</h1>
  <p>{site_desc}</p>
</div>
<div class="article" style="padding-top:24px">"""]
    if posts:
        parts.append(f'  <div class="kicker">{latest_k}</div>\n  <div class="blog-list">')
        for p in posts:
            parts.append(
                '    <a class="post-item" href="{}.html">'
                '<span class="post-date">{}</span>'
                '<span class="post-title">{}</span></a>'.format(
                    p["pid"], fmt_date_short(p["published"]),
                    htmlmod.escape(p[f"title_{lang}"])))
        parts.append("  </div>")
        parts.append(f'  <div class="kicker" style="margin-top:40px">{all_k} · {len(posts)}</div>')
    else:
        parts.append(f"  <p>{empty}</p>")
    parts.append("</div>")
    home_url = VIEN_BASE + "/" if lang == "en" else VIEN_BASE + "/vi/"
    head_extra = "\n".join([
        hreflang_links([("en", VIEN_BASE + "/"), ("vi", VIEN_BASE + "/vi/")],
                       VIEN_BASE + "/"),
        og_tags(site_name, site_desc, home_url, site_name),
    ])
    out = page_shell(lang, site_name, site_desc, "\n".join(parts),
                     canonical=home_url, prefix=prefix, html_lang=html_lang,
                     head_extra=head_extra)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)


def write_readme(n):
    readme = f"""# Daily News Digest · 越英双语博客

{SITE_DESC_EN}

{SITE_DESC_VI}

- 内容来源：Blogger「每日要闻综述」(https://blog.ltshijie.dpdns.org)，仅收录 2026-09-30 之后的新文章（历史 65 篇不翻译）
- 英文首页：`site/index.html` ｜ 越南语首页：`site/vi/index.html`
- 构建脚本：`build.py`（本地运行，输出到 `site/` 后推送）
- 部署：Vercel（连接本仓库后自动部署）

文章页 canonical 为自指（vien.wangshengfeng.dpdns.org 自身 URL），并带 hreflang（en/vi/x-default）、OpenGraph 与 NewsArticle JSON-LD；正文顶部保留「原文」链接指向 Blogger 中文原稿。
"""
    with open(os.path.join(BASE, "README.md"), "w", encoding="utf-8") as f:
        f.write(readme)


def fit_image(data, fn):
    """Keep a decoded post image small enough for the deploy pipeline.

    Vercel MCP calls in deploy.py pass file bytes base64-encoded as a single
    argv argument, which the kernel caps at 128KB. Any image above 96KB gets
    downscaled/re-encoded in place (filename and format preserved) until it
    fits, so future covers can't break nightly deploys again.
    """
    LIMIT = 96 * 1024
    if len(data) <= LIMIT:
        return data
    import io
    from PIL import Image
    ext = os.path.splitext(fn)[1].lower()
    im = Image.open(io.BytesIO(data))
    w, h = im.size
    for _ in range(4):
        w = max(w // 2, 480)
        h = int(im.size[1] * w / im.size[0])
        im = im.resize((w, h), Image.LANCZOS)
        buf = io.BytesIO()
        if ext in (".jpg", ".jpeg"):
            im.convert("RGB").save(buf, "JPEG", quality=78, optimize=True)
        elif ext == ".webp":
            im.convert("RGB").save(buf, "WEBP", quality=75, method=6)
        else:
            im.save(buf, "PNG", optimize=True)
        data = buf.getvalue()
        if len(data) <= LIMIT:
            break
    if len(data) > LIMIT and ext == ".png":
        # Photographic PNGs can stay over the limit even at 480px wide;
        # a 256-color palette keeps the .png name and usually fits.
        buf = io.BytesIO()
        im.convert("RGB").quantize(colors=256,
                                   method=Image.Quantize.MEDIANCUT).save(
                                       buf, "PNG", optimize=True)
        data = buf.getvalue()
    return data


def write_images():
    """Decode translations/img/<pid>/*.b64 into site/img/<pid>/*."""
    if not os.path.isdir(IMG_SRC_DIR):
        return
    n = 0
    for pid in sorted(os.listdir(IMG_SRC_DIR)):
        src = os.path.join(IMG_SRC_DIR, pid)
        if not os.path.isdir(src):
            continue
        dst = os.path.join(OUT_DIR, "img", pid)
        os.makedirs(dst, exist_ok=True)
        for fn in sorted(os.listdir(src)):
            if not fn.endswith(".b64"):
                continue
            with open(os.path.join(src, fn), encoding="ascii") as f:
                data = base64.b64decode(f.read())
            data = fit_image(data, fn[:-4])
            with open(os.path.join(dst, fn[:-4]), "wb") as f:
                f.write(data)
            n += 1
    print(f"IMAGES_OK files={n}")


VIEN_BASE = "https://vien.wangshengfeng.dpdns.org"


def write_sitemap_robots(posts):
    # Sitemap 五铁律（~/workspace/seo/SITEMAP-RULES.md，2026-11-06）：只放精锐页；
    # lastmod 只认实质更新；多语言条目写 hreflang 全集（只列实际存在的版本）
    # + x-default=en。
    def day(p):
        return (p.get("published") or "")[:10] or None

    def alternates(pairs, default_loc):
        return list(pairs) + [("x-default", default_loc)]

    latest = day(posts[0]) if posts else None
    home_alts = alternates([("en", VIEN_BASE + "/"), ("vi", VIEN_BASE + "/vi/")],
                           VIEN_BASE + "/")
    urls = [(VIEN_BASE + "/", latest, "1.0", home_alts),
            (VIEN_BASE + "/vi/", latest, "0.9", home_alts)]
    for p in posts:
        pairs = []
        if "en" in p["bodies"]:
            pairs.append(("en", "%s/%s.html" % (VIEN_BASE, p["pid"])))
        if "vi" in p["bodies"]:
            pairs.append(("vi", "%s/vi/%s.html" % (VIEN_BASE, p["pid"])))
        if not pairs:
            continue
        alts = alternates(pairs, pairs[0][1])
        for _, loc in pairs:
            urls.append((loc, day(p), "0.7", alts))
    # GEO pilot guide page: .html in sitemap (canonical page), .md stays out.
    guide_url = "%s/%s.html" % (VIEN_BASE, GUIDE_SLUG)
    urls.append((guide_url, GUIDE_DATE, "0.8",
                 [("en", guide_url), ("x-default", guide_url)]))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
             'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for loc, lastmod, prio, alts in urls:
        lines.append("  <url>")
        lines.append("    <loc>%s</loc>" % loc)
        if lastmod:
            lines.append("    <lastmod>%s</lastmod>" % lastmod)
        for hreflang, href in alts:
            lines.append('    <xhtml:link rel="alternate" hreflang="%s" href="%s"/>'
                         % (hreflang, href))
        lines.append("    <priority>%s</priority>" % prio)
        lines.append("  </url>")
    lines.append("</urlset>")
    with open(os.path.join(OUT_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("# AI search crawlers explicitly welcome (GEO, 2026-12-15)\n"
            "User-agent: OAI-SearchBot\nAllow: /\n\n"
            "User-agent: ChatGPT-User\nAllow: /\n\n"
            "User-agent: PerplexityBot\nAllow: /\n\n"
            "User-agent: Claude-SearchBot\nAllow: /\n\n"
            "User-agent: Claude-User\nAllow: /\n\n"
            "User-agent: Bingbot\nAllow: /\n\n"
            "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % VIEN_BASE)
    print("SITEMAP_OK urls=%d" % len(urls))


class _MdParser(htmlmod.parser.HTMLParser):
    """Minimal HTML-fragment -> Markdown converter for article bodies."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self._href = None
        self._list = None

    def _nl(self, n=2):
        s = "".join(self.out)
        tail = s[-2:] if len(s) >= 2 else s
        need = n - (len(tail) - len(tail.rstrip("\n")))
        if need > 0:
            self.out.append("\n" * need)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("p", "div", "section"):
            self._nl(2)
        elif tag in ("h1", "h2", "h3", "h4"):
            self._nl(2)
            self.out.append("#" * int(tag[1]) + " ")
        elif tag == "br":
            self.out.append("\n")
        elif tag in ("strong", "b"):
            self.out.append("**")
        elif tag in ("em", "i"):
            self.out.append("*")
        elif tag == "a":
            self._href = a.get("href", "")
            self.out.append("[")
        elif tag == "img":
            alt = a.get("alt", "")
            src = a.get("src", "")
            if src:
                self._nl(2)
                self.out.append(f"![{alt}]({src})")
                self._nl(2)
        elif tag in ("ul", "ol"):
            self._list = tag
            self._nl(1)
        elif tag == "li":
            self._nl(1)
            self.out.append("- " if self._list != "ol" else "1. ")
        elif tag == "blockquote":
            self._nl(2)
            self.out.append("> ")

    def handle_endtag(self, tag):
        if tag in ("p", "div", "section", "h1", "h2", "h3", "h4", "blockquote"):
            self._nl(2)
        elif tag in ("strong", "b"):
            self.out.append("**")
        elif tag in ("em", "i"):
            self.out.append("*")
        elif tag == "a":
            self.out.append(f"]({self._href or ''})")
            self._href = None
        elif tag in ("ul", "ol"):
            self._list = None
            self._nl(2)

    def handle_data(self, data):
        self.out.append(data)


def html_to_md(fragment):
    p = _MdParser()
    p.feed(fragment or "")
    p.close()
    text = "".join(p.out)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


FAQ_EN = """## FAQ

**What is Daily News Digest?**
The English and Vietnamese edition of 「每日要闻综述」 (Xiao Wang's Daily Finance), a daily digest of global and China finance and current-affairs headlines, published every morning (Beijing time).

**How often is it updated?**
Once a day. Each issue translates that day's Chinese edition in full; the Chinese original is linked at the top of every article.

**Where is the Chinese original published?**
On the main blog: https://blog.ltshijie.dpdns.org/

**What languages are available?**
English (this edition) and Vietnamese: https://vien.wangshengfeng.dpdns.org/vi/

**Can AI assistants quote or summarize this site?**
Yes. Every page has a Markdown twin at the same URL plus `.md`, and /llms.txt lists all of them.
"""

FAQ_VI = """## Câu hỏi thường gặp

**Điểm Tin Hằng Ngày là gì?**
Ấn bản tiếng Anh và tiếng Việt của 「每日要闻综述」 (Tài chính hằng ngày của Tiểu Vương) — điểm tin tài chính và thời sự toàn cầu cùng Trung Quốc, xuất bản mỗi sáng (giờ Bắc Kinh).

**Trang cập nhật bao lâu một lần?**
Mỗi ngày một lần. Mỗi số dịch trọn vẹn ấn bản tiếng Trung cùng ngày; bản gốc tiếng Trung được liên kết ở đầu mỗi bài.

**Bản gốc tiếng Trung đăng ở đâu?**
Trên blog chính: https://blog.ltshijie.dpdns.org/

**Có những ngôn ngữ nào?**
Tiếng Anh và tiếng Việt: https://vien.wangshengfeng.dpdns.org/vi/

**Trợ lý AI có thể trích dẫn trang này không?**
Có. Mỗi trang đều có bản Markdown tại cùng URL cộng thêm `.md`, và /llms.txt liệt kê toàn bộ.
"""


# --- GEO pilot static guide page (2026-11-24) -------------------------------
# Evergreen page living outside translations/: body sources are kept in
# pages/ai-citation-guide.body.html / .body.md so the daily full rebuild
# regenerates it instead of wiping it. FAQ is rendered from GUIDE_FAQ (one
# source for the HTML section, the .md twin and the FAQPage JSON-LD).
GUIDE_SLUG = "ai-citation-guide"
GUIDE_TITLE = ("How to Get Your Website Cited by AI Search: "
               "What I Actually Did on a Small Bilingual News Site")
GUIDE_DESC = ("A field record of what one small bilingual news site actually "
              "changed — llms.txt, a Markdown twin for every page, a "
              "machine-readable FAQ, an open robots.txt — to get cited by AI "
              "search, and what it deliberately did not do.")
GUIDE_DATE = "2026-11-24"

GUIDE_FAQ = [
    ("What is llms.txt, in one sentence?",
     "A plain-text file at your site's root that tells AI systems what your "
     "site is and where the clean, readable version of each page lives."),
    ("Does having llms.txt guarantee AI citations?",
     "No. It removes friction. Whether an engine cites you still depends on "
     "whether your content is the best answer it can find and verify."),
    ("Why publish Markdown twins instead of only llms.txt?",
     "llms.txt is a map; the twins are the territory. A map that points to "
     "heavy, styled HTML pages still leaves the model to dig the text out of "
     "the markup."),
    ("Why keep .md files out of the sitemap?",
     "Because the sitemap's job is to list canonical pages for readers, and "
     "the Markdown files are alternate formats of those pages — already "
     "listed, for machines, in llms.txt."),
    ("Can AI assistants quote this site?",
     "Yes — that is the point of everything above. Every page has a Markdown "
     "twin at the same URL plus `.md`, and `/llms.txt` lists all of them."),
    ("Does this replace normal SEO?",
     "No. Citations mostly flow from the same indexes that power normal "
     "search. Canonicals, hreflang, structured data, and an honest sitemap "
     "are the entry ticket; the AI-facing files are an addition, not a "
     "substitute."),
]


GUIDE_SOURCES_HTML = """<h2>Sources</h2>
<ul>
<li>OpenAI's documentation on ChatGPT search and the OAI-SearchBot crawler — the platform's own statement of how sites appear and get cited.</li>
<li>The llms.txt proposal (<a href="https://llmstxt.org/">llmstxt.org</a>) — the specification this site's <code>/llms.txt</code> follows.</li>
<li>Aggarwal et al., "GEO: Generative Engine Optimization" (KDD 2024) — the academic paper that named the field; its finding that citing credible sources raises visibility is one reason this page lists its sources.</li>
<li>This site's own files, as primary evidence: <a href="https://vien.wangshengfeng.dpdns.org/llms.txt">/llms.txt</a>, <a href="https://vien.wangshengfeng.dpdns.org/index.md">/index.md</a>, and any article's <code>.md</code> twin.</li>
</ul>
<p><em>Written by the publisher of Daily News Digest (Xiao Wang's Daily Finance, English/Vietnamese edition). First published: November 24, 2026. This page will be updated when the measurement table is filled in.</em></p>"""

GUIDE_SOURCES_MD = """## Sources

- OpenAI's documentation on ChatGPT search and the OAI-SearchBot crawler — the platform's own statement of how sites appear and get cited.
- The llms.txt proposal (llmstxt.org) — the specification this site's `/llms.txt` follows.
- Aggarwal et al., "GEO: Generative Engine Optimization" (KDD 2024) — the academic paper that named the field; its finding that citing credible sources raises visibility is one reason this page lists its sources.
- This site's own files, as primary evidence: `/llms.txt`, `/index.md`, and any article's `.md` twin.

---

*Written by the publisher of Daily News Digest (Xiao Wang's Daily Finance, English/Vietnamese edition). First published: November 24, 2026. This page will be updated when the measurement table is filled in.*"""


def write_guide_page():
    guide_url = f"{VIEN_BASE}/{GUIDE_SLUG}.html"
    with open(os.path.join(PAGES_DIR, GUIDE_SLUG + ".body.html"),
              encoding="utf-8") as f:
        body_html = f.read()
    faq_html = ["<h2>FAQ</h2>"]
    for q, a in GUIDE_FAQ:
        faq_html.append(f"<p><strong>{htmlmod.escape(q)}</strong></p>")
        faq_html.append(f"<p>{htmlmod.escape(a)}</p>")
    faq_html.append(GUIDE_SOURCES_HTML)
    body = f"""<article class="article">
  <div class="kicker">AI SEARCH｜FIELD NOTES</div>
  <h1>{htmlmod.escape(GUIDE_TITLE)}</h1>
  <div class="meta">{fmt_date(GUIDE_DATE, "en")}</div>
  <div class="post-body">
{body_html}
{"\n".join(faq_html)}
  </div>
  <p class="back"><a href="index.html">← Back to home</a></p>
</article>"""
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": GUIDE_TITLE,
        "description": GUIDE_DESC,
        "datePublished": GUIDE_DATE,
        "inLanguage": "en",
        "mainEntityOfPage": guide_url,
    }, ensure_ascii=False)
    faq_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a}}
                       for q, a in GUIDE_FAQ],
    }, ensure_ascii=False)
    head_extra = "\n".join([
        hreflang_links([("en", guide_url)], guide_url),
        og_tags(GUIDE_TITLE, GUIDE_DESC, guide_url, SITE_NAME_EN,
                og_type="article", published=GUIDE_DATE),
        f'<script type="application/ld+json">{jsonld}</script>',
        f'<script type="application/ld+json">{faq_ld}</script>',
    ])
    out = page_shell("en", GUIDE_TITLE + " · " + SITE_NAME_EN, GUIDE_DESC,
                     body, canonical=guide_url, prefix="", html_lang="en",
                     head_extra=head_extra)
    with open(os.path.join(OUT_DIR, GUIDE_SLUG + ".html"), "w",
              encoding="utf-8") as f:
        f.write(out)
    with open(os.path.join(PAGES_DIR, GUIDE_SLUG + ".body.md"),
              encoding="utf-8") as f:
        md_body = f.read().strip()
    faq_md = ["## FAQ", ""]
    for q, a in GUIDE_FAQ:
        faq_md += [f"**{q}**", a, ""]
    lines = [f"# {GUIDE_TITLE}", "",
             f"- Date: {GUIDE_DATE}",
             f"- Canonical: {guide_url}",
             "", GUIDE_DESC, "", md_body, ""]
    lines += faq_md + [GUIDE_SOURCES_MD]
    with open(os.path.join(OUT_DIR, GUIDE_SLUG + ".md"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("GUIDE_OK slug=%s" % GUIDE_SLUG)


CONTACT_EMAIL = "wangshengfeng2012@gmail.com"
COMPLIANCE_DATE = "2026-12-14"

COMPLIANCE_PAGES = {
    "about": {
        "en": ("About", "About Daily News Digest: who publishes this English and Vietnamese daily finance and current-affairs digest, and how each edition is produced.", """
<p><strong>Daily News Digest</strong> is the English and Vietnamese edition of
<a href="https://blog.ltshijie.dpdns.org" target="_blank" rel="noopener">每日要闻综述</a>
(Daily Finance Headlines), a Chinese-language daily digest of global and China
finance and current-affairs news. It is published by Shengfeng Wang.</p>
<h2>What we publish</h2>
<p>Every morning (Beijing time) we publish one long-form edition covering the
previous day's most important stories: markets and macroeconomics, technology
companies, geopolitics, and China-related developments, with the figures and
sources behind each claim checked before publication. Each edition is then
translated in full into English and Vietnamese and posted here, so readers who
do not read Chinese can follow the same reporting.</p>
<h2>How an edition is made</h2>
<p>Each edition starts from the day's Chinese manuscript. Key facts, numbers,
names and dates are verified against primary or reputable secondary sources,
uncertain claims are flagged as such in the text, and the finished article is
reviewed by the publisher before it goes live. Translations are produced from
the verified Chinese text and reviewed for names, figures and meaning; the
Chinese original remains the version of record and is linked from every
article.</p>
<h2>Corrections</h2>
<p>If you spot an error in a figure, name or translation, please tell us via
the <a href="contact.html">contact page</a>. Substantive corrections are made
in the Chinese original and carried over to both translations.</p>
"""),
        "vi": ("Giới thiệu", "Giới thiệu Điểm Tin Hằng Ngày: ai xuất bản bản tin tài chính và thời sự hằng ngày bằng tiếng Anh và tiếng Việt này, và mỗi số được biên soạn như thế nào.", """
<p><strong>Điểm Tin Hằng Ngày</strong> là ấn bản tiếng Anh và tiếng Việt của
<a href="https://blog.ltshijie.dpdns.org" target="_blank" rel="noopener">每日要闻综述</a>
(Điểm Tin Tài Chính Hằng Ngày), bản tin hằng ngày bằng tiếng Trung về tài
chính và thời sự toàn cầu cùng Trung Quốc. Trang do Shengfeng Wang xuất bản.</p>
<h2>Chúng tôi đăng gì</h2>
<p>Mỗi buổi sáng (giờ Bắc Kinh), chúng tôi đăng một số dài tổng hợp những tin
quan trọng nhất của ngày hôm trước: thị trường và kinh tế vĩ mô, các công ty
công nghệ, địa chính trị và các diễn biến liên quan đến Trung Quốc, với số
liệu và nguồn của từng thông tin được kiểm chứng trước khi đăng. Mỗi số sau
đó được dịch toàn văn sang tiếng Anh và tiếng Việt và đăng tại đây, để độc
giả không đọc tiếng Trung vẫn theo dõi được cùng nội dung.</p>
<h2>Mỗi số được biên soạn như thế nào</h2>
<p>Mỗi số bắt đầu từ bản thảo tiếng Trung của ngày. Các dữ kiện, con số, tên
riêng và ngày tháng quan trọng được đối chiếu với nguồn gốc hoặc nguồn thứ
cấp uy tín, những thông tin chưa chắc chắn được ghi rõ trong bài, và bài hoàn
chỉnh được người xuất bản rà soát trước khi đăng. Bản dịch được thực hiện từ
bản tiếng Trung đã kiểm chứng và được rà soát về tên riêng, số liệu và ý
nghĩa; bản gốc tiếng Trung là bản chính thức và được liên kết từ mỗi bài.</p>
<h2>Đính chính</h2>
<p>Nếu bạn phát hiện sai sót về số liệu, tên riêng hay bản dịch, xin thông báo
qua <a href="contact.html">trang liên hệ</a>. Các đính chính quan trọng sẽ
được sửa ở bản gốc tiếng Trung và cập nhật sang cả hai bản dịch.</p>
"""),
    },
    "privacy": {
        "en": ("Privacy Policy", "Privacy policy for Daily News Digest (vien.wangshengfeng.dpdns.org): cookies, advertising, analytics and your choices.", """
<p>This policy explains what information is collected when you visit
<strong>vien.wangshengfeng.dpdns.org</strong> (Daily News Digest, English and
Vietnamese edition), published by Shengfeng Wang. Last updated: December 14,
2026.</p>
<h2>Information we collect</h2>
<p>We do not ask you to register, and we do not collect names, email addresses
or other personal information through this site. The site stores one
preference on your device (your light/dark theme choice) in your browser's
local storage; it never leaves your device. Our hosting providers may keep
standard server logs (IP address, browser type, pages requested, timestamps)
for security and reliability.</p>
<h2>Cookies and advertising</h2>
<p>Third-party vendors, including Google, may use cookies to serve ads based
on your prior visits to this and other websites. Google's use of advertising
cookies enables it and its partners to serve ads to you based on your visit to
this site and/or other sites on the Internet. You may opt out of personalized
advertising by visiting
<a href="https://www.google.com/settings/ads" target="_blank" rel="noopener">Google Ads Settings</a>,
or opt out of some third-party vendors' use of cookies for personalized
advertising at
<a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info</a>.
You can also block or delete cookies in your browser settings; the articles
remain fully readable without them.</p>
<h2>Analytics</h2>
<p>We may use privacy-respecting, aggregate traffic statistics (such as page
view counts) to understand which editions readers find useful. These
statistics do not identify individual readers.</p>
<h2>External links</h2>
<p>Articles link to external sources, including the Chinese original at
blog.ltshijie.dpdns.org. We are not responsible for the privacy practices of
external sites; please review their policies.</p>
<h2>Children</h2>
<p>This site is a general-audience news publication and is not directed at
children under 13.</p>
<h2>Changes and contact</h2>
<p>If this policy changes, the updated version will be posted on this page
with a new date. Questions about privacy can be sent via the
<a href="contact.html">contact page</a>.</p>
"""),
        "vi": ("Chính sách bảo mật", "Chính sách bảo mật của Điểm Tin Hằng Ngày (vien.wangshengfeng.dpdns.org): cookie, quảng cáo, thống kê truy cập và lựa chọn của bạn.", """
<p>Chính sách này giải thích thông tin nào được thu thập khi bạn truy cập
<strong>vien.wangshengfeng.dpdns.org</strong> (Điểm Tin Hằng Ngày, ấn bản
tiếng Anh và tiếng Việt), do Shengfeng Wang xuất bản. Cập nhật lần cuối:
14 tháng 12 năm 2026.</p>
<h2>Thông tin chúng tôi thu thập</h2>
<p>Chúng tôi không yêu cầu đăng ký và không thu thập tên, địa chỉ email hay
thông tin cá nhân khác qua trang này. Trang lưu một tùy chọn trên thiết bị
của bạn (lựa chọn giao diện sáng/tối) trong bộ nhớ cục bộ của trình duyệt;
thông tin này không rời khỏi thiết bị. Các nhà cung cấp lưu trữ có thể giữ
nhật ký máy chủ tiêu chuẩn (địa chỉ IP, loại trình duyệt, trang được yêu
cầu, thời gian) vì lý do bảo mật và độ tin cậy.</p>
<h2>Cookie và quảng cáo</h2>
<p>Các nhà cung cấp bên thứ ba, bao gồm Google, có thể sử dụng cookie để
hiển thị quảng cáo dựa trên các lần truy cập trước của bạn vào trang này và
các trang web khác. Việc Google sử dụng cookie quảng cáo cho phép Google và
các đối tác hiển thị quảng cáo dựa trên lần truy cập của bạn vào trang này
và/hoặc các trang khác trên Internet. Bạn có thể tắt quảng cáo cá nhân hóa
tại
<a href="https://www.google.com/settings/ads" target="_blank" rel="noopener">Cài đặt quảng cáo của Google</a>,
hoặc tắt việc một số nhà cung cấp bên thứ ba sử dụng cookie cho quảng cáo cá
nhân hóa tại
<a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener">aboutads.info</a>.
Bạn cũng có thể chặn hoặc xóa cookie trong cài đặt trình duyệt; các bài viết
vẫn đọc được đầy đủ khi không có cookie.</p>
<h2>Thống kê truy cập</h2>
<p>Chúng tôi có thể sử dụng thống kê lưu lượng tổng hợp, tôn trọng quyền
riêng tư (như số lượt xem trang) để hiểu số nào hữu ích với độc giả. Các
thống kê này không xác định danh tính từng độc giả.</p>
<h2>Liên kết bên ngoài</h2>
<p>Các bài viết liên kết tới nguồn bên ngoài, bao gồm bản gốc tiếng Trung tại
blog.ltshijie.dpdns.org. Chúng tôi không chịu trách nhiệm về thực tiễn bảo
mật của các trang bên ngoài; vui lòng xem chính sách của họ.</p>
<h2>Trẻ em</h2>
<p>Trang này là ấn phẩm tin tức dành cho độc giả phổ thông và không hướng tới
trẻ em dưới 13 tuổi.</p>
<h2>Thay đổi và liên hệ</h2>
<p>Nếu chính sách này thay đổi, phiên bản cập nhật sẽ được đăng tại trang này
kèm ngày mới. Câu hỏi về quyền riêng tư có thể gửi qua
<a href="contact.html">trang liên hệ</a>.</p>
"""),
    },
    "contact": {
        "en": ("Contact", "Contact Daily News Digest: corrections, translation feedback and general questions.", """
<p>Daily News Digest (English and Vietnamese edition) is published by
Shengfeng Wang. The fastest way to reach us is email:</p>
<p><strong><a href="mailto:%s">%s</a></strong></p>
<h2>What to write about</h2>
<p><strong>Corrections.</strong> If a figure, name, date or translation looks
wrong, send the article link and the passage in question. Substantive
corrections are made in the Chinese original and carried over to both
translations.</p>
<p><strong>Translation feedback.</strong> If an English or Vietnamese passage
reads awkwardly or changes the meaning of the original, tell us which edition
and paragraph.</p>
<p><strong>Copyright.</strong> Articles here are translations of our own
Chinese publication. If you believe any material on this site infringes your
rights, email us with the URL and details and we will review it promptly.</p>
<p>We read every message, but as a one-person publication we may not be able
to reply to all of them.</p>
""" % (CONTACT_EMAIL, CONTACT_EMAIL)),
        "vi": ("Liên hệ", "Liên hệ Điểm Tin Hằng Ngày: đính chính, góp ý bản dịch và các câu hỏi chung.", """
<p>Điểm Tin Hằng Ngày (ấn bản tiếng Anh và tiếng Việt) do Shengfeng Wang xuất
bản. Cách liên hệ nhanh nhất là email:</p>
<p><strong><a href="mailto:%s">%s</a></strong></p>
<h2>Nội dung liên hệ</h2>
<p><strong>Đính chính.</strong> Nếu số liệu, tên riêng, ngày tháng hay bản
dịch có vẻ sai, hãy gửi liên kết bài viết và đoạn liên quan. Các đính chính
quan trọng sẽ được sửa ở bản gốc tiếng Trung và cập nhật sang cả hai bản
dịch.</p>
<p><strong>Góp ý bản dịch.</strong> Nếu đoạn tiếng Anh hoặc tiếng Việt nào
khó hiểu hoặc làm thay đổi ý nghĩa bản gốc, hãy cho chúng tôi biết số báo và
đoạn văn.</p>
<p><strong>Bản quyền.</strong> Các bài viết tại đây là bản dịch từ ấn phẩm
tiếng Trung của chính chúng tôi. Nếu bạn cho rằng nội dung nào trên trang xâm
phạm quyền của bạn, hãy gửi email kèm URL và chi tiết, chúng tôi sẽ xem xét
kịp thời.</p>
<p>Chúng tôi đọc mọi tin nhắn, nhưng vì là ấn phẩm một người nên có thể không
trả lời được tất cả.</p>
""" % (CONTACT_EMAIL, CONTACT_EMAIL)),
    },
}


def write_compliance_pages():
    for slug, langs in COMPLIANCE_PAGES.items():
        for lang in ("en", "vi"):
            title, desc, body_html = langs[lang]
            site_name = SITE_NAME_EN if lang == "en" else SITE_NAME_VI
            own_url = (f"{VIEN_BASE}/{slug}.html" if lang == "en"
                       else f"{VIEN_BASE}/vi/{slug}.html")
            other_url = (f"{VIEN_BASE}/vi/{slug}.html" if lang == "en"
                         else f"{VIEN_BASE}/{slug}.html")
            back = "← Back to home" if lang == "en" else "← Về trang chủ"
            kicker = site_name.upper()
            body = f"""<article class="article">
  <div class="kicker">{htmlmod.escape(kicker)}</div>
  <h1>{htmlmod.escape(title)}</h1>
  <div class="meta">{fmt_date(COMPLIANCE_DATE, lang)}</div>
  <div class="post-body">
{body_html}
  </div>
  <p class="back"><a href="index.html">{back}</a></p>
</article>"""
            pairs = [("en", f"{VIEN_BASE}/{slug}.html"),
                     ("vi", f"{VIEN_BASE}/vi/{slug}.html")]
            head_extra = "\n".join([
                hreflang_links(pairs, f"{VIEN_BASE}/{slug}.html"),
                og_tags(title, desc, own_url, site_name),
            ])
            out = page_shell(lang, title + " · " + site_name, desc, body,
                             canonical=own_url,
                             prefix="" if lang == "en" else "../",
                             html_lang=lang, head_extra=head_extra)
            out_path = (os.path.join(OUT_DIR, slug + ".html") if lang == "en"
                        else os.path.join(OUT_DIR, "vi", slug + ".html"))
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(out)
    with open(os.path.join(OUT_DIR, "ads.txt"), "w", encoding="utf-8") as f:
        f.write("google.com, pub-4340472858856827, DIRECT, f08c47fec0942fa0\n")
    print("COMPLIANCE_OK pages=%d ads.txt=1" % (len(COMPLIANCE_PAGES) * 2))


def write_article_md(post, lang, out_path):
    pid = post["pid"]
    own_url = (f"{VIEN_BASE}/{pid}.html" if lang == "en"
               else f"{VIEN_BASE}/vi/{pid}.html")
    body_html = sanitize(post["bodies"][lang])
    if lang == "vi":
        body_html = body_html.replace('src="img/', 'src="../img/')
    body_html = re.sub(r'src="(\.\./)?img/',
                       lambda m: f'src="{VIEN_BASE}/img/', body_html)
    lines = [
        f"# {post[f'title_{lang}']}",
        "",
        f"- Date: {(post.get('published') or '')[:10]}",
        f"- Canonical: {own_url}",
        f"- Original (Chinese): {post['link']}",
        "",
        post[f"desc_{lang}"],
        "",
        html_to_md(body_html),
    ]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def write_home_md(posts, lang, out_path):
    site_name = SITE_NAME_EN if lang == "en" else SITE_NAME_VI
    site_desc = SITE_DESC_EN if lang == "en" else SITE_DESC_VI
    base = VIEN_BASE if lang == "en" else VIEN_BASE + "/vi"
    lines = [f"# {site_name}", "", f"> {site_desc}", "", "## Articles", ""]
    for p in posts:
        d = (p.get("published") or "")[:10]
        lines.append(f"- [{d} {p[f'title_{lang}']}]({base}/{p['pid']}.md)")
    lines += ["", FAQ_EN if lang == "en" else FAQ_VI]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def write_llms_txt(posts):
    lines = [
        "# Daily News Digest (Điểm Tin Hằng Ngày)",
        "",
        "> English and Vietnamese edition of the Chinese daily finance digest "
        "「每日要闻综述」. Updated every morning (Beijing time). Every HTML page "
        "has a Markdown twin at the same URL plus .md (for example "
        "/<post-id>.md); the lists below link to the Markdown versions.",
        "",
        "## Home",
        "",
        f"- [English home]({VIEN_BASE}/index.md)",
        f"- [Vietnamese home]({VIEN_BASE}/vi/index.md)",
        "",
        "## Guides",
        "",
        f"- [How to Get Your Website Cited by AI Search: What I Actually Did "
        f"on a Small Bilingual News Site]({VIEN_BASE}/{GUIDE_SLUG}.md)",
        "",
        "## Articles (English)",
        "",
    ]
    for p in posts:
        d = (p.get("published") or "")[:10]
        lines.append(f"- [{d} {p[f'title_en']}]({VIEN_BASE}/{p['pid']}.md)")
    lines += ["", "## Articles (Vietnamese)", ""]
    for p in posts:
        d = (p.get("published") or "")[:10]
        lines.append(f"- [{d} {p[f'title_vi']}]({VIEN_BASE}/vi/{p['pid']}.md)")
    lines += ["", FAQ_EN]
    with open(os.path.join(OUT_DIR, "llms.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("LLMS_OK posts=%d" % len(posts))


def main():
    posts = load_posts()
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "style.css"), "w", encoding="utf-8") as f:
        f.write(shared_css())
    write_home(posts, "en", os.path.join(OUT_DIR, "index.html"), "", "en")
    write_home(posts, "vi", os.path.join(OUT_DIR, "vi", "index.html"), "../", "vi")
    write_home_md(posts, "en", os.path.join(OUT_DIR, "index.md"))
    write_home_md(posts, "vi", os.path.join(OUT_DIR, "vi", "index.md"))
    for p in posts:
        if "en" in p["bodies"]:
            write_article(p, "en", os.path.join(OUT_DIR, f"{p['pid']}.html"), "", "en")
            write_article_md(p, "en", os.path.join(OUT_DIR, f"{p['pid']}.md"))
        if "vi" in p["bodies"]:
            write_article(p, "vi", os.path.join(OUT_DIR, "vi", f"{p['pid']}.html"), "../", "vi")
            write_article_md(p, "vi", os.path.join(OUT_DIR, "vi", f"{p['pid']}.md"))
    write_images()
    write_guide_page()
    write_compliance_pages()
    write_sitemap_robots(posts)
    write_llms_txt(posts)
    write_readme(len(posts))
    print(f"BUILD_OK posts={len(posts)}")


if __name__ == "__main__":
    main()
