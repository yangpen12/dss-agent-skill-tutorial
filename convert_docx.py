# -*- coding: utf-8 -*-
"""把教程 HTML 转成排版好的 Word。

踩过的坑：
1. tencent-docx 的 insert_markdown 只要出现「代码块后紧跟引用块」就报错，
   且报错后会留下残块、文档状态损坏，后续全部失败。所以这里不走 Markdown，
   而是把 HTML 预处理（图/配图位/标题换行）后一次性 insert_html。
2. <pre> 会被转成 1x1 表格，内容不丢，需要后处理补等宽字体和底纹。
3. inline_shapes 不能直接遍历（StaleObjectError），要按索引重新取。
"""

import io
import os
import re

from tencent_docx import Document
from tencent_docx.shared import Pt, Border, Cm

HTML = r"D:/haowan/workbudy/DSS-智能体与Skill构建教程.html"
OUT = r"D:/haowan/workbudy/DSS-智能体与Skill构建教程.docx"
BASE = os.path.dirname(HTML)


def prep_body():
    html = io.open(HTML, encoding="utf-8").read()
    body = html[html.find("<body"):html.find("</body>")]
    body = re.sub(r"<style.*?</style>", "", body, flags=re.S)
    # nav 保留成普通块，速查索引不能丢
    body = body.replace("<nav", "<div").replace("</nav>", "</div>")
    # 标题内的换行在 Word 里没有意义，改成空格；
    # 但「第 4 章 · 实操」这类带说明的编号，用冒号接标题更顺
    body = re.sub(r'(<span class="num">第 \d 章 · [^<]*</span>)<br\s*/?>', r"\1：", body)
    body = re.sub(r"(<h[1-4][^>]*>)(.*?)(</h[1-4]>)",
                  lambda m: m.group(1) + re.sub(r"<br\s*/?>", " ", m.group(2)) + m.group(3),
                  body, flags=re.S)
    # 卡片内 h3 与章节标题重复
    body = re.sub(r'(<div class="card[^"]*">\s*<span class="tag">.*?</span>)\s*<h3>.*?</h3>',
                  r"\1", body, flags=re.S)

    def fig2img(m):
        seg = m.group(0)
        t = re.search(r'visual-title[^>]*>(.*?)</div>', seg, re.S)
        title = re.sub(r"<[^>]+>", "", t.group(1)) if t else ""
        title = title.replace("← 手机可左右滑动 →", "").strip()
        code = re.search(r"图\s*([\d\-]+)", title)
        if not code:
            return ""
        p = os.path.abspath(os.path.join(BASE, "images/图%s.png" % code.group(1))).replace("\\", "/")
        return ('<p align="center"><img src="%s"/></p>'
                '<p align="center"><i>%s</i></p>') % (p, title)

    body = re.sub(r'<figure class="visual".*?</figure>', fig2img, body, flags=re.S)

    def shot2p(m):
        seg = m.group(0)
        code = re.search(r'shot-tag">(.*?)</div>', seg, re.S)
        code = re.sub(r"<[^>]+>", "", code.group(1)).strip() if code else "配图"
        ph = re.search(r'shot-placeholder">(.*?)</div>', seg, re.S)
        where = ""
        if ph:
            where = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", ph.group(1)))
            where = where.replace("在此贴图", "").strip()
        out = ["<p><b>【配图位 %s】</b>%s</p>" % (code, where)]
        for dt, dd in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", seg, re.S):
            k = re.sub(r"<[^>]+>", "", dt).strip()
            v = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", dd)).strip()
            out.append("<p>%s %s</p>" % (k, v))
        out.append("<p>（此处插入截图）</p>")
        return "".join(out)

    body = re.sub(r'<figure class="shot".*?</figure>', shot2p, body, flags=re.S)
    body = re.sub(r"<svg.*?</svg>", "", body, flags=re.S)
    return body


def tryset(label, fn):
    try:
        fn()
    except Exception as e:
        print("skip", label, type(e).__name__, str(e)[:60])


def main():
    body = prep_body()
    doc = Document()
    doc.insert_html(body)

    st = doc.styles["Normal"]
    tryset("n1", lambda: setattr(st.paragraph_format, "line_spacing", 1.5))
    tryset("n2", lambda: setattr(st.paragraph_format, "space_after", Pt(4)))
    tryset("n3", lambda: (setattr(st.font, "size", Pt(10.5)),
                          setattr(st.font, "east_asia_name", "微软雅黑")))

    for name, size in [("Heading 1", 18), ("Heading 2", 15),
                       ("Heading 3", 12.5), ("Heading 4", 11)]:
        tryset(name, lambda n=name, s=size: (
            setattr(doc.styles[n].font, "size", Pt(s)),
            setattr(doc.styles[n].font, "east_asia_name", "微软雅黑")))

    items = list(doc.iter_inner_content())
    tables = [o for o in items if type(o).__name__ == "Table"]
    code_ts = [t for t in tables if len(t.rows) == 1 and len(t.columns) == 1]
    data_ts = [t for t in tables if not (len(t.rows) == 1 and len(t.columns) == 1)]
    print("代码块表", len(code_ts), "数据表", len(data_ts), "图片", len(doc.inline_shapes))

    for t in code_ts:
        c = t.cell(0, 0)
        tryset("cf", lambda c=c: setattr(c, "shading", "F6F7F9"))
        for p in c.paragraphs:
            tryset("cp", lambda p=p: (setattr(p.paragraph_format, "line_spacing", 1.2),
                                      setattr(p.paragraph_format, "space_after", Pt(0))))
            for r in p.runs:
                tryset("cfont", lambda r=r: (setattr(r.font, "name", "Consolas"),
                                             setattr(r.font, "size", Pt(9))))
        for side in ("top", "bottom", "left", "right"):
            tryset("cb", lambda t=t, s=side: setattr(t.borders, s, Border("single", Pt(0.5), "D8DEE6")))

    for t in data_ts:
        for c in t.rows[0].cells:
            tryset("thf", lambda c=c: setattr(c, "shading", "EDF2F9"))
            for p in c.paragraphs:
                for r in p.runs:
                    tryset("thfont", lambda r=r: (setattr(r.font, "bold", True),
                                                  setattr(r.font, "size", Pt(9.5))))

    # 图片统一宽度，避免超出页边距
    n = len(doc.inline_shapes)
    for i in range(n):
        tryset("img%d" % i, lambda i=i: setattr(doc.inline_shapes[i], "width", Cm(14.6)))

    doc.mark_aigc()
    doc.save(OUT)
    print("saved", OUT, os.path.getsize(OUT))


if __name__ == "__main__":
    main()
