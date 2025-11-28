# RocketMQ AWS 自动化部署工具

使用 Python 自动化部署 Apache RocketMQ 5.3.2 到 AWS 现有 VPC 环境。

## 快速开始

### 1. 安装依赖

```bash
pip3 install -r requirements.txt
```

### 2. 配置

```bash
# 复制配置模板
cp config.example.yaml config.yaml

# 编辑配置（填入你的 VPC、子网、密钥等信息）
vim config.yaml
```

**关键配置项**：
- `aws.vpc_id` - 你的 VPC ID
- `aws.subnets` - 子网列表（根据容量测试结果选择）
- `aws.key_name` - EC2 密钥对名称
- `aws.ssh_key_path` - 本地 SSH 私钥路径
- `security.enable_acl` - **建议设置为 false**（避免配置问题）

### 3. 测试可用区容量

```bash
python3 test_capacity.py
```

根据测试结果选择有容量的可用区，更新 `config.yaml` 中的子网配置。

### 4. 验证配置

```bash
python3 test_config.py
```

### 5. 部署

```bash
python3 deploy_rocketmq.py --action deploy
```

### 6. 检查状态

```bash
python3 deploy_rocketmq.py --action status
```

**如果 Broker 数量为 0**，运行：

```bash
python3 deploy_rocketmq.py --action fix-acl
```

## 主要命令

```bash
# 部署集群
python3 deploy_rocketmq.py --action deploy

# 检查集群状态
python3 deploy_rocketmq.py --action status

# 修复 ACL 问题（禁用 ACL 并重启）
python3 deploy_rocketmq.py --action fix-acl

# 重新配置服务
python3 deploy_rocketmq.py --action fix-services

# 测试可用区容量
python3 test_capacity.py

# 验证配置
python3 test_config.py
```

## 测试集群

SSH 到任一 RocketMQ 节点：

```bash
export NAMESRV_ADDR='your-nameserver-addresses'
cd /opt/rocketmq/rocketmq-5.3.2

# 创建 Topic
sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic

# 发送消息
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer

# 接收消息
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer
```

## 常见问题

### Broker 数量为 0

**原因**：ACL 配置格式错误导致 Broker 启动失败

**解决**：
```bash
python3 deploy_rocketmq.py --action fix-acl
```

### 实例容量不足

**解决**：
```bash
# 测试可用区容量
python3 test_capacity.py

# 根据结果更新 config.yaml 中的子网配置
```

## 文档

- [快速开始指南](docs/QUICKSTART.md) - 详细的部署步骤
- [部署检查清单](docs/DEPLOYMENT_CHECKLIST.md) - 部署前后的检查项
- [详细部署文档](docs/RocketMQ-AWS-部署文档.md) - 完整的中文部署文档

## 项目结构

```
.
├── deploy_rocketmq.py          # 主部署脚本
├── test_capacity.py            # 可用区容量测试
├── test_config.py              # 配置验证
├── config.yaml                 # 配置文件（需创建）
├── config.example.yaml         # 配置模板
├── requirements.txt            # Python 依赖
├── modules/                    # 核心模块
│   ├── config_loader.py
│   ├── aws_manager.py
│   ├── security_manager.py
│   ├── instance_manager.py
│   ├── rocketmq_installer.py
│   └── cluster_manager.py
└── docs/                       # 文档目录
```

## 核心特性

- ✅ 支持部署到现有 VPC
- ✅ 高可用架构（多 Master 多 Slave）
- ✅ 自动化配置和服务管理
- ✅ 内置故障修复功能
- ✅ 完整的中文文档

## 系统要求

- Python 3.7+
- AWS 凭证（IAM Role 或 AK/SK）
- 现有的 AWS VPC 和子网
- EC2 密钥对

## 许可证

MIT License
