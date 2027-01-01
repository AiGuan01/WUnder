# 奥地利学生职位

每天从公司官网的公开招聘接口读取实习、学生工和兼职，奥地利全部读取，其他国家只读取远程职位，做成可以左右滑的网页。

- `feed.py`：读取职位，写入 `jobs.json`。要增加公司，改最上面的 `COMPANIES`。Lidl 从官网公开的职位目录读取，只取每周 20 小时起或更少的普通岗位。
- 远程职位另外来自 [Himalayas](https://himalayas.app) 的官方接口，按它的[接口条款](https://himalayas.app/terms#api)：标明来源，申请只用它给的链接，过期就删，不转给其他招聘网站。只取奥地利可以申请的实习和入门兼职，不取写明无薪的实习。
- `index.html`：网页。学生的选择只保存在自己的浏览器里。
- 卡片上的关键词由 `feed.py` 的 `KEYWORDS` 从原文里找，只显示原文出现的词。要增加词，改那里。
- `plz.json`：奥地利邮编的坐标，用来算距离。来源：[GeoNames](https://www.geonames.org/)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)），每个邮编取中位数；维也纳各区的中心按 Statistik Austria 的区界计算。
- 样式：参考 WU Wien 公布的网页配色，但不是 WU 的服务，不使用它的标志。字体 Besley 和 Montserrat（SIL Open Font License 1.1）直接放在网页里，不连接 Google。
- `.github/workflows/update.yml`：每天自动更新并部署。

网站在 `gh-pages` 分支，由定时任务自动覆盖，不要手动修改那里。
