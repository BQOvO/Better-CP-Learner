# Better CPP Learner

管算法题单的桌面工具。洛谷 + Codeforces 的数据收在一处，题单想建多少建多少。

![概览](docs/shots/overview.png)

**为什么有这个**：洛谷题单一个最多 50 题、最多 20 个，不够用。

## 装

去 [Releases](https://github.com/BQOvO/Better-CP-Learner/releases) 下最新的 `BCL-x.y.z-windows-x64-setup.exe`，双击装。

装到 `%LOCALAPPDATA%\Programs\Better CPP Learner`，不用管理员权限。

从源码跑：

```bash
pip install -r requirements.txt
python main.py
```

## 第一次用

1. 打开「设置」页
2. 填 Codeforces 用户名（公开数据，不用登录）
3. 洛谷那块粘 cookie
4. 回主界面等几秒

### 洛谷 cookie 怎么拿

1. Edge 打开 www.luogu.com.cn，确认右上角是你的用户名
2. 按 F12
3. 切到「网络 / Network」，按 F5 刷新
4. 点第一条请求，右边找「请求标头」里的 `Cookie` 那一行
5. 右键 → 复制值
6. **立刻**切回设置页粘上，点「保存并验证」

整行粘就行，程序自己挑，不用管是哪个值。也能只粘 `__client_id`。

**拖久了会失效**，所以复制完马上粘。别用控制台的 `document.cookie`——`__client_id` 是 httponly，JS 读不到。

## 题单

![题单](docs/shots/trainings.png)

**建**：左上角「+ 新建题单」。也可以「导入洛谷题单」把官方的搬进来。

**加题**：进题单点「批量添加」，粘题号或链接，空格/逗号/换行分开都行。

支持的写法：

```
洛谷      P1328  B2001  P1055
洛谷链接  luogu.com.cn/problem/P1035
CF        1921C  1850F2  1921/C
CF 链接   codeforces.com/.../problem/1921/C
```

CF 的题号就是「比赛号 + 题目字母」。注意 `CF1921C` 会被当成洛谷的搬运题，想加 CF 原生题就用 `1921C`。

**整理**：

- 顶上可以按「全部 / 进行中 / 已完成」筛，也能按来源分组
- 右边下拉可以按名称、题数、进度排
- 「批量管理」进多选，能批量删或批量改分类

**详情页**：

![题单详情](docs/shots/training-detail.png)

- 按状态筛题（还没做 / 在较劲 / 过了）
- 「下一题 →」跳第一道没过的
- 每行「标过了」——不开浏览器、不等同步也能记
- 点 ✎ 写思路

「标过了」写的是手动记录，不碰同步数据。

## 做题

点题目直接用你的浏览器打开。油猴脚本、扩展、登录态都是现成的那套。

刚 AC 完切回来就能看见——软件每 5 秒自己看一眼有没有新提交，不用点同步。

## 打卡

![概览](docs/shots/overview.png)

概览上四个数：过了多少题、做过多少、提交多少次、通过率。

热力图是过去一年，一格代表那天过了几道不同的题。

## 模板

![模板](docs/shots/templates-whale_dark.png)

赛场速查用的那张纸。左边写 Markdown，右边实时看效果，写的时候就是打印出来的样子。

只有一份文件——上赛场你翻的是一张纸，不是一堆文件夹。平时不用管它叫什么，
**导出时才问文件名**（`Ctrl+E`）。

工具栏能插常用格式：粗体、斜体、删除线、下划线、行内代码、高亮、一到三级标题、
列表、待办、引用、代码块、表格、分隔线、链接。同样的按钮再点一次取消，
`## 标题` 上点「有序列表」会变成 `1. 标题` 而不是 `1. ## 标题`。

C++ 代码块带语法着色，翻板子时一眼能找到要的那段。

想在某处强行换页，点工具栏那个两张纸的按钮（`Ctrl+Enter`），插一行 `<!-- pagebreak -->`。**连按两次就是留一整张空白页**，页码照样占着，以后往里补东西。它不会插进代码块中间——光标在 ``` 里按下去，会自己跳到围栏外面再插。

右边是纸，不是面板：一页一张 A4，纸底印页号，底下那条栏报「当前页 / 总页数」，能敲页码直接跳，也有上一页下一页。纸默认按栏宽自动缩，`Ctrl+滚轮` 或者底下的 `+` `−` 手动缩放，点百分比回到自动。

**导出的 `.md` 拿去别的编辑器能看**：`==高亮==` 会转成 `<mark>`（GitHub、VS Code、
Typora 都认），代码块里的 `==` 一个都不动。有非标准写法时先弹框告诉你哪几行，
让你选转不转。

## 其他页面

- **比赛**：洛谷和 CF 的赛程，可以设提醒，到点右下角弹窗 + 任务栏闪
- **知识点**：每个知识点做过多少题、真实 AC 率多少
- **记录**：全部提交。「按题目」视图能看每道题试了几次

## 题包

设置页可以导出/导入 `.cplpack.json`，用来备份进度或者跟别人交换。

**最小的包**只写题目就行：

```json
{
  "format": "cpl-pack",
  "version": 1,
  "problems": [
    {"oj": "luogu", "local_id": "P1000"},
    {"oj": "codeforces", "local_id": "1921C"}
  ]
}
```

**带进度的**再加一段：

```json
{
  "format": "cpl-pack",
  "version": 1,
  "name": "深基第三章",
  "problems": [
    {"oj": "luogu", "local_id": "P1000", "title": "超级玛丽游戏",
     "difficulty": "入门", "tags": ["字符串"]}
  ],
  "progress": [
    {"pid": "luogu-P1000", "status": "ac", "day": "2026-12-01"}
  ]
}
```

`problems` 里必填的只有 `oj` 和 `local_id`，其他（`title` / `difficulty` / `tags` / `note`）都可以省。

`progress` 里 `status` 有四种：`ac` 过了、`upsolved` 事后补的、`attempted` 试过没过、`todo` 打算做。`day` 不写就算今天。

**导入不覆盖**：本地有的题跳过，进度同一天同一状态跳过。只补缺的。

## 界面

四套主题：浅色、深色、蓝色大肥鱼、蓝色大肥鱼·深。

![蓝色大肥鱼](docs/shots/theme-whale.png)

界面缩放 100% / 110% / 125% / 150%。

窗口没系统标题栏，自己画的。关掉会缩到托盘继续跑（比赛提醒不会断），彻底退出右键托盘图标。

## 数据在哪

```
C:\Users\<你>\AppData\Local\Better CPP Learner\
├── learner.db          数据库
├── browser\            洛谷登录态
└── logs\app.log        日志
```

重装、卸载都不动这个目录。想备份就整个复制走。

## 打包

```bash
py scripts/build.py --release
```

出 `dist/BCL/`（可直接运行的目录）和 `dist/BCL-<版本>-windows-x64-setup.exe`。

要打安装包得先装 [Inno Setup](https://jrsoftware.org/isinfo.php)。

打包后自检内嵌浏览器：

```bash
set BCL_SELFTEST=webengine
BCL.exe
```

结果写到 `%TEMP%\bcl-selftest.txt`。

## 许可

AGPL-3.0。
