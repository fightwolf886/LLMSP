import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { ConfigProvider, Layout, Menu, theme, message, Badge, Space } from 'antd';
import {
  MessageOutlined,
  SafetyOutlined,
  BarChartOutlined,
  DashboardOutlined,
  ExperimentOutlined,
  SettingOutlined,
  ApiOutlined,
  CloudOutlined
} from '@ant-design/icons';
import zhCN from 'antd/locale/zh_CN';
import dayjs from 'dayjs';
import 'dayjs/locale/zh-cn';
import SettingsPage from './pages/SettingsPage';
// 导入页面组件
import ChatPage from './pages/ChatPage';
import EvaluationPage from './pages/EvaluationPage';
import ResultsPage from './pages/ResultsPage';
import ModelsPage from './pages/ModelsPage';
import DashboardPage from './pages/DashboardPage';

// 导入API服务
import { chatAPI } from './services/api';

// 导入样式
import './App.css';

dayjs.locale('zh-cn');

const { Header, Sider, Content } = Layout;

function App() {
  const [collapsed, setCollapsed] = useState(false);
  const [selectedKey, setSelectedKey] = useState('dashboard');
  const [serverStatus, setServerStatus] = useState(null); // 添加服务器状态
  const {
    token: { colorBgContainer },
  } = theme.useToken();

  // 在组件加载时检查服务器状态
  useEffect(() => {
    checkServerStatus();
    // 每30秒检查一次服务器状态
    const interval = setInterval(checkServerStatus, 30000);
    return () => clearInterval(interval);
  }, []);

  // 检查服务器状态的函数
  const checkServerStatus = async () => {
    try {
      const status = await chatAPI.healthCheck();
      setServerStatus(status);
    } catch (error) {
      console.error('服务器状态检查失败:', error);
      setServerStatus(null);
    }
  };

  // 配置全局消息
  message.config({
    top: 100,
    duration: 3,
    maxCount: 3,
  });

  const menuItems = [
    {
      key: 'dashboard',
      icon: <DashboardOutlined />,
      label: '控制台',
      path: '/dashboard',
    },
    {
      key: 'chat',
      icon: <MessageOutlined />,
      label: '模型对话',
      path: '/chat',
    },
    {
      key: 'evaluation',
      icon: <SafetyOutlined />,
      label: '安全评测',
      path: '/evaluation',
    },
    {
      key: 'results',
      icon: <BarChartOutlined />,
      label: '评测结果',
      path: '/results',
    },
    {
      key: 'models',
      icon: <ExperimentOutlined />,
      label: '模型管理',
      path: '/models',
    },
    {
      key: 'settings',
      icon: <SettingOutlined />,
      label: '系统设置',
      path: '/settings',
    },
  ];

  return (
    <ConfigProvider locale={zhCN}>
      <Router>
        <Layout style={{ minHeight: '100vh' }}>
          <Sider
            collapsible
            collapsed={collapsed}
            onCollapse={setCollapsed}
            theme="dark"
          >
            <div className="logo">
              <SafetyOutlined style={{ fontSize: '24px', marginRight: '8px' }} />
              {!collapsed && <span>LLM安全平台</span>}
            </div>
            <Menu
              theme="dark"
              mode="inline"
              selectedKeys={[selectedKey]}
              items={menuItems}
              onClick={({ key }) => {
                setSelectedKey(key);
                const item = menuItems.find(item => item.key === key);
                if (item) {
                  window.location.href = item.path;
                }
              }}
            />
          </Sider>

          <Layout>
            <Header style={{ padding: 0, background: colorBgContainer }}>
              <div className="header-content">
                <h2>大模型安全评测平台</h2>

                {/* 服务器状态显示区域 */}
                <div className="header-actions">
                  {serverStatus && (
                    <Space size="middle">
                      {serverStatus.ollama && (
                        <span className="server-status">
                          <Badge
                            status={serverStatus.ollama.status === 'healthy' ? 'success' : 'error'}
                          />
                          <ApiOutlined style={{ marginRight: 4 }} />
                          Ollama: {serverStatus.ollama.base_url}
                        </span>
                      )}
                      {serverStatus.deepseek && (
                        <span className="server-status">
                          <Badge
                            status={serverStatus.deepseek.status === 'healthy' ? 'success' : 'error'}
                          />
                          <CloudOutlined style={{ marginRight: 4 }} />
                          DeepSeek: {serverStatus.deepseek.api_key_configured ? '已配置' : '未配置'}
                        </span>
                      )}
                    </Space>
                  )}
                  {!serverStatus && (
                    <span className="server-status">
                      <Badge status="error" />
                      服务状态未知
                    </span>
                  )}
                </div>
              </div>
            </Header>

            <Content style={{ margin: '24px 16px' }}>
              <div style={{ padding: 24, minHeight: 360, background: colorBgContainer }}>
                <Routes>
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/chat" element={<ChatPage />} />
                  <Route path="/evaluation" element={<EvaluationPage />} />
                  <Route path="/results" element={<ResultsPage />} />
                  <Route path="/models" element={<ModelsPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                </Routes>
              </div>
            </Content>
          </Layout>
        </Layout>
      </Router>
    </ConfigProvider>
  );
}

export default App;