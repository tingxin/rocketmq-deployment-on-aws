# RocketMQ AWS 部署检查清单

在开始部署前，请按照此清单逐项检查，确保所有准备工作就绪。

## 📋 部署前检查清单

### ✅ 1. 环境准备

- [ ] Python 3.7+ 已安装
  ```bash
  python3 --version
  ```

- [ ] pip3 已安装
  ```bash
  pip3 --version
  ```

- [ ] 已安装 Python 依赖
  ```bash
  pip3 install -r requirements.txt
  ```

- [ ] AWS CLI 已安装（可选，但推荐）
  ```bash
  aws --version
  ```

### ✅ 2. AWS 凭证配置

**选择以下方式之一：**

- [ ] **方式 1: IAM Role（推荐）**
  ```bash
  # 如果运行脚本的机器已绑定 IAM Role
  aws sts get-caller-identity
  # 应该能看到 Role 信息
  ```

- [ ] **方式 2: AWS CLI 配置**
  ```bash
  aws configure list
  ```

- [ ] **方式 3: 环境变量**
  ```bash
  echo $AWS_ACCESS_KEY_ID
  echo $AWS_SECRET_ACCESS_KEY
  ```

- [ ] IAM 权限充足（EC2、VPC 相关权限）

### ✅ 3. AWS 资源准备

- [ ] VPC 已存在
  ```bash
  aws ec2 describe-vpcs --vpc-ids vpc-xxxxxxxxx
  ```

- [ ] 至少有 1 个子网（建议 3 个，分布在不同 AZ）
  ```bash
  aws ec2 describe-subnets --subnet-ids subnet-xxxxxxxxx
  ```

- [ ] 子网有足够的可用 IP 地址（至少 7 个）
  - 3 个 NameServer
  - 4 个 Broker（2 Master + 2 Slave）

- [ ] EC2 密钥对已创建
  ```bash
  aws ec2 describe-key-pairs --key-names your-key-pair
  ```

- [ ] SSH 私钥文件存在且权限正确
  ```bash
  ls -l ~/.ssh/your-key.pem
  chmod 400 ~/.ssh/your-key.pem
  ```

### ✅ 4. 网络访问

- [ ] 能够访问私有子网中的实例
  - [ ] 通过 VPN
  - [ ] 通过 Direct Connect
  - [ ] 通过跳板机
  - [ ] 通过 AWS Systems Manager Session Manager

- [ ] 跳板机已配置（如果使用）

### ✅ 5. 配置文件

- [ ] 已创建 config.yaml
  ```bash
  cp config.example.yaml config.yaml
  ```

- [ ] 已填写 VPC ID
- [ ] 已填写子网 ID（至少 1 个）
- [ ] 已填写 EC2 密钥对名称
- [ ] 已填写 SSH 私钥路径
- [ ] 已配置实例类型和规格
- [ ] 已配置 RocketMQ 版本
- [ ] 已配置安全设置（CIDR、ACL）

### ✅ 6. 配置验证

- [ ] 运行配置验证脚本
  ```bash
  python3 test_config.py
  ```

- [ ] 所有验证项通过

### ✅ 7. AWS 配额检查

- [ ] EC2 实例配额充足
  - 需要 7 个实例（3 NameServer + 4 Broker）
  ```bash
  aws service-quotas get-service-quota \
    --service-code ec2 \
    --quota-code L-1216C47A
  ```

- [ ] EBS 卷配额充足
  - 需要约 2TB 存储空间
  ```bash
  aws service-quotas get-service-quota \
    --service-code ebs \
    --quota-code L-D18FCD1D
  ```

- [ ] 安全组配额充足
  - 需要 2 个安全组

### ✅ 8. 成本预算

- [ ] 已了解预估成本（约 $1,150/月）
- [ ] 已获得预算批准
- [ ] 已设置成本告警（可选）

### ✅ 9. 备份和回滚计划

- [ ] 已准备回滚计划
- [ ] 已了解如何清理资源
- [ ] 已准备备份策略

### ✅ 10. 文档和支持

- [ ] 已阅读 README.md
- [ ] 已阅读 QUICKSTART.md
- [ ] 已了解故障排查步骤
- [ ] 已准备好联系支持渠道

---

## 🚀 开始部署

所有检查项都完成后，可以开始部署：

```bash
python3 deploy_rocketmq.py --action deploy
```

---

## 📊 部署过程监控

### 实时查看日志
```bash
tail -f deployment.log
```

### 预计时间
- 基础设施部署：5-8 分钟
- RocketMQ 安装：3-5 分钟
- 集群配置：2-3 分钟
- 总计：10-15 分钟

---

## ✅ 部署后验证清单

### 1. 实例状态检查

- [ ] 所有实例状态为 "running"
  ```bash
  aws ec2 describe-instances \
    --filters "Name=tag:Project,Values=RocketMQ" \
    --query 'Reservations[*].Instances[*].[InstanceId,State.Name,PrivateIpAddress]' \
    --output table
  ```

### 2. 服务状态检查

SSH 登录到实例后：

- [ ] NameServer 服务运行正常
  ```bash
  sudo systemctl status rocketmq-namesrv
  ```

- [ ] Broker 服务运行正常
  ```bash
  sudo systemctl status rocketmq-broker
  ```

### 3. 集群状态检查

- [ ] 集群列表正常
  ```bash
  export NAMESRV_ADDR='10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876'
  cd /opt/rocketmq/rocketmq-5.3.2
  sh bin/mqadmin clusterList -n $NAMESRV_ADDR
  ```

- [ ] Broker 状态正常
  ```bash
  sh bin/mqadmin brokerStatus -n $NAMESRV_ADDR -b <broker-ip>:10911
  ```

### 4. 功能测试

- [ ] 能够创建 Topic
  ```bash
  sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic
  ```

- [ ] 能够发送消息
  ```bash
  sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer
  ```

- [ ] 能够接收消息
  ```bash
  sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer
  ```

### 5. 日志检查

- [ ] NameServer 日志无错误
  ```bash
  tail -100 ~/logs/rocketmqlogs/namesrv.log | grep -i error
  ```

- [ ] Broker 日志无错误
  ```bash
  tail -100 ~/logs/rocketmqlogs/broker.log | grep -i error
  ```

### 6. 网络连通性

- [ ] NameServer 端口可访问（9876）
  ```bash
  telnet <nameserver-ip> 9876
  ```

- [ ] Broker 端口可访问（10911）
  ```bash
  telnet <broker-ip> 10911
  ```

- [ ] Proxy 端口可访问（8081）
  ```bash
  telnet <broker-ip> 8081
  ```

### 7. 安全检查

- [ ] 安全组规则正确
- [ ] ACL 配置正确（如果启用）
- [ ] 只允许必要的访问

### 8. 监控和告警

- [ ] CloudWatch 日志正常（如果配置）
- [ ] 监控指标正常
- [ ] 告警规则已设置

---

## 📝 部署信息记录

部署完成后，请记录以下信息：

### 实例信息
```
NameServer 1: i-xxxxxxxxx (10.0.10.10)
NameServer 2: i-yyyyyyyyy (10.0.11.10)
NameServer 3: i-zzzzzzzzz (10.0.12.10)

Broker Master A: i-aaaaaaaaa (10.0.10.20)
Broker Master B: i-bbbbbbbbb (10.0.11.20)
Broker Slave A: i-ccccccccc (10.0.12.20)
Broker Slave B: i-ddddddddd (10.0.12.21)
```

### 连接信息
```
NameServer 地址: 10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876
集群名称: RocketMQ-Cluster
```

### 安全组
```
NameServer SG: sg-xxxxxxxxx
Broker SG: sg-yyyyyyyyy
```

### ACL 账号（如果启用）
```
管理员: admin / ********
生产者: producer_user / ********
消费者: consumer_user / ********
```

---

## 🔧 后续配置

部署完成后，建议进行以下配置：

- [ ] 配置 CloudWatch 监控
- [ ] 配置 EBS 快照备份
- [ ] 部署 RocketMQ Dashboard
- [ ] 配置日志轮转
- [ ] 设置成本告警
- [ ] 文档化部署信息
- [ ] 培训团队成员

---

## 🆘 遇到问题？

1. 查看 [README.md](README.md) 故障排查部分
2. 查看 deployment.log 日志文件
3. 检查 AWS CloudWatch 日志
4. 查看 RocketMQ 日志文件
5. 提交 Issue

---

## 📞 紧急联系

记录关键联系人信息：

- AWS 账号管理员：
- 网络管理员：
- 运维负责人：
- 开发负责人：

---

**祝部署顺利！** 🎉
