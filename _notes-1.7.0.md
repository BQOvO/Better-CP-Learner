## Better CPP Learner 1.7.0

这一版只有一件事：**模板页的编辑区能直接写 HTML 了。**

你贴进来的 `<div style="...">`、`<table>`、`<span style="color:red">`，现在预览里是画出来的样子，导出的 PDF 一样。以前它们是一行一行的字面量，看着像代码，其实谁也不认。

### 认哪些

**块级**：`div` `p` `section` `article` `center` `blockquote` `figure` `details` `pre` `hr` `h1`–`h6` `ul` `ol` `li` `dl` `dt` `dd` `table` `thead` `tbody` `tr` `td` `th`。

**行内**：`span` `b` `strong` `i` `em` `u` `s` `del` `ins` `mark` `code` `kbd` `sub` `sup` `small` `big` `font` `abbr` `q` `cite` `var` `a` `br`。

**属性**：`style`（颜色、字号、对齐、宽高、底色、边框、内边距）、`color`、`face`、`size`、`align`、`width`、`height`、`border`、`cellpadding`、`cellspacing`、`colspan`、`rowspan`、`bgcolor`、`href`、`title`。

### 不认的

`<script>` `<style>` `<iframe>` `<object>` `<embed>` `<svg>` `<math>` `<textarea>`——**连内容一起删**，不是留着文字。所以从网页上整段复制下来的东西，脚本和样式表不会变成正文里的一大坨乱码。

`javascript:` 的链接直接丢掉，剩个纯文字。

### 盒子为什么会被换掉

Qt 的富文本引擎认 `margin`，**不认 `padding`，也不认 `border`**。一张卡片你写 `padding:14px;border:2px solid #ccc`，直接喂给 Qt 会变成贴着左边一排字，边上一根线都没有。

所以带内边距或边框的块会被翻译成一个单格表格——`cellpadding` 和 `td` 上的 `border` 它是认的。翻译发生在你写的内容之外，编辑器里的源码一个字符不动，只有预览和导出走这条路。

代价是圆角、阴影、渐变、flex 这些依然画不出来。那些不是「没实现」，是 Qt 的排版器里根本没有这个概念。想做出圆角卡片，现在做不到。

### 安全的那一半

标签走白名单，属性也走白名单，其余一律剥掉。不白名单的标签不是「原样输出」而是整段删除——包括里面包的文字。这是故意的：从别的网站复制过来的东西带着 `onclick`、带着 `style="position:fixed"`，留着它们等于把一个网页塞进你的板子里。

### 顺带

- HTML 块不会被自动分页从中间劈开，跟代码块一个待遇。
- 行内代码里的 `<b>` 保持字面量——写 `` `<div>` `` 是想展示这串字符，不是想让它变成标签。
- 一行 `a < b 并且 c > d` 不会被当成标签吞掉。
- 没配对的带属性标签（比如孤零零一个 `<span style="x">`）会按原样显示，不会让后面整段文字都跟着变色。

### 安装

下载 `BCL-1.7.0-windows-x64-setup.exe`，双击装。不需要管理员权限。
