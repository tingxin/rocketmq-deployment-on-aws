"""EC2 实例管理模块"""

import logging
import time
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class InstanceManager:
    """EC2 实例管理器"""
    
    def __init__(self, config, aws_manager):
        """初始化实例管理器"""
        self.config = config
        self.aws_manager = aws_manager
        self.ec2_client = aws_manager.ec2_client
        
        self.rocketmq_config = config.get_rocketmq_config()
        self.aws_config = config.get_aws_config()
        self.tags = config.get_tags()
    
    def launch_nameserver_instances(self):
        """启动 NameServer 实例"""
        ns_config = self.rocketmq_config['nameserver']
        count = ns_config['count']
        
        instances = []
        subnets = self.aws_config['subnets']
        
        # 获取安全组
        from modules.security_manager import SecurityManager
        security_manager = SecurityManager(self.config, self.aws_manager)
        sg_ids = security_manager.get_security_group_ids()
        
        # 如果安全组不存在，创建它们
        if not sg_ids['nameserver_sg_id']:
            sg_ids = security_manager.create_security_groups()
        
        # 获取 AMI
        ami_id = self.aws_manager.get_latest_ami()
        
        # 在不同的可用区启动实例
        for i in range(count):
            subnet = subnets[i % len(subnets)]
            
            instance = self._launch_instance(
                name=f"rocketmq-nameserver-{i+1}",
                ami_id=ami_id,
                instance_type=ns_config['instance_type'],
                subnet_id=subnet['subnet_id'],
                security_group_ids=[sg_ids['nameserver_sg_id']],
                volume_size=ns_config['volume_size'],
                role='NameServer',
                index=i+1
            )
            
            instances.append(instance)
            logger.info(
                f"启动 NameServer 实例: {instance['InstanceId']} "
                f"在 {subnet['availability_zone']}"
            )
        
        return instances
    
    def launch_broker_instances(self):
        """启动 Broker 实例"""
        broker_config = self.rocketmq_config['broker']
        instances = []
        
        # 获取安全组
        from modules.security_manager import SecurityManager
        security_manager = SecurityManager(self.config, self.aws_manager)
        sg_ids = security_manager.get_security_group_ids()
        
        if not sg_ids['broker_sg_id']:
            sg_ids = security_manager.create_security_groups()
        
        # 获取 AMI
        ami_id = self.aws_manager.get_latest_ami()
        subnets = self.aws_config['subnets']
        
        # 启动 Master 实例
        for i, master in enumerate(broker_config['masters']):
            subnet = subnets[master['subnet_index']]
            
            instance = self._launch_instance(
                name=f"rocketmq-broker-{master['name']}-master",
                ami_id=ami_id,
                instance_type=master['instance_type'],
                subnet_id=subnet['subnet_id'],
                security_group_ids=[sg_ids['broker_sg_id']],
                volume_size=master['volume_size'],
                role='Broker-Master',
                broker_name=master['name'],
                broker_id=0
            )
            
            instances.append(instance)
            logger.info(
                f"启动 Broker Master 实例: {instance['InstanceId']} "
                f"({master['name']}) 在 {subnet['availability_zone']}"
            )
        
        # 启动 Slave 实例
        for i, slave in enumerate(broker_config['slaves']):
            subnet = subnets[slave['subnet_index']]
            
            instance = self._launch_instance(
                name=f"rocketmq-broker-{slave['name']}-slave",
                ami_id=ami_id,
                instance_type=slave['instance_type'],
                subnet_id=subnet['subnet_id'],
                security_group_ids=[sg_ids['broker_sg_id']],
                volume_size=slave['volume_size'],
                role='Broker-Slave',
                broker_name=slave['name'],
                broker_id=1,
                master_name=slave['master_name']
            )
            
            instances.append(instance)
            logger.info(
                f"启动 Broker Slave 实例: {instance['InstanceId']} "
                f"({slave['name']}) 在 {subnet['availability_zone']}"
            )
        
        return instances
    
    def _launch_instance(self, name, ami_id, instance_type, subnet_id,
                        security_group_ids, volume_size, role, **extra_tags):
        """启动单个实例"""
        # 准备用户数据脚本
        user_data = self._generate_user_data()
        
        # 准备标签
        tags = self.tags.copy()
        tags['Name'] = name
        tags['Role'] = role
        tags.update(extra_tags)
        
        tag_specifications = [{
            'ResourceType': 'instance',
            'Tags': [{'Key': k, 'Value': str(v)} for k, v in tags.items()]
        }]
        
        # 尝试启动实例
        try:
            response = self.ec2_client.run_instances(
                ImageId=ami_id,
                InstanceType=instance_type,
                KeyName=self.aws_config['key_name'],
                MinCount=1,
                MaxCount=1,
                NetworkInterfaces=[{
                    'DeviceIndex': 0,
                    'SubnetId': subnet_id,
                    'Groups': security_group_ids,
                    'AssociatePublicIpAddress': False
                }],
                BlockDeviceMappings=[
                    {
                        'DeviceName': '/dev/xvda',
                        'Ebs': {
                            'VolumeSize': volume_size,
                            'VolumeType': 'gp3',
                            'DeleteOnTermination': True,
                            'Encrypted': True
                        }
                    }
                ],
                UserData=user_data,
                TagSpecifications=tag_specifications
            )
            
            instance = response['Instances'][0]
            return instance
        
        except ClientError as e:
            error_code = e.response['Error']['Code']
            
            # 处理容量不足错误
            if error_code == 'InsufficientInstanceCapacity':
                logger.warning(f"容量不足: {instance_type} 在子网 {subnet_id} 不可用")
                logger.warning(f"错误详情: {e}")
                
                # 尝试使用其他可用区
                logger.info("尝试在其他可用区启动实例...")
                return self._launch_instance_with_fallback(
                    name, ami_id, instance_type, subnet_id,
                    security_group_ids, volume_size, role, 
                    user_data, tag_specifications, **extra_tags
                )
            else:
                logger.error(f"启动实例失败: {e}")
                raise
    
    def _launch_instance_with_fallback(self, name, ami_id, instance_type, 
                                       original_subnet_id, security_group_ids, 
                                       volume_size, role, user_data, 
                                       tag_specifications, **extra_tags):
        """在其他可用区尝试启动实例"""
        subnets = self.aws_config['subnets']
        
        # 尝试其他子网
        for subnet in subnets:
            if subnet['subnet_id'] == original_subnet_id:
                continue
            
            try:
                logger.info(f"尝试在 {subnet['availability_zone']} ({subnet['subnet_id']}) 启动实例...")
                
                response = self.ec2_client.run_instances(
                    ImageId=ami_id,
                    InstanceType=instance_type,
                    KeyName=self.aws_config['key_name'],
                    MinCount=1,
                    MaxCount=1,
                    NetworkInterfaces=[{
                        'DeviceIndex': 0,
                        'SubnetId': subnet['subnet_id'],
                        'Groups': security_group_ids,
                        'AssociatePublicIpAddress': False
                    }],
                    BlockDeviceMappings=[
                        {
                            'DeviceName': '/dev/xvda',
                            'Ebs': {
                                'VolumeSize': volume_size,
                                'VolumeType': 'gp3',
                                'DeleteOnTermination': True,
                                'Encrypted': True
                            }
                        }
                    ],
                    UserData=user_data,
                    TagSpecifications=tag_specifications
                )
                
                instance = response['Instances'][0]
                logger.info(f"✓ 成功在 {subnet['availability_zone']} 启动实例")
                return instance
            
            except ClientError as e:
                error_code = e.response['Error']['Code']
                if error_code == 'InsufficientInstanceCapacity':
                    logger.warning(f"✗ {subnet['availability_zone']} 也容量不足，继续尝试...")
                    continue
                else:
                    raise
        
        # 所有可用区都失败
        raise Exception(
            f"所有可用区都无法启动 {instance_type} 实例。"
            f"建议: 1) 稍后重试 2) 更换实例类型 3) 选择其他区域"
        )
    
    def _generate_user_data(self):
        """生成用户数据脚本"""
        user_data = """#!/bin/bash
# 系统初始化脚本

# 更新系统
yum update -y

# 安装基础工具
yum install -y wget unzip java-17-amazon-corretto-devel

# 系统优化
echo '* soft nofile 655350' >> /etc/security/limits.conf
echo '* hard nofile 655350' >> /etc/security/limits.conf

# 内核参数优化
cat >> /etc/sysctl.conf <<EOF
vm.overcommit_memory=1
vm.min_free_kbytes=1048576
vm.max_map_count=655360
net.core.somaxconn=2048
net.ipv4.tcp_max_syn_backlog=2048
EOF

sysctl -p

# 创建目录
mkdir -p /data/rocketmq/{store,logs}
chown -R ec2-user:ec2-user /data/rocketmq

# 标记初始化完成
touch /var/log/user-data-complete
"""
        return user_data
    
    def wait_for_instances(self, instances):
        """等待实例就绪"""
        instance_ids = [i['InstanceId'] for i in instances]
        
        # 等待实例运行
        self.aws_manager.wait_for_instance_running(instance_ids)
        
        # 等待状态检查通过
        self.aws_manager.wait_for_instance_status_ok(instance_ids)
        
        # 额外等待用户数据脚本执行完成
        logger.info("等待用户数据脚本执行完成...")
        time.sleep(60)
        
        # 更新实例信息（获取私有 IP）
        updated_instances = []
        for instance_id in instance_ids:
            instance = self.aws_manager.get_instance_by_id(instance_id)
            updated_instances.append(instance)
        
        return updated_instances
