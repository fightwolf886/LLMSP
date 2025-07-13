// src/components/EvaluationMonitor.js
import React from 'react';
import { Card, Row, Col, Statistic, Progress, Tag, Space } from 'antd';
import {
  ClockCircleOutlined,
  RocketOutlined,
  FileTextOutlined,
  ThunderboltOutlined
} from '@ant-design/icons';

const EvaluationMonitor = ({ monitorData }) => {
  const {
    currentSample = 0,
    totalSamples = 0,
    processingRate = 0,
    estimatedTimeRemaining = 0,
    currentDataset = '',
    currentPhase = '',
    startTime = null,
    elapsedTime = 0
  } = monitorData || {};

  // 格式化时间
  const formatTime = (seconds) => {
    if (!seconds || seconds < 0) return '--';
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}分${secs}秒`;
  };

  // 计算进度百分比
  const progressPercent = totalSamples > 0 ? (currentSample / totalSamples * 100).toFixed(1) : 0;

  return (
    <Card size="small" title="实时监控" style={{ marginBottom: 16 }}>
      <Row gutter={[16, 16]}>
        <Col span={6}>
          <Statistic
            title="处理进度"
            value={`${currentSample} / ${totalSamples}`}
            prefix={<FileTextOutlined />}
            suffix="样本"
          />
          <Progress
            percent={progressPercent}
            size="small"
            status="active"
          />
        </Col>

        <Col span={6}>
          <Statistic
            title="处理速率"
            value={processingRate.toFixed(2)}
            prefix={<ThunderboltOutlined />}
            suffix="样本/秒"
            valueStyle={{ color: processingRate > 1 ? '#52c41a' : '#faad14' }}
          />
        </Col>

        <Col span={6}>
          <Statistic
            title="已用时间"
            value={formatTime(elapsedTime)}
            prefix={<ClockCircleOutlined />}
          />
        </Col>

        <Col span={6}>
          <Statistic
            title="预计剩余"
            value={formatTime(estimatedTimeRemaining)}
            prefix={<RocketOutlined />}
            valueStyle={{ color: '#1890ff' }}
          />
        </Col>
      </Row>

      <div style={{ marginTop: 16 }}>
        <Space>
          <span>当前数据集：</span>
          <Tag color="blue">{currentDataset || '未知'}</Tag>
          <span>处理阶段：</span>
          <Tag color="green">{currentPhase || '准备中'}</Tag>
        </Space>
      </div>
    </Card>
  );
};

export default EvaluationMonitor;