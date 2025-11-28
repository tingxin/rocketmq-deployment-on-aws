# RocketMQ 客户端测试工具

提供两种方式测试 RocketMQ 集群是否正常工作。

## 方式 1: 使用 Shell 脚本（推荐，最简单）

### 使用方法

在任一 RocketMQ 节点上运行：

```bash
# 基本用法
./test_mq_simple.sh '<nameserver-address>'

# 示例
./test_mq_simple.sh '172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876'

# 指定自定义 Topic
./test_mq_simple.sh '172.31.60.127:9876;172.31.71.77:9876' MyTestTopic
```

### 测试内容

脚本会自动执行以下测试：
1. ✓ 检查集群状态
2. ✓ 创建测试 Topic
3. ✓ 查看 Topic 信息
4. ✓ 发送 10 条测试消息
5. ✓ 接收测试消息
6. ✓ 查看消费进度

### 成功输出示例

```
============================================================
RocketMQ 集群测试
============================================================
NameServer: 172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876
Topic: TestTopic
============================================================

步骤 1: 检查集群状态
------------------------------------------------------------
Cluster Name: RocketMQ-Cluster
BrokerName: broker-a
BrokerName: broker-b
✓ 集群连接成功

步骤 2: 创建测试 Topic
------------------------------------------------------------
✓ Topic 创建/更新成功

步骤 3: 查看 Topic 信息
------------------------------------------------------------
...

步骤 4: 发送测试消息
------------------------------------------------------------
发送消息 1/10...
发送消息 2/10...
...
✓ 消息发送成功

步骤 5: 接收测试消息
------------------------------------------------------------
启动消费者接收消息 (10 秒超时)...
✓ 消费者测试完成

步骤 6: 查看消费进度
------------------------------------------------------------
...

============================================================
✓ 测试完成 - RocketMQ 集群工作正常！
============================================================
```

---

## 方式 2: 使用 Python 客户端

### 安装依赖

```bash
pip3 install rocketmq-client-python
```

### 使用方法

```bash
# 测试生产者和消费者
python3 test_mq_client.py --nameserver '172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876'

# 只测试生产者
python3 test_mq_client.py --nameserver '172.31.60.127:9876' --mode producer

# 只测试消费者
python3 test_mq_client.py --nameserver '172.31.60.127:9876' --mode consumer

# 指定自定义 Topic
python3 test_mq_client.py --nameserver '172.31.60.127:9876' --topic MyTestTopic
```

### 参数说明

- `--nameserver`: NameServer 地址（必需）
- `--topic`: Topic 名称（默认: TestTopic）
- `--mode`: 测试模式
  - `producer`: 只测试生产者
  - `consumer`: 只测试消费者
  - `both`: 测试生产者和消费者（默认）

### 成功输出示例

```
============================================================
RocketMQ 集群测试
============================================================
NameServer: 172.31.60.127:9876;172.31.71.77:9876
Topic: TestTopic
模式: both
============================================================

============================================================
测试生产者
============================================================
✓ 生产者已连接到: 172.31.60.127:9876;172.31.71.77:9876
✓ Topic: TestTopic
  [1/10] 发送成功 - MsgId: xxx, Offset: 0
  [2/10] 发送成功 - MsgId: xxx, Offset: 1
  ...
  [10/10] 发送成功 - MsgId: xxx, Offset: 9

------------------------------------------------------------
发送统计: 成功 10, 失败 0
============================================================

等待 3 秒后开始消费...

============================================================
测试消费者
============================================================
✓ 消费者已连接到: 172.31.60.127:9876;172.31.71.77:9876
✓ 订阅 Topic: TestTopic
✓ 等待消息 (超时 30 秒)...

  [1] 接收消息:
      MsgId: xxx
      Keys: key_1
      Tags: TestTag
      Body: Hello RocketMQ - Message 1 - 1732723456.789
  ...

------------------------------------------------------------
接收统计: 共接收 10 条消息
============================================================

============================================================
✓ 测试通过 - RocketMQ 集群工作正常！
============================================================
```

---

## 方式 3: 手动测试（在 RocketMQ 节点上）

### 设置环境变量

```bash
export NAMESRV_ADDR='172.31.60.127:9876;172.31.71.77:9876;172.31.85.143:9876'
cd /opt/rocketmq/rocketmq-5.3.2
```

### 1. 创建 Topic

```bash
sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic
```

### 2. 发送消息

```bash
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Producer
```

### 3. 接收消息（在另一个终端）

```bash
sh bin/tools.sh org.apache.rocketmq.example.quickstart.Consumer
```

### 4. 查看集群状态

```bash
# 查看集群列表
sh bin/mqadmin clusterList -n $NAMESRV_ADDR

# 查看 Topic 状态
sh bin/mqadmin topicStatus -n $NAMESRV_ADDR -t TestTopic

# 查看消费进度
sh bin/mqadmin consumerProgress -n $NAMESRV_ADDR
```

---

## 故障排查

### 问题 1: 连接失败

**错误信息**：
```
connect to <> failed
```

**解决方案**：
1. 检查 NameServer 地址是否正确
2. 检查网络连通性：`telnet 172.31.60.127 9876`
3. 检查 NameServer 服务是否运行：`sudo systemctl status rocketmq-namesrv`

### 问题 2: Topic 不存在

**错误信息**：
```
No route info of this topic
```

**解决方案**：
```bash
# 创建 Topic
sh bin/mqadmin updateTopic -n $NAMESRV_ADDR -c RocketMQ-Cluster -t TestTopic
```

### 问题 3: 消息发送失败

**排查步骤**：
```bash
# 1. 检查 Broker 状态
sh bin/mqadmin clusterList -n $NAMESRV_ADDR

# 2. 检查 Broker 是否注册
# 应该看到 broker-a, broker-b 等

# 3. 查看 Broker 日志
tail -100 ~/logs/rocketmqlogs/broker.log
```

### 问题 4: Python 客户端导入失败

**错误信息**：
```
ModuleNotFoundError: No module named 'rocketmq'
```

**解决方案**：
```bash
pip3 install rocketmq-client-python
```

---

## 性能测试

### 使用 RocketMQ 自带的性能测试工具

```bash
export NAMESRV_ADDR='172.31.60.127:9876;172.31.71.77:9876'
cd /opt/rocketmq/rocketmq-5.3.2

# 生产者性能测试（发送 10000 条消息）
sh bin/benchmark.sh -n $NAMESRV_ADDR -t TestTopic -w 10000

# 消费者性能测试
sh bin/benchmark.sh -n $NAMESRV_ADDR -t TestTopic -s
```

---

## 总结

**推荐使用方式**：
1. **快速验证**：使用 `test_mq_simple.sh`（最简单）
2. **详细测试**：使用 `test_mq_client.py`（需要安装 Python 客户端）
3. **手动测试**：直接使用 RocketMQ 命令行工具（最灵活）

**验证成功的标志**：
- ✓ 能够连接到集群
- ✓ 能够创建 Topic
- ✓ 能够发送消息
- ✓ 能够接收消息
- ✓ Broker 数量 > 0

如果所有测试都通过，说明 RocketMQ 集群部署成功且工作正常！
