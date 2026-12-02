# 练题台 · Better CP Learner

记录算法刷题过程的桌面工作台。洛谷 + Codeforces 两边数据收在一处，看得见进度、弱点、比赛和每一天。

![概览](docs/shots/overview.png)

## 它能做什么

**概览** —— 一年热力图、今天做了几题、连续多少天、累计坐了多少小时。时长由提交时间戳推算（两个 OJ 都只给提交时刻），界面上标着「推算」，不装成精算。

**题单** —— 仿洛谷的两层结构：卡片墙 + 详情页。跟洛谷原生题单的区别是可以建任意多个、每个装任意多题，不受官方那 20 个的限制。每道题记最后一次提交状态（AC / WA / TLE / RE）和难度。点任意一行在浏览器打开题目。

![题单](docs/shots/trainings.png)

**比赛** —— 洛谷和 Codeforces 的赛程排在一起，按天分组，界面上有倒计时。可以给某场设提醒，到点会弹系统通知（窗口最小化到托盘也照样弹）。

![比赛](docs/shots/contests.png)

**弱点** —— 雷达图，维度不固定，有几个知识点就画几边形。越靠内越是你的弱项。

![弱点](docs/shots/weakness.png)

**记录** —— 全部提交，可以按 OJ、按状态、按题号搜索。

## 界面

浅色主题，白底灰线，强调色只有一种蓝。窗口关掉会缩到系统托盘继续跑，这样比赛提醒不会断——要彻底退出就右键托盘图标选「退出」。

## 安装

### 直接用现成的

去 [Releases](https://github.com/BQOvO/Better-CP-Learner/releases) 下载最新的 `CPPLearner-x.y.z-windows-x64.zip`，解压，双击 `CPPLearner.exe`。

不用装 Python，不用装运行库。

### 从源码跑

```bash
git clone https://github.com/BQOvO/Better-CP-Learner.git
cd Better-CP-Learner
pip install -r requirements.txt
python main.py
```

要求 Python 3.10+。窗口大小、显示缩放都需要系统里有 `Microsoft YaHei UI`（Windows 自带）。

## 第一次用

1. 打开「设置」页
2. 填 Codeforces 用户名 —— 这部分是公开数据，不用登录
3. 点「登录洛谷」，在弹出的窗口里正常登录
4. 回主界面，点右上角「同步数据」

洛谷没有公开接口，提交记录必须带登录凭证。登录窗口是软件自己内嵌的浏览器，登录态存在软件自己的目录里，**不会去读你系统浏览器的数据**，跟你的 Edge 完全隔离。

登录态过期了会有提示，重新登一次就行。

## 数据存在哪

```
C:\Users\<你>\AppData\Local\Better CP Learner\
├── learner.db          数据库（题目、提交、题单）
├── browser\            洛谷登录态
└── logs\app.log        日志
```

放在用户目录而不是程序目录，一是避开 Program Files 的写权限问题，二是重装程序数据不会丢。想备份就复制整个文件夹。

## 更新

「设置」页有「检查更新」，从 GitHub Releases 拉最新版，下载、校验、自动替换、重启。

更新包用 PyInstaller 打，zip 里的结构是「解压后直接就是 exe 目录」，所以更新器直接覆盖原目录就行。

## 自己打包

```bash
py scripts/build.py --release
```

产出：

```
dist/CPPLearner/CPPLearner.exe              可直接运行的目录
dist/CPPLearner-<版本>-windows-x64.zip      可传到 GitHub Release 的包
```

`--no-deploy` 跳过往 `E:\CPPLearner-BQ` 拷贝那步。

体积大概 150~200MB，主要是 QtWebEngine（登录洛谷必须用）。想去掉的话洛谷功能会残废。

## 项目结构

```
app/
├── config.py           路径、常量、配色表
├── core/
│   ├── models.py       Problem / Submission / Contest / Training
│   ├── parser.py       从粘贴文本里认题号
│   ├── syncer.py       两个 OJ 的同步流程
│   └── timeest.py      从提交时间戳推算时长
├── sources/
│   ├── codeforces.py   CF 公开 API
│   ├── luogu.py        洛谷（解析页面里的 lentille-context）
│   └── http.py         统一 UA、重试
├── storage/store.py    SQLite
├── update/updater.py   从 GitHub Releases 检查与安装
└── ui/
    ├── mainwindow.py   主窗口
    ├── theme.py        配色与样式表
    ├── widgets/        自绘图表（热力图、雷达、折线、柱状）
    └── pages/          六个页面
```

图表全用 `QPainter` 自绘，不引 matplotlib / pyecharts —— 那些打包进去体积翻倍，而且这些图用不着它们。

## 已知的限制

- **洛谷的题名**：不登录时拿不到（题面在 `translations` 里），所以没登录时题单里的题只有题号。登录后就正常了。
- **时长是推算的**：同一天相邻提交间隔 25 分钟内算一段，单条至少 3 分钟。误差大概 ±15%，界面上标了。
- **洛谷判题状态**：靠页面里的提交列表，如果洛谷改版就得跟着改解析。
- **比赛提醒**：目前是软件开着的时候提醒，关掉就没声音。

## 许可

**GNU Affero 通用公共许可证 3.0（AGPL-3.0）**

这是最严格的那一类 copyleft 协议。简单说：

- 你可以随便用、随便改、随便分发，甚至商用
- 但**改了就必须公开源码**，而且改过的版本也得继续用 AGPL
- **网络服务也算分发**——如果你把它改成网页服务让别人用，那些人也得能拿到源码

选它是因为这个项目用了别人的公开数据（洛谷、Codeforces），也该对等地把自己的东西交出去。

完整条款见 [LICENSE](LICENSE)。
