# Apache RocketMQ 5.3.2 在 AWS 环境部署实施文档

## 文档概述

本文档详细介绍如何在 AWS 云环境中部署 Apache RocketMQ 5.3.2 开源版本，包括基础架构设计、安装配置、高可用部署和运维监控等内容。

## 目录

1. [架构设计](#架构设计)
2. [前置准备](#前置准备)
3. [AWS 资源规划](#aws-资源规划)
4. [环境准备](#环境准备)
5. [RocketMQ 安装部署](#rocketmq-安装部署)
6. [集群配置](#集群配置)
7. [高可用配置](#高可用配置)
8. [安全配置](#安全配置)
9. [监控告警](#监控告警)
10. [测试验证](#测试验证)
11. [运维管理](#运维管理)
12. [故障排查](#故障排查)

---

## 1. 架构设计

### 1.1 推荐架构

**生产环境推荐架构（高可用）：**

```
VPC (10.0.0.0/16)
├── Public Subnet (10.0.1.0/24) - AZ1
│   └── NAT Gateway / Bastion Host
├── Private Subnet (10.0.10.0/24) - AZ1
│   ├── NameServer-1 (EC2)
│   └── Broker-Master-1 (EC2)
├── Private Subnet (10.0.11.0/24) - AZ2
│   ├── NameServer-2 (EC2)
│   └── Broker-Master-2 (EC2)
└── Private Subnet (10.0.12.0/24) - AZ3
    ├── NameServer-3 (EC2)
    └── Broker-Slave-1 (EC2)
```


### 1.2 组件说明

- **NameServer**: 路由注册中心，建议部署 2-3 个节点（奇数个）
- **Broker Master**: 消息主节点，负责读写操作
- **Broker Slave**: 消息从节点，负责读操作和备份
- **Proxy**: 代理层，与 Broker 部署在同一进程（Local 模式）

### 1.3 版本信息

- **RocketMQ 版本**: 5.3.2（最新稳定版）
- **JDK 版本**: OpenJDK 11 或 17（推荐）
- **操作系统**: Amazon Linux 2023 或 Ubuntu 22.04 LTS

---

## 2. 前置准备

### 2.1 所需权限

确保你拥有以下 AWS 权限：
- EC2 实例创建和管理
- VPC、子网、安全组配置
- EBS 卷创建和挂载
- CloudWatch 日志和监控配置
- （可选）ELB/ALB 配置
- （可选）Route53 DNS 配置

### 2.2 工具准备

在本地或跳板机准备以下工具：
- AWS CLI（已配置访问凭证）
- SSH 客户端
- Maven 3.6+（如需源码编译）
- Git（可选）

---

## 3. AWS 资源规划

### 3.1 EC2 实例规格建议

| 环境 | 组件 | 实例类型 | vCPU | 内存 | 存储 | 数量 |
|------|------|----------|------|------|------|------|
| 开发/测试 | NameServer | t3.medium | 2 | 4GB | 20GB | 1 |
| 开发/测试 | Broker | t3.large | 2 | 8GB | 100GB | 1 |
| 生产 | NameServer | m5.large | 2 | 8GB | 50GB | 3 |
| 生产 | Broker Master | m5.xlarge | 4 | 16GB | 500GB | 2+ |
| 生产 | Broker Slave | m5.xlarge | 4 | 16GB | 500GB | 2+ |

### 3.2 存储规划

- **系统盘**: 20-50GB gp3 SSD
- **数据盘**: 
  - CommitLog: 建议使用 io2 或 gp3 SSD，500GB-2TB
  - ConsumeQueue: 可使用 gp3 SSD，100-500GB
  - 建议挂载独立 EBS 卷到 `/data/rocketmq`

### 3.3 网络规划

- **VPC CIDR**: 10.0.0.0/16
- **子网划分**:
  - Public Subnet: 10.0.1.0/24（跳板机、NAT）
  - Private Subnet AZ1: 10.0.10.0/24
  - Private Subnet AZ2: 10.0.11.0/24
  - Private Subnet AZ3: 10.0.12.0/24

### 3.4 端口规划

| 服务 | 端口 | 说明 |
|------|------|------|
| NameServer | 9876 | 路由服务端口 |
| Broker | 10911 | Broker 主端口 |
| Broker | 10909 | Broker VIP 通道 |
| Proxy | 8080/8081 | gRPC Proxy 端口 |
| Console | 8080 | 管理控制台（可选）|

---

## 4. 环境准备

### 4.1 创建 VPC 和子网

```bash
# 创建 VPC
aws ec2 create-vpc --cidr-block 10.0.0.0/16 --tag-specifications 'ResourceType=vpc,Tags=[{Key=Name,Value=rocketmq-vpc}]'

# 记录 VPC ID
VPC_ID="vpc-xxxxxxxxx"

# 创建子网（示例：Private Subnet AZ1）
aws ec2 create-subnet \
  --vpc-id $VPC_ID \
  --cidr-block 10.0.10.0/24 \
  --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=rocketmq-private-az1}]'

# 重复创建其他子网...
```

### 4.2 创建安全组

```bash
# 创建 NameServer 安全组
aws ec2 create-security-group \
  --group-name rocketmq-nameserver-sg \
  --description "Security group for RocketMQ NameServer" \
  --vpc-id $VPC_ID

# 记录安全组 ID
NAMESERVER_SG="sg-xxxxxxxxx"

# 添加入站规则 - NameServer
aws ec2 authorize-security-group-ingress \
  --group-id $NAMESERVER_SG \
  --protocol tcp \
  --port 9876 \
  --cidr 10.0.0.0/16

# 创建 Broker 安全组
aws ec2 create-security-group \
  --group-name rocketmq-broker-sg \
  --description "Security group for RocketMQ Broker" \
  --vpc-id $VPC_ID

BROKER_SG="sg-yyyyyyyyy"

# 添加入站规则 - Broker
aws ec2 authorize-security-group-ingress \
  --group-id $BROKER_SG \
  --protocol tcp \
  --port 10909-10911 \
  --cidr 10.0.0.0/16

aws ec2 authorize-security-group-ingress \
  --group-id $BROKER_SG \
  --protocol tcp \
  --port 8080-8081 \
  --cidr 10.0.0.0/16

# 允许 Broker 之间通信（主从同步）
aws ec2 authorize-security-group-ingress \
  --group-id $BROKER_SG \
  --protocol tcp \
  --port 10912 \
  --source-group $BROKER_SG
```


### 4.3 启动 EC2 实例

```bash
# 启动 NameServer 实例（示例）
aws ec2 run-instances \
  --image-id ami-xxxxxxxxx \
  --instance-type m5.large \
  --key-name your-key-pair \
  --security-group-ids $NAMESERVER_SG \
  --subnet-id subnet-xxxxxxxxx \
  --block-device-mappings '[{"DeviceName":"/dev/xvda","Ebs":{"VolumeSize":50,"VolumeType":"gp3"}}]' \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=rocketmq-nameserver-1}]' \
  --user-data file://user-data.sh

# 启动 Broker 实例（类似方式）
# 建议为 Broker 额外挂载数据盘
```

### 4.4 创建和挂载 EBS 数据盘（Broker）

```bash
# 创建 EBS 卷
aws ec2 create-volume \
  --availability-zone us-east-1a \
  --size 500 \
  --volume-type gp3 \
  --iops 3000 \
  --throughput 125 \
  --tag-specifications 'ResourceType=volume,Tags=[{Key=Name,Value=rocketmq-broker-data}]'

# 挂载到实例
aws ec2 attach-volume \
  --volume-id vol-xxxxxxxxx \
  --instance-id i-xxxxxxxxx \
  --device /dev/sdf
```

登录实例后格式化和挂载：

```bash
# 格式化磁盘
sudo mkfs -t xfs /dev/nvme1n1

# 创建挂载点
sudo mkdir -p /data/rocketmq

# 挂载
sudo mount /dev/nvme1n1 /data/rocketmq

# 设置开机自动挂载
echo '/dev/nvme1n1 /data/rocketmq xfs defaults,nofail 0 2' | sudo tee -a /etc/fstab

# 设置权限
sudo chown -R ec2-user:ec2-user /data/rocketmq
```

---

## 5. RocketMQ 安装部署

### 5.1 系统环境配置

在所有 RocketMQ 节点上执行：

```bash
# 更新系统
sudo yum update -y  # Amazon Linux
# 或
sudo apt update && sudo apt upgrade -y  # Ubuntu

# 安装 Java（OpenJDK 17）
sudo yum install -y java-17-amazon-corretto-devel  # Amazon Linux
# 或
sudo apt install -y openjdk-17-jdk  # Ubuntu

# 验证 Java 版本
java -version

# 设置 JAVA_HOME
echo 'export JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto' | sudo tee -a /etc/profile
echo 'export PATH=$JAVA_HOME/bin:$PATH' | sudo tee -a /etc/profile
source /etc/profile

# 系统优化
# 增加文件描述符限制
echo '* soft nofile 655350' | sudo tee -a /etc/security/limits.conf
echo '* hard nofile 655350' | sudo tee -a /etc/security/limits.conf

# 调整内核参数
sudo tee -a /etc/sysctl.conf <<EOF
vm.overcommit_memory=1
vm.min_free_kbytes=1048576
vm.max_map_count=655360
net.core.somaxconn=2048
net.ipv4.tcp_max_syn_backlog=2048
EOF

sudo sysctl -p

# 关闭 swap（可选，生产环境建议）
sudo swapoff -a
sudo sed -i '/swap/d' /etc/fstab
```

### 5.2 下载和安装 RocketMQ

```bash
# 创建安装目录
sudo mkdir -p /opt/rocketmq
cd /opt/rocketmq

# 下载 RocketMQ 5.3.2 二进制包（推荐）
sudo wget https://dist.apache.org/repos/dist/release/rocketmq/5.3.2/rocketmq-all-5.3.2-bin-release.zip

# 或下载源码包编译
# sudo wget https://dist.apache.org/repos/dist/release/rocketmq/5.3.2/rocketmq-all-5.3.2-source-release.zip

# 安装 unzip
sudo yum install -y unzip  # Amazon Linux
# 或
sudo apt install -y unzip  # Ubuntu

# 解压
sudo unzip rocketmq-all-5.3.2-bin-release.zip
sudo mv rocketmq-all-5.3.2-bin-release rocketmq-5.3.2

# 设置权限
sudo chown -R ec2-user:ec2-user /opt/rocketmq

# 创建数据和日志目录
mkdir -p /data/rocketmq/{store,logs}

# 设置环境变量
echo 'export ROCKETMQ_HOME=/opt/rocketmq/rocketmq-5.3.2' >> ~/.bashrc
echo 'export PATH=$PATH:$ROCKETMQ_HOME/bin' >> ~/.bashrc
source ~/.bashrc
```

### 5.3 配置 JVM 参数

根据实例规格调整 JVM 内存：

**NameServer JVM 配置** (`bin/runserver.sh`):

```bash
cd $ROCKETMQ_HOME/bin

# 编辑 runserver.sh，修改 JVM 参数
# 对于 8GB 内存的实例，建议分配 4GB
JAVA_OPT="${JAVA_OPT} -server -Xms4g -Xmx4g -Xmn2g"
```

**Broker JVM 配置** (`bin/runbroker.sh`):

```bash
# 编辑 runbroker.sh，修改 JVM 参数
# 对于 16GB 内存的实例，建议分配 8GB
JAVA_OPT="${JAVA_OPT} -server -Xms8g -Xmx8g -Xmn4g"
```

---

## 6. 集群配置

### 6.1 NameServer 配置

NameServer 配置相对简单，主要通过启动参数指定。

创建配置文件 `/opt/rocketmq/rocketmq-5.3.2/conf/namesrv.properties`:

```properties
# NameServer 监听端口
listenPort=9876

# 日志目录
rocketmqHome=/opt/rocketmq/rocketmq-5.3.2
```

### 6.2 Broker 配置

#### 6.2.1 Master Broker 配置

创建 Master Broker 配置文件 `/opt/rocketmq/rocketmq-5.3.2/conf/broker-master.properties`:

```properties
# Broker 集群名称
brokerClusterName=RocketMQ-Cluster

# Broker 名称（同一组 Master-Slave 使用相同名称）
brokerName=broker-a

# Broker ID（0 表示 Master，>0 表示 Slave）
brokerId=0

# NameServer 地址（多个用分号分隔）
namesrvAddr=10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876

# Broker 监听端口
listenPort=10911

# 数据存储路径
storePathRootDir=/data/rocketmq/store
storePathCommitLog=/data/rocketmq/store/commitlog
storePathConsumeQueue=/data/rocketmq/store/consumequeue
storePathIndex=/data/rocketmq/store/index

# Broker 对外服务的 IP（重要：设置为实例的私有 IP）
brokerIP1=10.0.10.20

# 删除文件时间点（凌晨 4 点）
deleteWhen=04

# 文件保留时间（小时）
fileReservedTime=48

# 同步刷盘还是异步刷盘（SYNC_FLUSH/ASYNC_FLUSH）
flushDiskType=ASYNC_FLUSH

# 主从同步方式（SYNC_MASTER/ASYNC_MASTER）
brokerRole=ASYNC_MASTER

# 启用 Proxy
enableProxy=true

# 自动创建 Topic（生产环境建议关闭）
autoCreateTopicEnable=false

# 自动创建订阅组（生产环境建议关闭）
autoCreateSubscriptionGroup=false

# 消息大小限制（默认 4MB）
maxMessageSize=4194304

# 线程池配置
sendMessageThreadPoolNums=16
pullMessageThreadPoolNums=16
```


#### 6.2.2 Slave Broker 配置

创建 Slave Broker 配置文件 `/opt/rocketmq/rocketmq-5.3.2/conf/broker-slave.properties`:

```properties
# Broker 集群名称（与 Master 相同）
brokerClusterName=RocketMQ-Cluster

# Broker 名称（与对应的 Master 相同）
brokerName=broker-a

# Broker ID（>0 表示 Slave）
brokerId=1

# NameServer 地址
namesrvAddr=10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876

# Broker 监听端口
listenPort=10911

# 数据存储路径
storePathRootDir=/data/rocketmq/store
storePathCommitLog=/data/rocketmq/store/commitlog
storePathConsumeQueue=/data/rocketmq/store/consumequeue
storePathIndex=/data/rocketmq/store/index

# Broker 对外服务的 IP
brokerIP1=10.0.12.20

# 删除文件时间点
deleteWhen=04

# 文件保留时间
fileReservedTime=48

# 刷盘方式
flushDiskType=ASYNC_FLUSH

# Slave 角色
brokerRole=SLAVE

# 启用 Proxy
enableProxy=true

# 自动创建配置
autoCreateTopicEnable=false
autoCreateSubscriptionGroup=false

# 消息大小限制
maxMessageSize=4194304

# 线程池配置
sendMessageThreadPoolNums=16
pullMessageThreadPoolNums=16
```

### 6.3 多 Master 多 Slave 集群配置示例

假设部署 2 Master + 2 Slave 架构：

| 节点 | IP | 角色 | brokerName | brokerId |
|------|-----|------|------------|----------|
| Broker-1 | 10.0.10.20 | Master | broker-a | 0 |
| Broker-2 | 10.0.11.20 | Master | broker-b | 0 |
| Broker-3 | 10.0.12.20 | Slave | broker-a | 1 |
| Broker-4 | 10.0.12.21 | Slave | broker-b | 1 |

---

## 7. 高可用配置

### 7.1 主从同步配置

在 Master Broker 配置中设置同步方式：

```properties
# 同步双写（推荐生产环境）
brokerRole=SYNC_MASTER

# 或异步复制（性能更好，但可能丢失少量数据）
brokerRole=ASYNC_MASTER
```

### 7.2 DLedger 模式（自动主从切换）

RocketMQ 5.x 支持基于 Raft 协议的 DLedger 模式，实现自动故障转移。

**DLedger 配置示例**:

```properties
# 启用 DLedger
enableDLegerCommitLog=true

# DLedger 组名
dLegerGroup=broker-a

# DLedger 节点列表（至少 3 个节点）
dLegerPeers=n0-10.0.10.20:40911;n1-10.0.11.20:40911;n2-10.0.12.20:40911

# 当前节点 ID
dLegerSelfId=n0

# DLedger 数据目录
storePathRootDir=/data/rocketmq/dledger-store
```

### 7.3 使用 ELB 实现负载均衡（可选）

可以为 NameServer 配置 Network Load Balancer：

```bash
# 创建目标组
aws elbv2 create-target-group \
  --name rocketmq-nameserver-tg \
  --protocol TCP \
  --port 9876 \
  --vpc-id $VPC_ID \
  --health-check-protocol TCP \
  --health-check-port 9876

# 注册目标
aws elbv2 register-targets \
  --target-group-arn arn:aws:elasticloadbalancing:... \
  --targets Id=i-nameserver1 Id=i-nameserver2 Id=i-nameserver3

# 创建 NLB
aws elbv2 create-load-balancer \
  --name rocketmq-nameserver-nlb \
  --type network \
  --subnets subnet-xxxxxxxxx subnet-yyyyyyyyy \
  --scheme internal
```

---

## 8. 安全配置

### 8.1 启用 ACL 权限控制

创建 ACL 配置文件 `/opt/rocketmq/rocketmq-5.3.2/conf/plain_acl.yml`:

```yaml
# 全局白名单（不需要认证的 IP）
globalWhiteRemoteAddresses:
  - 10.0.*.*
  - 192.168.*.*

# 账号配置
accounts:
  - accessKey: admin
    secretKey: admin123456
    whiteRemoteAddress:
    admin: true
    defaultTopicPerm: DENY
    defaultGroupPerm: SUB
    topicPerms:
      - topicA=PUB|SUB
      - topicB=PUB|SUB
    groupPerms:
      - groupA=DENY
      - groupB=PUB|SUB

  - accessKey: producer_user
    secretKey: producer_pass123
    whiteRemoteAddress:
    admin: false
    defaultTopicPerm: DENY
    defaultGroupPerm: DENY
    topicPerms:
      - topicA=PUB
      - topicB=PUB

  - accessKey: consumer_user
    secretKey: consumer_pass123
    whiteRemoteAddress:
    admin: false
    defaultTopicPerm: DENY
    defaultGroupPerm: DENY
    topicPerms:
      - topicA=SUB
      - topicB=SUB
```

在 Broker 配置中启用 ACL：

```properties
# 启用 ACL
aclEnable=true
```

### 8.2 启用 TLS/SSL（可选）

生成证书：

```bash
# 生成自签名证书（生产环境建议使用 CA 签发的证书）
keytool -genkeypair -alias rocketmq -keyalg RSA -keysize 2048 \
  -validity 365 -keystore rocketmq.jks \
  -storepass changeit -keypass changeit \
  -dname "CN=rocketmq.example.com,OU=IT,O=Example,L=Beijing,ST=Beijing,C=CN"
```

在 Broker 配置中启用 TLS：

```properties
# 启用 TLS
tlsEnable=true
tlsKeyStoreType=JKS
tlsKeyStorePath=/opt/rocketmq/rocketmq-5.3.2/conf/rocketmq.jks
tlsKeyStorePassword=changeit
```

### 8.3 使用 AWS Secrets Manager 存储敏感信息

```bash
# 存储 ACL 密钥
aws secretsmanager create-secret \
  --name rocketmq/acl/admin \
  --secret-string '{"accessKey":"admin","secretKey":"admin123456"}'

# 在启动脚本中读取
SECRET=$(aws secretsmanager get-secret-value --secret-id rocketmq/acl/admin --query SecretString --output text)
```

---

## 9. 监控告警

### 9.1 配置 CloudWatch 日志

安装 CloudWatch Agent：

```bash
# 下载并安装 CloudWatch Agent
wget https://s3.amazonaws.com/amazoncloudwatch-agent/amazon_linux/amd64/latest/amazon-cloudwatch-agent.rpm
sudo rpm -U ./amazon-cloudwatch-agent.rpm

# 创建配置文件
sudo tee /opt/aws/amazon-cloudwatch-agent/etc/config.json <<EOF
{
  "logs": {
    "logs_collected": {
      "files": {
        "collect_list": [
          {
            "file_path": "/data/rocketmq/logs/rocketmqlogs/namesrv.log",
            "log_group_name": "/aws/rocketmq/namesrv",
            "log_stream_name": "{instance_id}"
          },
          {
            "file_path": "/data/rocketmq/logs/rocketmqlogs/broker.log",
            "log_group_name": "/aws/rocketmq/broker",
            "log_stream_name": "{instance_id}"
          }
        ]
      }
    }
  },
  "metrics": {
    "namespace": "RocketMQ",
    "metrics_collected": {
      "cpu": {
        "measurement": [{"name": "cpu_usage_idle"}],
        "totalcpu": false
      },
      "disk": {
        "measurement": [{"name": "used_percent"}],
        "resources": ["/data/rocketmq"]
      },
      "mem": {
        "measurement": [{"name": "mem_used_percent"}]
      }
    }
  }
}
EOF

# 启动 CloudWatch Agent
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl \
  -a fetch-config \
  -m ec2 \
  -s \
  -c file:/opt/aws/amazon-cloudwatch-agent/etc/config.json
```


### 9.2 RocketMQ 监控指标

RocketMQ 提供 JMX 监控接口，可以集成 Prometheus + Grafana。

**安装 Prometheus JMX Exporter**:

```bash
cd /opt/rocketmq/rocketmq-5.3.2

# 下载 JMX Exporter
wget https://repo1.maven.org/maven2/io/prometheus/jmx/jmx_prometheus_javaagent/0.20.0/jmx_prometheus_javaagent-0.20.0.jar

# 创建 JMX 配置文件
cat > jmx_exporter_config.yml <<EOF
lowercaseOutputName: true
lowercaseOutputLabelNames: true
whitelistObjectNames:
  - "org.apache.rocketmq.broker:*"
  - "org.apache.rocketmq.namesrv:*"
  - "java.lang:*"
EOF
```

修改启动脚本，添加 JMX Exporter：

```bash
# 在 runbroker.sh 中添加
JAVA_OPT="${JAVA_OPT} -javaagent:/opt/rocketmq/rocketmq-5.3.2/jmx_prometheus_javaagent-0.20.0.jar=9090:/opt/rocketmq/rocketmq-5.3.2/jmx_exporter_config.yml"
```

### 9.3 部署 RocketMQ Dashboard（可选）

```bash
# 下载 RocketMQ Dashboard
cd /opt
wget https://github.com/apache/rocketmq-dashboard/releases/download/rocketmq-dashboard-1.0.0/rocketmq-dashboard-1.0.0.jar

# 启动 Dashboard
nohup java -jar rocketmq-dashboard-1.0.0.jar \
  --rocketmq.config.namesrvAddr=10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876 \
  --server.port=8080 > dashboard.log 2>&1 &
```

### 9.4 CloudWatch 告警配置

```bash
# 创建 CPU 使用率告警
aws cloudwatch put-metric-alarm \
  --alarm-name rocketmq-broker-high-cpu \
  --alarm-description "Broker CPU usage > 80%" \
  --metric-name CPUUtilization \
  --namespace AWS/EC2 \
  --statistic Average \
  --period 300 \
  --threshold 80 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 2 \
  --dimensions Name=InstanceId,Value=i-xxxxxxxxx

# 创建磁盘使用率告警
aws cloudwatch put-metric-alarm \
  --alarm-name rocketmq-broker-high-disk \
  --alarm-description "Broker disk usage > 85%" \
  --metric-name disk_used_percent \
  --namespace RocketMQ \
  --statistic Average \
  --period 300 \
  --threshold 85 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 1
```

---

## 10. 测试验证

### 10.1 启动服务

#### 启动 NameServer

在所有 NameServer 节点上执行：

```bash
cd /opt/rocketmq/rocketmq-5.3.2

# 启动 NameServer
nohup sh bin/mqnamesrv > /dev/null 2>&1 &

# 查看日志
tail -f ~/logs/rocketmqlogs/namesrv.log

# 看到 "The Name Server boot success" 表示启动成功
```

#### 启动 Broker

在所有 Broker 节点上执行：

```bash
cd /opt/rocketmq/rocketmq-5.3.2

# 启动 Master Broker
nohup sh bin/mqbroker -c conf/broker-master.properties > /dev/null 2>&1 &

# 或启动 Slave Broker
nohup sh bin/mqbroker -c conf/broker-slave.properties > /dev/null 2>&1 &

# 查看日志
tail -f ~/logs/rocketmqlogs/broker.log

# 看到 "The broker boot success" 表示启动成功
```

### 10.2 创建 Systemd 服务（推荐）

**NameServer 服务**:

```bash
sudo tee /etc/systemd/system/rocketmq-namesrv.service <<EOF
[Unit]
Description=RocketMQ NameServer
After=network.target

[Service]
Type=simple
User=ec2-user
Group=ec2-user
Environment="JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto"
ExecStart=/opt/rocketmq/rocketmq-5.3.2/bin/mqnamesrv
ExecStop=/opt/rocketmq/rocketmq-5.3.2/bin/mqshutdown namesrv
Restart=on-failure
RestartSec=10
LimitNOFILE=655350

[Install]
WantedBy=multi-user.target
EOF

# 启用并启动服务
sudo systemctl daemon-reload
sudo systemctl enable rocketmq-namesrv
sudo systemctl start rocketmq-namesrv
sudo systemctl status rocketmq-namesrv
```

**Broker 服务**:

```bash
sudo tee /etc/systemd/system/rocketmq-broker.service <<EOF
[Unit]
Description=RocketMQ Broker
After=network.target rocketmq-namesrv.service

[Service]
Type=simple
User=ec2-user
Group=ec2-user
Environment="JAVA_HOME=/usr/lib/jvm/java-17-amazon-corretto"
ExecStart=/opt/rocketmq/rocketmq-5.3.2/bin/mqbroker -c /opt/rocketmq/rocketmq-5.3.2/conf/broker-master.properties
ExecStop=/opt/rocketmq/rocketmq-5.3.2/bin/mqshutdown broker
Restart=on-failure
RestartSec=10
LimitNOFILE=655350

[Install]
WantedBy=multi-user.target
EOF

# 启用并启动服务
sudo systemctl daemon-reload
sudo systemctl enable rocketmq-broker
sudo systemctl start rocketmq-broker
sudo systemctl status rocketmq-broker
```

### 10.3 验证集群状态

```bash
cd /opt/rocketmq/rocketmq-5.3.2

# 设置 NameServer 地址
export NAMESRV_ADDR='10.0.10.10:9876;10.0.11.10:9876;10.0.12.10:9876'

# 查看集群信息
sh bin/mqadmin clusterList -n $NAMESRV_ADDR

# 查看 Broker 状态
sh bin/mqadmin brokerStatus -n $NAMESRV_ADDR -b 10.0.10.20:10911

# 查看 Topic 列表
sh bin/mqadmin topicList -n $NAMESRV_ADDR
```

### 10.4 创建测试 Topic

```bash
# 创建 Topic
sh bin/mqadmin updateTopic \
  -n $NAMESRV_ADDR \
  -c RocketMQ-Cluster \
  -t TestTopic \
  -r 8 \
  -w 8

# 查看 Topic 详情
sh bin/mqadmin topicStatus -n $NAMESRV_ADDR -t TestTopic
```

### 10.5 发送和接收测试消息

**发送消息**:

```bash
# 使用命令行工具发送消息
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer

# 应该看到类似输出：
# SendResult [sendStatus=SEND_OK, msgId=...]
```

**接收消息**:

```bash
# 使用命令行工具接收消息
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer

# 应该看到类似输出：
# ConsumeMessageThread Receive New Messages: [MessageExt...]
```

### 10.6 使用 Java SDK 测试

创建测试项目 `pom.xml`:

```xml
<dependencies>
    <dependency>
        <groupId>org.apache.rocketmq</groupId>
        <artifactId>rocketmq-client-java</artifactId>
        <version>5.0.7</version>
    </dependency>
</dependencies>
```

**生产者示例**:

```java
import org.apache.rocketmq.client.apis.*;
import org.apache.rocketmq.client.apis.message.Message;
import org.apache.rocketmq.client.apis.producer.*;

public class ProducerTest {
    public static void main(String[] args) throws Exception {
        String endpoint = "10.0.10.10:8081"; // Proxy 地址
        String topic = "TestTopic";
        
        ClientServiceProvider provider = ClientServiceProvider.loadService();
        ClientConfiguration config = ClientConfiguration.newBuilder()
            .setEndpoints(endpoint)
            .build();
            
        Producer producer = provider.newProducerBuilder()
            .setTopics(topic)
            .setClientConfiguration(config)
            .build();
            
        Message message = provider.newMessageBuilder()
            .setTopic(topic)
            .setKeys("testKey")
            .setTag("testTag")
            .setBody("Hello RocketMQ on AWS!".getBytes())
            .build();
            
        SendReceipt receipt = producer.send(message);
        System.out.println("Message sent: " + receipt.getMessageId());
        
        producer.close();
    }
}
```

**消费者示例**:

```java
import org.apache.rocketmq.client.apis.*;
import org.apache.rocketmq.client.apis.consumer.*;
import java.util.Collections;

public class ConsumerTest {
    public static void main(String[] args) throws Exception {
        String endpoint = "10.0.10.10:8081";
        String topic = "TestTopic";
        String consumerGroup = "TestGroup";
        
        ClientServiceProvider provider = ClientServiceProvider.loadService();
        ClientConfiguration config = ClientConfiguration.newBuilder()
            .setEndpoints(endpoint)
            .build();
            
        FilterExpression filter = new FilterExpression("*", FilterExpressionType.TAG);
        
        PushConsumer consumer = provider.newPushConsumerBuilder()
            .setClientConfiguration(config)
            .setConsumerGroup(consumerGroup)
            .setSubscriptionExpressions(Collections.singletonMap(topic, filter))
            .setMessageListener(messageView -> {
                System.out.println("Received: " + new String(messageView.getBody().array()));
                return ConsumeResult.SUCCESS;
            })
            .build();
            
        Thread.sleep(Long.MAX_VALUE);
    }
}
```

---

## 11. 运维管理

### 11.1 常用管理命令

```bash
# 查看集群信息
sh bin/mqadmin clusterList -n $NAMESRV_ADDR

# 查看 Broker 运行时信息
sh bin/mqadmin brokerStatus -n $NAMESRV_ADDR -b <broker-address>

# 查看 Topic 统计信息
sh bin/mqadmin topicStatus -n $NAMESRV_ADDR -t <topic-name>

# 查看消费者组信息
sh bin/mqadmin consumerProgress -n $NAMESRV_ADDR -g <group-name>

# 重置消费位点
sh bin/mqadmin resetOffsetByTime -n $NAMESRV_ADDR -g <group-name> -t <topic-name> -s <timestamp>

# 删除 Topic
sh bin/mqadmin deleteTopic -n $NAMESRV_ADDR -c <cluster-name> -t <topic-name>

# 更新 Broker 配置
sh bin/mqadmin updateBrokerConfig -n $NAMESRV_ADDR -b <broker-address> -k <key> -v <value>
```


### 11.2 备份策略

#### 11.2.1 配置文件备份

```bash
# 创建备份脚本
cat > /opt/rocketmq/backup-config.sh <<'EOF'
#!/bin/bash
BACKUP_DIR="/data/rocketmq/backups/config"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p $BACKUP_DIR

# 备份配置文件
tar -czf $BACKUP_DIR/rocketmq-config-$DATE.tar.gz \
  /opt/rocketmq/rocketmq-5.3.2/conf/

# 保留最近 30 天的备份
find $BACKUP_DIR -name "rocketmq-config-*.tar.gz" -mtime +30 -delete

echo "Config backup completed: $BACKUP_DIR/rocketmq-config-$DATE.tar.gz"
EOF

chmod +x /opt/rocketmq/backup-config.sh

# 添加到 crontab（每天凌晨 2 点执行）
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/rocketmq/backup-config.sh") | crontab -
```

#### 11.2.2 数据备份（使用 EBS 快照）

```bash
# 创建 EBS 快照脚本
cat > /opt/rocketmq/backup-data.sh <<'EOF'
#!/bin/bash
VOLUME_ID="vol-xxxxxxxxx"  # 替换为实际的卷 ID
DESCRIPTION="RocketMQ data backup $(date +%Y-%m-%d)"

# 创建快照
SNAPSHOT_ID=$(aws ec2 create-snapshot \
  --volume-id $VOLUME_ID \
  --description "$DESCRIPTION" \
  --tag-specifications "ResourceType=snapshot,Tags=[{Key=Name,Value=rocketmq-backup},{Key=Date,Value=$(date +%Y%m%d)}]" \
  --query 'SnapshotId' \
  --output text)

echo "Snapshot created: $SNAPSHOT_ID"

# 删除 30 天前的快照
OLD_SNAPSHOTS=$(aws ec2 describe-snapshots \
  --owner-ids self \
  --filters "Name=tag:Name,Values=rocketmq-backup" \
  --query "Snapshots[?StartTime<='$(date -d '30 days ago' --iso-8601)'].SnapshotId" \
  --output text)

for SNAP in $OLD_SNAPSHOTS; do
  aws ec2 delete-snapshot --snapshot-id $SNAP
  echo "Deleted old snapshot: $SNAP"
done
EOF

chmod +x /opt/rocketmq/backup-data.sh

# 添加到 crontab（每天凌晨 3 点执行）
(crontab -l 2>/dev/null; echo "0 3 * * * /opt/rocketmq/backup-data.sh") | crontab -
```

### 11.3 日志管理

```bash
# 配置日志轮转
sudo tee /etc/logrotate.d/rocketmq <<EOF
/data/rocketmq/logs/rocketmqlogs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    create 0644 ec2-user ec2-user
    sharedscripts
    postrotate
        /bin/kill -USR1 \$(cat /opt/rocketmq/rocketmq-5.3.2/bin/*.pid 2>/dev/null) 2>/dev/null || true
    endscript
}
EOF
```

### 11.4 性能调优

#### 11.4.1 操作系统调优

```bash
# 创建调优脚本
sudo tee /etc/sysctl.d/99-rocketmq.conf <<EOF
# 网络优化
net.core.rmem_max=16777216
net.core.wmem_max=16777216
net.ipv4.tcp_rmem=4096 87380 16777216
net.ipv4.tcp_wmem=4096 65536 16777216
net.core.netdev_max_backlog=5000
net.ipv4.tcp_max_syn_backlog=8192

# 文件系统优化
vm.dirty_ratio=15
vm.dirty_background_ratio=5
vm.swappiness=1

# 内存优化
vm.overcommit_memory=1
vm.min_free_kbytes=1048576
EOF

sudo sysctl -p /etc/sysctl.d/99-rocketmq.conf
```

#### 11.4.2 磁盘 I/O 优化

```bash
# 设置磁盘调度器为 deadline 或 noop
echo deadline | sudo tee /sys/block/nvme1n1/queue/scheduler

# 永久生效
echo 'ACTION=="add|change", KERNEL=="nvme[0-9]n[0-9]", ATTR{queue/scheduler}="deadline"' | \
  sudo tee /etc/udev/rules.d/60-scheduler.rules
```

### 11.5 扩容操作

#### 11.5.1 添加新的 Broker

1. 按照前面步骤准备新的 EC2 实例
2. 安装 RocketMQ 并配置（使用新的 brokerName）
3. 启动 Broker
4. 验证集群状态

```bash
# 在新 Broker 上启动
sh bin/mqbroker -c conf/broker-new.properties

# 验证
sh bin/mqadmin clusterList -n $NAMESRV_ADDR
```

#### 11.5.2 扩容磁盘

```bash
# 1. 在 AWS 控制台扩展 EBS 卷大小
# 2. 在实例上扩展文件系统

# 查看当前分区
sudo lsblk

# 扩展 XFS 文件系统
sudo xfs_growfs /data/rocketmq

# 验证
df -h /data/rocketmq
```

### 11.6 升级操作

```bash
# 1. 备份当前版本
cp -r /opt/rocketmq/rocketmq-5.3.2 /opt/rocketmq/rocketmq-5.3.2.backup

# 2. 下载新版本
cd /opt/rocketmq
wget https://dist.apache.org/repos/dist/release/rocketmq/5.x.x/rocketmq-all-5.x.x-bin-release.zip
unzip rocketmq-all-5.x.x-bin-release.zip

# 3. 复制配置文件
cp rocketmq-5.3.2/conf/*.properties rocketmq-5.x.x/conf/

# 4. 滚动升级（逐个节点）
# 停止旧版本
sudo systemctl stop rocketmq-broker

# 更新 systemd 服务文件中的路径
sudo sed -i 's/5.3.2/5.x.x/g' /etc/systemd/system/rocketmq-broker.service
sudo systemctl daemon-reload

# 启动新版本
sudo systemctl start rocketmq-broker

# 验证
sudo systemctl status rocketmq-broker
tail -f ~/logs/rocketmqlogs/broker.log
```

---

## 12. 故障排查

### 12.1 常见问题

#### 问题 1: Broker 无法连接到 NameServer

**症状**: Broker 日志显示 "connect to <> failed"

**排查步骤**:
```bash
# 1. 检查 NameServer 是否运行
ps aux | grep namesrv

# 2. 检查网络连通性
telnet 10.0.10.10 9876

# 3. 检查安全组规则
aws ec2 describe-security-groups --group-ids $NAMESERVER_SG

# 4. 检查 Broker 配置中的 namesrvAddr
grep namesrvAddr /opt/rocketmq/rocketmq-5.3.2/conf/broker-master.properties
```

**解决方案**:
- 确保 NameServer 正常运行
- 检查安全组是否允许 9876 端口
- 确认 Broker 配置中的 NameServer 地址正确

#### 问题 2: 消息发送失败

**症状**: 客户端报错 "No route info of this topic"

**排查步骤**:
```bash
# 1. 检查 Topic 是否存在
sh bin/mqadmin topicList -n $NAMESRV_ADDR | grep YourTopic

# 2. 检查 Topic 路由信息
sh bin/mqadmin topicRoute -n $NAMESRV_ADDR -t YourTopic

# 3. 检查 Broker 是否正常注册
sh bin/mqadmin clusterList -n $NAMESRV_ADDR
```

**解决方案**:
```bash
# 创建 Topic
sh bin/mqadmin updateTopic \
  -n $NAMESRV_ADDR \
  -c RocketMQ-Cluster \
  -t YourTopic \
  -r 8 \
  -w 8
```

#### 问题 3: 磁盘空间不足

**症状**: Broker 日志显示 "disk full" 或消息发送被拒绝

**排查步骤**:
```bash
# 检查磁盘使用情况
df -h /data/rocketmq

# 检查 CommitLog 文件
du -sh /data/rocketmq/store/commitlog/

# 查看 Broker 配置
grep fileReservedTime /opt/rocketmq/rocketmq-5.3.2/conf/broker-master.properties
```

**解决方案**:
```bash
# 1. 手动清理过期文件
sh bin/mqadmin cleanExpiredCQ -n $NAMESRV_ADDR -b <broker-address>

# 2. 调整文件保留时间（小时）
sh bin/mqadmin updateBrokerConfig \
  -n $NAMESRV_ADDR \
  -b <broker-address> \
  -k fileReservedTime \
  -v 24

# 3. 扩容磁盘（参考 11.5.2）
```

#### 问题 4: 消费堆积

**症状**: 消费者消费速度慢，消息大量堆积

**排查步骤**:
```bash
# 查看消费进度
sh bin/mqadmin consumerProgress -n $NAMESRV_ADDR -g YourConsumerGroup

# 查看消费者连接
sh bin/mqadmin consumerConnection -n $NAMESRV_ADDR -g YourConsumerGroup
```

**解决方案**:
- 增加消费者实例数量
- 优化消费者业务逻辑
- 增加消费线程数
- 考虑使用批量消费

#### 问题 5: 主从同步延迟

**症状**: Slave 数据落后 Master 较多

**排查步骤**:
```bash
# 查看主从同步延迟
sh bin/mqadmin brokerStatus -n $NAMESRV_ADDR -b <slave-broker-address> | grep "slaveFallBehindMuch"

# 检查网络延迟
ping <master-broker-ip>
```

**解决方案**:
- 检查网络带宽是否充足
- 检查 Slave 磁盘 I/O 性能
- 考虑升级实例规格
- 检查是否有大量消息积压

### 12.2 日志分析

```bash
# 查看 NameServer 日志
tail -f ~/logs/rocketmqlogs/namesrv.log

# 查看 Broker 日志
tail -f ~/logs/rocketmqlogs/broker.log

# 查看 Proxy 日志
tail -f ~/logs/rocketmqlogs/proxy.log

# 搜索错误日志
grep -i error ~/logs/rocketmqlogs/*.log

# 搜索特定消息 ID
grep "msgId=xxxx" ~/logs/rocketmqlogs/*.log
```

### 12.3 性能分析

```bash
# 查看 JVM 内存使用
jstat -gcutil <pid> 1000 10

# 查看线程状态
jstack <pid> > thread_dump.txt

# 查看堆内存
jmap -heap <pid>

# 生成堆转储
jmap -dump:format=b,file=heap_dump.hprof <pid>
```

### 12.4 紧急恢复

#### 数据恢复

```bash
# 1. 停止 Broker
sudo systemctl stop rocketmq-broker

# 2. 从 EBS 快照恢复
# 在 AWS 控制台从快照创建新卷，然后挂载

# 3. 挂载恢复的数据
sudo mount /dev/nvme2n1 /mnt/recovery

# 4. 复制数据
sudo rsync -av /mnt/recovery/store/ /data/rocketmq/store/

# 5. 启动 Broker
sudo systemctl start rocketmq-broker
```

#### 集群重建

如果整个集群出现问题，按以下顺序重启：

```bash
# 1. 停止所有 Broker
for host in broker1 broker2 broker3; do
  ssh $host "sudo systemctl stop rocketmq-broker"
done

# 2. 停止所有 NameServer
for host in ns1 ns2 ns3; do
  ssh $host "sudo systemctl stop rocketmq-namesrv"
done

# 3. 启动所有 NameServer
for host in ns1 ns2 ns3; do
  ssh $host "sudo systemctl start rocketmq-namesrv"
done

# 等待 10 秒
sleep 10

# 4. 启动所有 Broker
for host in broker1 broker2 broker3; do
  ssh $host "sudo systemctl start rocketmq-broker"
done
```

---

## 13. 成本优化建议

### 13.1 使用 Spot 实例（非生产环境）

```bash
# 创建 Spot 实例请求
aws ec2 request-spot-instances \
  --spot-price "0.05" \
  --instance-count 1 \
  --type "one-time" \
  --launch-specification file://spot-spec.json
```

### 13.2 使用 Reserved Instances（生产环境）

对于长期运行的生产环境，购买 1 年或 3 年的预留实例可节省 30-70% 成本。

### 13.3 存储优化

- 使用 gp3 替代 gp2，性能更好且成本更低
- 定期清理过期数据
- 合理设置 `fileReservedTime` 参数

### 13.4 使用 Auto Scaling（可选）

对于消费者应用，可以配置 Auto Scaling 根据消息堆积情况自动扩缩容。

---

## 14. 安全最佳实践

1. **网络隔离**: 将 RocketMQ 部署在私有子网，通过 VPN 或 Direct Connect 访问
2. **最小权限原则**: 为 EC2 实例配置最小必要的 IAM 角色权限
3. **启用加密**: 
   - 使用 EBS 加密
   - 启用 TLS/SSL 传输加密
4. **访问控制**: 
   - 启用 ACL 权限控制
   - 使用安全组限制访问来源
5. **审计日志**: 启用 CloudTrail 记录 API 调用
6. **定期更新**: 及时更新 RocketMQ 版本和操作系统补丁

---

## 15. 附录

### 15.1 参考资源

- [RocketMQ 官方文档](https://rocketmq.apache.org/docs/quickStart/01quickstart)
- [RocketMQ GitHub](https://github.com/apache/rocketmq)
- [AWS EC2 文档](https://docs.aws.amazon.com/ec2/)
- [AWS VPC 文档](https://docs.aws.amazon.com/vpc/)

### 15.2 快速命令参考

```bash
# 启动服务
sudo systemctl start rocketmq-namesrv
sudo systemctl start rocketmq-broker

# 停止服务
sudo systemctl stop rocketmq-broker
sudo systemctl stop rocketmq-namesrv

# 查看状态
sudo systemctl status rocketmq-namesrv
sudo systemctl status rocketmq-broker

# 查看日志
tail -f ~/logs/rocketmqlogs/namesrv.log
tail -f ~/logs/rocketmqlogs/broker.log

# 集群管理
export NAMESRV_ADDR='10.0.10.10:9876;10.0.11.10:9876'
sh bin/mqadmin clusterList -n $NAMESRV_ADDR
sh bin/mqadmin topicList -n $NAMESRV_ADDR
sh bin/mqadmin consumerProgress -n $NAMESRV_ADDR
```

### 15.3 配置文件模板

完整的配置文件模板已在文档中提供，可根据实际环境调整。

---

## 结语

本文档提供了在 AWS 环境部署 RocketMQ 5.3.2 的完整指南。实际部署时请根据业务需求和环境特点进行调整。建议先在测试环境验证，确认无误后再部署到生产环境。

如有问题，可参考官方文档或社区支持。

**文档版本**: 1.0  
**最后更新**: 2024-11-27  
**适用版本**: Apache RocketMQ 5.3.2
