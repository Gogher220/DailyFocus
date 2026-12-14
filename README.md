# DailyFocus：从 Notion 日历到置顶计划

> **让 Notion 里的计划不再沉睡在标签页深处——读取、整理并自适应排布你的 Notion 日程，实时置顶在电脑桌面与手机主屏之上。**

**DailyFocus** 是一套轻量、高颜值的 **「Notion 自适应日程排布 Skill + Windows 桌面强置顶组件 + Android 原生桌面小组件/全局置顶悬浮窗」** 开源方案。

它旨在解决一个极高频的痛点：我们在 Notion 里建了完善的课程表、项目库、阅读清单与待办事项，但真正投入学习或工作时，浏览器标签页一关就会忘记时间边界。**DailyFocus** 将你自己的 Notion 数据库与固定课表整合为**零冲突时间块**，并在电脑与手机双端实时置顶呈现三件最关键的事：
1. **今天要做的全部事情**（带分类色彩、完成度与阶段里程碑倒数）
2. **此刻正在做的事情 + 它持续时间的终末**（`至 HH:MM 结束`，精确到秒的剩余倒计时与进度条）
3. **下一件要做的事情 + 它持续时间的始终**（`始终：HH:MM – HH:MM` 与距开始倒计时）
4. **双端每日同步励志语录**（精选金斯伯格 RBG、斯嘉丽·奥哈拉、玛丽·居里、大卫·希尔伯特、理查德·费曼、阿尔贝·加缪等 45 条「坚韧前行 · 相信未来 · 纯粹求知」中英双语箴言，每日 `00:00` 双端自动同步焕新）

> **项目阶段定位（v1.0）**：早期版本专注于 **「读取和整理 Notion 内容、进行零冲突自适应排布，并在双端置顶呈现」**——完全尊重并复用你现有的 Notion 数据库结构，零侵入、不改乱原表；后续版本将逐步引入双向状态写回、专注番茄统计等进阶能力。

---

## 一、界面预览

| Windows 桌面完整置顶面板 | Windows 精简置顶浮条模式 (`▬`) |
| :---: | :---: |
| ![DailyFocus 完整置顶面板](docs/images/desktop-full.png) | ![DailyFocus 精简置顶浮条](docs/images/desktop-mini.png) |

---

## 二、整体工作流架构

```mermaid
flowchart LR
    subgraph UserNotion["你的 Notion 与日历生态"]
        DB1["任意 Notion 数据库<br/>(学习 / 科研 / 工作 / 生活)"]
        ICS["固定课表与例会<br/>(Outlook / Google / 教务 ICS)"]
    end

    subgraph AdaptiveLayer["自适应读取与排布层"]
        SKILL["Notion Skill<br/>dailyfocus-notion-planner<br/>(读取盘点 → 约束对齐 → 零冲突排布)"]
        DISC["Notion Search API 自动发现<br/>(免填数据库 ID · 自动语义配色)"]
    end

    subgraph PinnedClients["双端实时置顶呈现 (同源每日语录)"]
        PC["Windows 电脑端 (.exe)<br/>Win32 HWND_TOPMOST 全局置顶<br/>完整面板 + 精简浮条 + 扫码同步服务"]
        MOB["Android 手机端 (.apk)<br/>① 4x3 桌面原生小组件<br/>② 跨应用全局悬浮置顶胶囊<br/>③ 锁屏与通知栏静音常驻"]
    end

    DB1 <-->|"读取整理 & 自适应排块"| SKILL
    ICS --> SKILL
    DB1 -->|"填入 Token 自动识别全部日历库"| DISC
    ICS --> DISC
    SKILL -->|"导出 schedule.json (5s 热加载)"| PC
    DISC --> PC
    DISC -->|"5G 直连同步"| MOB
    PC <-->|"同 Wi-Fi 扫码双向同步 / 私密 Gist 云中继"| MOB
```

---

## 三、核心特性

- **零配置自动发现你的 Notion 数据库（无需手查 32 位数据库 ID）**：
  无论你有 1 个还是 8 个 Notion 数据库，只要包含 `Date`（日期）属性并在数据库右上角 `Connections` 授权你的 Integration，**电脑端与手机端填入 `ntn_...` Token 后均会自动搜索识别全部数据库、自动匹配日期列与标题列，并根据库名语义自动分配低饱和和谐莫兰迪配色**。
- **开箱即用的自适应排程 Notion Skill（`skills/dailyfocus-notion-planner`）**：
  同时兼容 **Notion 官方 Skills 导入**（已打包好 `releases/dailyfocus-notion-skill.tar.gz`）与 **Claude Code / Antigravity / Cursor / Codex** 本地技能目录。支持按个人餐休底线、天气动态变化、截止日期先后与微习惯粒度进行零重叠时间块排布。
- **电脑端底层强置顶与防误触设计（Windows `.exe`）**：
  - 原生 Win32 `SetWindowPos(HWND_TOPMOST)` 强置顶 + 3 秒防掉置顶巡检守护（始终浮于浏览器、IDE、PDF 阅读器上方，且不抢打字焦点）；
  - 支持 `Ctrl+P` 一键切换置顶、右键 **`🔒 锁定窗口位置`** 防误触拖动、四档透明度调节与 **`▬` 单行精简浮条模式**。
- **手机端三种原生置顶形态（Android `.apk`，仅 ~125 KB 零臃肿）**：
  - **🧩 主屏原生小组件（`AppWidgetProvider`）**：4×3 可自由拉伸，桌面直接查看此刻终末、下一件始终、今日进度与每日名言，带桌面一键 `↻ 同步` 按钮；
  - **📌 跨应用全局悬浮窗置顶（`TYPE_APPLICATION_OVERLAY`）**：可在微信、B 站、文献阅读器等任意手机 App 上方置顶悬浮，支持自由拖动与「胶囊态 / 展开卡片态」轻点切换；
  - **🔔 锁屏与通知栏常驻置顶**：静音固定于锁屏与下拉通知栏首条。
- **双端同源每日励志名言引擎**：
  内置 `data/quotes.json`（45 条精选双语箴言），采用日期确定性轮换算法，**即使双端完全离线，每天零点也会自动切换至同一条新语录**；支持随时编辑 JSON 打造你的私人精神曲库。

---

## 四、快速上手说明（3 分钟连接你自己的 Notion）

### 1. 下载或运行程序
- **直接运行发布包（推荐，免装 Python / Android 环境）**：
  前往仓库 **[Releases](../../releases)** 页面（或 `releases/` 目录）下载：
  - 电脑端：`DailyFocus-Windows-x64.exe`（双击即用，同级自动生成便携数据目录 `DailyFocus_Data/`，内置随当前日期动态对齐的体验示例日程）
  - 手机端：`DailyFocus_Mobile.apk`（发送至安卓手机直接安装，体积约 `125 KB`）
- **或从源码直接运行（电脑端）**：
  ```bash
  git clone https://github.com/Gogher220/DailyFocus.git
  cd DailyFocus
  pip install -r requirements.txt
  python -m src.main
  ```

### 2. 三步连接你自己的 Notion（无需手动填写数据库 ID）
1. **创建专属 Integration Token**：
   浏览器打开 [https://www.notion.so/profile/integrations](https://www.notion.so/profile/integrations) → 点击 **New integration**（类型选 Internal，名称如 `DailyFocus`）→ 复制生成的 **`Internal Integration Secret`**（以 `ntn_` 或 `secret_` 开头）。
2. **授权你要展示的 Notion 数据库**：
   打开你自己的 Notion 任务库 / 学习计划库 / 个人生活库（可授权多个，只需表内含有一个 **Date 日期属性**）→ 点击页面右上角 **`···` → `Connections`（连接）** → 搜索并勾选刚才创建的 `DailyFocus`。
3. **自动发现并同步**：
   - **电脑端**：点击 `DailyFocus` 右上角 **`⚙` → `接入 Notion`** → 粘贴 Token → 点击 **`🔍 自动发现数据库`**（即可看到已识别的全部数据库与日期列）→（可选）在下方粘贴 Outlook / Google Calendar / Apple / 飞书 / 学校教务系统的 `.ics` 课表订阅链接 → 点击 **「保存并生效」**！
   - **手机端**：既可在同一 Wi-Fi / 手机热点下点击电脑端右上角 **`📱`** 扫码与电脑端双向同步；也可在手机端右上角 **`⚙`** 直接粘贴同一个 Notion Token，在 5G 网络下独立自动发现并拉取你的全部 Notion 日程！

### 3. 安装并使用 Notion Skill 进行 AI 自适应排程
当你希望让 AI 自动读取你 Notion 里的待办事项、结合你的作息习惯排好每天的时间块并同步到 DailyFocus 时：

- **方式 A：导入到 Notion 官方 Skills**
  将仓库中的 [`releases/dailyfocus-notion-skill.tar.gz`](releases/dailyfocus-notion-skill.tar.gz) 导入你的 Notion Skills 数据库（或将 [`skills/dailyfocus-notion-planner/SKILL.md`](skills/dailyfocus-notion-planner/SKILL.md) 复制为 Notion 页面并标记为 Skill）。
- **方式 B：安装到 Claude Code / Antigravity / Cursor / Codex**
  将 `skills/dailyfocus-notion-planner` 文件夹复制到你的 Agent Skills 目录：
  ```bash
  # Claude Code 示例
  cp -r skills/dailyfocus-notion-planner ~/.claude/skills/

  # Antigravity 示例
  cp -r skills/dailyfocus-notion-planner ~/.gemini/antigravity/skills/
  ```
- **方式 C：命令行独立发现、同步与时间冲突审计**
  ```bash
  # 1. 自动发现你已授权的所有 Notion 日历数据库
  python skills/dailyfocus-notion-planner/scripts/notion_sync_cli.py --token ntn_你的Token --discover

  # 2. 拉取全部日程写入 data/schedule.json 并自动执行零时间冲突审计
  python skills/dailyfocus-notion-planner/scripts/notion_sync_cli.py --token ntn_你的Token --sync --out data/schedule.json
  ```

### 4. 手机端开启小组件与全局置顶
安装 `DailyFocus_Mobile.apk` 后，主界面顶部提供三个原生置顶开关：
- 点击 **`🧩 添加桌面小组件`**（或长按手机桌面空白处 → 小组件 → 选择 `DailyFocus · 实时专注与语录`），即可把实时日程与每日语录固定在手机主屏；
- 点击 **`📌 全局悬浮置顶`**（首次按系统提示开启「显示在其他应用上层」权限），即可生成跨应用置顶悬浮胶囊：手指按住可任意拖动，轻点胶囊可在 **「单行倒计时胶囊」** 与 **「此刻 + 下一件 + 今日名言卡片」** 间展开/收起；
- 点击 **`🔔 通知栏常驻`**，即可在手机锁屏与通知栏首条静音展示当前任务与下一项安排。

---

## 五、自适应排布完整使用示例（Examples）

### 示例 1：期末备考 + 科研微习惯 + 生活底线自适应排布（学生 / 科研场景）

当你在 Notion 中有「学期课程复习」「科研安排」「个人生活」三个数据库，可在开启 `dailyfocus-notion-planner` 技能后直接对 AI 说：

```text
我和你复盘一下本周进度，请读取我的 Notion 日历数据库重新排布接下来三周的计划，并同步更新到 DailyFocus：
1. 【背诵类课程】上周没来得及开启，从本周一起从第 1 章开始按“两天一章”排在每晚 23:00–23:50，考前 3 天再集中全天冲刺；
2. 【专业核心课 A】从第 1 章开始，严格“隔一天”留出 2.5 小时完整时间块整理考点；【专业核心课 B】本周从第 2 章开始推进；
3. 【科研论文】主体写作已基本完成，取消原本大块写作时间，改为每天午休后用 25 分钟（12:35–13:00）跟进新消融实验即可；
4. 【生活与天气自适应】最近持续大雪，取消晚间户外夜跑，将 21:30–22:55 统一归并为晚间洗漱与身心休整；每天保留 1 小时午饭午休与 30 分钟晚饭；
5. 【硬截止日期】1月4日考背诵课、1月8日考核心课A、1月13日考核心课B与编程课，非紧急的新项目顺延到 1月14日考完次日启动。请保证不同类别配色和谐且 0 时间冲突。
```

**排布与置顶效果**：
- AI 会原地更新/创建无重叠的 `DATE_TIME` 时间块（例如每天 `11:30–12:30` 暖杏色午餐午休 → `12:35–13:00` 静谧蓝 25m 科研消融跟进 → `13:05–14:15` 鼠尾草绿编程实操 → `19:00–21:30` 考点整理 → `21:30–22:55` 洗漱休整 → `23:00–23:50` 两天一章带背 → `23:50–00:00` 每日复盘）；
- 导出后，电脑右上角置顶窗口与手机桌面小组件在 5 秒内同步显示当前所处时间块与精确结束倒计时。

---

### 示例 2：研发工程师 Sprint 深度工作与会议隔离（职场 / 开发者场景）

```text
请用 dailyfocus-notion-planner 读取我 Notion 里的「Sprint 任务板」与固定会议日历，排布本周执行计划：
1. 每个工作日上午没有固定会议的时段，优先锁定至少 2 小时连续的【深度编码】块，不塞零碎杂事；
2. 每天 12:00–13:15 锁定午餐与午休，17:30–18:00 锁定晚餐；
3. 每天下午 16:30–17:00 固定安排 30 分钟集中处理 Code Review 与消息回复；
4. 周六晚 19:30–21:30 安排一部电影，周日下午安排 2 小时技术书籍精读，其余时间留白。
```

---

### 示例 3：自定义你的每日励志名言库（`DailyFocus_Data/quotes.json`）

双端共享的名言库采用极简 JSON 数组格式（位于源码 `data/quotes.json` 或运行目录 `DailyFocus_Data/quotes.json`），你可以随时加入触动自己的句子，电脑端与手机端扫码同步后会自动对齐：

```json
[
  {
    "id": "q01",
    "theme": "坚韧前行",
    "zh": "为你所珍视的事物而奋斗，并用一种能让他人愿与你同行的方式去坚持。",
    "en": "Fight for the things that you care about, but do it in a way that will lead others to join you.",
    "author": "鲁斯·巴德·金斯伯格 (Ruth Bader Ginsburg)",
    "source": "哈佛大学拉德克利夫学院演讲 · 2015"
  },
  {
    "id": "q02",
    "theme": "相信未来",
    "zh": "毕竟，明天又是崭新的一天！无论今夜风雪多大，明天我总能找到办法。",
    "en": "After all, tomorrow is another day!",
    "author": "斯嘉丽·奥哈拉 (Scarlett O'Hara)",
    "source": "玛格丽特·米切尔《乱世佳人》(Gone with the Wind)"
  },
  {
    "id": "q03",
    "theme": "纯粹求知",
    "zh": "我们必须知道，我们必将知道。",
    "en": "Wir müssen wissen. Wir werden wissen. (We must know — we will know.)",
    "author": "大卫·希尔伯特 (David Hilbert)",
    "source": "哥尼斯堡演讲 · 1930"
  }
]
```

---

## 六、仓库目录结构与自行打包指南

```text
DailyFocus/
├── src/                                  # Windows 桌面端核心源码 (PySide6 + Win32 Topmost)
│   ├── main.py                           # 单实例入口与高 DPI 渲染配置
│   ├── widget.py                         # 无边框置顶主面板 + 精简浮条 + 语录卡片
│   ├── dialogs.py                        # Notion 自动发现设置面板 + 手机扫码同步面板
│   ├── sync_engine.py                    # Notion Search/Query 自动发现引擎 + RFC5545 ICS 解析
│   ├── mobile_bridge.py                  # 局域网双向同步 HTTP 服务 + APK 分发 + Gist 云同步
│   ├── scheduler.py                      # 实时「此刻 / 空档 / 下一件」秒级计算引擎
│   ├── quotes.py                         # 双端同源确定性每日语录引擎
│   └── qr_mini.py                        # 零外部依赖 ISO-18004 二维码渲染器
├── android_app/                          # Android 原生端源码 (纯原生 SDK 零第三方臃肿依赖)
│   ├── AndroidManifest.xml               # 小组件、前景置顶服务与悬浮窗声明
│   ├── res/                              # 深色圆角桌面小组件布局与矢量样式
│   └── java/io/github/dailyfocus/
│       ├── MainActivity.java             # 沉浸式主界面与原生 JS Bridge
│       ├── DailyFocusWidgetProvider.java # 手机桌面原生 AppWidgetProvider
│       ├── FloatingPinService.java       # 跨应用全局置顶悬浮窗 & 锁屏常驻通知服务
│       └── ScheduleEngine.java           # Android 原生端实时日程与语录计算引擎
├── mobile_web/
│   └── template.html                     # 手机端交互界面与 Notion 直连自动发现前端
├── skills/
│   └── dailyfocus-notion-planner/        # 通用自适应排程 Notion Skill 技能包
│       ├── SKILL.md                      # 技能核心指令规范 (兼容 Notion Skills & Claude/AGY)
│       ├── scripts/
│       │   ├── notion_sync_cli.py        # 命令行 Notion 自动发现、同步与零冲突审计工具
│       │   └── export_mcp_calendar.py    # Notion Calendar MCP 快照转换工具
│       └── references/
│           └── prompt-examples.md        # 多场景自适应排程提示词模板
├── data/
│   ├── schedule.json                     # 开箱即用动态今日体验日程（接入 Notion 后自动替换）
│   └── quotes.json                       # 45 条中英双语励志共鸣名言库
├── scripts/
│   ├── build_mobile_assets.py            # 构建手机端内置资源包
│   ├── build_android_apk.py              # 一键编译并签名 Android APK
│   └── generate_icon.py                  # 生成五色圆环专注图标 (.ico / .png)
├── releases/
│   ├── DailyFocus_Mobile.apk             # 封装好的通用版安卓安装包
│   └── dailyfocus-notion-skill.tar.gz    # 可直接上传 Notion Skills 的标准技能包
├── tests/
│   └── test_scheduler.py                 # 核心排程、语录轮换与配色单元测试
└── DailyFocus.spec                       # Windows 单文件 EXE PyInstaller 打包配置
```

### 从源码重新封装双端安装包
```bash
# 1. 运行单元测试
python -m unittest discover -s tests -v

# 2. 封装 Windows 单文件独立可执行程序 (输出至 dist/DailyFocus.exe)
pyinstaller --noconfirm --clean DailyFocus.spec

# 3. 封装并签名 Android 原生安装包 (需配置 JAVA_HOME 与 ANDROID_SDK_ROOT，输出至 releases/DailyFocus_Mobile.apk)
python scripts/build_android_apk.py
```

---

## 七、演进路线图（Roadmap）

- [x] **v1.0（当前版本 — 读取整理、自适应排布与双端置顶）**
  - 免配置自动发现任意用户的 Notion 日历数据库并自适应分配莫兰迪配色
  - 配套通用 `dailyfocus-notion-planner` Skill 实现零时间冲突排块与突发动态顺延
  - Windows `HWND_TOPMOST` 桌面置顶面板 / 精简浮条 + Android 桌面小组件 / 跨应用全局悬浮置顶
  - 电脑与手机每日自动同步更新中英双语励志语录
- [ ] **v1.1（双向状态写回）**：在桌面/手机端勾选完成 `✓` 或快速新增临时日程时，可选一键反向回写更新原 Notion 页面 `Status` 属性与新建数据库条目。
- [ ] **v1.2（专注计时与复盘周报）**：记录每个日程块的实际专注投入时长，周末自动向 Notion 生成「计划 vs 实际」可视化复盘小结。
- [ ] **v1.3（更多平台扩展）**：macOS 菜单栏置顶常驻端与 iOS WidgetKit 小组件适配。

---

## License

本项目基于 [MIT License](LICENSE) 开源，欢迎自由使用、改编与提交 PR！
