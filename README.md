# AI剧本审核数据看板

交互式数据可视化看板，用于分析AI剧本审核标签数据。

## 功能

- 双周对比分析
- 波动率分析
- 占比分析
- 多周趋势图
- 热力图

## 部署到 Streamlit Cloud

1. 上传文件到GitHub
2. 登录 https://streamlit.io/cloud
3. 点击 "New app"
4. 选择仓库和 `dashboard_app_cloud.py`
5. 配置 Secrets（见下方）
6. 部署

### Secrets 配置

在 Streamlit Cloud 的 App Settings > Secrets 中添加：

```toml
[database]
host = "你的数据库地址"
port = 3306
user = "用户名"
password = "密码"
database = "数据库名"
```

## 本地运行

```bash
pip install -r requirements.txt
streamlit run dashboard_app_cloud.py
```

需要在 `.streamlit/secrets.toml` 中配置数据库信息。
