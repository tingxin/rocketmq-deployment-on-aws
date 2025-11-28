#!/usr/bin/env python3
"""
配置验证脚本 - 在实际部署前验证配置
"""

import sys
import boto3
from pathlib import Path
from modules.config_loader import ConfigLoader

def test_config(config_file='config.yaml'):
    """测试配置文件"""
    print("=" * 60)
    print("RocketMQ 部署配置验证")
    print("=" * 60)
    
    # 1. 加载配置
    print("\n[1/6] 加载配置文件...")
    try:
        config = ConfigLoader(config_file)
        print("✓ 配置文件加载成功")
    except Exception as e:
        print(f"✗ 配置文件加载失败: {e}")
        return False
    
    # 2. 验证 AWS 凭证
    print("\n[2/6] 验证 AWS 凭证...")
    try:
        aws_config = config.get_aws_config()
        ec2_client = boto3.client('ec2', region_name=aws_config['region'])
        
        # 测试凭证（MaxResults 最小值为 5）
        ec2_client.describe_vpcs(MaxResults=5)
        
        # 获取当前身份信息
        sts_client = boto3.client('sts', region_name=aws_config['region'])
        identity = sts_client.get_caller_identity()
        
        print(f"✓ AWS 凭证有效 (Region: {aws_config['region']})")
        print(f"  账号: {identity['Account']}")
        print(f"  用户/角色: {identity['Arn']}")
        
        # 判断是否使用 IAM Role
        if ':assumed-role/' in identity['Arn']:
            print(f"  认证方式: IAM Role (推荐)")
        elif ':user/' in identity['Arn']:
            print(f"  认证方式: IAM User")
        
    except Exception as e:
        print(f"✗ AWS 凭证验证失败: {e}")
        print("\n提示: 请确保已配置 AWS 凭证（IAM Role、aws configure 或环境变量）")
        return False
    
    # 3. 验证 VPC
    print("\n[3/6] 验证 VPC...")
    try:
        vpc_id = aws_config['vpc_id']
        response = ec2_client.describe_vpcs(VpcIds=[vpc_id])
        vpc = response['Vpcs'][0]
        print(f"✓ VPC 存在: {vpc_id}")
        print(f"  CIDR: {vpc['CidrBlock']}")
        print(f"  状态: {vpc['State']}")
    except Exception as e:
        print(f"✗ VPC 验证失败: {e}")
        return False
    
    # 4. 验证子网
    print("\n[4/6] 验证子网...")
    try:
        subnets = aws_config['subnets']
        subnet_ids = [s['subnet_id'] for s in subnets]
        response = ec2_client.describe_subnets(SubnetIds=subnet_ids)
        
        for subnet in response['Subnets']:
            print(f"✓ 子网: {subnet['SubnetId']}")
            print(f"  可用区: {subnet['AvailabilityZone']}")
            print(f"  CIDR: {subnet['CidrBlock']}")
            print(f"  可用IP: {subnet['AvailableIpAddressCount']}")
    except Exception as e:
        print(f"✗ 子网验证失败: {e}")
        return False
    
    # 5. 验证密钥对
    print("\n[5/6] 验证 EC2 密钥对...")
    try:
        key_name = aws_config['key_name']
        response = ec2_client.describe_key_pairs(KeyNames=[key_name])
        print(f"✓ 密钥对存在: {key_name}")
    except Exception as e:
        print(f"✗ 密钥对验证失败: {e}")
        return False
    
    # 6. 验证 SSH 私钥文件
    print("\n[6/6] 验证 SSH 私钥文件...")
    try:
        ssh_key_path = Path(aws_config['ssh_key_path']).expanduser()
        if ssh_key_path.exists():
            print(f"✓ SSH 私钥文件存在: {ssh_key_path}")
        else:
            print(f"✗ SSH 私钥文件不存在: {ssh_key_path}")
            return False
    except Exception as e:
        print(f"✗ SSH 私钥验证失败: {e}")
        return False
    
    # 配置摘要
    print("\n" + "=" * 60)
    print("配置摘要")
    print("=" * 60)
    
    rocketmq_config = config.get_rocketmq_config()
    print(f"\nRocketMQ 版本: {rocketmq_config['version']}")
    print(f"集群名称: {rocketmq_config['cluster_name']}")
    print(f"\nNameServer 数量: {rocketmq_config['nameserver']['count']}")
    print(f"NameServer 实例类型: {rocketmq_config['nameserver']['instance_type']}")
    
    print(f"\nBroker Master 数量: {len(rocketmq_config['broker']['masters'])}")
    for master in rocketmq_config['broker']['masters']:
        print(f"  - {master['name']}: {master['instance_type']}")
    
    print(f"\nBroker Slave 数量: {len(rocketmq_config['broker']['slaves'])}")
    for slave in rocketmq_config['broker']['slaves']:
        print(f"  - {slave['name']}: {slave['instance_type']}")
    
    security_config = config.get_security_config()
    print(f"\nACL 启用: {security_config.get('enable_acl', False)}")
    print(f"允许访问 CIDR: {security_config['allowed_cidr']}")
    
    print("\n" + "=" * 60)
    print("✓ 所有配置验证通过！")
    print("=" * 60)
    print("\n可以开始部署:")
    print("  python3 deploy_rocketmq.py --action deploy")
    print()
    
    return True


if __name__ == '__main__':
    config_file = sys.argv[1] if len(sys.argv) > 1 else 'config.yaml'
    success = test_config(config_file)
    sys.exit(0 if success else 1)
