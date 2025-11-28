# 使用示例

本文档提供了各种使用场景的示例。

## 场景 1: 基础部署（最小配置）

### 配置文件
```yaml
# config-minimal.yaml
aws:
  region: us-east-1
  vpc_id: vpc-0123456789abcdef0
  subnets:
    - subnet_id: subnet-0123456789abcdef0
      availability_zone: us-east-1a
  key_name: my-key
  ssh_key_path: ~/.ssh/my-key.pem

rocketmq:
  version: "5.3.2"
  download_url: "https://dist.apache.org/repos/dist/release/rocketmq/5.3.2/rocketmq-all-5.3.2-bin-release.zip"
  cluster_name: RocketMQ-Test
  
  nameserver:
    count: 1
    instance_type: t3.medium
    volume_size: 30
    jvm_heap: 2g
  
  broker:
    masters:
      - name: broker-a
        instance_type: t3.large
        subnet_index: 0
        volume_size: 100
        jvm_heap: 4g
    slaves: []
    file_reserved_time: 24
    flush_disk_type: ASYNC_FLUSH
    enable_proxy: true
    auto_create_topic: true

security:
  allowed_cidr: 10.0.0.0/16
  enable_acl: false

tags:
  Project: RocketMQ
  Environment: Test
```

### 部署命令
```bash
python3 deploy_rocketmq.py --config config-minimal.yaml --action deploy
```

---

## 场景 2: 生产环境高可用部署

### 配置文件
```yaml
# config-production.yaml
aws:
  region: us-east-1
  vpc_id: vpc-0123456789abcdef0
  subnets:
    - subnet_id: subnet-0123456789abcdef0
      availability_zone: us-east-1a
    - subnet_id: subnet-0123456789abcdef1
      availability_zone: us-east-1b
    - subnet_id: subnet-0123456789abcdef2
      availability_zone: us-east-1c
  key_name: prod-key
  ssh_key_path: ~/.ssh/prod-key.pem

rocketmq:
  version: "5.3.2"
  download_url: "https://dist.apache.org/repos/dist/release/rocketmq/5.3.2/rocketmq-all-5.3.2-bin-release.zip"
  cluster_name: RocketMQ-Production
  
  nameserver:
    count: 3
    instance_type: m5.large
    volume_size: 50
    jvm_heap: 4g
  
  broker:
    masters:
      - name: broker-a
        instance_type: m5.xlarge
        subnet_index: 0
        volume_size: 500
        jvm_heap: 8g
      - name: broker-b
        instance_type: m5.xlarge
        subnet_index: 1
        volume_size: 500
        jvm_heap: 8g
    
    slaves:
      - name: broker-a
        master_name: broker-a
        instance_type: m5.xlarge
        subnet_index: 2
        volume_size: 500
        jvm_heap: 8g
      - name: broker-b
        master_name: broker-b
        instance_type: m5.xlarge
        subnet_index: 2
        volume_size: 500
        jvm_heap: 8g
    
    file_reserved_time: 72
    flush_disk_type: ASYNC_FLUSH
    broker_role_master: SYNC_MASTER
    enable_proxy: true
    auto_create_topic: false

security:
  allowed_cidr: 10.0.0.0/16
  enable_acl: true
  acl_accounts:
    - access_key: admin
      secret_key: StrongPassword123!
      admin: true
    - access_key: app_producer
      secret_key: ProducerPass456!
      admin: false
      permissions:
        - topic: "*"
          perm: PUB
    - access_key: app_consumer
      secret_key: ConsumerPass789!
      admin: false
      permissions:
        - topic: "*"
          perm: SUB

tags:
  Project: RocketMQ
  Environment: Production
  CostCenter: Engineering
  Owner: platform-team
```

### 部署命令
```bash
python3 deploy_rocketmq.py --config config-production.yaml --action deploy
```

---

## 场景 3: 使用 Python 代码直接调用

### 示例代码
```python
#!/usr/bin/env python3
"""
自定义部署脚本示例
"""

from modules.config_loader import ConfigLoader
from modules.aws_manager import AWSManager
from modules.security_manager import SecurityManager
from modules.instance_manager import InstanceManager

# 1. 加载配置
config = ConfigLoader('config.yaml')

# 2. 初始化 AWS 管理器
aws_manager = AWSManager(config)

# 3. 验证 VPC
if aws_manager.validate_vpc():
    print("✓ VPC 验证成功")

# 4. 创建安全组
security_manager = SecurityManager(config, aws_manager)
sg_ids = security_manager.create_security_groups()
print(f"✓ 安全组创建成功: {sg_ids}")

# 5. 启动实例
instance_manager = InstanceManager(config, aws_manager)
nameserver_instances = instance_manager.launch_nameserver_instances()
print(f"✓ 启动了 {len(nameserver_instances)} 个 NameServer 实例")

broker_instances = instance_manager.launch_broker_instances()
print(f"✓ 启动了 {len(broker_instances)} 个 Broker 实例")

# 6. 等待实例就绪
all_instances = nameserver_instances + broker_instances
instance_manager.wait_for_instances(all_instances)
print("✓ 所有实例已就绪")
```

---

## 场景 4: 仅验证配置（不部署）

```bash
# 验证配置文件
python3 test_config.py config.yaml

# 验证多个配置文件
python3 test_config.py config-dev.yaml
python3 test_config.py config-staging.yaml
python3 test_config.py config-prod.yaml
```

---

## 场景 5: 分步部署

### 步骤 1: 仅创建基础设施
```python
#!/usr/bin/env python3
from deploy_rocketmq import RocketMQDeployer

deployer = RocketMQDeployer('config.yaml')
nameserver_instances, broker_instances = deployer.deploy_infrastructure()

# 保存实例信息
import json
with open('instances.json', 'w') as f:
    json.dump({
        'nameservers': nameserver_instances,
        'brokers': broker_instances
    }, f, indent=2, default=str)
```

### 步骤 2: 安装 RocketMQ
```python
#!/usr/bin/env python3
import json
from deploy_rocketmq import RocketMQDeployer

# 加载实例信息
with open('instances.json', 'r') as f:
    instances = json.load(f)

deployer = RocketMQDeployer('config.yaml')
deployer.install_rocketmq(
    instances['nameservers'],
    instances['brokers']
)
```

### 步骤 3: 配置和启动
```python
#!/usr/bin/env python3
import json
from deploy_rocketmq import RocketMQDeployer

with open('instances.json', 'r') as f:
    instances = json.load(f)

deployer = RocketMQDeployer('config.yaml')
deployer.configure_cluster(
    instances['nameservers'],
    instances['brokers']
)
```

---

## 场景 6: 多环境部署

### 目录结构
```
configs/
├── dev.yaml
├── staging.yaml
└── prod.yaml
```

### 部署脚本
```bash
#!/bin/bash
# deploy-multi-env.sh

ENVIRONMENT=$1

if [ -z "$ENVIRONMENT" ]; then
    echo "Usage: $0 <dev|staging|prod>"
    exit 1
fi

CONFIG_FILE="configs/${ENVIRONMENT}.yaml"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "Config file not found: $CONFIG_FILE"
    exit 1
fi

echo "Deploying to $ENVIRONMENT environment..."
python3 deploy_rocketmq.py --config "$CONFIG_FILE" --action deploy
```

### 使用
```bash
chmod +x deploy-multi-env.sh

# 部署到开发环境
./deploy-multi-env.sh dev

# 部署到生产环境
./deploy-multi-env.sh prod
```

---

## 场景 7: 使用跳板机部署

### SSH 配置
```bash
# ~/.ssh/config
Host bastion
    HostName 54.123.45.67
    User ec2-user
    IdentityFile ~/.ssh/bastion-key.pem

Host 10.0.*.*
    ProxyJump bastion
    User ec2-user
    IdentityFile ~/.ssh/private-key.pem
```

### 部署
```bash
# 配置文件中使用私有 IP
python3 deploy_rocketmq.py --action deploy
```

---

## 场景 8: 集成 CI/CD

### GitLab CI 示例
```yaml
# .gitlab-ci.yml
stages:
  - validate
  - deploy

validate-config:
  stage: validate
  script:
    - pip3 install -r requirements.txt
    - python3 test_config.py config-prod.yaml
  only:
    - main

deploy-production:
  stage: deploy
  script:
    - pip3 install -r requirements.txt
    - python3 deploy_rocketmq.py --config config-prod.yaml --action deploy
  only:
    - main
  when: manual
  environment:
    name: production
```

### GitHub Actions 示例
```yaml
# .github/workflows/deploy.yml
name: Deploy RocketMQ

on:
  push:
    branches: [ main ]
  workflow_dispatch:

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Validate config
        run: python3 test_config.py config.yaml

  deploy:
    needs: validate
    runs-on: ubuntu-latest
    if: github.event_name == 'workflow_dispatch'
    steps:
      - uses: actions/checkout@v2
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Configure AWS credentials
        uses: aws-actions/configure-aws-credentials@v1
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: us-east-1
      - name: Deploy RocketMQ
        run: python3 deploy_rocketmq.py --action deploy
```

---

## 场景 9: 自定义配置模板

### 使用 Jinja2 模板
```python
#!/usr/bin/env python3
"""
从模板生成配置文件
"""

from jinja2 import Template
import yaml

template_str = """
aws:
  region: {{ region }}
  vpc_id: {{ vpc_id }}
  subnets:
    {% for subnet in subnets %}
    - subnet_id: {{ subnet.id }}
      availability_zone: {{ subnet.az }}
    {% endfor %}
  key_name: {{ key_name }}
  ssh_key_path: {{ ssh_key_path }}

rocketmq:
  version: "5.3.2"
  cluster_name: {{ cluster_name }}
  nameserver:
    count: {{ nameserver_count }}
    instance_type: {{ nameserver_instance_type }}
  broker:
    masters:
      {% for i in range(broker_master_count) %}
      - name: broker-{{ 'abcdefgh'[i] }}
        instance_type: {{ broker_instance_type }}
        subnet_index: {{ i % subnets|length }}
        volume_size: 500
        jvm_heap: 8g
      {% endfor %}
"""

# 参数
params = {
    'region': 'us-east-1',
    'vpc_id': 'vpc-0123456789abcdef0',
    'subnets': [
        {'id': 'subnet-111', 'az': 'us-east-1a'},
        {'id': 'subnet-222', 'az': 'us-east-1b'},
        {'id': 'subnet-333', 'az': 'us-east-1c'},
    ],
    'key_name': 'my-key',
    'ssh_key_path': '~/.ssh/my-key.pem',
    'cluster_name': 'RocketMQ-Cluster',
    'nameserver_count': 3,
    'nameserver_instance_type': 'm5.large',
    'broker_master_count': 2,
    'broker_instance_type': 'm5.xlarge',
}

# 生成配置
template = Template(template_str)
config_content = template.render(**params)

# 保存配置文件
with open('config-generated.yaml', 'w') as f:
    f.write(config_content)

print("✓ 配置文件已生成: config-generated.yaml")
```

---

## 场景 10: 监控和告警集成

### 添加 CloudWatch 监控
```python
#!/usr/bin/env python3
"""
为部署的实例配置 CloudWatch 监控
"""

import boto3
from modules.config_loader import ConfigLoader

config = ConfigLoader('config.yaml')
cloudwatch = boto3.client('cloudwatch', region_name=config.get('aws.region'))

# 获取实例 ID（从部署输出或 AWS API）
instance_ids = ['i-xxx', 'i-yyy', 'i-zzz']

# 创建 CPU 告警
for instance_id in instance_ids:
    cloudwatch.put_metric_alarm(
        AlarmName=f'rocketmq-{instance_id}-high-cpu',
        ComparisonOperator='GreaterThanThreshold',
        EvaluationPeriods=2,
        MetricName='CPUUtilization',
        Namespace='AWS/EC2',
        Period=300,
        Statistic='Average',
        Threshold=80.0,
        ActionsEnabled=True,
        AlarmDescription='Alert when CPU exceeds 80%',
        Dimensions=[
            {
                'Name': 'InstanceId',
                'Value': instance_id
            },
        ]
    )
    print(f"✓ 已为 {instance_id} 创建 CPU 告警")
```

---

## 常用命令速查

### 验证配置
```bash
python3 test_config.py [config-file]
```

### 部署集群
```bash
python3 deploy_rocketmq.py --config config.yaml --action deploy
```

### 查看日志
```bash
tail -f deployment.log
```

### 查看实例
```bash
aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=RocketMQ" \
  --query 'Reservations[*].Instances[*].[InstanceId,State.Name,PrivateIpAddress,Tags[?Key==`Name`].Value|[0]]' \
  --output table
```

### SSH 连接
```bash
ssh -i ~/.ssh/key.pem ec2-user@<private-ip>
```

### 检查服务
```bash
sudo systemctl status rocketmq-namesrv
sudo systemctl status rocketmq-broker
```

### 查看集群
```bash
export NAMESRV_ADDR='ip1:9876;ip2:9876;ip3:9876'
cd /opt/rocketmq/rocketmq-5.3.2
sh bin/mqadmin clusterList -n $NAMESRV_ADDR
```

---

更多示例和详细说明，请参考：
- [README.md](README.md)
- [QUICKSTART.md](QUICKSTART.md)
- [RocketMQ-AWS-部署文档.md](RocketMQ-AWS-部署文档.md)
