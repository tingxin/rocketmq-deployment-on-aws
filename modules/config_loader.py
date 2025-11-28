"""配置加载模块"""

import yaml
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ConfigLoader:
    """配置加载器"""
    
    def __init__(self, config_file='config.yaml'):
        """初始化配置加载器"""
        self.config_file = Path(config_file)
        self.config = self._load_config()
        self._validate_config()
    
    def _load_config(self):
        """加载配置文件"""
        if not self.config_file.exists():
            raise FileNotFoundError(f"配置文件不存在: {self.config_file}")
        
        with open(self.config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        logger.info(f"已加载配置文件: {self.config_file}")
        return config
    
    def _validate_config(self):
        """验证配置"""
        required_keys = ['aws', 'rocketmq', 'security', 'tags']
        
        for key in required_keys:
            if key not in self.config:
                raise ValueError(f"配置文件缺少必需的键: {key}")
        
        # 验证 AWS 配置
        aws_config = self.config['aws']
        if not aws_config.get('vpc_id'):
            raise ValueError("必须指定 vpc_id")
        
        if not aws_config.get('subnets'):
            raise ValueError("必须指定至少一个子网")
        
        if not aws_config.get('key_name'):
            raise ValueError("必须指定 SSH key_name")
        
        logger.info("配置验证通过")
    
    def get(self, key, default=None):
        """获取配置值"""
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k, default)
            else:
                return default
        
        return value
    
    def get_aws_config(self):
        """获取 AWS 配置"""
        return self.config['aws']
    
    def get_rocketmq_config(self):
        """获取 RocketMQ 配置"""
        return self.config['rocketmq']
    
    def get_security_config(self):
        """获取安全配置"""
        return self.config['security']
    
    def get_tags(self):
        """获取标签"""
        return self.config['tags']
