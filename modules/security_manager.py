"""安全组管理模块"""

import logging
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class SecurityManager:
    """安全组管理器"""
    
    def __init__(self, config, aws_manager):
        """初始化安全管理器"""
        self.config = config
        self.aws_manager = aws_manager
        self.ec2_client = aws_manager.ec2_client
        self.vpc_id = aws_manager.vpc_id
        
        self.nameserver_sg_id = None
        self.broker_sg_id = None
    
    def create_security_groups(self):
        """创建安全组"""
        self.nameserver_sg_id = self._create_nameserver_sg()
        self.broker_sg_id = self._create_broker_sg()
        
        return {
            'nameserver_sg_id': self.nameserver_sg_id,
            'broker_sg_id': self.broker_sg_id
        }
    
    def _create_nameserver_sg(self):
        """创建 NameServer 安全组"""
        sg_name = 'rocketmq-nameserver-sg'
        
        # 检查是否已存在
        existing_sg = self._get_security_group_by_name(sg_name)
        if existing_sg:
            logger.info(f"NameServer 安全组已存在: {existing_sg}")
            return existing_sg
        
        try:
            # 创建安全组
            response = self.ec2_client.create_security_group(
                GroupName=sg_name,
                Description='Security group for RocketMQ NameServer',
                VpcId=self.vpc_id
            )
            sg_id = response['GroupId']
            logger.info(f"创建 NameServer 安全组: {sg_id}")
            
            # 添加标签
            tags = self.config.get_tags()
            tags['Name'] = sg_name
            tags['Component'] = 'NameServer'
            self.aws_manager.create_tags([sg_id], tags)
            
            # 添加入站规则
            allowed_cidr = self.config.get_security_config()['allowed_cidr']
            
            self.ec2_client.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 9876,
                        'ToPort': 9876,
                        'IpRanges': [{'CidrIp': allowed_cidr, 'Description': 'NameServer port'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 22,
                        'ToPort': 22,
                        'IpRanges': [{'CidrIp': allowed_cidr, 'Description': 'SSH'}]
                    }
                ]
            )
            
            logger.info(f"NameServer 安全组规则配置完成")
            return sg_id
        
        except ClientError as e:
            logger.error(f"创建 NameServer 安全组失败: {e}")
            raise
    
    def _create_broker_sg(self):
        """创建 Broker 安全组"""
        sg_name = 'rocketmq-broker-sg'
        
        # 检查是否已存在
        existing_sg = self._get_security_group_by_name(sg_name)
        if existing_sg:
            logger.info(f"Broker 安全组已存在: {existing_sg}")
            return existing_sg
        
        try:
            # 创建安全组
            response = self.ec2_client.create_security_group(
                GroupName=sg_name,
                Description='Security group for RocketMQ Broker',
                VpcId=self.vpc_id
            )
            sg_id = response['GroupId']
            logger.info(f"创建 Broker 安全组: {sg_id}")
            
            # 添加标签
            tags = self.config.get_tags()
            tags['Name'] = sg_name
            tags['Component'] = 'Broker'
            self.aws_manager.create_tags([sg_id], tags)
            
            # 添加入站规则
            allowed_cidr = self.config.get_security_config()['allowed_cidr']
            
            self.ec2_client.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 10909,
                        'ToPort': 10912,
                        'IpRanges': [{'CidrIp': allowed_cidr, 'Description': 'Broker ports'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 8080,
                        'ToPort': 8081,
                        'IpRanges': [{'CidrIp': allowed_cidr, 'Description': 'Proxy ports'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 22,
                        'ToPort': 22,
                        'IpRanges': [{'CidrIp': allowed_cidr, 'Description': 'SSH'}]
                    }
                ]
            )
            
            # 允许 Broker 之间通信（主从同步）
            self.ec2_client.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 10909,
                        'ToPort': 10912,
                        'UserIdGroupPairs': [{'GroupId': sg_id, 'Description': 'Broker to Broker'}]
                    }
                ]
            )
            
            logger.info(f"Broker 安全组规则配置完成")
            return sg_id
        
        except ClientError as e:
            logger.error(f"创建 Broker 安全组失败: {e}")
            raise
    
    def _get_security_group_by_name(self, group_name):
        """根据名称获取安全组"""
        try:
            response = self.ec2_client.describe_security_groups(
                Filters=[
                    {'Name': 'group-name', 'Values': [group_name]},
                    {'Name': 'vpc-id', 'Values': [self.vpc_id]}
                ]
            )
            
            if response['SecurityGroups']:
                return response['SecurityGroups'][0]['GroupId']
            return None
        
        except ClientError as e:
            logger.error(f"查询安全组失败: {e}")
            return None
    
    def get_security_group_ids(self):
        """获取安全组 ID"""
        return {
            'nameserver_sg_id': self.nameserver_sg_id,
            'broker_sg_id': self.broker_sg_id
        }
