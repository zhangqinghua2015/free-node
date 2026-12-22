# free-node 新机器部署与运行指南

在新机器（Ubuntu / Debian）上部署 `free-node` 时，按顺序补齐系统依赖、`yt-dlp` Node.js 运行时、Python 虚拟环境、有效 `cookies.txt` 以及 Git 免密 Token 凭证，即可完整运行并自动推送。

## 1. 安装系统依赖并启用 `yt-dlp` 的 Node.js 运行时

1. 更新软件源并安装 `git`、`python3-venv`、`python3-pip`、`nodejs` 和 `ffmpeg`（提供 `ffmpeg` 与 `ffprobe`，用于裁剪音频与视频抽帧）：

```bash
apt update && apt install -y git python3-venv python3-pip nodejs ffmpeg
```

2. 写入 `yt-dlp` 全局配置，自动调用 Node.js 解算 YouTube JS 挑战：

```bash
mkdir -p /etc/yt-dlp
echo "--js-runtimes node" > /etc/yt-dlp/config
```

## 2. 克隆仓库并安装 Python 虚拟环境依赖

1. 将仓库克隆到持久化目录 `/root/free-node`（仓库已包含 `main.py`、`audio_extractor.py`、`requirements.txt` 和 `.github/workflows/extract.yml`）：

```bash
cd /root
git clone https://github.com/zhangqinghua2015/free-node.git
cd /root/free-node
```

2. 创建 `.venv` 虚拟环境并安装全部依赖（包含 `yt-dlp[default]` 和 `faster-whisper`）：

```bash
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -r requirements.txt
```

3. 在无 GPU、共享 CPU 的容器上提前缓存一次 `faster-whisper` 的 `base` 模型，避免首次正式任务等待下载：

```bash
OMP_NUM_THREADS=2 .venv/bin/python -c 'from faster_whisper import WhisperModel; WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)'
```

## 3. 放入有效的 `cookies.txt`

1. 在本地电脑打开浏览器无痕窗口并登录 YouTube（建议使用备用账号）。
2. 使用 Cookie 导出扩展导出 Netscape 格式的 `cookies.txt`，导出后立刻关闭无痕窗口，防止浏览器继续刷新导致会话 Cookie 轮换失效。
3. 上传文件至 `/root/free-node/cookies.txt`（必须与运行 `main.py` 时的工作目录一致）。
4. 确认 `.gitignore` 已排除 `cookies.txt` 和 `.venv/`，避免误提交到公开仓库：

```bash
grep -qxF "cookies.txt" .gitignore || echo "cookies.txt" >> .gitignore
grep -qxF ".venv/" .gitignore || echo ".venv/" >> .gitignore
```

## 4. 配置 Git 身份与免密推送凭证

1. 设置全局提交者用户名和邮箱，并开启本地凭证存储：

```bash
cd /root/free-node
git config --global user.name "zhangqinghua2015"
git config --global user.email "你的邮箱@example.com"
git config --global credential.helper store
```

2. 在 GitHub 的 **Settings -> Developer settings -> Personal access tokens** 中准备一条具备仓库读写权限的令牌（Classic Token 勾选 `repo`，Fine-grained Token 对 `free-node` 开启 `Contents: Read and write`）。
3. 同步一次远程 `master` 分支并触发一次推送，把令牌保存到本机（以后定时任务会自动免密使用）：

```bash
git pull --rebase origin master
git push origin master
```

* `Username` 提示处输入：`zhangqinghua2015`
* `Password` 提示处直接粘贴令牌后按回车（终端默认不显示输入字符，不要填账号登录密码）

## 5. 验证媒体解析与双频道运行

1. 用 `yt-dlp` 检查能否正常调用 Node.js 解出音视频格式（将 `QA2d8iDeWJs` 替换为任意最新视频 ID）：

```bash
cd /root/free-node
.venv/bin/python -m yt_dlp -F --cookies cookies.txt QA2d8iDeWJs
```

2. 确认日志出现 `[jsc:node] Solving JS challenges using node` 且列出 `mp4`、`m4a` 或 `webm` 格式后，实跑两个频道：

```bash
OMP_NUM_THREADS=2 .venv/bin/python main.py jcnode
OMP_NUM_THREADS=2 .venv/bin/python main.py QFZYFX
```

## 6. 配置每 8 小时自动更新任务

* **容器面板计划任务（如 Altare 的 Schedules）**：Cron 表达式填 `0 0/8 * * *`，命令填入：

```bash
cd /root/free-node && git pull --rebase origin master && OMP_NUM_THREADS=2 .venv/bin/python main.py jcnode; OMP_NUM_THREADS=2 .venv/bin/python main.py QFZYFX
```

* **普通 Linux 主机的 `crontab`**：

```bash
(crontab -l 2>/dev/null | grep -v "free-node"; echo "0 */8 * * * cd /root/free-node && git pull --rebase origin master >> /var/log/free-node.log 2>&1 && OMP_NUM_THREADS=2 .venv/bin/python main.py jcnode >> /var/log/free-node.log 2>&1; OMP_NUM_THREADS=2 .venv/bin/python main.py QFZYFX >> /var/log/free-node.log 2>&1") | crontab -
```

## 常见报错速查

* **`returned no media formats` 或 `Only images are available`**：检查 `/etc/yt-dlp/config` 是否含 `--js-runtimes node`、`node -v` 是否正常，以及 `cookies.txt` 是否过期。
* **`Author identity unknown`**：补跑第 4 步里的 `git config --global user.name` 和 `user.email`。
* **`Password authentication is not supported`**：在 `Password` 提示处粘贴 `ghp_` 或 `github_pat_` 令牌，不要输入登录密码；若曾输错导致缓存了错误凭证，先删掉 `~/.git-credentials` 再重跑 `git push origin master`。
* **`rejected - non-fast-forward`**：先执行 `git pull --rebase origin master` 拉取 `.github/workflows/extract.yml` 自动生成的 `.yaml` 提交，再执行 `git push origin master`。
