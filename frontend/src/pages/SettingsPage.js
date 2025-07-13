import React, { useState, useEffect } from 'react';
import {
  Card, Form, Input, Button, Space, message, Spin,
  Alert, Divider, Typography
} from 'antd';
import {
  SettingOutlined, SaveOutlined, ReloadOutlined,
  ApiOutlined
} from '@ant-design/icons';
import { chatAPI } from '../services/api';

const { Title, Text } = Typography;

const SettingsPage = () => {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [testing, setTesting] = useState(false);
  const [currentConfig, setCurrentConfig] = useState(null);

  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    try {
      setLoading(true);
      const config = await chatAPI.getConfig();
      setCurrentConfig(config);
      form.setFieldsValue(config);
    } catch (error) {
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async (values) => {
    try {
      setLoading(true);
      await chatAPI.updateConfig(values);
      message.success('配置更新成功');
      setCurrentConfig(values);
    } catch (error) {
      message.error(error.response?.data?.error || '更新配置失败');
    } finally {
      setLoading(false);
    }
  };

  const testConnection = async () => {
    try {
      setTesting(true);
      const result = await chatAPI.healthCheck();
      if (result.status === 'healthy') {
        message.success('连接测试成功');
      } else {
        message.error('连接测试失败');
      }
    } catch (error) {
      message.error('无法连接到Ollama服务');
    } finally {
      setTesting(false);
    }
  };

  if (loading && !currentConfig) {
    return (
      <div style={{ textAlign: 'center', padding: '100px' }}>
        <Spin size="large" tip="加载配置中..." />
      </div>
    );
  }

  return (
    <div className="settings-page">
      <Card>
        <Title level={2}>
          <SettingOutlined /> 系统设置
        </Title>
        <Text type="secondary">
          配置Ollama服务连接和默认参数
        </Text>
      </Card>

      <Card style={{ marginTop: 16 }}>
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSave}
          initialValues={currentConfig}
        >
          <Title level={4}>
            <ApiOutlined /> Ollama服务配置
          </Title>

          <Alert
            message="修改服务地址后，请先测试连接确保服务可用"
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
          />

          <Form.Item
            label="Ollama服务地址"
            name="ollama_base_url"
            rules={[
              { required: true, message: '请输入Ollama服务地址' },
              {
                pattern: /^https?:\/\//,
                message: '地址必须以http://或https://开头'
              }
            ]}
            extra="例如: http://localhost:11434 或 http://192.168.1.100:11434"
          >
            <Input
              prefix={<ApiOutlined />}
              placeholder="http://localhost:11434"
              size="large"
            />
          </Form.Item>

          <Form.Item
            label="默认模型"
            name="ollama_default_model"
            rules={[
              { required: true, message: '请输入默认模型名称' }
            ]}
            extra="例如: llama2, mistral, deepseek-R1:14b 等"
          >
            <Input
              placeholder="deepseek-R1:14b"
              size="large"
            />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button
                type="primary"
                htmlType="submit"
                icon={<SaveOutlined />}
                loading={loading}
                size="large"
              >
                保存配置
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={testConnection}
                loading={testing}
                size="large"
              >
                测试连接
              </Button>
            </Space>
          </Form.Item>
        </Form>

        <Divider />

        <div>
          <Title level={5}>当前配置</Title>
          {currentConfig && (
            <Alert
              message={
                <div>
                  <p><strong>服务地址:</strong> {currentConfig.ollama_base_url}</p>
                  <p><strong>默认模型:</strong> {currentConfig.ollama_default_model}</p>
                </div>
              }
              type="success"
            />
          )}
        </div>
      </Card>
    </div>
  );
};

export default SettingsPage;