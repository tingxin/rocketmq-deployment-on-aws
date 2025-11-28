# 快速开始指南

本指南帮助你完成 RocketMQ 在 AWS 现有 VPC 中的完整部署。

## 步骤 1: 准备环境

### 1.1 安装 Python 依赖

```bash
pip3 install -r requirements.txt
```

### 1.2 配置 AWS 凭证

**如果你的机器已绑定 IAM Role（推荐）**：
```bash
# 无需配置，boto3 会自动使用 IAM Role
# 验证 Role 是否生效
aws sts get-caller-identity
```

**如果没有 IAM Role，使用以下方式之一**：

```bash
# 方式 1: 使用 AWS CLI 配置
aws configure

# 方式 2: 设置环境变量
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export AWS_DEFAULT_REGION=us-east-1
```

### 1.3 准备 SSH 密钥

确保你有 EC2 密钥对和对应的私钥文件：

```bash
# 查看现有密钥对
aws ec2 describe-key-pairs --query 'KeyPairs[*].KeyName' --output table

# 设置私钥权限
chmod 400 ~/.ssh/your-key.pem
```

## 步骤 2: 获取 AWS 资源信息

### 2.1 获取 VPC ID

```bash
# 列出所有 VPC
aws ec2 describe-vpcs --query 'Vpcs[*].[VpcId,CidrBlock,Tags[?Key==`Name`].Value|[0]]' --output table
```

### 2.2 获取子网 ID

```bash
# 列出指定 VPC 的所有子网
aws ec2 describe-subnets \
  --filters "Name=vpc-id,Values=vpc-xxxxxxxxx" \
  --query 'Subnets[*].[SubnetId,AvailabilityZone,CidrBlock,AvailableIpAddressCount,Tags[?Key==`Name`].Value|[0]]' \
  --output table
```

**重要**：选择有足够可用 IP 的子网（至少 10 个可用 IP）

### 2.3 测试可用区容量（重要！）

在部署前，先测试哪些可用区有足够的实例容量：

```bash
python3 test_capacity.py
```

这个脚本会测试你的 VPC 中各个可用区的 m5/m6i 实例容量，并给出推荐配置。

**根据测试结果选择有容量的可用区！**

## 步骤 3: 创建配置文件

### 3.1 复制配置模板

```bash
cp config.example.yaml config.yaml
```

### 3.2 编辑配置文件

```bash
vim config.yaml  # 或使用你喜欢的编辑器
```

### 3.3 配置示例

```yaml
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
  key_name: my-key-pair
  ssh_key_path: ~/.ssh/my-key-pair.pem

rocketmq:
  version: "5.3.2"
  download_url: "https://dist.apache.org/repos/dist/release/rocketmq/5.3.2/rocketmq-all-5.3.2-bin-release.zip"
  cluster_name: RocketMQ-Cluster
  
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
    
    file_reserved_time: 48
    flush_disk_type: ASYNC_FLUSH
    broker_role_master: ASYNC_MASTER
    enable_proxy: true
    auto_create_topic: false

security:
  allowed_cidr: 10.0.0.0/16
  enable_acl: false

tags:
  Project: RocketMQ
  Environment: Production
```

## 步骤 4: 验证配置

在实际部署前，先验证配置是否正确：

```bash
python3 test_config.py
```

**必须看到以下信息才能继续**：
- ✓ AWS 凭证有效
- ✓ VPC 存在
- ✓ 子网验证成功
- ✓ 密钥对存在
- ✓ SSH 私钥文件存在

## 步骤 5: 开始部署

### 5.1 执行部署

```bash
python3 deploy_rocketmq.py --action deploy
```

### 5.2 部署过程

部署大约需要 15-20 分钟，包括：

1. **验证配置** (1 分钟)
2. **创建安全组** (1 分钟)
3. **启动 EC2 实例** (3-5 分钟)
4. **等待实例就绪** (2-3 分钟)
5. **安装 RocketMQ** (5-8 分钟)
6. **配置集群** (2-3 分钟)
7. **启动服务** (1-2 分钟)
8. **验证集群** (1 分钟)

### 5.3 监控部署进度

在另一个终端查看日志：

```bash
tail -f deployment.log
```

## 步骤 6: 验证部署

### 6.1 检查部署结果

部署成功后，**必须确认 Broker 数量不为 0**：

```
============================================================
部署信息摘要
============================================================

NameServer 节点:
  1. i-0123456789abcdef0
     私有IP: 172.31.60.127
     可用区: us-east-2a
  ...

Broker 节点:
  1. i-0123456789abcdef3 (Broker-Master)
     私有IP: 172.31.51.5
     可用区: us-east-2a
  ...

NameServer 地址: 172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876

✓ 集群验证成功
Broker 数量: 4  ← 必须 > 0
```

### 6.2 如果 Broker 数量为 0

**常见原因**：
1. ACL 配置格式错误（已在最新代码中修复）
2. Broker 服务启动失败
3. 网络连接问题

**解决方案**：

```bash
# 运行修复脚本
python3 fix_services.py
```

如果还是失败，SSH 到任一 Broker 实例检查：

```bash
ssh -i ~/.ssh/your-key.pem ec2-user@<broker-ip>

# 查看服务状态
sudo systemctl status rocketmq-broker

# 查看错误日志
sudo journalctl -u rocketmq-broker -n 50 --no-pager

# 查看 Broker 日志
tail -100 ~/logs/rocketmqlogs/broker.log
```

**如果看到 ACL 相关错误**，临时禁用 ACL：

```bash
# 在 Broker 实例上
sed -i 's/aclEnable=true/aclEnable=false/g' /opt/rocketmq/rocketmq-5.3.2/conf/broker.properties
sudo systemctl restart rocketmq-broker
```

### 6.3 查看所有实例

```bash
# 查看 NameServer 实例
aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=RocketMQ" "Name=tag:Role,Values=NameServer" \
  --query 'Reservations[*].Instances[*].[InstanceId,State.Name,PrivateIpAddress]' \
  --output table

# 查看 Broker 实例
aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=RocketMQ" "Name=tag:Role,Values=Broker-*" \
  --query 'Reservations[*].Instances[*].[InstanceId,State.Name,PrivateIpAddress,Tags[?Key==`Name`].Value|[0]]' \
  --output table
```

### 6.4 SSH 登录验证

```bash
# 通过跳板机或 VPN 连接到实例
ssh -i ~/.ssh/your-key.pem ec2-user@172.31.51.5

# 检查服务状态
sudo systemctl status rocketmq-broker

# 查看日志
tail -100 ~/logs/rocketmqlogs/broker.log

# 检查是否有错误
grep -i error ~/logs/rocketmqlogs/broker.log
```

### 6.5 验证集群状态

在任一实例上执行：

```bash
# 设置 NameServer 地址
export NAMESRV_ADDR='172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876'
cd /opt/rocketmq/rocketmq-5.3.2

# 查看集群列表
sh bin/mqadmin clusterList -n $NAMESRV_ADDR

# 应该看到类似输出：
# Cluster Name: RocketMQ-Cluster
# BrokerName: broker-a
# BrokerName: broker-b
```

### 6.6 测试消息收发

```bash
# 创建测试 Topic
sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic

# 发送消息
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer

# 接收消息（在另一个终端）
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer
```

## 常见问题和故障排查

### Q1: ACL 配置导致 Broker 启动失败

**错误信息**：
```
org.apache.rocketmq.acl.common.AclException: found undefined alias =PUB
```

**原因**：ACL 配置文件格式错误（已在最新代码中修复）

**解决方案**：
```bash
# 方案 1: 运行修复脚本（推荐）
python3 fix_services.py

# 方案 2: 临时禁用 ACL
# 在 Broker 实例上执行
sed -i 's/aclEnable=true/aclEnable=false/g' /opt/rocketmq/rocketmq-5.3.2/conf/broker.properties
sudo systemctl restart rocketmq-broker

# 方案 3: 修改配置文件禁用 ACL
# 编辑 config.yaml，设置 enable_acl: false
# 然后运行 python3 fix_services.py
```

### Q2: 部署失败 - InsufficientInstanceCapacity

**错误信息**：
```
InsufficientInstanceCapacity: We currently do not have sufficient m6i.large capacity
```

**解决方案**：
1. 运行容量测试：`python3 test_capacity.py`
2. 根据测试结果选择有容量的可用区
3. 更新 `config.yaml` 中的子网配置
4. 或者更换实例类型（如使用 m5 系列）

### Q3: Broker 数量为 0（通用排查）

**症状**：部署完成但 Broker 数量显示为 0

**快速修复**：
```bash
# 运行修复脚本
python3 fix_services.py
```

**详细排查步骤**：
```bash
# 1. SSH 登录到 Broker 实例
ssh -i ~/.ssh/your-key.pem ec2-user@<broker-ip>

# 2. 检查服务状态
sudo systemctl status rocketmq-broker

# 3. 查看错误日志
sudo journalctl -u rocketmq-broker -n 50 --no-pager

# 4. 查看 Broker 日志
tail -100 ~/logs/rocketmqlogs/broker.log

# 5. 检查配置
cat /opt/rocketmq/rocketmq-5.3.2/conf/broker.properties | grep -E "namesrvAddr|brokerIP1"
```

**常见原因及解决方案**：

| 原因 | 解决方案 |
|------|----------|
| ACL 配置错误 | 禁用 ACL 或运行 fix_services.py |
| NameServer 地址错误 | 检查配置文件中的 namesrvAddr |
| 网络不通 | 检查安全组规则 |
| 内存不足 | 升级实例规格或调整 JVM 参数 |
| 端口被占用 | 检查端口占用情况 |

### Q4: 如何访问私有子网中的实例？

**方案 1: 使用跳板机**
```bash
ssh -i key.pem ec2-user@bastion-public-ip
ssh -i key.pem ec2-user@172.31.51.5
```

**方案 2: 使用 SSH 隧道**
```bash
ssh -i key.pem -J ec2-user@bastion-public-ip ec2-user@172.31.51.5
```

**方案 3: 使用 AWS Systems Manager**
```bash
aws ssm start-session --target i-0123456789abcdef0
```

### Q5: 服务启动失败

**检查步骤**：
```bash
# 查看 systemd 日志
sudo journalctl -u rocketmq-broker -n 100 --no-pager

# 查看 RocketMQ 日志
tail -200 ~/logs/rocketmqlogs/broker.log

# 检查端口占用
sudo netstat -tlnp | grep -E "9876|10911"

# 检查磁盘空间
df -h /data/rocketmq

# 检查内存
free -h
```

### Q6: 如何重新部署？

**如果实例已存在**：
```bash
# 使用继续部署脚本
python3 continue_deploy.py
```

**如果需要完全重新部署**：
```bash
# 1. 终止所有实例
aws ec2 terminate-instances --instance-ids $(aws ec2 describe-instances \
  --filters "Name=tag:Project,Values=RocketMQ" \
  --query 'Reservations[*].Instances[*].InstanceId' --output text)

# 2. 删除安全组
aws ec2 delete-security-group --group-id sg-xxx

# 3. 重新部署
python3 deploy_rocketmq.py --action deploy
```

## 下一步

- 📖 阅读完整文档：[README.md](README.md)
- 📖 查看详细部署文档：[RocketMQ-AWS-部署文档.md](RocketMQ-AWS-部署文档.md)
- 🔧 配置监控和告警
- 🔒 配置备份策略
- 📊 部署 RocketMQ Dashboard

## 成本估算

基于示例配置（3 NameServer + 4 Broker）：

| 组件 | 实例类型 | 数量 | 月成本（约）|
|------|----------|------|------------|
| NameServer | m5.large | 3 | $270 |
| Broker | m5.xlarge | 4 | $720 |
| EBS (gp3) | 500GB | 4 | $160 |
| **总计** | | | **$1,150/月** |

*价格基于 us-east-1 区域，实际价格可能有所不同*

## 支持

如有问题，请：
1. 查看 [README.md](README.md) 中的故障排查部分
2. 查看部署日志 `deployment.log`
3. 提交 Issue

祝部署顺利！🚀


## 完整部署流程总结

### 标准部署流程

```bash
# 1. 安装依赖
pip3 install -r requirements.txt

# 2. 测试可用区容量（重要！）
python3 test_capacity.py

# 3. 创建配置文件
cp config.example.yaml config.yaml
vim config.yaml  # 根据容量测试结果配置

# 4. （可选）禁用 ACL 避免配置问题
# 编辑 config.yaml，设置 enable_acl: false

# 5. 验证配置
python3 test_config.py

# 6. 开始部署
python3 deploy_rocketmq.py --action deploy

# 7. 验证集群（确保 Broker 数量 > 0）
# 如果 Broker 数量为 0，运行修复脚本
python3 fix_services.py

# 8. 测试消息收发
# SSH 到任一 RocketMQ 节点
export NAMESRV_ADDR='your-nameserver-addresses'
cd /opt/rocketmq/rocketmq-5.3.2
sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer
```

### 部署检查清单

部署前确认：
- [ ] AWS 凭证已配置（IAM Role 或 AK/SK）
- [ ] VPC 和子网已准备好
- [ ] 已运行容量测试，选择有容量的可用区
- [ ] SSH 密钥对已创建，私钥文件存在
- [ ] 配置文件已正确填写
- [ ] （推荐）禁用 ACL：`enable_acl: false`
- [ ] 配置验证通过

部署后确认：
- [ ] 所有实例状态为 running
- [ ] NameServer 服务正常运行
- [ ] Broker 服务正常运行
- [ ] **Broker 数量 > 0**（最重要！）
- [ ] 如果 Broker 数量为 0，运行 `python3 fix_services.py`
- [ ] 能够创建 Topic
- [ ] 能够发送和接收消息

### 关键配置项

```yaml
aws:
  region: us-east-2                    # AWS 区域
  vpc_id: vpc-xxxxxxxxx                # VPC ID
  subnets:                             # 使用容量测试推荐的子网
    - subnet_id: subnet-xxxxxxxxx
      availability_zone: us-east-2a
    - subnet_id: subnet-yyyyyyyyy
      availability_zone: us-east-2c
  key_name: your-key-pair              # EC2 密钥对名称
  ssh_key_path: ~/.ssh/your-key.pem    # 本地私钥路径

rocketmq:
  nameserver:
    count: 3                           # NameServer 数量
    instance_type: m5.large            # 实例类型
  broker:
    masters:
      - name: broker-a
        instance_type: m5.xlarge       # 根据容量测试选择
        subnet_index: 0
    slaves:
      - name: broker-a
        master_name: broker-a
        instance_type: m5.xlarge
        subnet_index: 1

security:
  enable_acl: false                    # 推荐先禁用 ACL，部署成功后再启用
  allowed_cidr: 10.0.0.0/16           # 允许访问的 CIDR
```

### 成功标志

看到以下输出说明部署成功：

```
============================================================
部署成功！
============================================================

NameServer 地址: 172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876

✓ 集群验证成功
Broker 数量: 4

连接配置:
  export NAMESRV_ADDR='172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876'
```

**重点**：Broker 数量必须大于 0！

### 下一步

- 📖 阅读 [README.md](README.md) 了解更多功能
- 📖 查看 [RocketMQ-AWS-部署文档.md](RocketMQ-AWS-部署文档.md) 了解运维管理
- 🔧 配置监控和告警
- 💾 设置备份策略
- 📊 部署 RocketMQ Dashboard

---

**遇到问题？**
1. 查看 `deployment.log` 日志
2. 运行 `python3 fix_services.py` 修复服务
3. 参考本文档的故障排查部分
4. 提交 Issue

祝部署顺利！🚀
