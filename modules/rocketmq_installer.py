"""RocketMQ 安装模块"""

import logging
import paramiko
import time
from pathlib import Path

logger = logging.getLogger(__name__)


class RocketMQInstaller:
    """RocketMQ 安装器"""
    
    def __init__(self, config):
        """初始化安装器"""
        self.config = config
        self.rocketmq_config = config.get_rocketmq_config()
        self.aws_config = config.get_aws_config()
        
        self.version = self.rocketmq_config['version']
        self.download_url = self.rocketmq_config['download_url']
        self.ssh_key_path = Path(self.aws_config['ssh_key_path']).expanduser()
    
    def install_nameserver(self, instance):
        """在 NameServer 实例上安装 RocketMQ"""
        private_ip = instance['PrivateIpAddress']
        instance_id = instance['InstanceId']
        
        logger.info(f"开始在 {instance_id} ({private_ip}) 上安装 RocketMQ")
        
        try:
            ssh = self._connect_ssh(private_ip)
            
            # 安装 RocketMQ
            self._install_rocketmq_base(ssh)
            
            # 配置 JVM 参数
            ns_config = self.rocketmq_config['nameserver']
            self._configure_nameserver_jvm(ssh, ns_config['jvm_heap'])
            
            ssh.close()
            logger.info(f"NameServer 安装完成: {instance_id}")
        
        except Exception as e:
            logger.error(f"安装失败 {instance_id}: {e}")
            raise
    
    def install_broker(self, instance):
        """在 Broker 实例上安装 RocketMQ"""
        private_ip = instance['PrivateIpAddress']
        instance_id = instance['InstanceId']
        
        logger.info(f"开始在 {instance_id} ({private_ip}) 上安装 RocketMQ")
        
        try:
            ssh = self._connect_ssh(private_ip)
            
            # 安装 RocketMQ
            self._install_rocketmq_base(ssh)
            
            # 配置 JVM 参数
            # 从标签中获取 broker 配置
            tags = {tag['Key']: tag['Value'] for tag in instance.get('Tags', [])}
            role = tags.get('Role', '')
            
            if 'Master' in role:
                masters = self.rocketmq_config['broker']['masters']
                broker_name = tags.get('broker_name', '')
                broker_cfg = next((m for m in masters if m['name'] == broker_name), masters[0])
                jvm_heap = broker_cfg['jvm_heap']
            else:
                slaves = self.rocketmq_config['broker']['slaves']
                broker_name = tags.get('broker_name', '')
                broker_cfg = next((s for s in slaves if s['name'] == broker_name), slaves[0])
                jvm_heap = broker_cfg['jvm_heap']
            
            self._configure_broker_jvm(ssh, jvm_heap)
            
            ssh.close()
            logger.info(f"Broker 安装完成: {instance_id}")
        
        except Exception as e:
            logger.error(f"安装失败 {instance_id}: {e}")
            raise
    
    def _connect_ssh(self, host, username='ec2-user', retries=5):
        """建立 SSH 连接"""
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        for attempt in range(retries):
            try:
                ssh.connect(
                    hostname=host,
                    username=username,
                    key_filename=str(self.ssh_key_path),
                    timeout=30
                )
                logger.debug(f"SSH 连接成功: {host}")
                return ssh
            except Exception as e:
                if attempt < retries - 1:
                    logger.warning(f"SSH 连接失败，重试 {attempt + 1}/{retries}: {e}")
                    time.sleep(10)
                else:
                    logger.error(f"SSH 连接失败: {host}")
                    raise
    
    def _execute_command(self, ssh, command, check_error=True):
        """执行 SSH 命令"""
        logger.debug(f"执行命令: {command}")
        stdin, stdout, stderr = ssh.exec_command(command)
        
        exit_code = stdout.channel.recv_exit_status()
        output = stdout.read().decode('utf-8')
        error = stderr.read().decode('utf-8')
        
        if check_error and exit_code != 0:
            logger.error(f"命令执行失败: {command}")
            logger.error(f"错误输出: {error}")
            raise Exception(f"命令执行失败: {error}")
        
        return output, error, exit_code
    
    def _install_rocketmq_base(self, ssh):
        """安装 RocketMQ 基础环境"""
        commands = [
            # 创建安装目录
            "sudo mkdir -p /opt/rocketmq",
            "sudo chown ec2-user:ec2-user /opt/rocketmq",
            
            # 下载 RocketMQ
            f"cd /opt/rocketmq && wget -q {self.download_url}",
            
            # 解压
            f"cd /opt/rocketmq && unzip -q rocketmq-all-{self.version}-bin-release.zip",
            f"cd /opt/rocketmq && mv rocketmq-all-{self.version}-bin-release rocketmq-{self.version}",
            
            # 设置环境变量
            f"echo 'export ROCKETMQ_HOME=/opt/rocketmq/rocketmq-{self.version}' >> ~/.bashrc",
            "echo 'export PATH=$PATH:$ROCKETMQ_HOME/bin' >> ~/.bashrc",
            
            # 创建数据目录
            "mkdir -p /data/rocketmq/{store,logs}",
            
            # 设置 Java 环境
            "echo 'export JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto' >> ~/.bashrc",
        ]
        
        for cmd in commands:
            self._execute_command(ssh, cmd)
        
        logger.info("RocketMQ 基础安装完成")
    
    def _configure_nameserver_jvm(self, ssh, heap_size):
        """配置 NameServer JVM 参数"""
        # 不修改原始脚本，而是通过环境变量设置 JVM 参数
        logger.info(f"NameServer JVM 配置: heap={heap_size} (将通过 systemd 环境变量设置)")
    
    def _configure_broker_jvm(self, ssh, heap_size):
        """配置 Broker JVM 参数"""
        # 不修改原始脚本，而是通过环境变量设置 JVM 参数
        # 这样更安全，不会破坏脚本语法
        logger.info(f"Broker JVM 配置: heap={heap_size} (将通过 systemd 环境变量设置)")
