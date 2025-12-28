# AmEx 欢迎奖励监控系统设计方案

## 整体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        本地运行环境                              │
│                    (住宅宽带 / 手机热点)                         │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                      监控主程序 (Daemon)                         │
│  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────────┐  │
│  │ 调度器   │ →  │ 浏览器   │ →  │ 解析器   │ →  │ 通知 & 记录  │  │
│  │Scheduler│    │ Manager │    │ Parser  │    │ Dispatcher  │  │
│  └─────────┘    └─────────┘    └─────────┘    └─────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                                │
                ┌───────────────┼───────────────┐
                ▼               ▼               ▼
          ┌──────────┐   ┌──────────┐   ┌──────────┐
          │ Telegram │   │ 本地日志  │   │ 截图存档  │
          │   Bot    │   │  SQLite  │   │   PNG    │
          └──────────┘   └──────────┘   └──────────┘
```

---

## 模块分解

### 模块 1: 调度器 (Scheduler)

**职责**：控制检测频率，实现智能退避

```
状态机:

[空闲] ──定时触发──▶ [检测中] ──成功──▶ [分析结果]
  ▲                    │                    │
  │                    │失败                │
  │                    ▼                    ▼
  │              [错误恢复]           [决定下次间隔]
  │                    │                    │
  └────────────────────┴────────────────────┘
```

**检测间隔策略**:

| 情况          | 下次检测间隔      |
| ------------- | ----------------- |
| 正常 (< 200k) | 5-10 分钟 (随机)  |
| 发现 200k+    | 1-2 分钟 (加速)   |
| 发现 250k+    | 停止，等待用户    |
| 连续失败 3 次 | 30 分钟 (冷却)    |
| 被检测/403    | 2 小时 (深度冷却) |

---

### 模块 2: 浏览器管理器 (Browser Manager)

**职责**：管理 Chrome 生命周期，模拟真实用户

#### 启动流程

1. 检查 Chrome 进程残留 → 清理僵尸进程
2. 随机选择 User-Agent (从预设池)
3. 随机设置窗口大小 (1920x1080 / 1440x900 / ...)
4. 启动 undetected-chromedriver
5. 设置隐式等待 & 页面加载超时

#### 页面交互模拟 (反检测)

1. 访问 AmEx 首页 (不直接访问目标页)
2. 随机等待 2-5 秒
3. 模拟鼠标移动轨迹 (贝塞尔曲线)
4. 点击导航到信用卡页面
5. 随机滚动 (非匀速)
6. 到达目标页面，等待内容加载

#### 退出流程

1. 无论成功失败，必须执行 `driver.quit()`
2. 使用 context manager (`with` 语句) 确保资源释放
3. 检查并 kill 残留 chrome/chromedriver 进程

---

### 模块 3: 解析器 (Parser)

**职责**：提取积分数值，验证结果有效性

#### 多层解析策略

```
Layer 1: 正则表达式匹配 (现有 patterns)
    ↓ 失败
Layer 2: CSS 选择器定位关键元素
    ↓ 失败
Layer 3: XPath 备用路径
    ↓ 失败
Layer 4: 全文搜索数字 + 上下文验证
```

#### 结果验证

- 积分值是否在合理范围 (50,000 - 300,000)
- 页面是否包含 "Business Platinum" 关键词
- 是否出现错误页面 / 验证码 / 403
- 页面加载是否完整 (检查特定元素存在)

---

### 模块 4: 通知分发器 (Dispatcher)

**职责**：多渠道通知，本地记录

#### 通知触发条件

| 事件       | 动作                             |
| ---------- | -------------------------------- |
| 250k+ 发现 | 紧急通知 + 截图 + 保持浏览器打开 |
| 200k+ 发现 | 普通通知 + 截图                  |
| 正常检测   | 仅记录日志                       |
| 连续失败   | 警告通知                         |
| 脚本启动   | 启动确认                         |

#### Telegram 消息格式

```
🎯 AmEx 高额 Offer 发现!

💰 积分: 250,000
💳 卡片: Business Platinum
🕐 时间: 2025-12-27 14:32:05
🔗 链接: [点击申请]

[附带页面截图]
```

---

## 数据持久化设计

### SQLite 数据库结构

**表: check_history**

| 字段       | 类型     | 说明                   |
| ---------- | -------- | ---------------------- |
| id         | INTEGER  | 自增主键               |
| timestamp  | DATETIME | 检测时间               |
| max_offer  | INTEGER  | 发现的最高积分         |
| all_offers | TEXT     | JSON 格式所有积分      |
| status     | TEXT     | success/failed/blocked |
| error_msg  | TEXT     | 错误信息 (如有)        |
| screenshot | TEXT     | 截图文件路径           |
| page_hash  | TEXT     | 页面内容 hash (去重)   |

### 文件结构

```
amex-monitor/
├── stealth_main.py      # 主程序入口
├── config.yaml          # 配置文件 (Telegram token)
├── data/
│   ├── history.db       # SQLite 数据库
│   └── screenshots/     # 截图目录
│       ├── 2025-12-27_143205_250000.png
│       └── ...
└── logs/
    └── monitor.log      # 运行日志
```

---

## 完整工作流时序图

```
┌──────┐     ┌──────────┐     ┌─────────┐     ┌────────┐     ┌──────────┐
│ 定时  │     │ 浏览器    │     │ AmEx    │     │ 解析器  │     │ Telegram │
│ 触发  │     │ Manager  │     │ 网站    │     │ Parser │     │   Bot    │
└──┬───┘     └────┬─────┘     └────┬────┘     └───┬────┘     └────┬─────┘
   │              │                │              │               │
   │ 触发检测     │                │              │               │
   ├─────────────▶│                │              │               │
   │              │                │              │               │
   │              │ 启动 Chrome    │              │               │
   │              ├───────────────▶│              │               │
   │              │                │              │               │
   │              │ 模拟访问首页   │              │               │
   │              ├───────────────▶│              │               │
   │              │                │              │               │
   │              │ 导航到目标页   │              │               │
   │              ├───────────────▶│              │               │
   │              │                │              │               │
   │              │ 返回页面内容   │              │               │
   │              │◀───────────────┤              │               │
   │              │                │              │               │
   │              │ 截图保存       │              │               │
   │              ├────────────────┼──────────────┤               │
   │              │                │              │               │
   │              │ 传递 HTML      │              │               │
   │              ├────────────────┼─────────────▶│               │
   │              │                │              │               │
   │              │                │   提取积分   │               │
   │              │                │   验证结果   │               │
   │              │                │              │               │
   │              │                │  返回结果    │               │
   │◀─────────────┼────────────────┼──────────────┤               │
   │              │                │              │               │
   │ [如果 250k+] │                │              │               │
   ├──────────────┼────────────────┼──────────────┼──────────────▶│
   │              │                │              │    发送通知   │
   │              │                │              │    + 截图     │
   │              │                │              │               │
   │ 记录到数据库 │                │              │               │
   ├──────────────┤                │              │               │
   │              │                │              │               │
   │ 计算下次间隔 │                │              │               │
   ├──────────────┤                │              │               │
   │              │                │              │               │
   │              │ 关闭浏览器     │              │               │
   │              ├───────────────▶│              │               │
   │              │                │              │               │
   ▼              ▼                ▼              ▼               ▼
```

---

## 配置项设计

```yaml
# config.yaml

telegram:
  bot_token: 'your_bot_token'
  chat_id: 'your_chat_id'

monitoring:
  target_url: 'https://www.americanexpress.com/us/credit-cards/...'
  check_interval_normal: [300, 600] # 5-10 分钟随机
  check_interval_hot: [60, 120] # 发现 200k+ 后加速
  cooldown_on_error: 1800 # 出错后冷却 30 分钟
  cooldown_on_block: 7200 # 被封后冷却 2 小时

thresholds:
  alert_level_1: 200000 # 普通通知
  alert_level_2: 250000 # 紧急通知 + 保持浏览器

browser:
  headless: false # 住宅环境建议 false
  window_sizes:
    - [1920, 1080]
    - [1440, 900]
    - [1536, 864]

logging:
  level: INFO
  max_file_size: 10MB
  backup_count: 5
```

---

## 错误处理策略

| 错误类型        | 处理方式                     |
| --------------- | ---------------------------- |
| 网络超时        | 重试 1 次，失败则等待 5 分钟 |
| Chrome 崩溃     | 清理进程，立即重启           |
| 403 Forbidden   | 深度冷却 2 小时，通知用户    |
| 验证码/人机验证 | 截图通知，等待手动处理       |
| 页面结构变化    | 通知用户，继续尝试备用解析   |
| 解析无结果      | 保存 HTML 用于调试，继续运行 |

---

## 技术选型

| 组件         | 技术                          | 原因                   |
| ------------ | ----------------------------- | ---------------------- |
| 浏览器自动化 | undetected-chromedriver       | 绕过基础反爬检测       |
| 定时调度     | Python threading/schedule     | 轻量，无需额外依赖     |
| 数据存储     | SQLite                        | 单文件，无需数据库服务 |
| 通知         | python-telegram-bot           | 官方库，稳定可靠       |
| 配置         | PyYAML                        | 人类可读，易于修改     |
| 日志         | logging + RotatingFileHandler | 标准库，自动轮转       |

---

## 部署建议

### 推荐环境

- **最佳**: 家庭电脑 + 住宅宽带
- **次选**: 树莓派 + 4G/5G Dongle
- **备选**: 手机热点 + 笔记本

### 不推荐

- GitHub Actions (数据中心 IP 被封)
- Google Colab (会被强制断开)
- 云服务器 (数据中心 IP)

### 运行方式

```bash
# 前台运行
python stealth_main.py

# 后台运行 (Linux/Mac)
nohup python stealth_main.py > /dev/null 2>&1 &

# 使用 screen (推荐)
screen -S amex-monitor
python stealth_main.py
# Ctrl+A, D 分离
```

---

## 风险分析与修正方案

### 已识别的致命缺陷

原始设计存在三个关键问题，可能导致方案在实际对抗 AmEx/Akamai 风控时失效。

---

### 缺陷 1: IP 行为信誉问题

**问题描述**：

即使使用 `undetected-chromedriver` 和拟人行为，如果同一个家庭宽带 IP 在短时间内连续发起多次"无痕模式"的全新会话请求，Akamai 会基于 IP 行为信誉 (Behavioral Reputation) 封锁该 IP。

```
原方案问题:
每 5 分钟新建 Session → 1 小时 12 次 → IP 被标记为"异常"
```

**修正方案 A: 持久化 Session (推荐)**

1. 启动浏览器后保持打开状态
2. 通过页面刷新 (F5) 而不是新建 Session
3. 每 20-30 分钟刷新一次页面
4. 模拟"用户反复查看同一页面"的行为

优势: 符合正常用户行为模式
劣势: 浏览器需要长时间运行，可能内存泄漏

**修正方案 B: 超低频检测 + 时段感知**

| 时间段        | 检测频率         | 原因           |
| ------------- | ---------------- | -------------- |
| 00:00 - 06:00 | 每 2 小时 1 次   | 低活跃期       |
| 06:00 - 09:00 | 每 30 分钟 1 次  | 促销可能上线   |
| 09:00 - 18:00 | 每 1 小时 1 次   | 工作时间       |
| 18:00 - 00:00 | 每 30 分钟 1 次  | 用户活跃期     |

每日总请求: ~20 次 (远低于封锁阈值)

**修正方案 C: 多入口轮换 (如果有条件)**

```
家庭宽带 → 手机热点 A → 手机热点 B → 家庭宽带 ...
```

实现: 脚本检测当前网络接口，自动切换
限制: 需要多个手机/SIM 卡

---

### 缺陷 2: Session 超时与远程访问问题

**问题描述**：

- AmEx 页面有 Session Timeout（通常 15-30 分钟）
- 凌晨 3 点发现 250k，早上 8 点醒来 Session 已过期
- 浏览器开在家里电脑上，人在外面无法操作

**修正方案: 多层保障机制**

#### Layer 1: Session 保活

发现高额 Offer 后:
- 每 5 分钟执行一次微小交互 (滚动/移动鼠标)
- 监测 "Session Expired" 弹窗，自动刷新
- 最多保活 4 小时，之后强制通知用户

#### Layer 2: 远程访问能力

预装远程桌面:
- Chrome Remote Desktop (免费，跨平台)
- TeamViewer
- macOS: 内置屏幕共享

Telegram 通知中包含: "远程桌面已就绪，请立即连接"

#### Layer 3: 关键信息提取 (兜底方案)

即使 Session 过期，也要保存:
- 完整页面截图 (证明 Offer 存在)
- 精确 URL (含所有参数)
- Offer 出现的时间戳
- 当时的 Cookies (尝试恢复用)
- 浏览器指纹信息 (User-Agent, 窗口大小等)

**改进后的 Jackpot 处理流程**:

```
发现 250k+
    │
    ├──▶ 立即截图 (全页面 + Offer 区域)
    │
    ├──▶ 提取并保存 URL + Cookies
    │
    ├──▶ 发送 Telegram 紧急通知
    │        ├─ 截图
    │        ├─ 远程桌面连接提示
    │        └─ "请在 15 分钟内操作"
    │
    ├──▶ 启动 Session 保活循环
    │        └─ 每 5 分钟微交互
    │
    ├──▶ 持续监测页面状态
    │        ├─ Session 过期? → 尝试刷新恢复
    │        └─ Offer 消失? → 通知用户
    │
    └──▶ 4 小时后若无响应
             └─ 保存所有数据，关闭浏览器，恢复正常检测
```

---

### 缺陷 3: 隐身模式指纹检测

**问题描述**：

Chrome 的隐身模式有特征（例如 FileSystem API 的配额差异）。AmEx 有时会针对隐身模式用户降权，反而不给高 Offer。

**修正方案: 使用持久化 Profile (非隐身模式)**

1. 创建专用 Chrome Profile
   ```
   ~/.amex-monitor-profile/
   ```

2. Profile 特征:
   - 有正常的浏览历史 (预先"养号")
   - 有一些常见网站的 Cookies
   - 安装 1-2 个常见扩展 (uBlock Origin)
   - 有书签、自定义设置等

3. Offer 检测后的清理:
   - 仅清理 AmEx 相关 Cookies
   - 保留其他网站数据 (维持"真实用户"指纹)

4. 定期"养号":
   - 每周手动用该 Profile 浏览其他网站
   - 或脚本自动访问一些新闻/购物网站

---

## 修正后的架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                        本地运行环境                              │
│                    (住宅宽带 / 手机热点)                         │
│                              +                                  │
│                    Chrome Remote Desktop                        │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                      监控主程序 (Daemon)                         │
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ 智能调度器    │    │ 持久化浏览器  │    │ Session 保活器   │  │
│  │ (时段感知)   │ →  │ (Profile复用) │ →  │ (Jackpot模式)    │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│          │                   │                    │             │
│          ▼                   ▼                    ▼             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ 解析器       │    │ 状态监测器    │    │ 证据收集器       │  │
│  │ (多层fallback)│    │ (403/验证码)  │    │ (截图+Cookies)   │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                                │
                ┌───────────────┼───────────────┐
                ▼               ▼               ▼
          ┌──────────┐   ┌──────────┐   ┌──────────┐
          │ Telegram │   │  SQLite  │   │ 证据存档  │
          │ (紧急+   │   │ (历史+   │   │ (截图+   │
          │ 远程提示) │   │ 统计)    │   │ Cookies) │
          └──────────┘   └──────────┘   └──────────┘
```

---

## 修正后的配置项

```yaml
# config.yaml (修正版)

telegram:
  bot_token: 'your_bot_token'
  chat_id: 'your_chat_id'

monitoring:
  target_url: 'https://www.americanexpress.com/us/credit-cards/...'

  # 时段感知检测策略
  schedule:
    night:      # 00:00 - 06:00
      interval: 7200  # 2 小时
    morning:    # 06:00 - 09:00
      interval: 1800  # 30 分钟
    daytime:    # 09:00 - 18:00
      interval: 3600  # 1 小时
    evening:    # 18:00 - 00:00
      interval: 1800  # 30 分钟

  cooldown_on_error: 1800   # 出错后冷却 30 分钟
  cooldown_on_block: 7200   # 被封后冷却 2 小时

thresholds:
  alert_level_1: 200000     # 普通通知
  alert_level_2: 250000     # 紧急通知 + Jackpot 模式

jackpot_mode:
  keepalive_interval: 300   # 5 分钟保活一次
  max_keepalive_hours: 4    # 最多保活 4 小时
  save_cookies: true        # 保存 Cookies
  save_screenshot: true     # 保存截图

browser:
  headless: false
  use_profile: true         # 使用持久化 Profile
  profile_path: '~/.amex-monitor-profile'
  window_sizes:
    - [1920, 1080]
    - [1440, 900]
    - [1536, 864]

remote_access:
  remind_in_notification: true
  chrome_remote_desktop: true

logging:
  level: INFO
  max_file_size: 10MB
  backup_count: 5
```

---

## 新增模块: Session 保活器

```
┌─────────────────────────────────────────────────────────────────┐
│  Session 保活器状态机:                                           │
│                                                                 │
│  [正常检测] ──发现250k+──▶ [Jackpot模式]                         │
│                                │                                │
│                                ▼                                │
│                    ┌─────────────────────┐                      │
│                    │  发送紧急通知       │                       │
│                    │  保存截图+Cookies   │                       │
│                    │  启动保活循环       │                       │
│                    └─────────────────────┘                      │
│                                │                                │
│           ┌────────────────────┼────────────────────┐           │
│           ▼                    ▼                    ▼           │
│    [每5分钟微交互]      [监测Session状态]     [等待用户响应]     │
│           │                    │                    │           │
│           │              Session过期?          用户操作?        │
│           │                    │                    │           │
│           │                    ▼                    ▼           │
│           │              [尝试刷新恢复]      [退出Jackpot模式]   │
│           │                    │                                │
│           └────────────────────┴────────────────────────────────│
│                                │                                │
│                          4小时超时?                              │
│                                │                                │
│                                ▼                                │
│                    [保存所有数据，恢复正常检测]                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 新增文件结构

```
amex-monitor/
├── stealth_main.py           # 主程序入口
├── config.yaml               # 配置文件
├── modules/
│   ├── scheduler.py          # 智能调度器 (时段感知 + 突发模式)
│   ├── browser_manager.py    # 混合模式浏览器管理
│   ├── cookie_manager.py     # 精细化 Cookie 管理 (新增)
│   ├── parser.py             # 多层解析器
│   ├── session_keeper.py     # Session 保活器
│   ├── evidence_collector.py # 证据收集器
│   ├── network_manager.py    # 网络接口管理 (新增)
│   └── notifier.py           # Telegram 通知
├── data/
│   ├── history.db            # SQLite 数据库
│   ├── screenshots/          # 截图目录
│   └── evidence/             # 证据存档
│       ├── 2025-12-27_143205/
│       │   ├── screenshot.png
│       │   ├── cookies.json
│       │   ├── page_source.html  # 新增: HTML 源码
│       │   ├── url.txt
│       │   └── metadata.json
│       └── ...
├── profile/                  # Chrome Profile
│   └── .amex-monitor-profile/
└── logs/
    └── monitor.log
```

---

## 核心逻辑悖论与修正

### 问题: 持久化 vs. 刷新的矛盾

原始设计存在根本性矛盾：

```
┌─────────────────────────────────────────────────────────────────┐
│  悖论分析:                                                       │
│                                                                 │
│  AmEx 高额 Offer 基于 A/B 测试算法分发                           │
│                                                                 │
│  情况 A: 保留 Cookies (模拟真实用户)                             │
│  → AmEx "记住"你 → 第一次 150k → 永远 150k                       │
│                                                                 │
│  情况 B: 清除 Cookies 但不换 IP                                  │
│  → AmEx 检测"同一 IP 反复重置身份" → 触发风控 (403/验证码)        │
│                                                                 │
│  结论: 方案"太像正常用户"，无法触发"新用户"高额奖励随机算法        │
└─────────────────────────────────────────────────────────────────┘
```

### 解决方案: 混合模式 (Hybrid Approach)

在"模拟真实"和"强制重置"之间找到平衡点。

---

## 精细化 Cookie 管理策略

### 分层保留/清除策略

```
┌─────────────────────────────────────────────────────────────────┐
│  Cookie 分层管理:                                                │
│                                                                 │
│  ✅ 保留 (维持真实用户指纹):                                      │
│  ├─ 静态资源缓存 (JS/CSS/Images) → 加快加载，节省带宽            │
│  ├─ 非 AmEx 的 Cookies (Google, Amazon, etc.)                   │
│  └─ 浏览器 LocalStorage (非 AmEx 域)                            │
│                                                                 │
│  ❌ 必须清除 (每次检测前):                                        │
│  ├─ americanexpress.com 域下所有 Cookies                        │
│  ├─ *.americanexpress.com 子域 Cookies                          │
│  ├─ AmEx 相关 LocalStorage                                      │
│  └─ AmEx 相关 SessionStorage                                    │
│                                                                 │
│  目的: 让 AmEx 把你当成"新访客"，重新计算 Offer                   │
└─────────────────────────────────────────────────────────────────┘
```

### Cookie Manager 模块设计

```python
# 伪代码: cookie_manager.py

AMEX_DOMAINS = [
    'americanexpress.com',
    '.americanexpress.com',
    'www.americanexpress.com',
    'global.americanexpress.com',
]

def selective_clear(driver):
    """选择性清除 AmEx Cookies，保留其他"""

    # 1. 获取所有 Cookies
    all_cookies = driver.get_cookies()

    # 2. 过滤出非 AmEx Cookies
    preserved_cookies = [
        c for c in all_cookies
        if not any(domain in c['domain'] for domain in AMEX_DOMAINS)
    ]

    # 3. 清除所有 Cookies
    driver.delete_all_cookies()

    # 4. 恢复非 AmEx Cookies
    for cookie in preserved_cookies:
        driver.add_cookie(cookie)

    # 5. 清除 AmEx LocalStorage
    driver.execute_script("""
        for (let key in localStorage) {
            if (key.includes('amex') || key.includes('americanexpress')) {
                localStorage.removeItem(key);
            }
        }
    """)
```

---

## 软性 IP 轮换策略

### 多网卡轮换方案

```
┌─────────────────────────────────────────────────────────────────┐
│  硬件配置:                                                       │
│                                                                 │
│  电脑同时连接:                                                   │
│  ├─ Wi-Fi (家庭宽带) → 接口: en0                                │
│  └─ USB 共享 (手机热点) → 接口: en6                              │
│                                                                 │
│  轮换逻辑:                                                       │
│  ├─ 检测 #1: 使用 en0 (家庭宽带)                                │
│  ├─ 检测 #2: 使用 en6 (手机热点)                                │
│  ├─ 检测 #3: 使用 en0 (家庭宽带)                                │
│  └─ ...交替进行                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### macOS 网络切换实现

```bash
# 获取当前网络接口
networksetup -listallhardwareports

# 设置路由优先级 (需要 sudo)
# 临时将手机热点设为默认路由
sudo route delete default
sudo route add default <手机热点网关>

# 或者: 禁用/启用网卡
sudo ifconfig en0 down  # 禁用 Wi-Fi
sudo ifconfig en0 up    # 启用 Wi-Fi
```

### Network Manager 模块设计

```
┌─────────────────────────────────────────────────────────────────┐
│  网络管理器状态机:                                               │
│                                                                 │
│  启动时:                                                         │
│  ├─ 检测可用网络接口                                             │
│  ├─ 记录每个接口的 IP 地址                                       │
│  └─ 建立轮换队列                                                 │
│                                                                 │
│  每次检测前:                                                     │
│  ├─ 从队列取下一个接口                                           │
│  ├─ 切换默认路由到该接口                                         │
│  ├─ 验证 IP 已变更                                               │
│  └─ 记录本次使用的 IP                                            │
│                                                                 │
│  异常处理:                                                       │
│  ├─ 接口不可用 → 跳过，使用下一个                                │
│  └─ 所有接口不可用 → 发送告警，等待恢复                          │
└─────────────────────────────────────────────────────────────────┘
```

---

## 调度器增强: 突发模式 (Burst Mode)

### 原有问题

每天约 20 次检测过于保守，可能错过短暂出现的高额 Offer。

### 突发模式设计

```
┌─────────────────────────────────────────────────────────────────┐
│  突发模式触发条件:                                               │
│                                                                 │
│  当检测到 IP 变化时 (刚轮换到新 IP):                             │
│  → 新 IP 是最安全的时刻                                          │
│  → 启动突发模式: 5 分钟内高频检测 3 次                           │
│                                                                 │
│  时间线:                                                         │
│  ┌────┬────┬────┬─────────────────────────────────────┐         │
│  │ 0s │ 90s│180s│          正常间隔 (30-120分钟)       │         │
│  │ #1 │ #2 │ #3 │              #4                     │         │
│  └────┴────┴────┴─────────────────────────────────────┘         │
│    └─ 突发模式 ─┘                                                │
└─────────────────────────────────────────────────────────────────┘
```

### 调度器状态机 (增强版)

```
┌─────────────────────────────────────────────────────────────────┐
│                                                                 │
│  [空闲] ──定时触发──▶ [检查IP] ──IP变化──▶ [突发模式]            │
│    ▲                    │                      │                │
│    │                    │IP未变                │ 3次检测完成    │
│    │                    ▼                      ▼                │
│    │              [正常检测]◀──────────────────┘                │
│    │                    │                                       │
│    │                    ▼                                       │
│    │              [分析结果]                                     │
│    │                    │                                       │
│    │         ┌──────────┼──────────┐                           │
│    │         ▼          ▼          ▼                           │
│    │    [< 200k]   [200k+]    [250k+]                          │
│    │         │          │          │                           │
│    │         │          │          ▼                           │
│    │         │          │    [Jackpot模式]                      │
│    │         │          │                                       │
│    └─────────┴──────────┘                                       │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 证据收集器增强

### 新增: HTML 源码保存

```
┌─────────────────────────────────────────────────────────────────┐
│  证据收集清单 (增强版):                                          │
│                                                                 │
│  1. screenshot.png      全页面截图                              │
│  2. offer_region.png    Offer 区域截图 (裁剪)                   │
│  3. cookies.json        所有 Cookies                            │
│  4. page_source.html    完整 HTML 源码 (新增)                   │
│  5. url.txt             精确 URL (含参数)                       │
│  6. metadata.json       元数据                                  │
│     ├─ timestamp        检测时间                                │
│     ├─ user_agent       浏览器 UA                               │
│     ├─ window_size      窗口大小                                │
│     ├─ ip_address       当前 IP                                 │
│     └─ network_interface 使用的网络接口                         │
└─────────────────────────────────────────────────────────────────┘

保存 HTML 源码的原因:
├─ 截图可能 CSS 加载失败导致空白
├─ 小字在截图中看不清
├─ 方便事后分析 AmEx 前端反爬逻辑变化
└─ 作为申诉/联系客服的原始证据
```

---

## Session 保活器增强

### 新增: Cookie 有效性验证

```
┌─────────────────────────────────────────────────────────────────┐
│  Cookie 注入测试流程:                                            │
│                                                                 │
│  保存 cookies.json 后:                                          │
│                                                                 │
│  1. 启动新的 Headless Chrome 进程                               │
│  2. 加载保存的 Cookies                                          │
│  3. 访问 AmEx 页面                                              │
│  4. 检查 Offer 是否仍然可见                                      │
│                                                                 │
│  验证结果:                                                       │
│  ├─ 成功 → 标记 cookies.json 为"已验证"                         │
│  └─ 失败 → 发送告警: "Cookie 可能已失效，请尽快操作"             │
└─────────────────────────────────────────────────────────────────┘
```

---

## 远程访问增强

### 新增: 服务状态监控

```
┌─────────────────────────────────────────────────────────────────┐
│  脚本启动时检查:                                                 │
│                                                                 │
│  1. Chrome Remote Desktop 服务状态                              │
│     └─ macOS: pgrep -x "remoting_host"                         │
│                                                                 │
│  2. 如果服务未运行:                                              │
│     ├─ 尝试自动启动                                             │
│     └─ 失败则发送 Telegram 告警:                                │
│        "⚠️ 远程桌面服务未运行，发现 250k 时将无法远程连接"       │
│                                                                 │
│  3. 定期检查 (每小时):                                           │
│     └─ 服务是否仍在运行                                          │
└─────────────────────────────────────────────────────────────────┘
```

---

## 修正后的配置项 (最终版)

```yaml
# config.yaml (最终版)

telegram:
  bot_token: 'your_bot_token'
  chat_id: 'your_chat_id'

monitoring:
  target_url: 'https://www.americanexpress.com/us/credit-cards/...'

  # 时段感知检测策略
  schedule:
    night:      # 00:00 - 06:00
      interval: 7200  # 2 小时
    morning:    # 06:00 - 09:00
      interval: 1800  # 30 分钟
    daytime:    # 09:00 - 18:00
      interval: 3600  # 1 小时
    evening:    # 18:00 - 00:00
      interval: 1800  # 30 分钟

  # 突发模式 (新增)
  burst_mode:
    enabled: true
    trigger: 'ip_change'        # IP 变化时触发
    check_count: 3              # 突发检测次数
    interval_seconds: 90        # 突发检测间隔

  cooldown_on_error: 1800
  cooldown_on_block: 7200

thresholds:
  alert_level_1: 200000
  alert_level_2: 250000

jackpot_mode:
  keepalive_interval: 300
  max_keepalive_hours: 4
  save_cookies: true
  save_screenshot: true
  save_html: true               # 新增: 保存 HTML 源码
  verify_cookies: true          # 新增: Cookie 有效性验证

# 精细化 Cookie 管理 (新增)
cookie_management:
  mode: 'selective'             # selective | full_clear | preserve_all
  clear_domains:
    - 'americanexpress.com'
    - '.americanexpress.com'
  preserve_domains:
    - 'google.com'
    - 'amazon.com'
  clear_localstorage: true
  clear_sessionstorage: true

# 网络管理 (新增)
network:
  rotation_enabled: true
  interfaces:
    - name: 'Wi-Fi'
      interface_id: 'en0'
      type: 'home_broadband'
    - name: 'iPhone USB'
      interface_id: 'en6'
      type: 'mobile_hotspot'
  rotation_strategy: 'round_robin'  # round_robin | random

browser:
  headless: false
  use_profile: true
  profile_path: '~/.amex-monitor-profile'
  window_sizes:
    - [1920, 1080]
    - [1440, 900]
    - [1536, 864]

remote_access:
  check_on_startup: true        # 新增: 启动时检查
  check_interval: 3600          # 新增: 每小时检查
  chrome_remote_desktop: true
  alert_if_unavailable: true    # 新增: 不可用时告警

logging:
  level: INFO
  max_file_size: 10MB
  backup_count: 5
```

---

## 修正后的架构图 (最终版)

```
┌─────────────────────────────────────────────────────────────────┐
│                        本地运行环境                              │
│              Wi-Fi (家庭宽带) + USB (手机热点)                   │
│                    Chrome Remote Desktop                        │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                      监控主程序 (Daemon)                         │
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ 网络管理器    │    │ Cookie管理器  │    │ 智能调度器       │  │
│  │ (IP轮换)     │ →  │ (选择性清除)  │ →  │ (时段+突发模式)  │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│          │                   │                    │             │
│          ▼                   ▼                    ▼             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ 混合模式浏览器 │    │ 状态监测器    │    │ Session保活器    │  │
│  │ (Profile复用) │    │ (403/验证码)  │    │ (Cookie验证)    │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│          │                   │                    │             │
│          ▼                   ▼                    ▼             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ 解析器       │    │ 证据收集器    │    │ 远程服务监控     │  │
│  │ (多层fallback)│    │ (截图+HTML)   │    │ (CRD状态检查)   │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                                │
                ┌───────────────┼───────────────┐
                ▼               ▼               ▼
          ┌──────────┐   ┌──────────┐   ┌──────────┐
          │ Telegram │   │  SQLite  │   │ 证据存档  │
          │ (紧急+   │   │ (历史+   │   │ (截图+   │
          │ 远程提示) │   │ 统计)    │   │ HTML)    │
          └──────────┘   └──────────┘   └──────────┘
```

---

## 实现阶段关键技术坑

以下是代码实现时必须注意的隐蔽问题。

---

### 坑 1: DNS 缓存污染

**问题描述**：

在 macOS 上，即使用 `networksetup` 切换了网卡，系统 DNS 缓存 (`mDNSResponder`) 可能依然保留着上一个网络的解析结果。这会导致：
- Chrome 启动后，虽然路由表变了，但 DNS 请求可能还在尝试走旧的路径
- Socket 连接复用导致 IP 没有真正切换

**解决方案**：

在 Network Manager 的切换逻辑中，必须加入刷新 DNS 的命令：

```python
# network_manager.py

import subprocess

def switch_network(interface_id: str):
    """切换网络接口"""

    # 1. 切换默认路由 (原有逻辑)
    # ...

    # 2. 刷新 DNS 缓存 (关键!)
    subprocess.run(['sudo', 'dscacheutil', '-flushcache'], check=True)
    subprocess.run(['sudo', 'killall', '-HUP', 'mDNSResponder'], check=True)

    # 3. 等待 DNS 刷新生效
    time.sleep(2)

    # 4. 验证 IP 变更
    new_ip = get_current_ip()
    logger.info(f"网络切换完成，当前 IP: {new_ip}")
```

---

### 坑 2: Chrome Profile 的 SingletonLock

**问题描述**：

使用持久化 Profile (`~/.amex-monitor-profile`) 时，如果上一次脚本异常退出（比如被强制 Kill），Profile 目录下会残留一个 `SingletonLock` 文件。这会导致下一次 `undetected-chromedriver` 启动时报错或卡死。

**解决方案**：

在 Browser Manager 的启动前检查阶段，加入强制解锁逻辑：

```python
# browser_manager.py

import os
import glob

def cleanup_profile_locks(profile_path: str):
    """清理 Profile 残留锁文件"""

    lock_patterns = [
        os.path.join(profile_path, 'SingletonLock'),
        os.path.join(profile_path, 'SingletonSocket'),
        os.path.join(profile_path, 'SingletonCookie'),
        os.path.join(profile_path, 'lockfile'),
    ]

    for pattern in lock_patterns:
        for lock_file in glob.glob(pattern):
            try:
                os.remove(lock_file)
                logger.warning(f"已删除残留锁文件: {lock_file}")
            except OSError as e:
                logger.error(f"无法删除锁文件 {lock_file}: {e}")

def start_browser():
    """启动浏览器"""

    # 1. 清理锁文件 (必须在启动前执行)
    cleanup_profile_locks(PROFILE_PATH)

    # 2. 启动 Chrome
    options = uc.ChromeOptions()
    options.add_argument(f'--user-data-dir={PROFILE_PATH}')
    # ...
```

---

### 坑 3: Cookie 验证的双刃剑

**问题描述**：

原设计的 "Cookie 验证" 步骤会启动新的 Headless Chrome 进程验证 Cookie 有效性。

**风险**：

AmEx 的 Session 可能会绑定 IP。如果你在短时间内用同一个 Cookie 发起两个并发 Session（一个在保活，一个在验证），可能会触发安全警报导致 Session 立即失效。

**解决方案**：

不要启动新进程验证。利用当前浏览器实例打开新 Tab 来验证：

```python
# session_keeper.py

def verify_session_in_same_browser(driver):
    """在同一个浏览器中验证 Session (安全方式)"""

    # 1. 记录当前窗口句柄
    original_window = driver.current_window_handle

    # 2. 打开新 Tab
    driver.execute_script("window.open('about:blank', '_blank');")
    new_window = [w for w in driver.window_handles if w != original_window][0]
    driver.switch_to.window(new_window)

    # 3. 在新 Tab 中访问 AmEx 页面
    driver.get(AMEX_TARGET_URL)
    time.sleep(5)

    # 4. 检查 Offer 是否仍然可见
    page_source = driver.page_source
    offers = parse_offers(page_source)

    # 5. 关闭新 Tab，切回原窗口
    driver.close()
    driver.switch_to.window(original_window)

    # 6. 返回验证结果
    if offers and max(offers) >= 250000:
        logger.info("Session 验证成功，Offer 仍然有效")
        return True
    else:
        logger.warning("Session 验证失败，Offer 可能已消失")
        return False
```

**优势**：
- 共用同一个 Socket 和 Browser Context
- 不会触发 "多设备登录" 警报
- 最安全的验证方式

---

### 坑 4: 解析器误报抑制

**问题描述**：

AmEx 页面上经常会有干扰项，例如：
- "Refer a friend and earn **30,000** points"
- "Spend **$250,000** on eligible purchases"
- "Up to **10,000** bonus points on travel"

正则如果不严谨，会把这些数字当成 Welcome Offer。

**解决方案**：

#### 4.1 上下文约束

确保数字周围的文本包含正确关键词，且不包含干扰词：

```python
# parser.py

# 正向关键词 (必须包含)
POSITIVE_KEYWORDS = [
    'welcome offer',
    'welcome bonus',
    'earn',
    'membership rewards',
    'limited time offer',
]

# 负向关键词 (必须排除)
NEGATIVE_KEYWORDS = [
    'spend',
    'refer',
    'purchase',
    'transfer',
    'after you spend',
    'on eligible purchases',
]

def validate_offer_context(match_text: str) -> bool:
    """验证匹配文本的上下文是否有效"""

    text_lower = match_text.lower()

    # 检查正向关键词
    has_positive = any(kw in text_lower for kw in POSITIVE_KEYWORDS)

    # 检查负向关键词
    has_negative = any(kw in text_lower for kw in NEGATIVE_KEYWORDS)

    return has_positive and not has_negative
```

#### 4.2 数值范围过滤

设置硬性过滤器，过滤不合理的数值：

```python
# parser.py

# 有效 Offer 范围
MIN_VALID_OFFER = 150000   # 低于 150k 不值得弹窗
MAX_VALID_OFFER = 400000   # 高于 400k 可能是解析错误

def filter_valid_offers(offers: list) -> list:
    """过滤有效的 Offer 数值"""

    valid_offers = []

    for offer in offers:
        if MIN_VALID_OFFER <= offer <= MAX_VALID_OFFER:
            valid_offers.append(offer)
        elif offer > MAX_VALID_OFFER:
            logger.warning(f"异常高值 {offer:,}，可能是解析错误，已忽略")
        else:
            logger.debug(f"低值 {offer:,}，不值得关注，已忽略")

    return valid_offers
```

#### 4.3 增强版正则表达式

```python
# parser.py

# 更严谨的正则模式
OFFER_PATTERNS = [
    # 模式 1: "Earn X Membership Rewards" (排除 Spend)
    r'(?<!Spend\s)(?<!spend\s)Earn\s+(\d{2,3}(?:,\d{3})*)\s*Membership\s+Rewards',

    # 模式 2: "Welcome Offer: X points"
    r'Welcome\s+(?:Offer|Bonus)[:\s]+(\d{2,3}(?:,\d{3})*)',

    # 模式 3: "Limited Time: X points"
    r'Limited\s+Time[:\s]+(\d{2,3}(?:,\d{3})*)\s*(?:points|Membership)',

    # 模式 4: 标题标签内的大数字 (通常是主 Offer)
    r'<h[1-3][^>]*>.*?(\d{2,3}(?:,\d{3})*)\s*(?:points|Membership).*?</h[1-3]>',
]

def parse_offers_with_validation(page_source: str) -> list:
    """带验证的 Offer 解析"""

    all_offers = []

    for pattern in OFFER_PATTERNS:
        matches = re.finditer(pattern, page_source, re.IGNORECASE | re.DOTALL)
        for match in matches:
            # 提取上下文 (前后 100 个字符)
            start = max(0, match.start() - 100)
            end = min(len(page_source), match.end() + 100)
            context = page_source[start:end]

            # 验证上下文
            if validate_offer_context(context):
                value_str = match.group(1)
                value = int(value_str.replace(',', ''))
                all_offers.append(value)

    # 过滤有效范围
    valid_offers = filter_valid_offers(all_offers)

    # 去重并排序
    return sorted(set(valid_offers), reverse=True)
```

---

### 坑 5: undetected-chromedriver 版本兼容性

**问题描述**：

Chrome 浏览器会自动更新，但 `undetected-chromedriver` 可能没有及时跟进，导致版本不匹配启动失败。

**解决方案**：

```python
# browser_manager.py

import undetected_chromedriver as uc

def start_browser_with_version_check():
    """带版本检查的浏览器启动"""

    try:
        # 尝试正常启动
        driver = uc.Chrome(options=options)
        return driver

    except Exception as e:
        error_msg = str(e).lower()

        if 'version' in error_msg or 'chromedriver' in error_msg:
            logger.error("Chrome 版本不匹配，尝试强制更新 chromedriver")

            # 强制下载匹配版本
            driver = uc.Chrome(
                options=options,
                driver_executable_path=None,  # 让 uc 自动下载
                version_main=None,  # 自动检测 Chrome 版本
            )
            return driver

        else:
            raise
```

---

### 技术坑总结表

| 坑 | 模块 | 后果 | 解决方案 |
|----|------|------|----------|
| DNS 缓存污染 | Network Manager | IP 没有真正切换 | 切换后执行 `dscacheutil -flushcache` |
| SingletonLock | Browser Manager | Chrome 启动卡死 | 启动前删除锁文件 |
| Cookie 验证双刃剑 | Session Keeper | Session 被踢 | 用同一浏览器新 Tab 验证 |
| 解析器误报 | Parser | 误判干扰项为 Offer | 上下文约束 + 数值范围过滤 |
| 版本不匹配 | Browser Manager | Chrome 启动失败 | 自动检测并下载匹配版本 |
