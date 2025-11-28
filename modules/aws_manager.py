"""AWS 资源管理模块"""

import boto3
import logging
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class AWSManager:
    """AWS 资源管理器"""
    
    def __init__(self, config):
        """初始化 AWS 管理器"""
        self.config = config
        aws_config = config.get_aws_config()
        
        self.region = aws_config['region']
        self.vpc_id = aws_config['vpc_id']
        self.subnets = aws_config['subnets']
        
        # 初始化 boto3 客户端
        self.ec2_client = boto3.client('ec2', region_name=self.region)
        self.ec2_resource = boto3.resource('ec2', region_name=self.region)
        
        logger.info(f"AWS Manager 初始化完成 (Region: {self.region})")
    
    def validate_vpc(self):
        """验证 VPC 是否存在"""
        try:
            response = self.ec2_client.describe_vpcs(VpcIds=[self.vpc_id])
            if not response['Vpcs']:
                logger.error(f"VPC 不存在: {self.vpc_id}")
                return False
            
            vpc = response['Vpcs'][0]
            logger.info(f"VPC 验证成功: {self.vpc_id} ({vpc.get('CidrBlock')})")
            return True
        except ClientError as e:
            logger.error(f"VPC 验证失败: {e}")
            return False
    
    def validate_subnets(self):
        """验证子网是否存在"""
        subnet_ids = [s['subnet_id'] for s in self.subnets]
        
        try:
            response = self.ec2_client.describe_subnets(SubnetIds=subnet_ids)
            subnets = response['Subnets']
            
            for subnet in subnets:
                logger.info(
                    f"子网验证成功: {subnet['SubnetId']} "
                    f"({subnet['AvailabilityZone']}, {subnet['CidrBlock']})"
                )
            
            return True
        except ClientError as e:
            logger.error(f"子网验证失败: {e}")
            return False
    
    def get_latest_ami(self, ami_name_pattern='amzn2-ami-hvm-*-x86_64-gp2'):
        """获取最新的 AMI"""
        try:
            response = self.ec2_client.describe_images(
                Owners=['amazon'],
                Filters=[
                    {'Name': 'name', 'Values': [ami_name_pattern]},
                    {'Name': 'state', 'Values': ['available']},
                    {'Name': 'architecture', 'Values': ['x86_64']},
                    {'Name': 'root-device-type', 'Values': ['ebs']}
                ]
            )
            
            # 按创建时间排序，获取最新的
            images = sorted(
                response['Images'],
                key=lambda x: x['CreationDate'],
                reverse=True
            )
            
            if images:
                ami_id = images[0]['ImageId']
                logger.info(f"找到最新 AMI: {ami_id} ({images[0]['Name']})")
                return ami_id
            else:
                raise Exception("未找到匹配的 AMI")
        
        except ClientError as e:
            logger.error(f"获取 AMI 失败: {e}")
            raise
    
    def create_tags(self, resource_ids, tags):
        """为资源创建标签"""
        try:
            tag_list = [{'Key': k, 'Value': v} for k, v in tags.items()]
            self.ec2_client.create_tags(Resources=resource_ids, Tags=tag_list)
            logger.debug(f"已为资源创建标签: {resource_ids}")
        except ClientError as e:
            logger.error(f"创建标签失败: {e}")
    
    def get_instance_by_id(self, instance_id):
        """根据实例 ID 获取实例信息"""
        try:
            response = self.ec2_client.describe_instances(InstanceIds=[instance_id])
            if response['Reservations']:
                return response['Reservations'][0]['Instances'][0]
            return None
        except ClientError as e:
            logger.error(f"获取实例信息失败: {e}")
            return None
    
    def wait_for_instance_running(self, instance_ids):
        """等待实例运行"""
        logger.info(f"等待实例运行: {instance_ids}")
        waiter = self.ec2_client.get_waiter('instance_running')
        waiter.wait(InstanceIds=instance_ids)
        logger.info("所有实例已运行")
    
    def wait_for_instance_status_ok(self, instance_ids):
        """等待实例状态检查通过"""
        logger.info(f"等待实例状态检查: {instance_ids}")
        waiter = self.ec2_client.get_waiter('instance_status_ok')
        waiter.wait(InstanceIds=instance_ids)
        logger.info("所有实例状态检查通过")
