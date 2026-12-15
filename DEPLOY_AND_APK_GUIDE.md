# 刷剧英语 BingeFluent · 云端上线与安卓 `.apk` 自动打包指南

本指南帮助你用 **0 本地配置成本**，把「刷剧英语 BingeFluent」部署到公网云服务器，并通过 GitHub Actions 自动编译出真正的安卓安装包 **`BingeFluent-Android.apk`**，实现 **电脑端 + 安卓 App + 苹果端随时随地云同步**！

---

## 第一步：把本项目推送到你的 GitHub 仓库（安全方式）

> ⚠️ 本项目已配置 `.gitignore`，会自动忽略 `data/`、`settings.json`（含你的 API Key）和 `.venv/`，绝不会泄露你的密钥和隐私数据。

1. 在浏览器登录 https://github.com ，点击右上角 **+** → **New repository**，新建一个仓库（例如叫 `bingefluent`，建议选 **Private 私有**）。
2. 在本机 PowerShell 中进入 `c:\ai学英语` 执行：
   ```powershell
   git init
   git add .
   git commit -m "Initial release of BingeFluent"
   git branch -M main
   git remote add origin https://github.com/<你的GitHub用户名>/bingefluent.git
   git push -u origin main
   ```
   （首次 `git push` 时会弹出 GitHub 官方浏览器授权窗口，点确认授权即可，无需在文件里写密码。）

---

## 第二步：免费部署云端后端（出门在外 4G/5G 随时可用）

### 方案 A：Render.com 一键部署（最简单）
1. 打开 https://render.com ，使用 GitHub 登录。
2. 点击 **New +** → **Blueprint**（或 **Web Service**），选中你的 `bingefluent` 仓库（仓库根目录已自带 `Dockerfile` 和 `render.yaml`）。
3. 在 **Environment Variables** 中按需配置：
   * `BINGEFLUENT_REQUIRE_AUTH` = `1`（强制多用户注册登录，数据按账号隔离）
   * `DEFAULT_DEEPSEEK_API_KEY` = （可选：如果你想让好友免填 Key 直接用，填你的 DeepSeek Key；留空则每位好友在设置里填自己的 Key）
4. 部署完成后你会得到一个公网网址，例如：`https://bingefluent.onrender.com`。

### 方案 B：国内云服务器（阿里云 / 腾讯云轻量，国内访问最快）
在装有 Docker 的服务器上执行：
```bash
git clone <你的仓库地址>
cd bingefluent
docker build -t bingefluent .
docker run -d --name bingefluent -p 8000:8000 \
  -v $(pwd)/cloud_data:/app/data \
  -e BINGEFLUENT_REQUIRE_AUTH=1 \
  bingefluent
```

---

## 第三步：在 GitHub 一键免费打包真正的安卓安装包 `.apk`

1. 打开你的 GitHub 仓库 → 点击顶部 **Actions** 标签页。
2. 左侧选择 **`Build Android APK (刷剧英语 BingeFluent)`**。
3. 点击右侧 **`Run workflow`**，在 `cloud_url` 输入框填入第二步拿到的云端网址（例如 `https://bingefluent.onrender.com`），点绿色按钮开始编译！
4. 等待约 3–5 分钟编译完成，点进该次运行记录底部 **Artifacts**，下载 **`BingeFluent-Android-APK`**，解压即可获得 **`BingeFluent-Android.apk`**！
5. 直接把 `.apk` 发给安卓手机点击安装，图标就是专属爆米花耳机，打开后注册/登录账号即可与电脑端 100% 实时同步！

---

## 第四步：电脑端也连上云端同步
打开电脑桌面上的 **刷剧英语 BingeFluent** → 左侧 **⚙️ 设置** → 第 3 项 **「云端同步服务器」** 填入你的云端网址 → 点 **「应用并重载」** → 用同一个账号登录，电脑和手机数据即刻实时同步！

---

## 附：后续如何开通 Google / QQ / 微信登录？
后端已预留标准 OAuth 入口，后续拿到对应平台凭证后，在云端服务器配置以下环境变量即可：
* **Google 登录**：`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`
* **QQ 登录**：`QQ_APP_ID`、`QQ_APP_KEY`（QQ 互联个人可申请）
* **微信登录**：`WECHAT_APP_ID`、`WECHAT_APP_SECRET`（需微信开放平台企业主体认证）
