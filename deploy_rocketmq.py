#!/usr/bin/env python3
"""
RocketMQ AWS 部署主脚本
"""

import argparse
import logging
import sys
from pathlib import Path

from modules.config_loader import ConfigLoader
from modules.aws_manager import AWSManager
from modules.security_manager import SecurityManager
from modules.instance_manager import InstanceManager
from modules.rocketmq_installer import RocketMQInstaller
from modules.cluster_manager import ClusterManager

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('deployment.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


class RocketMQDeployer:
    """RocketMQ 部署器"""
    
    def __init__(self, config_file='config.yaml'):
        """初始化部署器"""
        self.config = ConfigLoader(config_file)
        self.aws_manager = AWSManager(self.config)
        self.security_manager = SecurityManager(self.config, self.aws_manager)
        self.instance_manager = InstanceManager(self.config, self.aws_manager)
        self.installer = RocketMQInstaller(self.config)
        self.cluster_manager = ClusterManager(self.config, self.aws_manager)
    
    def deploy_infrastructure(self):
        """部署基础设施"""
        logger.info("=" * 60)
        logger.info("开始部署基础设施")
        logger.info("=" * 60)
        
        # 1. 验证 VPC
        logger.info("验证 VPC 配置...")
        if not self.aws_manager.validate_vpc():
            raise Exception("VPC 验证失败")
        
        # 2. 创建安全组
        logger.info("创建安全组...")
        self.security_manager.create_security_groups()
        
        # 3. 启动 NameServer 实例
        logger.info("启动 NameServer 实例...")
        nameserver_instances = self.instance_manager.launch_nameserver_instances()
        logger.info(f"成功启动 {len(nameserver_instances)} 个 NameServer 实例")
        
        # 4. 启动 Broker 实例
        logger.info("启动 Broker 实例...")
        broker_instances = self.instance_manager.launch_broker_instances()
        logger.info(f"成功启动 {len(broker_instances)} 个 Broker 实例")
        
        # 5. 等待实例就绪
        logger.info("等待实例就绪...")
        all_instances = nameserver_instances + broker_instances
        self.instance_manager.wait_for_instances(all_instances)
        
        logger.info("基础设施部署完成")
        return nameserver_instances, broker_instances
    
    def install_rocketmq(self, nameserver_instances, broker_instances):
        """安装 RocketMQ"""
        logger.info("=" * 60)
        logger.info("开始安装 RocketMQ")
        logger.info("=" * 60)
        
        # 1. 在 NameServer 上安装
        logger.info("在 NameServer 节点上安装 RocketMQ...")
        for instance in nameserver_instances:
            logger.info(f"安装到 {instance['InstanceId']} ({instance['PrivateIpAddress']})")
            self.installer.install_nameserver(instance)
        
        # 2. 在 Broker 上安装
        logger.info("在 Broker 节点上安装 RocketMQ...")
        for instance in broker_instances:
            logger.info(f"安装到 {instance['InstanceId']} ({instance['PrivateIpAddress']})")
            self.installer.install_broker(instance)
        
        logger.info("RocketMQ 安装完成")
    
    def configure_cluster(self, nameserver_instances, broker_instances):
        """配置集群"""
        logger.info("=" * 60)
        logger.info("开始配置 RocketMQ 集群")
        logger.info("=" * 60)
        
        # 1. 配置 NameServer
        logger.info("配置 NameServer...")
        self.cluster_manager.configure_nameservers(nameserver_instances)
        
        # 2. 配置 Broker
        logger.info("配置 Broker...")
        self.cluster_manager.configure_brokers(nameserver_instances, broker_instances)
        
        # 3. 启动服务
        logger.info("启动 RocketMQ 服务...")
        self.cluster_manager.start_services(nameserver_instances, broker_instances)
        
        logger.info("集群配置完成")
    
    def verify_cluster(self, nameserver_instances):
        """验证集群"""
        logger.info("=" * 60)
        logger.info("验证集群状态")
        logger.info("=" * 60)
        
        result = self.cluster_manager.verify_cluster(nameserver_instances)
        
        if result['success']:
            logger.info("✓ 集群验证成功")
            logger.info(f"NameServer 地址: {result['nameserver_addr']}")
            logger.info(f"Broker 数量: {result['broker_count']}")
        else:
            logger.error("✗ 集群验证失败")
            raise Exception("集群验证失败")
        
        return result
    
    def deploy(self):
        """执行完整部署"""
        try:
            logger.info("开始 RocketMQ 部署流程")
            
            # 1. 部署基础设施
            nameserver_instances, broker_instances = self.deploy_infrastructure()
            
            # 2. 安装 RocketMQ
            self.install_rocketmq(nameserver_instances, broker_instances)
            
            # 3. 配置集群
            self.configure_cluster(nameserver_instances, broker_instances)
            
            # 4. 验证集群
            result = self.verify_cluster(nameserver_instances)
            
            # 5. 输出部署信息
            self.print_deployment_info(nameserver_instances, broker_instances, result)
            
            logger.info("=" * 60)
            logger.info("RocketMQ 部署成功完成！")
            logger.info("=" * 60)
            
        except Exception as e:
            logger.error(f"部署失败: {str(e)}", exc_info=True)
            raise
    
    def check_status(self):
        """检查集群状态"""
        logger.info("=" * 60)
        logger.info("检查 RocketMQ 集群状态")
        logger.info("=" * 60)
        
        # 获取 NameServer 实例
        nameserver_instances = self._get_instances_by_role('NameServer')
        
        if not nameserver_instances:
            logger.error("未找到 NameServer 实例")
            return
        
        # 验证集群
        result = self.cluster_manager.verify_cluster(nameserver_instances)
        
        if result['success']:
            logger.info(f"✓ 集群连接成功")
            logger.info(f"NameServer 地址: {result['nameserver_addr']}")
            logger.info(f"Broker 数量: {result['broker_count']}")
            
            if result['broker_count'] > 0:
                logger.info("✓ 集群正常")
                print("\n集群详情:")
                print(result.get('output', ''))
            else:
                logger.warning("Broker 数量为 0")
                logger.info("运行以下命令修复: python3 deploy_rocketmq.py --action fix-acl")
        else:
            logger.error(f"集群验证失败: {result.get('error', 'Unknown')}")
    
    def fix_acl(self):
        """禁用所有 Broker 的 ACL 并重启"""
        logger.info("=" * 60)
        logger.info("禁用 ACL 并重启所有 Broker")
        logger.info("=" * 60)
        
        # 获取 Broker 实例
        broker_instances = self._get_instances_by_role('Broker-Master', 'Broker-Slave')
        
        if not broker_instances:
            logger.error("未找到 Broker 实例")
            return
        
        logger.info(f"找到 {len(broker_instances)} 个 Broker 实例")
        
        import paramiko
        import time
        
        for instance in broker_instances:
            instance_id = instance['InstanceId']
            private_ip = instance['PrivateIpAddress']
            
            logger.info(f"处理 {instance_id} ({private_ip})...")
            
            try:
                # SSH 连接
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                ssh.connect(
                    hostname=private_ip,
                    username='ec2-user',
                    key_filename=str(self.config.get_aws_config()['ssh_key_path']),
                    timeout=30
                )
                
                # 禁用 ACL
                cmd = "sed -i 's/aclEnable=true/aclEnable=false/g' /opt/rocketmq/rocketmq-5.3.2/conf/broker.properties"
                stdin, stdout, stderr = ssh.exec_command(cmd)
                stdout.channel.recv_exit_status()
                
                # 重启服务
                cmd = "sudo systemctl restart rocketmq-broker"
                stdin, stdout, stderr = ssh.exec_command(cmd)
                stdout.channel.recv_exit_status()
                
                logger.info(f"  ✓ 已禁用 ACL 并重启")
                
                # 等待启动
                time.sleep(5)
                
                # 检查启动状态
                cmd = "tail -20 ~/logs/rocketmqlogs/broker.log | grep 'boot success'"
                stdin, stdout, stderr = ssh.exec_command(cmd)
                output = stdout.read().decode('utf-8')
                
                if 'boot success' in output:
                    logger.info(f"  ✓ Broker 启动成功")
                else:
                    logger.warning(f"  ⚠ 未确认启动状态")
                
                ssh.close()
                
            except Exception as e:
                logger.error(f"  ✗ 处理失败: {e}")
        
        logger.info("=" * 60)
        logger.info("处理完成，等待 30 秒后检查集群...")
        logger.info("=" * 60)
        time.sleep(30)
        
        # 检查状态
        self.check_status()
    
    def fix_services(self):
        """重新配置并重启所有服务"""
        logger.info("=" * 60)
        logger.info("重新配置并重启所有服务")
        logger.info("=" * 60)
        
        # 获取实例
        nameserver_instances = self._get_instances_by_role('NameServer')
        broker_instances = self._get_instances_by_role('Broker-Master', 'Broker-Slave')
        
        if not nameserver_instances or not broker_instances:
            logger.error("未找到实例")
            return
        
        # 重新配置
        logger.info("重新配置 NameServer...")
        self.cluster_manager.configure_nameservers(nameserver_instances)
        
        logger.info("重新配置 Broker...")
        self.cluster_manager.configure_brokers(nameserver_instances, broker_instances)
        
        # 重启服务
        logger.info("重启服务...")
        self.cluster_manager.start_services(nameserver_instances, broker_instances)
        
        # 验证
        logger.info("验证集群...")
        self.check_status()
    
    def _get_instances_by_role(self, *roles):
        """根据角色获取实例"""
        response = self.aws_manager.ec2_client.describe_instances(
            Filters=[
                {'Name': 'tag:Project', 'Values': ['RocketMQ']},
                {'Name': 'tag:Role', 'Values': list(roles)},
                {'Name': 'instance-state-name', 'Values': ['running']}
            ]
        )
        
        instances = []
        for reservation in response['Reservations']:
            for instance in reservation['Instances']:
                instances.append(instance)
        
        return instances
    
    def print_deployment_info(self, nameserver_instances, broker_instances, verify_result):
        """打印部署信息"""
        print("\n" + "=" * 60)
        print("部署信息摘要")
        print("=" * 60)
        
        print("\nNameServer 节点:")
        for i, instance in enumerate(nameserver_instances, 1):
            print(f"  {i}. {instance['InstanceId']}")
            print(f"     私有IP: {instance['PrivateIpAddress']}")
            print(f"     可用区: {instance['Placement']['AvailabilityZone']}")
        
        print("\nBroker 节点:")
        for i, instance in enumerate(broker_instances, 1):
            # 正确处理 Tags（Tags 是列表，不是字典）
            tags = {tag['Key']: tag['Value'] for tag in instance.get('Tags', [])}
            role = tags.get('Role', 'Unknown')
            print(f"  {i}. {instance['InstanceId']} ({role})")
            print(f"     私有IP: {instance['PrivateIpAddress']}")
            print(f"     可用区: {instance['Placement']['AvailabilityZone']}")
        
        print(f"\nNameServer 地址: {verify_result['nameserver_addr']}")
        print(f"\n连接配置:")
        print(f"  export NAMESRV_ADDR='{verify_result['nameserver_addr']}'")
        
        print("\n" + "=" * 60)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='RocketMQ AWS 部署工具')
    parser.add_argument(
        '--config',
        default='config.yaml',
        help='配置文件路径 (默认: config.yaml)'
    )
    parser.add_argument(
        '--action',
        choices=['deploy', 'status', 'fix-acl', 'fix-services'],
        default='deploy',
        help='执行的操作'
    )
    
    args = parser.parse_args()
    
    deployer = RocketMQDeployer(args.config)
    
    if args.action == 'deploy':
        deployer.deploy()
    elif args.action == 'status':
        deployer.check_status()
    elif args.action == 'fix-acl':
        deployer.fix_acl()
    elif args.action == 'fix-services':
        deployer.fix_services()


if __name__ == '__main__':
    main()
