# -*- coding: utf-8 -*-
"""把教程 HTML 转成结构完整的 Markdown。

设计要点：
1. 用标准库 html.parser 建一棵轻量节点树，按块级元素逐个还原语义，
   不依赖第三方库，也不做「整段 strips 掉标签」的粗暴处理。
2. 平台截图占位（figure.shot）和操作步骤（.opstep）保留完整结构，
   因为这两块是读者真正要照着做的地方，丢了就没法用。
3. SVG 图解不内联，导出为 images/图X-X.png 后按图号引用。
"""

import io
import os
import re
from html.parser import HTMLParser

SRC = "DSS-智能体与Skill构建教程.html"
DST = "DSS-智能体与Skill构建教程.md"

VOID = {"br", "img", "hr", "meta", "link", "input", "source", "col"}
SKIP = {"style", "script", "svg", "title", "desc", "defs", "path", "text", "g",
        "rect", "circle", "line", "polyline", "polygon", "ellipse", "marker",
        "filter", "lineargradient", "stop", "feblend", "feoffset", "fegaussianblur"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or [])
        self.children = []
        self.parent = parent

    @property
    def cls(self):
        return self.attrs.get("class", "")

    def __repr__(self):
        return "<%s %s>" % (self.tag, self.cls)


class Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs, self.stack[-1]))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


# ---------------- 文本处理 ----------------

HB = "\x00"  # 硬换行占位符


def text_of(node):
    """取纯文本（不含任何标记），用于标题、标签等。"""
    out = []
    for c in node.children:
        if isinstance(c, str):
            out.append(c)
        elif c.tag in SKIP:
            continue
        elif c.tag == "br":
            out.append(" ")
        else:
            out.append(text_of(c))
    return "".join(out)


def inline(node, table=False):
    """把节点内联内容转成 Markdown 行内标记。"""
    out = []

    def walk(n):
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
                continue
            t = c.tag
            if t in SKIP:
                continue
            if t in ("strong", "b"):
                out.append("**%s**" % inline(c, table))
            elif t in ("em", "i"):
                out.append("*%s*" % inline(c, table))
            elif t == "code":
                out.append("`%s`" % text_of(c).strip())
            elif t == "br":
                out.append("<br>" if table else HB)
            elif t == "a":
                out.append(inline(c, table))
            elif t == "img":
                continue
            else:
                out.append(inline(c, table))

    walk(node)
    s = "".join(out)
    if table:
        s = re.sub(r"\s+", " ", s).strip()
        return s
    # 逐行整理：压缩行内多余空格，保留硬换行
    lines = []
    for line in s.split(HB):
        line = re.sub(r"[ \t]+", " ", line).strip()
        lines.append(line)
    out_s = ("  \n").join(lines)
    out_s = re.sub(r"\n{3,}", "\n\n", out_s)
    out_s = re.sub(r"^(\s*\n)+", "", out_s)
    return out_s.strip()


def quote(body):
    """把多行文本逐行加 > 前缀，形成 Markdown 引用块。

    非空行统一补两个空格的硬换行，否则相邻两行会被合并成一段。
    列表项和已有硬换行的行保持原样。
    """
    lines = []
    for line in body.split("\n"):
        raw = line.rstrip()
        if raw.strip() == "":
            lines.append(">")
        elif raw.endswith("  "):
            lines.append("> " + raw)          # 硬换行原样保留
        elif raw.lstrip().startswith("- "):
            lines.append("> " + raw.strip())
        else:
            lines.append("> " + raw.strip() + "  ")
    res = []
    for ln in lines:
        if ln == ">" and res and res[-1] == ">":
            continue
        res.append(ln)
    return "\n".join(res)


def walk_children(node, out):
    for c in node.children:
        if isinstance(c, Node):
            render_block(c, out)


# ---------------- 块级渲染 ----------------

def render_table(t, out):
    rows = []
    for tr in t.children:
        if not isinstance(tr, Node) or tr.tag != "tr":
            continue
        cells = []
        for td in tr.children:
            if isinstance(td, Node) and td.tag in ("td", "th"):
                cells.append(inline(td, table=True).replace("|", "\\|"))
        if cells:
            rows.append(cells)
    if not rows:
        return
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    head = rows[0]
    if not any(head):                      # 表头全空时补一个占位
        head = [" "] * width
    lines = ["| " + " | ".join(head) + " |",
             "| " + " | ".join(["---"] * width) + " |"]
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    out.append("\n".join(lines))


def render_visual(fig, out):
    title = ""
    for c in fig.children:
        if isinstance(c, Node) and "visual-title" in c.cls:
            title = text_of(c).replace("← 手机可左右滑动 →", "").strip()
    code = re.search(r"图\s*([\d\-]+)", title)
    if not code:
        return
    rel = "images/图%s.png" % code.group(1)
    out.append("![%s](%s)" % (title, rel))
    out.append("*%s*" % title)


def render_shot(fig, out):
    tag = ""
    where = ""
    specs = []
    for c in fig.children:
        if not isinstance(c, Node):
            continue
        if "shot-tag" in c.cls:
            tag = text_of(c).strip()
        elif "shot-placeholder" in c.cls:
            where = text_of(c).replace("在此贴图", "").strip()
            where = re.sub(r"\s+", " ", where)
        elif "shot-spec" in c.cls:
            for dt in c.children:
                if not isinstance(dt, Node) or dt.tag != "dl":
                    continue
                k = None
                for d in dt.children:
                    if not isinstance(d, Node):
                        continue
                    if d.tag == "dt":
                        k = text_of(d).strip().rstrip("：:")
                    elif d.tag == "dd" and k:
                        v = re.sub(r"\s+", " ", text_of(d)).strip()
                        specs.append((k, v))
                        k = None
    body = ["**【配图位 %s】%s**" % (tag, where)]
    body.append("")
    for k, v in specs:
        body.append("- **%s**：%s" % (k, v))
    body.append("")
    body.append("*（此处贴截图，贴好后删掉本段）*")
    out.append(quote("\n".join(body)))


def render_opstep(div, out):
    num, name = "", ""
    rows = []
    for c in div.children:
        if not isinstance(c, Node):
            continue
        if "op-h" in c.cls:
            for s in c.children:
                if isinstance(s, Node) and "n" in s.cls.split():
                    num = text_of(s).strip()
                elif isinstance(s, Node):
                    name = text_of(s).strip()
        elif "op-b" in c.cls:
            for r in c.children:
                if isinstance(r, Node) and "op-row" in r.cls:
                    k = v = ""
                    for s in r.children:
                        if isinstance(s, Node) and "k" in s.cls.split():
                            k = text_of(s).strip()
                        elif isinstance(s, Node) and "v" in s.cls.split():
                            v = inline(s)
                    if k:
                        rows.append((k, v))
    body = ["**%s｜%s**" % (num, name), ""]
    for k, v in rows:
        body.append("- **%s**：%s" % (k, v))
    out.append(quote("\n".join(body)))


def render_note(div, out):
    title = ""
    parts = []
    warn = "warn" in div.cls.split()
    for c in div.children:
        if not isinstance(c, Node):
            continue
        if "h" in c.cls.split():
            title = text_of(c).strip()
        elif c.tag == "p":
            parts.append(inline(c))
        elif c.tag == "ul":
            for li in c.children:
                if isinstance(li, Node) and li.tag == "li":
                    parts.append("- " + inline(li))
    if warn:
        title = "⚠ " + title if title else "⚠ 注意"
    body = []
    if title:
        body.append("**%s**" % title)
        body.append("")
    body.extend(parts)
    out.append(quote("\n".join(body)))


def render_fail(div, out):
    title, items = "", []
    for c in div.children:
        if not isinstance(c, Node):
            continue
        if "h" in c.cls.split():
            title = text_of(c).strip()
        elif c.tag == "ul":
            for li in c.children:
                if isinstance(li, Node) and li.tag == "li":
                    items.append("- " + inline(li))
        elif c.tag == "p":
            items.append(inline(c))
    body = []
    if title:
        body.append("**%s**" % title)
        body.append("")
    body.extend(items)
    out.append(quote("\n".join(body)))


def render_list(node, out, ordered):
    lines = []
    idx = 0
    for li in node.children:
        if not isinstance(li, Node) or li.tag != "li":
            continue
        body = render_list_item(li)
        if not body:
            continue
        if ordered:
            idx += 1
            head, rest = body[0], body[1:]
            lines.append("%d. %s" % (idx, head))
            lines.extend("   " + x if x else "" for x in rest)
        else:
            head, rest = body[0], body[1:]
            lines.append("- " + head)
            lines.extend("  " + x if x else "" for x in rest)
    if lines:
        out.append("\n".join(lines))


def render_list_item(li):
    """列表项内部若有块级子元素，按块拆行；否则整体走行内转换。"""
    block_tags = {"ul", "ol", "p", "div", "table", "pre"}
    has_block = any(isinstance(c, Node) and c.tag in block_tags for c in li.children)

    if not has_block:
        t = inline(li)
        return t.split("\n") if t else []

    lines = []
    buf = []

    def flush():
        piece = "".join(buf)
        piece = re.sub(r"\s+", " ", piece).strip()
        if piece:
            lines.append(piece)
        buf.clear()

    for c in li.children:
        if isinstance(c, str):
            buf.append(c)
        elif c.tag in block_tags:
            flush()
            if c.tag in ("ul", "ol"):
                sub = []
                render_list(c, sub, c.tag == "ol")
                if sub:
                    lines.extend(sub[0].split("\n"))
            else:
                t = inline(c)
                if t:
                    lines.append(t)
        elif c.tag in SKIP:
            continue
        else:
            buf.append(inline(c))
    flush()

    if not lines:
        return []
    first = lines[0]
    rest = []
    for x in lines[1:]:
        if re.match(r"^(?:[-*]|\d+\.)\s", x):
            rest.append("  " + x)
        else:
            rest.append(x)
    return [first] + rest


def render_card(div, out):
    tag = ""
    for c in div.children:
        if isinstance(c, Node) and "tag" in c.cls.split():
            tag = text_of(c).strip()
    if tag:
        out.append("*%s*" % tag)
    for c in div.children:
        if not isinstance(c, Node):
            continue
        if "tag" in c.cls.split():
            continue
        if c.tag == "h3":          # 卡片内的标题与章节标题重复，跳过
            continue
        render_block(c, out)


def render_cmp(div, out):
    for c in div.children:
        if not isinstance(c, Node):
            continue
        if "bad" in c.cls.split() or "good" in c.cls.split():
            label = ""
            for s in c.children:
                if isinstance(s, Node) and "lbl" in s.cls:
                    label = text_of(s).strip()
                    break
            if label:
                out.append("**%s**" % label)
            for s in c.children:
                if isinstance(s, Node) and "lbl" not in s.cls:
                    render_block(s, out)
        else:
            render_block(c, out)


def render_block(n, out):
    t = n.tag
    cls = n.cls

    if t in SKIP:
        return
    if "backtop" in cls.split():
        return

    if t == "header" and "cover" in cls:
        h1 = next((c for c in n.children if isinstance(c, Node) and c.tag == "h1"), None)
        kicker = next((c for c in n.children if isinstance(c, Node) and "kicker" in c.cls), None)
        if h1:
            title = inline(h1).replace("  \n", " —— ").strip()
            title = re.sub(r"\s+", " ", title)
            out.append("# " + title)
        if kicker:
            out.append("*%s*" % text_of(kicker).strip())
        return

    if t == "nav":
        h2 = next((c for c in n.children if isinstance(c, Node) and c.tag == "h2"), None)
        if h2:
            out.append("## " + text_of(h2).strip())
        # 索引项在 <ol> 里，不是 nav 的直接子节点
        lst = next((c for c in n.children if isinstance(c, Node) and c.tag in ("ol", "ul")), None)
        if lst is not None:
            render_list(lst, out, lst.tag == "ol")
        return

    if t == "h1":
        out.append("# " + inline(n))
        return
    if t == "h2":
        if "chap" in cls:
            num = ""
            for c in n.children:
                if isinstance(c, Node) and "num" in c.cls:
                    num = text_of(c).strip()
            full = re.sub(r"\s+", " ", inline(n)).strip()
            rest = full[len(num):].strip() if num and full.startswith(num) else full
            if num and rest:
                # 「第 4 章 · 实操」这类带说明的编号用冒号接标题更顺
                sep = "：" if "·" in num else " "
                out.append("## " + num + sep + rest)
            else:
                out.append("## " + full)
        else:
            out.append("## " + inline(n))
        return
    if t == "h3":
        out.append("### " + inline(n))
        return
    if t == "h4":
        out.append("#### " + inline(n))
        return

    if t == "p":
        s = inline(n)
        if s:
            out.append(s)
        return

    if t == "blockquote":
        inner = []
        for c in n.children:
            if isinstance(c, Node) and c.tag == "p":
                inner.append(inline(c))
        out.append(quote("\n".join(inner)))
        return

    if t == "pre":
        code = text_of(n).strip("\n")
        out.append("```\n" + code + "\n```")
        return

    if t in ("ul", "ol"):
        render_list(n, out, t == "ol")
        return

    if t == "table":
        render_table(n, out)
        return

    if t == "figure":
        if "visual" in cls.split():
            render_visual(n, out)
        elif "shot" in cls.split():
            render_shot(n, out)
        return

    if t == "div":
        cs = cls.split()
        if "tw" in cs:
            walk_children(n, out)
        elif "opstep" in cs:
            render_opstep(n, out)
        elif "note" in cs:
            render_note(n, out)
        elif "fail" in cs:
            render_fail(n, out)
        elif "keyline" in cs:
            out.append(quote("**一句话记住**\n\n" + inline(n)))
        elif "analogy" in cs:
            out.append(quote("**打个比方**\n\n" + inline(n)))
        elif "cmp" in cs:
            render_cmp(n, out)
        elif any(x.startswith("c-") for x in cs) or "card" in cs:
            render_card(n, out)
        elif "diagram-scroll" in cs or "visual-title" in cs:
            return
        elif "lbl" in cs:
            out.append("**%s**" % text_of(n).strip())
        else:
            walk_children(n, out)
        return

    walk_children(n, out)


def main():
    html = io.open(SRC, encoding="utf-8").read()
    body_start = html.find("<body")
    body_end = html.find("</body>")
    body = html[body_start:body_end]

    p = Builder()
    p.feed(body)

    out = []
    for c in p.root.children:
        if isinstance(c, Node):
            render_block(c, out)

    md = "\n\n".join(x for x in out if x and x.strip())
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"

    head = (
        "<!-- 本文件由教程 HTML 转换而来。图片放在 images/ 目录，"
        "移动本文件时请连 images 文件夹一起复制。 -->\n\n"
    )
    io.open(DST, "w", encoding="utf-8").write(head + md)

    print("字符数", len(md))
    print("行数", md.count("\n") + 1)
    print("图片引用", len(re.findall(r"!\[", md)))
    print("配图位", md.count("【配图位"))
    print("表格", md.count("| --- |"))
    print("代码块", md.count("```") // 2)
    print("残留 8D", md.count("8D"))
    print("残留标签", len(re.findall(r"</?(div|span|figure|p|table|svg)[ >]", md)))


if __name__ == "__main__":
    main()
