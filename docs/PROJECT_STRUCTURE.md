# 项目结构说明

## 目录结构

```
rocketmq-aws-deployment/
├── deploy_rocketmq.py          # 主部署脚本
├── test_config.py              # 配置验证脚本
├── config.yaml                 # 实际配置文件（需自行创建）
├── config.example.yaml         # 配置文件示例
├── requirements.txt            # Python 依赖
├── .gitignore                  # Git 忽略文件
│
├── modules/                    # 核心模块目录
│   ├── __init__.py
│   ├── config_loader.py        # 配置加载模块
│   ├── aws_manager.py          # AWS 资源管理模块
│   ├── security_manager.py     # 安全组管理模块
│   ├── instance_manager.py     # EC2 实例管理模块
│   ├── rocketmq_installer.py   # RocketMQ 安装模块
│   └── cluster_manager.py      # 集群配置管理模块
│
├── README.md                   # 完整文档
├── QUICKSTART.md               # 快速开始指南
├── PROJECT_STRUCTURE.md        # 本文件
└── RocketMQ-AWS-部署文档.md    # 详细部署文档（中文）
```

## 模块说明

### 1. deploy_rocketmq.py
**主部署脚本**

- 入口文件，协调所有模块
- 实现完整的部署流程
- 提供命令行接口

**主要类：**
- `RocketMQDeployer`: 部署器主类

**主要方法：**
- `deploy_infrastructure()`: 部署基础设施
- `install_rocketmq()`: 安装 RocketMQ
- `configure_cluster()`: 配置集群
- `verify_cluster()`: 验证集群
- `deploy()`: 执行完整部署

### 2. test_config.py
**配置验证脚本**

- 在部署前验证配置
- 检查 AWS 资源是否存在
- 验证权限和凭证

### 3. modules/config_loader.py
**配置加载模块**

**主要类：**
- `ConfigLoader`: 配置加载器

**功能：**
- 加载 YAML 配置文件
- 验证配置完整性
- 提供配置访问接口

### 4. modules/aws_manager.py
**AWS 资源管理模块**

**主要类：**
- `AWSManager`: AWS 资源管理器

**功能：**
- 管理 boto3 客户端
- 验证 VPC 和子网
- 获取 AMI
- 管理实例生命周期
- 创建资源标签

### 5. modules/security_manager.py
**安全组管理模块**

**主要类：**
- `SecurityManager`: 安全组管理器

**功能：**
- 创建 NameServer 安全组
- 创建 Broker 安全组
- 配置安全组规则
- 管理入站/出站规则

### 6. modules/instance_manager.py
**EC2 实例管理模块**

**主要类：**
- `InstanceManager`: 实例管理器

**功能：**
- 启动 NameServer 实例
- 启动 Broker 实例
- 配置实例参数
- 生成用户数据脚本
- 等待实例就绪

### 7. modules/rocketmq_installer.py
**RocketMQ 安装模块**

**主要类：**
- `RocketMQInstaller`: RocketMQ 安装器

**功能：**
- 通过 SSH 连接实例
- 下载和安装 RocketMQ
- 配置 JVM 参数
- 系统环境优化

### 8. modules/cluster_manager.py
**集群配置管理模块**

**主要类：**
- `ClusterManager`: 集群管理器

**功能：**
- 配置 NameServer
- 配置 Broker（Master/Slave）
- 生成配置文件
- 配置 ACL
- 创建 systemd 服务
- 启动服务
- 验证集群状态

## 数据流

```
1. 用户运行 deploy_rocketmq.py
   ↓
2. ConfigLoader 加载配置
   ↓
3. AWSManager 验证 AWS 资源
   ↓
4. SecurityManager 创建安全组
   ↓
5. InstanceManager 启动 EC2 实例
   ↓
6. 等待实例就绪
   ↓
7. RocketMQInstaller 安装 RocketMQ
   ↓
8. ClusterManager 配置集群
   ↓
9. ClusterManager 启动服务
   ↓
10. ClusterManager 验证集群
    ↓
11. 输出部署信息
```

## 配置文件结构

```yaml
aws:                    # AWS 配置
  region:              # 区域
  vpc_id:              # VPC ID
  subnets:             # 子网列表
  key_name:            # 密钥对名称
  ssh_key_path:        # SSH 私钥路径

rocketmq:              # RocketMQ 配置
  version:             # 版本
  download_url:        # 下载地址
  cluster_name:        # 集群名称
  nameserver:          # NameServer 配置
    count:             # 数量
    instance_type:     # 实例类型
    volume_size:       # 磁盘大小
    jvm_heap:          # JVM 堆内存
  broker:              # Broker 配置
    masters:           # Master 列表
    slaves:            # Slave 列表
    file_reserved_time: # 文件保留时间
    flush_disk_type:   # 刷盘方式
    enable_proxy:      # 启用 Proxy

security:              # 安全配置
  allowed_cidr:        # 允许访问的 CIDR
  enable_acl:          # 启用 ACL
  acl_accounts:        # ACL 账号列表

tags:                  # 资源标签
  Project:             # 项目名称
  Environment:         # 环境
  ManagedBy:           # 管理方式
```

## 扩展指南

### 添加新功能

1. **创建新模块**
   ```python
   # modules/new_feature.py
   class NewFeatureManager:
       def __init__(self, config, aws_manager):
           self.config = config
           self.aws_manager = aws_manager
       
       def do_something(self):
           pass
   ```

2. **在主脚本中集成**
   ```python
   from modules.new_feature import NewFeatureManager
   
   class RocketMQDeployer:
       def __init__(self, config_file):
           # ...
           self.new_feature = NewFeatureManager(self.config, self.aws_manager)
   ```

3. **添加配置项**
   ```yaml
   # config.yaml
   new_feature:
     option1: value1
     option2: value2
   ```

### 添加新的部署步骤

在 `deploy_rocketmq.py` 的 `deploy()` 方法中添加：

```python
def deploy(self):
    # 现有步骤...
    
    # 新步骤
    logger.info("执行新步骤...")
    self.new_feature.do_something()
```

### 自定义 Broker 配置

修改 `modules/cluster_manager.py` 中的 `_generate_broker_config()` 方法。

### 添加监控

创建 `modules/monitoring.py`：

```python
class MonitoringManager:
    def setup_cloudwatch(self, instances):
        # 配置 CloudWatch
        pass
    
    def setup_prometheus(self, instances):
        # 配置 Prometheus
        pass
```

## 依赖关系

```
deploy_rocketmq.py
├── modules/config_loader.py
├── modules/aws_manager.py
│   └── boto3
├── modules/security_manager.py
│   └── modules/aws_manager.py
├── modules/instance_manager.py
│   └── modules/aws_manager.py
│   └── modules/security_manager.py
├── modules/rocketmq_installer.py
│   └── paramiko
└── modules/cluster_manager.py
    └── modules/aws_manager.py
    └── paramiko
    └── jinja2
```

## 最佳实践

### 1. 错误处理
- 所有模块都应该有适当的异常处理
- 使用 logging 记录详细信息
- 在关键步骤添加重试机制

### 2. 配置管理
- 敏感信息不要提交到版本控制
- 使用 config.example.yaml 作为模板
- 验证配置的完整性和正确性

### 3. 代码组织
- 每个模块职责单一
- 使用类封装相关功能
- 保持接口简洁清晰

### 4. 测试
- 在测试环境先验证
- 使用 test_config.py 验证配置
- 逐步部署，及时验证

### 5. 日志
- 使用统一的日志格式
- 记录关键操作和错误
- 保存日志文件供排查

## 常见修改场景

### 场景 1: 更改实例类型
修改 `config.yaml`:
```yaml
rocketmq:
  nameserver:
    instance_type: m5.2xlarge  # 从 m5.large 改为 m5.2xlarge
```

### 场景 2: 添加更多 Broker
修改 `config.yaml`:
```yaml
rocketmq:
  broker:
    masters:
      - name: broker-c  # 新增
        instance_type: m5.xlarge
        subnet_index: 0
        volume_size: 500
        jvm_heap: 8g
```

### 场景 3: 启用 TLS
需要修改 `modules/cluster_manager.py` 中的配置模板，添加 TLS 相关配置。

### 场景 4: 集成 CloudWatch
创建 `modules/monitoring.py` 并在部署流程中调用。

## 维护建议

1. **定期更新依赖**
   ```bash
   pip3 install --upgrade -r requirements.txt
   ```

2. **备份配置**
   ```bash
   cp config.yaml config.yaml.backup
   ```

3. **查看日志**
   ```bash
   tail -f deployment.log
   ```

4. **版本控制**
   - 使用 Git 管理代码
   - 不要提交 config.yaml
   - 记录每次部署的配置变更

## 故障排查

### 查看模块日志
每个模块都使用 Python logging，可以通过日志文件查看详细信息。

### 调试模式
修改日志级别：
```python
logging.basicConfig(level=logging.DEBUG)
```

### 单独测试模块
```python
from modules.config_loader import ConfigLoader
config = ConfigLoader('config.yaml')
print(config.get_aws_config())
```

## 贡献指南

1. Fork 项目
2. 创建功能分支
3. 提交更改
4. 推送到分支
5. 创建 Pull Request

## 许可证

MIT License
