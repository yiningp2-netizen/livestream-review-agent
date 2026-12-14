# 直播数据复盘 Agent
> **Free version** — turn a livestream CSV export into a GMV review report: daily GMV, peak vs. baseline, ROI checks.
> **Pro version** ($9, one-time) adds multi-room comparison, anomaly flags and a ready-to-send review summary: https://agensi.io/skills/livestream-review-agent-pro-csv-to-gmv-report
> Built by a livestream operator who ran 2 rooms / 2 hosts, ~¥142k daily GMV baseline (peak ¥202,788 on 2026-02-24, labeled separately), Qianchuan net ROI 50+.


把直播场次数据变成一份可执行的复盘报告：指标计算 + 规则结论 + 下一步动作，可选接 LLM 生成一段自然语言复盘。

复盘方法来自真实的女装直播运营实践（抖音、视频号双平台），沉淀成一个能跑的工具：每场只看成交额、观看人数、订单、转化率、投放这几个数，算清楚、比明白、再决定下期怎么做。

> **数据说明：本仓库所有数据均为合成示例数据（synthetic example data），仅用于演示，不包含任何真实业务数字。**

## 它算什么

输入一个场次 CSV，输出一份 Markdown 复盘报告，包含：

> **Free version** — turn a livestream CSV export into a GMV review report: daily GMV, peak vs. baseline, ROI checks.
> > **Pro version** ($9, one-time) adds multi-room comparison, anomaly flags and a ready-to-send review summary: https://agensi.io/skills/livestream-review-agent-pro-csv-to-gmv-report
> > > Built by a livestream operator who ran 2 rooms / 2 hosts, ~¥142k daily GMV baseline (peak ¥202,788 on 2026-02-24, labeled separately), Qianchuan net ROI 50+.
> > > 
- 总成交额、场均成交额、总观看、总订单、整体转化率（订单 / 观看）
- 总时长、小时产出（成交额 / 小时）
- 最好 / 最差场次、转化率最高 / 最低场次、峰值日
- 投放 ROI（只有存在投放花费时才算；粗口径，分子为全部成交额，含自然流量，仅用于趋势对比）
- 规则生成的关键结论和下一步动作（例如：复盘最好场次进 SOP、转化率偏低时先优化讲解节奏、ROI 偏低时收紧投放定向）

可选：设置 `OPENAI_API_KEY` 后用 `--llm` 调一次 chat API，把算好的指标写成一段自然语言复盘。没有 key 也能正常用，报告里会注明已跳过 LLM 叙述。

## 快速开始

Python 3.9+，只用标准库，不装任何依赖。

```bash
# 默认：读 data/sample_sessions.csv，输出 report.md
python3 main.py

# 指定输入和输出（生成示例报告）
python3 main.py --input data/sample_sessions.csv --output example_report.md --note "数据为合成示例数据（synthetic example data），仅用于演示，不含任何真实业务数字。"

# 跑测试
python3 -m unittest
```

## 输入 CSV 格式

列：`date, start_time, duration_hours, gmv, viewers, orders, ad_spend`

```csv
date,start_time,duration_hours,gmv,viewers,orders,ad_spend
2026-02-01,17:30,5.0,18240,8420,214,1450
2026-02-02,19:00,5.0,24180,11350,296,1980
```

以 `#` 开头的行会被当作注释跳过。`ad_spend` 为 0 表示该场没有投放。

## 开 LLM 叙述（可选）

```bash
OPENAI_API_KEY=sk-... python3 main.py --llm

# 用兼容 OpenAI 接口的其他服务
OPENAI_API_KEY=sk-... OPENAI_BASE_URL=https://api.example.com/v1 python3 main.py --llm

# 换模型（默认 gpt-4o-mini，也可用 OPENAI_MODEL 环境变量）
OPENAI_API_KEY=sk-... python3 main.py --llm --model gpt-4o
```

没有设置 `OPENAI_API_KEY` 时，`--llm` 会跳过 LLM 调用并在报告里注明，指标与规则结论不受影响。

## 示例输出

用示例数据跑出来的报告见 [example_report.md](example_report.md)。核心指标如下：

| 指标 | 数值 |
| --- | --- |
| 场次 | 20 |
| 总成交额 | 470,450.00 元 |
| 场均成交额 | 23,522.50 元 |
| 总观看 | 228,270 人次 |
| 总订单 | 5,789 单 |
| 整体转化率 | 2.54% |
| 小时产出 | 4,681.09 元/小时 |
| 投放 ROI（粗口径） | 14.63 |

关键结论（节选）：

- 最好的一场是 2026-02-21 20:00，成交额 44,680.00 元，占总成交额 9.50%。
- 最差的一场是 2026-02-09 17:30，成交额 9,860.00 元，仅为场均的 41.92%。
- 投放总花费 32,160.00 元（16 场有投放），整体投放 ROI 为 14.63。

## 项目结构

```
livestream-review-agent/
├── main.py                     # 命令行工具（标准库 only）
├── data/
│   └── sample_sessions.csv     # 20 场合成示例数据（2026 年 2 月）
├── tests/
│   └── test_main.py            # 指标计算单元测试
├── example_report.md           # 在示例数据上实际跑出来的报告
├── LICENSE                     # MIT
└── .gitignore
```

## 测试

```bash
python3 -m unittest
```

14 个测试，覆盖指标计算（总和、均值、转化率、小时产出、最好/最差场次、峰值日、投放 ROI 及无投放时跳过）、CSV 解析（含 `#` 注释行与缺列报错）、报告生成、LLM 未配置 key 时跳过。

## License

MIT
