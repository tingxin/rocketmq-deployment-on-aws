# IAM Role 配置指南

## 概述

如果你在 EC2 实例上运行部署脚本，**强烈推荐**使用 IAM Role 而不是 AK/SK。这样更安全，且无需管理密钥。

## 为什么使用 IAM Role？

✅ **更安全** - 无需在代码或配置中存储密钥  
✅ **自动轮换** - AWS 自动管理临时凭证  
✅ **更简单** - boto3 自动获取凭证，无需配置  
✅ **最佳实践** - AWS 官方推荐方式  

## 检查当前机器是否已绑定 Role

```bash
# 方法 1: 使用 AWS CLI
aws sts get-caller-identity

# 如果输出包含 "assumed-role"，说明已绑定 Role
# 示例输出:
# {
#     "UserId": "AIDACKCEVSQ6C2EXAMPLE:i-1234567890abcdef0",
#     "Account": "123456789012",
#     "Arn": "arn:aws:sts::123456789012:assumed-role/MyEC2Role/i-1234567890abcdef0"
# }

# 方法 2: 查询实例元数据
curl http://169.254.169.254/latest/meta-data/iam/security-credentials/

# 如果返回 Role 名称，说明已绑定
```

## 如果已绑定 Role

**无需任何配置！** 直接运行脚本即可：

```bash
# 验证配置
python3 test_config.py

# 开始部署
python3 deploy_rocketmq.py --action deploy
```

boto3 会自动使用 IAM Role 的临时凭证。

## 如果未绑定 Role - 创建和绑定步骤

### 步骤 1: 创建 IAM Role

```bash
# 1. 创建信任策略文件
cat > trust-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "ec2.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

# 2. 创建 IAM Role
aws iam create-role \
  --role-name RocketMQ-Deployment-Role \
  --assume-role-policy-document file://trust-policy.json \
  --description "Role for RocketMQ deployment script"
```

### 步骤 2: 附加权限策略

**方式 1: 使用 AWS 托管策略（快速但权限较大）**

```bash
# 附加 EC2 完全访问权限
aws iam attach-role-policy \
  --role-name RocketMQ-Deployment-Role \
  --policy-arn arn:aws:iam::aws:policy/AmazonEC2FullAccess

# 附加 VPC 只读权限
aws iam attach-role-policy \
  --role-name RocketMQ-Deployment-Role \
  --policy-arn arn:aws:iam::aws:policy/AmazonVPCReadOnlyAccess
```

**方式 2: 创建自定义策略（推荐，最小权限）**

```bash
# 1. 创建权限策略文件
cat > deployment-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeVpcs",
        "ec2:DescribeSubnets",
        "ec2:DescribeSecurityGroups",
        "ec2:DescribeKeyPairs",
        "ec2:DescribeImages",
        "ec2:DescribeInstances",
        "ec2:DescribeInstanceStatus",
        "ec2:DescribeVolumes",
        "ec2:DescribeSnapshots"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ec2:CreateSecurityGroup",
        "ec2:AuthorizeSecurityGroupIngress",
        "ec2:AuthorizeSecurityGroupEgress",
        "ec2:RevokeSecurityGroupIngress",
        "ec2:RevokeSecurityGroupEgress",
        "ec2:DeleteSecurityGroup"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ec2:RunInstances",
        "ec2:StartInstances",
        "ec2:StopInstances",
        "ec2:TerminateInstances",
        "ec2:RebootInstances"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ec2:CreateTags",
        "ec2:DeleteTags"
      ],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ec2:CreateVolume",
        "ec2:AttachVolume",
        "ec2:DetachVolume",
        "ec2:DeleteVolume"
      ],
      "Resource": "*"
    }
  ]
}
EOF

# 2. 创建策略
aws iam create-policy \
  --policy-name RocketMQ-Deployment-Policy \
  --policy-document file://deployment-policy.json \
  --description "Minimum permissions for RocketMQ deployment"

# 3. 附加策略到 Role（替换 ACCOUNT_ID）
aws iam attach-role-policy \
  --role-name RocketMQ-Deployment-Role \
  --policy-arn arn:aws:iam::ACCOUNT_ID:policy/RocketMQ-Deployment-Policy
```

### 步骤 3: 创建实例配置文件

```bash
# 1. 创建实例配置文件
aws iam create-instance-profile \
  --instance-profile-name RocketMQ-Deployment-Profile

# 2. 将 Role 添加到实例配置文件
aws iam add-role-to-instance-profile \
  --instance-profile-name RocketMQ-Deployment-Profile \
  --role-name RocketMQ-Deployment-Role
```

### 步骤 4: 绑定到 EC2 实例

**如果是新实例（启动时绑定）：**

```bash
aws ec2 run-instances \
  --image-id ami-xxxxxxxxx \
  --instance-type t3.medium \
  --key-name your-key \
  --iam-instance-profile Name=RocketMQ-Deployment-Profile \
  ...
```

**如果是现有实例（运行时绑定）：**

```bash
# 1. 关联实例配置文件
aws ec2 associate-iam-instance-profile \
  --instance-id i-1234567890abcdef0 \
  --iam-instance-profile Name=RocketMQ-Deployment-Profile

# 2. 验证绑定
aws ec2 describe-instances \
  --instance-ids i-1234567890abcdef0 \
  --query 'Reservations[0].Instances[0].IamInstanceProfile'
```

### 步骤 5: 验证配置

在 EC2 实例上运行：

```bash
# 1. 检查 Role 是否生效
aws sts get-caller-identity

# 应该看到类似输出:
# {
#     "UserId": "AIDACKCEVSQ6C2EXAMPLE:i-1234567890abcdef0",
#     "Account": "123456789012",
#     "Arn": "arn:aws:sts::123456789012:assumed-role/RocketMQ-Deployment-Role/i-1234567890abcdef0"
# }

# 2. 测试权限
aws ec2 describe-vpcs --max-results 1

# 3. 运行配置验证脚本
python3 test_config.py
```

## 使用 AWS 控制台配置（图形界面）

### 1. 创建 IAM Role

1. 打开 IAM 控制台: https://console.aws.amazon.com/iam/
2. 左侧菜单选择 "角色" (Roles)
3. 点击 "创建角色" (Create role)
4. 选择 "AWS 服务" (AWS service)
5. 选择 "EC2"
6. 点击 "下一步"
7. 搜索并选择策略:
   - `AmazonEC2FullAccess` (或自定义策略)
   - `AmazonVPCReadOnlyAccess`
8. 点击 "下一步"
9. 角色名称: `RocketMQ-Deployment-Role`
10. 点击 "创建角色"

### 2. 绑定到 EC2 实例

1. 打开 EC2 控制台: https://console.aws.amazon.com/ec2/
2. 选择你的实例
3. 点击 "操作" (Actions) → "安全" (Security) → "修改 IAM 角色" (Modify IAM role)
4. 选择 `RocketMQ-Deployment-Role`
5. 点击 "更新 IAM 角色" (Update IAM role)

### 3. 验证

在实例上运行:
```bash
aws sts get-caller-identity
```

## 常见问题

### Q1: 绑定 Role 后需要重启实例吗？
A: 不需要。绑定后立即生效，但可能需要等待几秒钟。

### Q2: 可以同时使用 Role 和 AK/SK 吗？
A: 可以，但 boto3 会优先使用 IAM Role。如果 Role 存在，AK/SK 会被忽略。

### Q3: 如何查看 Role 的权限？
```bash
# 查看 Role 附加的策略
aws iam list-attached-role-policies --role-name RocketMQ-Deployment-Role

# 查看策略详情
aws iam get-policy-version \
  --policy-arn arn:aws:iam::aws:policy/AmazonEC2FullAccess \
  --version-id v1
```

### Q4: 权限不足怎么办？
如果遇到权限错误，需要给 Role 添加相应权限：

```bash
# 查看错误日志中缺少的权限，例如 ec2:CreateSnapshot
# 然后更新策略或附加新策略
```

### Q5: 如何移除 Role？
```bash
# 从实例移除
aws ec2 disassociate-iam-instance-profile \
  --association-id iip-assoc-xxxxxxxxx

# 删除 Role（需要先移除所有关联）
aws iam remove-role-from-instance-profile \
  --instance-profile-name RocketMQ-Deployment-Profile \
  --role-name RocketMQ-Deployment-Role

aws iam delete-instance-profile \
  --instance-profile-name RocketMQ-Deployment-Profile

aws iam detach-role-policy \
  --role-name RocketMQ-Deployment-Role \
  --policy-arn arn:aws:iam::aws:policy/AmazonEC2FullAccess

aws iam delete-role --role-name RocketMQ-Deployment-Role
```

## 最佳实践

1. ✅ **使用最小权限原则** - 只授予必要的权限
2. ✅ **定期审查权限** - 确保权限仍然合适
3. ✅ **使用自定义策略** - 比托管策略更精确
4. ✅ **为不同环境使用不同 Role** - 开发、测试、生产分离
5. ✅ **启用 CloudTrail** - 记录所有 API 调用

## 总结

- ✅ **已绑定 Role**: 无需任何配置，直接运行脚本
- ⚠️ **未绑定 Role**: 按照本文档创建并绑定 Role
- ❌ **不推荐**: 使用 AK/SK（除非在本地开发环境）

使用 IAM Role 是 AWS 的最佳实践，既安全又方便！
