# 今天给客户直接使用（最快路径）

目标：拿到一个公网链接，客户打开就能填写。

## 方案（推荐）
用 Render 免费/低成本部署。

## 步骤

1. 把项目上传到 GitHub

```bash
cd /Users/you/Documents/codex
git init
git add .
git commit -m "mvp v1"
git branch -M main
git remote add origin <你的GitHub仓库地址>
git push -u origin main
```

2. 在 Render 创建 Web Service
- 打开 https://render.com
- 选择 `New +` -> `Web Service`
- 连接你的 GitHub 仓库
- Render 会自动识别：
  - Build Command: `pip install -r requirements.txt`
  - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

3. 等待部署完成（约 2-8 分钟）
- 拿到公网地址，例如：
  - `https://crisis-assessment-mvp.onrender.com`

4. 发给客户填写
- 表单页面：`https://你的地址/ui`
- API 文档：`https://你的地址/docs`

## 客户体验
客户只需要打开 `/ui`，填写表单，点击：
- `生成诊断`
- `导出 PDF 报告`

## 常见问题
- 如果首次打开慢：Render 免费实例会冷启动，等 20-60 秒刷新即可。
- 如果你修改代码：push 到 GitHub 后会自动重新部署。
