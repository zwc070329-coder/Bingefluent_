<div align="center">
  <img src="frontend/icons/icon-192.png" width="88" height="88" alt="刷剧英语 BingeFluent" style="border-radius:20px;" />
  <h1>刷剧英语 BingeFluent</h1>
  <p><strong>AI 美剧 / 英剧 / 英语电影看前预习、整集剧本点词与盲听闪卡系统</strong></p>
  <p>输入剧名集数或电影名称，无需下载视频，自动提炼地道口语短语、连读提示与带说话人整集剧本，刷着剧就流利了。</p>
</div>

---

## 立即下载与使用

前往 **[Releases 最新正式版](https://github.com/zwc070329-coder/Bingefluent_/releases/latest)** 直接下载安装包，或直接在线使用：

| 平台 | 获取方式 | 说明 |
| :--- | :--- | :--- |
| **Windows 电脑版** | [下载 `BingeFluent-Windows.exe`](https://github.com/zwc070329-coder/Bingefluent_/releases/latest/download/BingeFluent-Windows.exe) | 绿色免安装，双击即开独立桌面窗口，免装 Python |
| **Android 安卓版** | [下载 `BingeFluent-Android.apk`](https://github.com/zwc070329-coder/Bingefluent_/releases/latest/download/BingeFluent-Android.apk) | 原生安卓安装包，支持手机端独立全屏运行 |
| **iPhone / iPad** | Safari 打开 [bingefluent.onrender.com](https://bingefluent.onrender.com) | 点击底部「分享 → 添加到主屏幕」即可像原生 App 全屏使用 |
| **网页直达** | [https://bingefluent.onrender.com](https://bingefluent.onrender.com) | 电脑/平板/手机任意浏览器即开即用 |

> 注册登录同一账号后，电脑端与手机端的片库、生词闪卡、复习进度和词汇画像自动实时云端同步，且已内置官方免费 AI（也可在「用户设置」中填入自己的个人 API Key）。

---

## 核心功能

- **剧集 & 电影双模式**：输入任意美剧/英剧（含季、集）或英语电影，自动提炼高频动词短语、俚语习语与 B2/C1 核心表达。
- **科学两阶段词汇量测评**：基于 18,000 词干净大词库，融合「60 词宽频速扫 + 隐藏假词防虚高」与「20 题 CAT-IRT 实时自适应精测 + 6 题影视短语」，测完自动写入专属个人词频过滤门槛，告别推送早就认识的基础词。
- **整集剧本 · 带说话人 & 点词查短语**：查看每句标注角色名的整集英文剧本，点击任意单词或拖选任意短语即可结合上下文查释义，一键加入盲听闪卡。
- **盲听闪卡 & SM-2 间隔复习**：内置神经语音 TTS（正常语速 + 慢速连读精听），先听后看，配合防剧透模式与遗忘曲线复习。
- **瑞士极简界面 & 三套主题**：提供 **极简白 / 奶油纸 / 极简黑** 三种配色，左下角一键切换。

---

## 开发者本地运行（可选）

```bash
python -m venv .venv
.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python desktop_app.py
```
