# 交换机配置备份脚本（脱敏版）

本项目用于批量备份交换机启动配置。已完成敏感信息脱敏：所有账号、密码、邮箱等不再硬编码，需通过环境变量提供。

## 环境准备
- Python 3.8+
- 安装依赖：

```bash
pip install paramiko
```

## 配置
通过环境变量提供必要参数（PowerShell 示例）：

```powershell
$env:SWITCH_LIST_FILE="switch_list.txt"        # 交换机IP列表文件
$env:TFTP_SERVER_IP="10.0.0.10"                # TFTP服务器IP
$env:SSH_USERNAME="your-username"              # SSH用户名
$env:SSH_PASSWORD="your-password"              # SSH密码
$env:SSH_PORT="22"                             # 可选，默认22
$env:COMMAND_DELAY="1"                         # 可选，默认1
$env:TIMEOUT="30"                              # 可选，默认30
$env:PING_TIMEOUT="2"                          # 可选，默认2

# 邮件通知（可选，配置完整才会发送）
$env:SMTP_SERVER="smtp.example.com"
$env:SMTP_PORT="25"
$env:SMTP_USERNAME="noreply@example.com"
$env:SMTP_PASSWORD="app-password"
$env:SENDER_EMAIL="noreply@example.com"        # 可选
$env:RECEIVER_EMAILS="ops1@example.com,ops2@example.com"
```

说明：
- 未设置的必需项（如 SSH 认证、TFTP_SERVER_IP）会导致对应操作跳过。
- 邮件配置不完整时，脚本会跳过发送邮件。

## 交换机列表
- 默认读取当前目录下的 `switch_list.txt`，每行一个IP。
- 仓库内示例数据使用占位地址（192.0.2.0/24、198.51.100.0/24、203.0.113.0/24），请替换为实际环境。

## 使用

```bash
python switch_backup.py
```

脚本行为：
- 逐台检查在线状态，建立SSH会话，执行备份到 TFTP。
- 生成总结并在邮件配置完整时发送通知。

## 安全提示
- 不要在仓库中存放真实账号密码或生产IP清单。
- 推荐通过 CI/运行环境注入环境变量，避免本地明文保存。
- 如需本地配置文件，建议使用不纳入版本控制的 `.env` 或私密配置，并在代码中通过环境变量读取。
