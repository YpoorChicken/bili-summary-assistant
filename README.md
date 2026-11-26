# B 站 @ 自动总结视频助手

用户在视频评论里 @ 机器人后，机器人读取该视频，生成一段结构化总结，并回复在这条评论下面。

实现路径、接口约束和分步验收见 [docs/技术方案.md](docs/技术方案.md)。

## 步骤 0：确认登录态

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

用专用小号在网页登录一次，把 `SESSDATA`、`bili_jct`、`buvid3`、`DedeUserID` 填进 `.env`。这四项必须来自同一次登录。然后：

```bash
python scripts/check_login.py
```

通过时打印 `isLogin: true`、`mid` 和 `uname`，并且 `mid` 等于 `BILI_DEDEUSERID`。脚本不打印 Cookie。

`.env` 等同账号密码，不要提交。默认 `DRY_RUN=true`。进程入口 `python -m app.main` 要等后续步骤把轮询和工人接上后再用。
