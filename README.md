# MeetSage

## 启动项目

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 `.env`

在项目根目录填写以下配置：

```env
ALIBABA_CLOUD_ACCESS_KEY_ID=你的AccessKeyId
ALIBABA_CLOUD_ACCESS_KEY_SECRET=你的AccessKeySecret
TINGWU_APP_KEY=你的通义听悟AppKey
```

### 3. 可选：刷新前端历史会议清单

如果你本地已经有 `output/` 下的历史会议结果，先执行：

```bash
python scripts/build_frontend_manifest.py
```

### 4. 启动本地服务

在项目根目录运行：

```bash
python -m meetsage serve-web --host 127.0.0.1 --port 4173
```

### 5. 打开前端页面

浏览器访问：

```text
http://127.0.0.1:4173/frontend/
```

## 说明

- 不要再使用 `python -m http.server`
- 前端点击“开始会议”会调用本地 `serve-web` 提供的接口
- 发言人数默认使用自动识别，不需要手动固定人数
- 如果提示缺少麦克风依赖，请先重新执行 `pip install -r requirements.txt`
