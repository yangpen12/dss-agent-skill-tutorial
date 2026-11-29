# DSS 平台智能体与 Skill 构建教程

面向 Fab 厂员工的培训材料，讲解 Agent、Skill、MCP、系统提示词、大语言模型五个概念及其配合方式，以及在 DSS 平台上创建、优化智能体与 Skill 的操作路径。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| `DSS-智能体与Skill构建教程.md` | 主稿，便于编辑与提交修改 |
| `DSS-智能体与Skill构建教程.docx` | Word 版，用于审阅批注与内部流转 |
| `DSS-智能体与Skill构建教程.html` | 单文件网页版，九张图解内联，浏览器直接打开 |
| `images/` | 九张 SVG 图解导出的 PNG，供 md 与 docx 引用 |
| `convert_md.py` | HTML → Markdown 转换脚本 |
| `convert_docx.py` | HTML → Word 转换脚本 |

## 内容结构

1. 设备异常初判：典型场景与任务拆解
2. 五个概念，和它们怎么配合
3. 六个场景：判断该建 Agent 还是 Skill
4. 实操：创建一个智能体
5. 实操：编写一个 Skill
6. 优化系统提示词：从「能看」到「能用」
7. 优化智能体与 Skill：从单次可用到持续可用
8. 附录：配图总清单

## 修改流程

以 HTML 为源稿，改完后运行脚本同步另外两种格式：

```bash
python convert_md.py
python convert_docx.py
```

`convert_docx.py` 依赖 `tencent_docx`，需在提供该库的环境中运行。

## 待补内容

文档中留有 7 处平台截图占位，标记为 `【配图位 图 x-x】`，每处附有「拍什么 / 画面须含 / 标注要求」三条说明，按此拍摄后替换即可。

## 注意

`images/` 需与 `.md` 一同移动，否则图片无法显示；`.docx` 中的图片已内嵌，不受影响。
