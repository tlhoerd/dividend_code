"""将排版后的 Markdown 转换为专业 HTML —— 含封面、页码（从 Introduction 起）、优化图片尺寸"""
import re
import markdown
from pathlib import Path

BASE_DIR = Path(r"g:\课件\2025\研一下\wq\report")
MD_FILE = BASE_DIR / "report_en_formatted.md"
HTML_FILE = BASE_DIR / "report_en.html"
LOGO_FILE = (BASE_DIR / "HKUST_LOGO.png").resolve().as_posix()

with open(MD_FILE, "r", encoding="utf-8") as f:
    md = f.read()

# 提取标题
title_match = re.match(r'^# (.+)$', md, re.MULTILINE)
paper_title = title_match.group(1) if title_match else "Untitled"

# 图片路径转绝对路径
md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)',
            lambda m: f'![{m.group(1)}]({ (BASE_DIR / m.group(2)).resolve().as_posix() })', md)

# 保护数学公式
math_blocks = {}
counter = [0]

def protect_display(m):
    c = counter[0]; counter[0] += 1
    key = f"MATH_DISPLAY_{c}"
    math_blocks[key] = m.group(0)
    return f"\n{key}\n"

def protect_inline(m):
    c = counter[0]; counter[0] += 1
    key = f"MATH_INLINE_{c}"
    math_blocks[key] = m.group(0)
    return key

md = re.sub(r'\$\$(.+?)\$\$', protect_display, md, flags=re.DOTALL)
md = re.sub(r'\$(.+?)\$', protect_inline, md)

# 标准 markdown 转换
body = markdown.markdown(md, extensions=['tables', 'toc', 'fenced_code', 'nl2br'],
                         extension_configs={'toc': {'permalink': False}})

# 恢复数学公式
for key, val in math_blocks.items():
    if key.startswith("MATH_INLINE_"):
        body = body.replace(key, val)
    else:
        body = body.replace(f"<p>{key}</p>", val)
        body = body.replace(key, val)

# -------- 拆分：封面之前的内容 vs Introduction 起的内容 --------
intro_pattern = r'<h2[^>]*>1\.\s+Introduction</h2>'
intro_match = re.search(intro_pattern, body)
if intro_match:
    pre_intro = body[:intro_match.start()]
    post_intro = body[intro_match.start():]
else:
    pre_intro = ""
    post_intro = body

# 移除 pre_intro 中的 h1 标题（封面已包含），保留 Abstract 部分
pre_intro = re.sub(r'<h1[^>]*>.*?</h1>\s*', '', pre_intro, flags=re.DOTALL)

# -------- 封面 --------
cover_html = f'''<div class="cover-page">
    <div class="cover-inner">
        <div class="cover-logo">
            <img src="{LOGO_FILE}" alt="HKUST Logo">
        </div>
        <div class="cover-rule"></div>
        <h1 class="cover-title">{paper_title}</h1>
        <div class="cover-rule"></div>
        <div class="cover-info">
            <p class="cover-team">WorldQuant Quantative Capstone</p>
            <p class="cover-members">Cao Zheming &ensp;·&ensp; Liu Yueming &ensp;·&ensp; Zhao Lemeng</p>
        </div>
        <p class="cover-date">May 2025</p>
    </div>
</div>'''

# -------- 完整 HTML --------
html = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{paper_title}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<script>
document.addEventListener("DOMContentLoaded", function() {{
    renderMathInElement(document.body, {{
        delimiters: [
            {{left: "$$", right: "$$", display: true}},
            {{left: "$",  right: "$",  display: false}}
        ],
        throwOnError: false
    }});
}});
</script>
<style>
    @import url('https://fonts.googleapis.com/css2?family=Times+New+Roman&display=swap');

    /* ========== Page Setup ========== */
    @page {{
        size: A4;
        margin: 2.2cm 2cm 2.8cm 2cm;
        @bottom-center {{
            content: counter(page);
            font-family: 'Times New Roman', Georgia, serif;
            font-size: 10pt;
            color: #666;
        }}
    }}
    @page cover {{
        margin: 0;
        @bottom-center {{ content: none; }}
    }}

    * {{ box-sizing: border-box; margin: 0; padding: 0; }}

    /* ========== Cover Page ========== */
    .cover-page {{
        page: cover;
        display: flex;
        align-items: center;
        justify-content: center;
        min-height: 100vh;
        text-align: center;
        padding: 60px 50px;
        page-break-after: always;
        background: linear-gradient(to bottom, #fafbfc 0%, #ffffff 100%);
    }}
    .cover-inner {{
        max-width: 620px;
    }}
    .cover-logo img {{
        max-width: 180px;
        height: auto;
        margin-bottom: 36px;
        border: none;
        border-radius: 0;
    }}
    .cover-rule {{
        width: 100px;
        height: 2.5px;
        background: #1a3a5c;
        margin: 28px auto;
        border-radius: 1px;
    }}
    .cover-title {{
        font-family: 'Times New Roman', Georgia, serif;
        font-size: 24pt;
        font-weight: bold;
        color: #1a3a5c;
        line-height: 1.35;
        margin: 0;
        border: none;
        text-align: center;
    }}
    .cover-info {{
        margin: 42px 0 50px;
    }}
    .cover-team {{
        font-family: 'Times New Roman', Georgia, serif;
        font-size: 15pt;
        font-weight: bold;
        color: #333;
        margin-bottom: 16px;
        letter-spacing: 0.5px;
    }}
    .cover-members {{
        font-family: 'Times New Roman', Georgia, serif;
        font-size: 13pt;
        color: #555;
        line-height: 2.2;
    }}
    .cover-date {{
        font-family: 'Times New Roman', Georgia, serif;
        font-size: 12pt;
        color: #999;
        margin-top: 8px;
    }}

    /* ========== Content Body ========== */
    body {{
        font-family: 'Times New Roman', Georgia, serif;
        font-size: 12pt;
        line-height: 1.4;
        color: #222;
        max-width: 800px;
        margin: 0 auto;
        padding: 0 30px;
        text-align: justify;
    }}
    .content-body {{
        counter-reset: page 1;
    }}
    h2 {{
        font-size: 14pt;
        font-weight: bold;
        margin: 28px 0 10px;
        padding-bottom: 4px;
        border-bottom: 1px solid #333;
    }}
    h3 {{
        font-size: 13pt;
        font-weight: bold;
        margin: 22px 0 8px;
    }}
    h4 {{
        font-size: 12pt;
        font-weight: bold;
        margin: 18px 0 6px;
    }}
    p {{ margin: 8px 0; }}
    hr {{ border: none; border-top: 1px solid #aaa; margin: 24px 0; }}
    strong {{ color: #111; }}
    em {{ font-style: italic; }}

    table {{
        width: 100%;
        border-collapse: collapse;
        margin: 14px 0;
        font-size: 10.5pt;
    }}
    th, td {{
        border: 1px solid #555;
        padding: 6px 8px;
        text-align: center;
    }}
    th {{ background: #e8e8e8; font-weight: bold; }}
    tr:nth-child(even) {{ background: #f9f9f9; }}

    /* ========== Images ========== */
    img {{
        display: block;
        max-width: 85%;
        height: auto;
        margin: 16px auto;
        border: 1px solid #ddd;
        border-radius: 2px;
    }}
    img[alt*="Dividend Market Analysis"] {{ max-width: 95%; }}
    img[alt*="Scree Plot"] {{ max-width: 95%; }}
    img[alt*="R2 Plot"] {{ max-width: 95%; }}
    img[alt*="Factor Correlation"] {{ max-width: 85%; }}
    img[alt*="CFA"] {{ max-width: 88%; }}
    img[alt*="Days to Section"] {{ max-width: 68%; }}
    img[alt*="ROC Curve"] {{ max-width: 65%; }}

    code {{ font-family: Consolas, monospace; font-size: 10pt; background: #f4f4f4; padding: 1px 4px; border-radius: 2px; }}
    pre {{ background: #f4f4f4; padding: 12px; overflow-x: auto; font-size: 10pt; margin: 10px 0; }}

    ul, ol {{ margin: 8px 0 8px 28px; }}
    li {{ margin: 3px 0; }}

    .katex-display {{ margin: 12px 0; }}

    /* ========== Captions ========== */
    .caption {{
        text-align: center;
        font-size: 12pt;
        font-weight: normal;
        margin: 8px 0 12px;
        color: #222;
    }}
    .caption strong {{
        font-weight: bold;
    }}

    @media print {{
        body {{ margin: 0; padding: 0 40px; max-width: none; }}
        .cover-page {{ margin: 0; padding: 0; }}
        img {{ max-width: 80%; }}
        img[alt*="Factor Correlation"] {{ max-width: 80%; }}
        img[alt*="Scree Plot"] {{ max-width: 85%; }}
        img[alt*="CFA"] {{ max-width: 82%; }}
    }}
</style>
</head>
<body>
{cover_html}
{pre_intro}
<div class="content-body">
{post_intro}
</div>
</body>
</html>'''

with open(HTML_FILE, "w", encoding="utf-8") as f:
    f.write(html)

print(f"HTML 已生成: {HTML_FILE}")

# -------- 无封面版本（正文从 Abstract 开始）--------
nocover_html = html.replace(
    f'<body>\n{cover_html}\n{pre_intro}\n<div class="content-body">',
    f'<body>\n<div class="content-body" style="counter-reset: page 1;">\n{pre_intro}\n')
nocover_html = nocover_html.replace(
    '@page cover {{\n        margin: 0;\n        @bottom-center {{ content: none; }}\n    }}',
    '')
nocover_html = nocover_html.replace(
    '    .cover-page {{\n        page: cover;',
    '    .cover-page {{\n        display: none;')

NOCOVER_FILE = BASE_DIR / "report_en_nocover.html"
with open(NOCOVER_FILE, "w", encoding="utf-8") as f:
    f.write(nocover_html)

print(f"无封面 HTML 已生成: {NOCOVER_FILE}")
