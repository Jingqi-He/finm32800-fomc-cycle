# Part A 使用与交接说明

本次实现包括：共享 FOMC 日历、Figure 2 及更新图、作者数据逐日验证、验证表、验证图、测试、walkthrough notebook、Part A 报告和本地 ChartBook 网站。

## 先看哪些文件

- `_output/part_a_report.pdf`：适合阅读和交给组员的英文 Part A 报告。
- `_output/figure2_fomc_meeting_timing.png`：原论文 Figure 2 的复现图。
- `_output/calendar_validation_by_cycle_day.png`：验证图。
- `_output/calendar_validation_by_year.csv`：逐年验证表。
- `_data/clean/fomc_calendar_daily.csv`：给 B/C/D 和 extension 使用的共享日历。
- `_output/02_fomc_calendar.ipynb`：展示数据、边界情况和验证结果的 notebook。
- `docs/index.html`：本地 ChartBook 展示页，尚不等于已经发布到 GitHub Pages。

## 日历具体怎么算

1. 只按周一到周五计数；周末不进入日历。
2. 美国股市节假日仍占一个位置。例如 Good Friday 后的周一应继续累计，不能把节假日删掉再数。
3. 定期会议最后一天是 day 0；两天的会议取第二天。
4. 下一次定期会议前六个工作日，重新标成 -6、-5、-4、-3、-2、-1。
5. week 0 是 day -1 到 3；week 1 是 4 到 8；week 2 是 9 到 13，依此类推。
6. even weeks 是 0、2、4、6。
7. 临时会议、电话会议、书面投票不重置周期。取消的定期会议也不重置。
8. 超过 day 33 的日期保留在共享日历中，但 `in_paper_window=False`、`cycle_week` 为空。复现论文时先过滤这个标记，不能把空值当成 odd week。

两个特殊例子：2003-09-15 是讨论沟通实践的额外会议，2003-09-16 才是该次政策会议；2020 年 3 月定期会议被取消，紧急会议也不作为 baseline 的周期起点。代码保留这些事件及来源供检查。

## 作者数据是怎么用的

我们从美联储官方页面独立建立生产日历。作者的会议日期只作为另一份验证来源，不拿它直接替代官方日历。

作者公开的 ZIP 里包含 `fomc_data_base.dta` 和 Stata 程序。输入文件给出会议日标记，程序再生成 cycle day/week。我们只提取其中的会议日期，存入 `data_manual/author_scheduled_meetings.csv`；完整原始输入、收益率及供应商数据不提交到仓库。来源、文件哈希和日期范围记在旁边的 JSON 中。

`src/author_reference.py` 单独实现作者的 Stata 日期标记规则，再与官方日历逐日比较。全量对照先保留论文样本的所有工作日，然后才做超长周期排除。验证标准预先固定为零标签差异、零缺失日期。

原论文样本核对结果：184 次定期会议、6,000 个工作日；cycle day、cycle week、会议日标记差异均为零；两侧均没有缺失日期；排除超过 day 33 的 3 天后，分析样本为 5,997 天。完整逐日审计在 `_data/clean/calendar_reconciliation.parquet`。

## 如何运行

从项目根目录运行，使用 Python 3.12：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-part-a.txt
doit
```

已经创建环境时，只需先激活环境再运行 `doit`。

完整构建需要安装提供 `latexmk` 和 `pdflatex` 的 MacTeX/TeX Live。
如果暂时没有 LaTeX，可运行：

```bash
doit part_a_data
```

这会生成日历、验证、图表并运行测试。数据下载使用公开来源，无需 WRDS 或 API key。

网站可这样查看：

```bash
python -m http.server 8000 --directory docs
```

然后打开 `http://localhost:8000`。

## 如何交给组员

让组员使用整个 Part A 代码贡献，运行流水线后读取共享文件。字段定义在 `docs_src/dataframes/fomc_calendar_daily.md`，不要只手动复制一张截图。

- B：按 `date` 合并美国收益率，明确区分市场休市和数据缺失；复现时按论文口径处理休市日零收益。
- C：保留同一份美国 FOMC 标签，在自己的收益率分析中处理国际市场时差。
- D：使用两个未重置的距离字段构造事件窗口，避免把 `cycle_id` 切换误解为会议已经召开。
- Extension：先筛选 `in_paper_window`，使用 `is_even_week`；不含 week 0 的稳健性版本再排除 `is_week_zero`。

日历固定更新到 `src/settings.py` 中的 `END_DATE`。实际收益率样本应取各数据源共同可用的截止日。只更新日历不能证明 even-week return effect 是否延续。

## GitHub 和个人贡献

当前工作是在本地工作区完成的。接下来应把代码和小型参考日期文件放进你的 Part A 分支，发起 PR，由队友审核后合并。按照评分要求，你也需要审核一位队友的 PR。

`_data/`、`_output/`、虚拟环境和 `.env` 不作为原始数据或秘密提交。共享数据可以由组员运行流水线重新生成。完整小组报告、其他分工的分析以及 GitHub Pages 发布还需要与组员合并完成。
