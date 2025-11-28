"""RocketMQ 集群管理模块"""

import logging
import paramiko
import time
from pathlib import Path
from jinja2 import Template

logger = logging.getLogger(__name__)


class ClusterManager:
    """RocketMQ 集群管理器"""
    
    def __init__(self, config, aws_manager):
        """初始化集群管理器"""
        self.config = config
        self.aws_manager = aws_manager
        self.rocketmq_config = config.get_rocketmq_config()
        self.aws_config = config.get_aws_config()
        self.security_config = config.get_security_config()
        
        self.version = self.rocketmq_config['version']
        self.cluster_name = self.rocketmq_config['cluster_name']
        self.ssh_key_path = Path(self.aws_config['ssh_key_path']).expanduser()
    
    def configure_nameservers(self, nameserver_instances):
        """配置 NameServer"""
        for instance in nameserver_instances:
            private_ip = instance['PrivateIpAddress']
            instance_id = instance['InstanceId']
            
            logger.info(f"配置 NameServer: {instance_id} ({private_ip})")
            
            try:
                ssh = self._connect_ssh(private_ip)
                
                # 创建 systemd 服务
                self._create_nameserver_service(ssh)
                
                ssh.close()
                logger.info(f"NameServer 配置完成: {instance_id}")
            
            except Exception as e:
                logger.error(f"配置失败 {instance_id}: {e}")
                raise
    
    def configure_brokers(self, nameserver_instances, broker_instances):
        """配置 Broker"""
        # 获取 NameServer 地址列表
        nameserver_addrs = ';'.join([
            f"{ns['PrivateIpAddress']}:9876"
            for ns in nameserver_instances
        ])
        
        for instance in broker_instances:
            private_ip = instance['PrivateIpAddress']
            instance_id = instance['InstanceId']
            
            # 获取实例标签
            tags = {tag['Key']: tag['Value'] for tag in instance.get('Tags', [])}
            role = tags.get('Role', '')
            broker_name = tags.get('broker_name', '')
            broker_id = int(tags.get('broker_id', '0'))
            
            logger.info(f"配置 Broker: {instance_id} ({private_ip}) - {role}")
            
            try:
                ssh = self._connect_ssh(private_ip)
                
                # 生成 Broker 配置文件
                broker_config = self._generate_broker_config(
                    broker_name=broker_name,
                    broker_id=broker_id,
                    broker_ip=private_ip,
                    nameserver_addrs=nameserver_addrs,
                    is_master=(broker_id == 0)
                )
                
                # 上传配置文件
                self._upload_broker_config(ssh, broker_config, broker_id)
                
                # 配置 ACL（如果启用）
                if self.security_config.get('enable_acl', False):
                    self._configure_acl(ssh)
                
                # 获取 JVM 配置
                broker_config = self.rocketmq_config['broker']
                if broker_id == 0:  # Master
                    masters = broker_config['masters']
                    broker_cfg = next((m for m in masters if m['name'] == broker_name), masters[0])
                else:  # Slave
                    slaves = broker_config['slaves']
                    broker_cfg = next((s for s in slaves if s['name'] == broker_name), slaves[0])
                
                heap_size = broker_cfg.get('jvm_heap', '8g')
                
                # 创建 systemd 服务
                self._create_broker_service(ssh, broker_id, heap_size)
                
                ssh.close()
                logger.info(f"Broker 配置完成: {instance_id}")
            
            except Exception as e:
                logger.error(f"配置失败 {instance_id}: {e}")
                raise
    
    def start_services(self, nameserver_instances, broker_instances):
        """启动服务"""
        # 先启动 NameServer
        logger.info("启动 NameServer 服务...")
        for instance in nameserver_instances:
            private_ip = instance['PrivateIpAddress']
            instance_id = instance['InstanceId']
            
            try:
                ssh = self._connect_ssh(private_ip)
                self._execute_command(ssh, "sudo systemctl start rocketmq-namesrv")
                self._execute_command(ssh, "sudo systemctl enable rocketmq-namesrv")
                ssh.close()
                
                logger.info(f"NameServer 已启动: {instance_id}")
            except Exception as e:
                logger.error(f"启动 NameServer 失败 {instance_id}: {e}")
                raise
        
        # 等待 NameServer 启动
        logger.info("等待 NameServer 启动...")
        time.sleep(10)
        
        # 启动 Broker
        logger.info("启动 Broker 服务...")
        for instance in broker_instances:
            private_ip = instance['PrivateIpAddress']
            instance_id = instance['InstanceId']
            
            try:
                ssh = self._connect_ssh(private_ip)
                self._execute_command(ssh, "sudo systemctl start rocketmq-broker")
                self._execute_command(ssh, "sudo systemctl enable rocketmq-broker")
                ssh.close()
                
                logger.info(f"Broker 已启动: {instance_id}")
            except Exception as e:
                logger.error(f"启动 Broker 失败 {instance_id}: {e}")
                raise
        
        # 等待 Broker 启动
        logger.info("等待 Broker 启动...")
        time.sleep(15)
    
    def verify_cluster(self, nameserver_instances):
        """验证集群状态"""
        nameserver_addrs = ';'.join([
            f"{ns['PrivateIpAddress']}:9876"
            for ns in nameserver_instances
        ])
        
        # 在第一个 NameServer 上执行验证
        first_ns = nameserver_instances[0]
        private_ip = first_ns['PrivateIpAddress']
        
        try:
            ssh = self._connect_ssh(private_ip)
            
            # 检查集群状态
            cmd = f"""
            export NAMESRV_ADDR='{nameserver_addrs}'
            cd /opt/rocketmq/rocketmq-{self.version}
            sh bin/mqadmin clusterList -n $NAMESRV_ADDR
            """
            
            output, error, exit_code = self._execute_command(ssh, cmd, check_error=False)
            
            ssh.close()
            
            if exit_code == 0:
                # 解析输出，统计 Broker 数量
                # 每个 Broker 行包含集群名称，统计包含集群名称的行数（排除表头）
                lines = output.strip().split('\n')
                broker_count = 0
                for line in lines:
                    # 跳过表头和空行
                    if line.strip() and not line.startswith('#') and self.cluster_name in line:
                        broker_count += 1
                
                return {
                    'success': True,
                    'nameserver_addr': nameserver_addrs,
                    'broker_count': broker_count,
                    'output': output
                }
            else:
                return {
                    'success': False,
                    'error': error
                }
        
        except Exception as e:
            logger.error(f"验证集群失败: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _connect_ssh(self, host, username='ec2-user', retries=3):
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
                return ssh
            except Exception as e:
                if attempt < retries - 1:
                    time.sleep(5)
                else:
                    raise
    
    def _execute_command(self, ssh, command, check_error=True):
        """执行 SSH 命令"""
        stdin, stdout, stderr = ssh.exec_command(command)
        exit_code = stdout.channel.recv_exit_status()
        output = stdout.read().decode('utf-8')
        error = stderr.read().decode('utf-8')
        
        if check_error and exit_code != 0:
            raise Exception(f"命令执行失败: {error}")
        
        return output, error, exit_code

    
    def _generate_broker_config(self, broker_name, broker_id, broker_ip,
                                nameserver_addrs, is_master):
        """生成 Broker 配置"""
        broker_config = self.rocketmq_config['broker']
        cluster_name = self.rocketmq_config['cluster_name']
        
        config_template = """
# Broker 配置文件
brokerClusterName={{ cluster_name }}
brokerName={{ broker_name }}
brokerId={{ broker_id }}

# NameServer 地址
namesrvAddr={{ nameserver_addrs }}

# 监听端口
listenPort=10911

# Broker IP
brokerIP1={{ broker_ip }}

# 存储路径
storePathRootDir=/data/rocketmq/store
storePathCommitLog=/data/rocketmq/store/commitlog
storePathConsumeQueue=/data/rocketmq/store/consumequeue
storePathIndex=/data/rocketmq/store/index

# 删除文件时间点
deleteWhen=04

# 文件保留时间（小时）
fileReservedTime={{ file_reserved_time }}

# 刷盘方式
flushDiskType={{ flush_disk_type }}

# Broker 角色
brokerRole={{ broker_role }}

# 启用 Proxy
enableProxy={{ enable_proxy }}

# 自动创建配置
autoCreateTopicEnable={{ auto_create_topic }}
autoCreateSubscriptionGroup={{ auto_create_topic }}

# 消息大小限制
maxMessageSize=4194304

# 线程池配置
sendMessageThreadPoolNums=16
pullMessageThreadPoolNums=16
queryMessageThreadPoolNums=8
adminBrokerThreadPoolNums=16
clientManageThreadPoolNums=32
consumerManageThreadPoolNums=32

# ACL 配置
aclEnable={{ 'true' if enable_acl else 'false' }}
"""
        
        template = Template(config_template)
        
        # 获取 ACL 配置
        enable_acl = self.security_config.get('enable_acl', False)
        
        config_content = template.render(
            cluster_name=cluster_name,
            broker_name=broker_name,
            broker_id=broker_id,
            broker_ip=broker_ip,
            nameserver_addrs=nameserver_addrs,
            file_reserved_time=broker_config['file_reserved_time'],
            flush_disk_type=broker_config['flush_disk_type'],
            broker_role='ASYNC_MASTER' if is_master else 'SLAVE',
            enable_proxy='true' if broker_config['enable_proxy'] else 'false',
            auto_create_topic='true' if broker_config['auto_create_topic'] else 'false',
            enable_acl=enable_acl
        )
        
        logger.info(f"Broker 配置生成完成 (ACL: {'启用' if enable_acl else '禁用'})")
        
        return config_content
    
    def _upload_broker_config(self, ssh, config_content, broker_id):
        """上传 Broker 配置文件"""
        config_file = f"/opt/rocketmq/rocketmq-{self.version}/conf/broker.properties"
        
        # 使用 SFTP 上传配置
        sftp = ssh.open_sftp()
        with sftp.file(config_file, 'w') as f:
            f.write(config_content)
        sftp.close()
        
        logger.info(f"Broker 配置文件已上传: {config_file}")
    
    def _configure_acl(self, ssh):
        """配置 ACL"""
        # 检查是否启用 ACL
        enable_acl = self.security_config.get('enable_acl', False)
        
        if not enable_acl:
            logger.info("ACL 已禁用，跳过 ACL 配置")
            return
        
        acl_accounts = self.security_config.get('acl_accounts', [])
        
        if not acl_accounts:
            logger.warning("ACL 已启用但未配置账号，跳过")
            return
        
        # 生成 ACL 配置
        acl_config = "# ACL 配置\n"
        acl_config += "globalWhiteRemoteAddresses:\n"
        acl_config += f"  - {self.security_config['allowed_cidr']}\n\n"
        acl_config += "accounts:\n"
        
        for account in acl_accounts:
            acl_config += f"  - accessKey: {account['access_key']}\n"
            acl_config += f"    secretKey: {account['secret_key']}\n"
            acl_config += f"    admin: {str(account.get('admin', False)).lower()}\n"
            
            if 'permissions' in account:
                acl_config += "    topicPerms:\n"
                for perm in account['permissions']:
                    # 修复：topic 和 perm 都需要引号，避免 YAML 解析错误
                    topic = perm['topic']
                    perm_value = perm['perm']
                    acl_config += f"      - \"{topic}={perm_value}\"\n"
            
            acl_config += "\n"
        
        # 上传 ACL 配置
        acl_file = f"/opt/rocketmq/rocketmq-{self.version}/conf/plain_acl.yml"
        sftp = ssh.open_sftp()
        with sftp.file(acl_file, 'w') as f:
            f.write(acl_config)
        sftp.close()
        
        logger.info("ACL 配置已上传")
    
    def _create_nameserver_service(self, ssh):
        """创建 NameServer systemd 服务"""
        # 获取 JVM 配置
        ns_config = self.rocketmq_config['nameserver']
        heap_size = ns_config.get('jvm_heap', '4g')
        
        service_content = f"""[Unit]
Description=RocketMQ NameServer
After=network.target

[Service]
Type=simple
User=ec2-user
Group=ec2-user
Environment="JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto"
Environment="JAVA_OPT=-server -Xms{heap_size} -Xmx{heap_size} -Xmn2g -XX:+UseG1GC"
ExecStart=/opt/rocketmq/rocketmq-{self.version}/bin/mqnamesrv
ExecStop=/opt/rocketmq/rocketmq-{self.version}/bin/mqshutdown namesrv
Restart=on-failure
RestartSec=10
LimitNOFILE=655350

[Install]
WantedBy=multi-user.target
"""
        
        # 上传服务文件
        service_file = "/tmp/rocketmq-namesrv.service"
        sftp = ssh.open_sftp()
        with sftp.file(service_file, 'w') as f:
            f.write(service_content)
        sftp.close()
        
        # 移动到 systemd 目录
        self._execute_command(ssh, f"sudo mv {service_file} /etc/systemd/system/")
        self._execute_command(ssh, "sudo systemctl daemon-reload")
        
        logger.info("NameServer systemd 服务已创建")
    
    def _create_broker_service(self, ssh, broker_id, heap_size='8g'):
        """创建 Broker systemd 服务"""
        service_content = f"""[Unit]
Description=RocketMQ Broker
After=network.target

[Service]
Type=simple
User=ec2-user
Group=ec2-user
Environment="JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto"
Environment="JAVA_OPT=-server -Xms{heap_size} -Xmx{heap_size} -XX:+UseG1GC -XX:MaxGCPauseMillis=200"
ExecStart=/opt/rocketmq/rocketmq-{self.version}/bin/mqbroker -c /opt/rocketmq/rocketmq-{self.version}/conf/broker.properties
ExecStop=/opt/rocketmq/rocketmq-{self.version}/bin/mqshutdown broker
Restart=on-failure
RestartSec=10
LimitNOFILE=655350

[Install]
WantedBy=multi-user.target
"""
        
        # 上传服务文件
        service_file = "/tmp/rocketmq-broker.service"
        sftp = ssh.open_sftp()
        with sftp.file(service_file, 'w') as f:
            f.write(service_content)
        sftp.close()
        
        # 移动到 systemd 目录
        self._execute_command(ssh, f"sudo mv {service_file} /etc/systemd/system/")
        self._execute_command(ssh, "sudo systemctl daemon-reload")
        
        logger.info("Broker systemd 服务已创建")
