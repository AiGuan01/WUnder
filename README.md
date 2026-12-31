# 奥地利学生职位

每天从公司官网的公开招聘接口读取实习、学生工和兼职，做成可以左右滑的网页。

- `feed.py`：读取职位，写入 `jobs.json`。要增加公司，改最上面的 `COMPANIES`。
- `index.html`：网页。学生的选择只保存在自己的浏览器里。
- `.github/workflows/update.yml`：每天自动更新并部署。

首次使用：在 Settings → Pages 把 Source 设为 **GitHub Actions**，再到 Actions 里手动运行一次。
