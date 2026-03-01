import paramiko
import time
import socket
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
import os

# ================== 配置信息 ==================
# 请根据实际情况修改以下参数
def _int_env(name, default):
    val = os.getenv(name)
    return int(val) if val is not None and val != "" else default

SWITCH_LIST_FILE = os.getenv("SWITCH_LIST_FILE", "switch_list.txt")
TFTP_SERVER_IP = os.getenv("TFTP_SERVER_IP")
SSH_USERNAME = os.getenv("SSH_USERNAME")
SSH_PASSWORD = os.getenv("SSH_PASSWORD")
SSH_PORT = _int_env("SSH_PORT", 22)
COMMAND_DELAY = _int_env("COMMAND_DELAY", 1)
TIMEOUT = _int_env("TIMEOUT", 30)
PING_TIMEOUT = _int_env("PING_TIMEOUT", 2)

# ================== SMTP 邮件配置 ==================
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = _int_env("SMTP_PORT", 25)
SMTP_USERNAME = os.getenv("SMTP_USERNAME")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
_receivers = os.getenv("RECEIVER_EMAILS")
RECEIVER_EMAILS = [e.strip() for e in _receivers.split(",")] if _receivers else []
EMAIL_SUBJECT = f"交换机配置备份任务报告 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

# ================== 函数定义 ==================

def get_switch_ips(filename):
    """从文件中读取交换机IP列表"""
    try:
        with open(filename, 'r') as f:
            ips = [line.strip() for line in f if line.strip()]
        return ips
    except FileNotFoundError:
        print(f"错误：交换机列表文件 {filename} 不存在")
        return []

def is_switch_online(ip, port=SSH_PORT):
    """检测交换机是否在线（通过端口连通性检测）"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(PING_TIMEOUT)
            result = s.connect_ex((ip, port))
            return result == 0
    except Exception as e:
        print(f"检测 {ip} 在线状态时出错: {str(e)}")
        return False

def backup_switch_config(ip):
    """备份单个交换机配置"""
    print(f"\n#####################　开始处理交换机 {ip} #########################")
    
    # 先检测交换机是否在线
    if not is_switch_online(ip):
        print(f"交换机 {ip} 不在线，跳过备份")
        return False, "设备不在线"

    if not SSH_USERNAME or not SSH_PASSWORD:
        print("SSH认证信息未配置，跳过备份")
        return False, "SSH认证未配置"

    # 初始化SSH客户端
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    try:
        ssh.connect(
            hostname=ip,
            port=SSH_PORT,
            username=SSH_USERNAME,
            password=SSH_PASSWORD,
            timeout=TIMEOUT,
            look_for_keys=False,
            allow_agent=False
        )
        
        channel = ssh.invoke_shell()
        time.sleep(COMMAND_DELAY)
        
        # 构造备份命令
        backup_date = datetime.now().strftime("%Y%m%d")
        filename = f"{ip}_{backup_date}_startup.cfg"
        if not TFTP_SERVER_IP:
            print("TFTP服务器IP未配置，跳过备份命令")
            return False, "TFTP服务器未配置"
        backup_command = f"backup startup-configuration to {TFTP_SERVER_IP} {filename}\n"
        print(f"执行命令: {backup_command.strip()}")
        channel.send(backup_command)
        time.sleep(COMMAND_DELAY * 5)  # 给备份足够时间
        
        # 读取输出
        output = channel.recv(65535).decode('utf-8', errors='ignore')
        
        if "Done" in output or "finished" in output:
            print(f"交换机 {ip} 配置备份成功√")
            return True, "备份成功"
        else:
            print(f"交换机 {ip} 备份失败（输出中未找到 'Done' 或 'finished'）")
            return False, f"备份失败，输出：{output[:200]}..."

    except Exception as e:
        error_msg = f"连接或操作交换机 {ip} 时出错: {str(e)}"
        print(error_msg)
        return False, f"连接失败：{str(e)}"
    finally:
        if ssh.get_transport() is not None and ssh.get_transport().is_active():
            ssh.close()

def send_email(summary, success_list, fail_list, offline_list):
    """发送邮件通知"""
    if not SMTP_SERVER or not SMTP_USERNAME or not SMTP_PASSWORD or not RECEIVER_EMAILS:
        print("邮件配置不完整，跳过发送")
        return
    try:
        # 创建邮件对象
        msg = MIMEMultipart()
        msg['To'] = Header("IT运维团队", 'utf-8')
        msg['Subject'] = Header(EMAIL_SUBJECT, 'utf-8')

        # 构建邮件正文
        body = f"""
        <h2>交换机配置备份任务报告</h2>
        <p><strong>备份位置：</strong> TFTP: {TFTP_SERVER_IP if TFTP_SERVER_IP else '未配置'}</p>
        <p><strong>执行时间：</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        <p><strong>总设备数：</strong> {summary['total']}</p>
        <p><strong>成功备份：</strong> {summary['success']} 台</p>
        <p><strong>备份失败：</strong> {summary['fail']} 台</p>
        <p><strong>设备不在线：</strong> {summary['offline']} 台</p>

        <h3>✅ 成功设备列表：</h3>
        <ul>
        {''.join(f'<li>{ip}</li>' for ip in success_list)}
        </ul>

        <h3>❌ 失败设备列表：</h3>
        <ul>
        {''.join(f'<li>{ip} - {reason}</li>' for ip, reason in fail_list)}
        </ul>

        <h3>⚠️ 不在线设备列表：</h3>
        <ul>
        {''.join(f'<li>{ip}</li>' for ip in offline_list)}
        </ul>

        <hr>
        <p><small>本邮件由自动化脚本生成，无需回复。</small></p>
        """
        
        msg.attach(MIMEText(body, 'html', 'utf-8'))

        # 连接SMTP服务器并发送
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.sendmail(SMTP_USERNAME, RECEIVER_EMAILS, msg.as_string())
        server.quit()

        print("✅ 邮件发送成功！")
    except Exception as e:
        print(f"❌ 邮件发送失败: {str(e)}")

def main():
    """主函数"""
    # 获取交换机IP列表
    switch_ips = get_switch_ips(SWITCH_LIST_FILE)
    if not switch_ips:
        print("没有可用的交换机IP，程序退出")
        return

    print(f"共发现 {len(switch_ips)} 台交换机，开始批量处理...")

    # 记录结果
    success_count = 0
    fail_count = 0
    offline_count = 0
    success_list = []
    fail_list = []
    offline_list = []

    # 逐个处理交换机
    for ip in switch_ips:
        result, reason = backup_switch_config(ip)
        if result:
            success_count += 1
            success_list.append(ip)
        else:
            if not is_switch_online(ip):
                offline_count += 1
                offline_list.append(ip)
            else:
                fail_count += 1
                fail_list.append((ip, reason))
        time.sleep(2)  # 避免压力过大

    # 输出总结报告
    summary = {
        'total': len(switch_ips),
        'success': success_count,
        'fail': fail_count,
        'offline': offline_count
    }

    report = f"""
    处理完成！总计 {len(switch_ips)} 台交换机
    成功备份: {success_count} 台
    备份失败: {fail_count} 台
    设备不在线: {offline_count} 台
    """
    print(report)

    # 发送邮件
    send_email(summary, success_list, fail_list, offline_list)

if __name__ == "__main__":
    main()
