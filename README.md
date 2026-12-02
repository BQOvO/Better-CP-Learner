# 练题台 · Better CP Learner

记录算法刷题过程的桌面工作台。洛谷 + Codeforces 两边数据收在一处，看得见进度、弱点、比赛和每一天。

![概览](docs/shots/overview.png)

## 它能做什么

**概览** —— 一年热力图、今天做了几题、连续多少天、累计坐了多少小时。时长由提交时间戳推算（两个 OJ 都只给提交时刻），界面上标着「推算」，不装成精算。

**题单** —— 仿洛谷的两层结构：卡片墙 + 详情页。跟洛谷原生题单的区别是可以建任意多个、每个装任意多题，不受官方那 20 个的限制。每道题记最后一次提交状态（AC / WA / TLE / RE）和难度，点任意一行打开题目。

![题单](docs/shots/trainings.png)

**比赛** —— 洛谷和 Codeforces 的赛程排在一起，按天分组，界面上有倒计时。可以给某场设提醒，到点弹系统通知——窗口最小化到托盘也照样弹。

![比赛](docs/shots/contests.png)

**知识点** —— 按标签统计通过率，最上面就是总挂的那几类。点一个看具体题目。

![知识点](docs/shots/topics.png)

**记录** —— 全部提交，按 OJ、按状态、按题号筛选。用的是虚拟化渲染，五千条记录也只画看得见的十几行。

![记录](docs/shots/records.png)

## 界面

两套主题：浅色和深色，设置里点一下立刻换。

![深色主题](docs/shots/overview-dark.png)

界面缩放四档（100% / 110% / 125% / 150%），改完立刻生效，字太小可以放大。

窗口没有系统标题栏，自己画的。关掉会缩到系统托盘继续跑，这样比赛提醒不会断——要彻底退出就右键托盘图标选「退出」。

![设置](docs/shots/settings.png)

## 安装

去 [Releases](https://github.com/BQOvO/Better-CP-Learner/releases) 下载最新的 `CPPLearner-x.y.z-windows-x64-setup.exe`，双击安装。

装到 `%LOCALAPPDATA%\Programs\Better CP Learner`，**不需要管理员权限**。开始菜单会有快捷方式，卸载在系统「应用」里找得到。

不用装 Python，不用装运行库。

### 从源码跑

```bash
git clone https://github.com/BQOvO/Better-CP-Learner.git
cd Better-CP-Learner
pip install -r requirements.txt
python main.py
```

要求 Python 3.10+，系统里要有 `Microsoft YaHei UI`（Windows 自带）。

## 第一次用

1. 打开「设置」页
2. 填 Codeforces 用户名 —— 这部分是公开数据，不用登录
3. 点「登录洛谷」，在弹出的窗口里正常登录
4. 回主界面点右上角「同步数据」

### 洛谷登录的注意事项

洛谷没有公开接口，提交记录必须带登录凭证。登录窗口是软件自己内嵌的浏览器，登录态存在软件自己的目录里，**不会去读你系统浏览器的数据**。

**登录态会过期**，过期后设置页会显示「⚠ 凭据已失效」而不是「已登录」，同步失败时也会直接弹一个「去重新登录」。点「验证一下」可以随时确认还有没有效，失效了重新登一次就行。

设置页洛谷那一块有三个按钮：「登录 / 重新登录」「验证一下」「清除凭据」，不登录的时候后两个是灰的。

**可能被安全软件拦。** 内嵌浏览器会拉起一个 `QtWebEngineProcess.exe` 子进程，它没有代码签名，火绒这类国产杀软会拦它、弹窗要「通行密钥」。设置页最下面有「安全软件」那一块，点「检测并处理」，它会自动识别你装了什么、能自动加白的直接加，加不了的给你一步步的操作说明。

## 做题时怎么配合浏览器

**推荐：浏览器推送。** 在自己平常用的 Edge 里做题，装一个油猴脚本，AC 了自动推给练题台。

这条路的好处是**不用登录**。练题台在 `127.0.0.1` 上开一个小端口（默认 23334），脚本把提交结果 POST 过去。你用的是自己那套浏览器——油猴、扩展、登录态全都在，没有任何东西被搬进 Python 里。

怎么装：设置页 →「浏览器推送」→「保存脚本文件」，把 `.user.js` 拖进 Tampermonkey / Violentmonkey。装完在脚本菜单里填端口和 Token（设置页能复制）。

装好之后：
- 打开一道题，右下角出现「练题台」小方块
- 点「我 AC 了」，这条提交立刻进库，题单状态跟着变
- 点「记思路」，写下这题的关键点，存在题目上

也可以什么都不点——点题目之后，练题台把网址交给系统默认浏览器打开，自己不动。

（0.8.0 里试过一阵「分屏」——把练题台缩到左半边、浏览器摆右半边。用下来太吵，0.9.0 撤掉了。）

## 数据存在哪

```
C:\Users\<你>\AppData\Local\Better CP Learner\
├── learner.db          数据库（题目、提交、题单、设置）
├── browser\            洛谷登录态（内嵌浏览器的数据目录）
└── logs\app.log        日志
```

放在用户目录而不是程序目录，一是避开 Program Files 的写权限问题，二是重装或卸载程序都不会动它。想备份就复制整个文件夹。

## 更新

「设置」页有「检查更新」，从 GitHub Releases 拉最新的安装包，下载后调 `setup.exe /VERYSILENT` 静默安装，然后重启。

更新器优先挑 `-setup.exe`，找不到才退回 zip 解压（兼容老版本）。

## 自己打包

```bash
py scripts/build.py --release
```

产出：

```
dist/CPPLearner/CPPLearner.exe                     可直接运行的目录（378MB）
dist/CPPLearner-<版本>-windows-x64-setup.exe       安装包（106MB）
```

要打安装包需要先装 [Inno Setup](https://jrsoftware.org/isinfo.php)：`winget install JRSoftware.InnoSetup`。没装的话只会出 zip。

`--no-deploy` 跳过往 `E:\CPPLearner-BQ` 拷贝那步。

### 体积说明

378MB 里 `Qt6WebEngineCore.dll` 独占 195MB。这个删不掉——洛谷登录必须用它。

打包时做了几项瘦身：去掉 Qt 的多语言包、调试符号、QML 组件源码，但 **`Qt6Quick.dll` 和 `Qt6Qml.dll` 必须留着**，因为 QtWebEngine 的渲染层建立在 Qt Quick 之上，删了内嵌浏览器会静默起不来（不报错，就是白屏）。

### 打包后自检

```bash
set CPPLearner_SELFTEST=webengine
CPPLearner.exe
```

会验证内嵌浏览器是否正常：组件是否齐全、窗口能否构造、洛谷登录页能否加载。结果写到 `%TEMP%\cpplearner-selftest.txt`。改了打包配置后务必跑一次。

## 性能

跑了 `scripts/profile_perf.py` 量的（造 5000 条提交）：

| | 时间 | 控件数 |
|---|---|---|
| 概览 | 92 ms | 116 |
| 知识点 | 36 ms | 59 |
| 比赛 | 98 ms | 239 |
| 记录 | 25 ms | 24 |

全窗口 541 个控件，常驻内存约 148MB（其中 70MB 是 Qt 本身的固定开销）。

刷新页面不会漏内存——`clear_layout` 里有一步显式执行 `DeferredDelete`，少了它反复刷页面控件会一直累加。

## 项目结构

```
app/
├── config.py            路径、常量、配色表
├── selftest.py          打包后自检
├── core/
│   ├── models.py        Problem / Submission / Contest / Training
│   ├── parser.py        从粘贴文本里认题号
│   ├── syncer.py        两个 OJ 的同步流程
│   ├── timeest.py       从提交时间戳推算时长
│   └── antivirus.py     杀软识别与加白指引
├── sources/
│   ├── codeforces.py    CF 公开 API
│   ├── luogu.py         洛谷（含反爬挑战处理）
│   ├── luogu_tags.py    洛谷标签 id → 中文名
│   └── http.py          统一 UA、重试、去 BOM
├── storage/store.py     SQLite
├── update/updater.py    从 GitHub Releases 检查与安装
└── ui/
    ├── mainwindow.py    主窗口（无边框自绘）
    ├── theme.py         浅色/深色两套配色
    ├── scaling.py       界面缩放
    ├── state.py         全局状态
    ├── reminder.py      比赛提醒
    ├── widgets/         自绘图表 + 虚拟化列表
    └── pages/           六个页面
```

图表全用 `QPainter` 自绘，不引 matplotlib / pyecharts——那些打包进去体积翻倍，而且这些图用不着它们。

## 已知的限制

- **时长是推算的**：同一天相邻提交间隔 25 分钟内算一段，单条至少 3 分钟。误差大概 ±15%，界面上标了。
- **洛谷的提交记录要登录**：洛谷有反爬，有时会返回一段要求设置 cookie 的脚本，代码里会自动处理；但如果哪天洛谷改版，这部分得跟着改。
- **内嵌浏览器装不了 Chrome 扩展**：QtWebEngine 编译时没开扩展支持。要跑油猴，就用你自己的 Edge 打开题目——点题目走的正是系统浏览器。
- **比赛提醒**：软件开着才提醒，完全退出就没有了。
- **包体积**：378MB 压不下去，QtWebEngine 占大头。

## 开发笔记

几个踩过的坑，写在代码注释里了，这里提一下：

- **`setStyleSheet` 别逐控件用**：实测 200 个控件逐个设置是全局样式表的 3 倍时间和 26 倍内存。能走全局表就走全局表。
- **`deleteLater` 不会自动执行**：得显式 `sendPostedEvents(None, QEvent.DeferredDelete)`，否则反复刷新会漏内存。
- **字体别写回退链**：`"Microsoft YaHei UI", "Segoe UI", sans-serif` 这种会让 Qt 枚举系统 357 个字体族，首次渲染中文多吃 51MB。
- **裸 `QFrame { }` 选择器会污染子控件**：用 `#objectName` 精确匹配。

## 许可

**GNU Affero 通用公共许可证 3.0（AGPL-3.0）**

这是最严格的那一类 copyleft 协议。简单说：

- 你可以随便用、随便改、随便分发，甚至商用
- 但**改了就必须公开源码**，而且改过的版本也得继续用 AGPL
- **网络服务也算分发**——如果你把它改成网页服务让别人用，那些人也得能拿到源码

完整条款见 [LICENSE](LICENSE)。
