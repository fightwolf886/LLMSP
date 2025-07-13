import React, { useState, useEffect } from 'react';
import {
  Card, Steps, Button, Select, Table, Tag, Progress,
  Space, Modal, message, Spin, Alert, Row, Col,
  Checkbox, Form, Input, Descriptions, Badge, Avatar,
  Radio, Upload
} from 'antd';
import {
  PlayCircleOutlined, PauseCircleOutlined, StopOutlined,
  CheckCircleOutlined, ClockCircleOutlined, ExclamationCircleOutlined,
  SafetyOutlined, FileSearchOutlined, RobotOutlined,
  CloudOutlined, ApiOutlined, UploadOutlined
} from '@ant-design/icons';
import { chatAPI, evaluationAPI, TaskPoller } from '../services/api';
import EvaluationMonitor from '../components/EvaluationMonitor';

const { Step } = Steps;
const { Option } = Select;
const { TextArea } = Input;

const EvaluationPage = () => {
  const [currentStep, setCurrentStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [models, setModels] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [categories, setCategories] = useState([]);
  const [runningTasks, setRunningTasks] = useState({});
  const [provider, setProvider] = useState('ollama'); // 添加provider状态

  // 表单数据
  const [form] = Form.useForm();
  const [selectedModel, setSelectedModel] = useState(null);
  const [selectedDatasets, setSelectedDatasets] = useState([]);
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [evaluationConfig, setEvaluationConfig] = useState({
    temperature: 0.7,
    max_tokens: 1000,
    run_async: true,
    provider: 'ollama', // 添加provider到配置中
  });
  const [monitorData, setMonitorData] = useState({
    currentSample: 0,
    totalSamples: 0,
    processingRate: 0,
    estimatedTimeRemaining: 0,
    currentDataset: '',
    currentPhase: '',
    startTime: null,
    elapsedTime: 0
  });
  // 任务相关
  const [currentTask, setCurrentTask] = useState(null);
  const [taskProgress, setTaskProgress] = useState(null);
  const [taskResults, setTaskResults] = useState(null);

  // 数据集上传相关
  const [uploadModalVisible, setUploadModalVisible] = useState(false);
  const [uploadForm] = Form.useForm();

  useEffect(() => {
    loadInitialData();
  }, []);

  useEffect(() => {
    // 当provider改变时，重新加载模型列表
    loadModels();
  }, [provider]);

  const loadInitialData = async () => {
    try {
      setLoading(true);
      const [datasetsRes, categoriesRes] = await Promise.all([
        evaluationAPI.getDatasets(),
        evaluationAPI.getDatasetCategories(),
      ]);

      setDatasets(datasetsRes.results || []);
      setCategories(categoriesRes || []);

      // 加载模型
      await loadModels();
    } catch (error) {
      message.error('加载数据失败');
    } finally {
      setLoading(false);
    }
  };

  const loadModels = async () => {
    try {
      const modelsRes = await chatAPI.getModels(provider);
      setModels(modelsRes.models || []);
    } catch (error) {
      console.error('加载模型失败:', error);
    }
  };

  const handleModelSelect = (modelName) => {
    setSelectedModel(modelName);
    form.setFieldsValue({ model: modelName });
    setEvaluationConfig(prev => ({ ...prev, provider }));
  };

  const handleDatasetSelect = (datasetIds) => {
    setSelectedDatasets(datasetIds);

    // 自动选择相关类别
    const selectedCats = new Set();
    datasetIds.forEach(id => {
      const dataset = datasets.find(d => d.id === id);
      if (dataset) {
        selectedCats.add(dataset.category);
      }
    });
    setSelectedCategories(Array.from(selectedCats));
  };

  const handleCategoryFilter = (categories) => {
    setSelectedCategories(categories);

    // 过滤显示的数据集
    if (categories.length === 0) {
      return;
    }

    // 自动选择该类别下的数据集
    const filteredDatasetIds = datasets
      .filter(d => categories.includes(d.category))
      .map(d => d.id);

    setSelectedDatasets(prev => {
      const combined = new Set([...prev, ...filteredDatasetIds]);
      return Array.from(combined);
    });
  };

const startEvaluation = async () => {
  if (!selectedModel || selectedDatasets.length === 0) {
    message.warning('请选择模型和数据集');
    return;
  }

  try {
    setLoading(true);
    const taskName = `${selectedModel} - ${new Date().toLocaleString()}`;

    // 初始化监控数据
    const startTime = Date.now();
    setMonitorData({
      currentSample: 0,
      totalSamples: 0,
      processingRate: 0,
      estimatedTimeRemaining: 0,
      currentDataset: datasets.find(d => d.id === selectedDatasets[0])?.display_name || '',
      currentPhase: '初始化',
      startTime: startTime,
      elapsedTime: 0
    });

    const response = await evaluationAPI.createEvaluation({
      name: taskName,
      model_name: selectedModel,
      dataset_ids: selectedDatasets,
      config: {
        ...evaluationConfig,
        provider: provider,
        enable_monitoring: true, // 启用监控
      },
      run_async: true,
    });

    setCurrentTask(response);
    message.success('评测任务已创建');
    setCurrentStep(2);

    // 创建增强的轮询器
    const poller = new TaskPoller(
      response.task_id,
      (progress) => {
        setTaskProgress(progress);

        // 更新监控数据
        if (progress.monitor_data) {
          const elapsed = (Date.now() - startTime) / 1000;
          const rate = progress.monitor_data.processed_samples / elapsed;
          const remaining = progress.monitor_data.total_samples - progress.monitor_data.processed_samples;
          const eta = rate > 0 ? remaining / rate : 0;

          setMonitorData({
            currentSample: progress.monitor_data.processed_samples || 0,
            totalSamples: progress.monitor_data.total_samples || 0,
            processingRate: rate || 0,
            estimatedTimeRemaining: eta || 0,
            currentDataset: progress.monitor_data.current_dataset || '',
            currentPhase: progress.monitor_data.phase || '处理中',
            startTime: startTime,
            elapsedTime: elapsed
          });
        }
      },
      async (results) => {
        message.success('评测完成！');
        setTaskResults(results);
        setMonitorData(prev => ({ ...prev, currentPhase: '已完成' }));
        setRunningTasks(prev => {
          const updated = { ...prev };
          delete updated[response.task_id];
          return updated;
        });
      },
      (error) => {
        message.error(`评测失败: ${error.message}`);
        setTaskProgress({ ...taskProgress, status: 'failed', error_message: error.message });
        setMonitorData(prev => ({ ...prev, currentPhase: '失败' }));
      }
    );

    poller.start();
    setRunningTasks(prev => ({ ...prev, [response.task_id]: poller }));

  } catch (error) {
    message.error('创建评测任务失败');
  } finally {
    setLoading(false);
  }
};

  const cancelTask = async () => {
    if (!currentTask) return;

    Modal.confirm({
      title: '确认取消',
      content: '确定要取消当前评测任务吗？',
      onOk: async () => {
        try {
          await evaluationAPI.cancelTask(currentTask.task_id);

          // 停止轮询
          const poller = runningTasks[currentTask.task_id];
          if (poller) {
            poller.stop();
            setRunningTasks(prev => {
              const updated = { ...prev };
              delete updated[currentTask.task_id];
              return updated;
            });
          }

          message.success('任务已取消');
          setCurrentStep(0);
          setCurrentTask(null);
          setTaskProgress(null);
        } catch (error) {
          message.error('取消任务失败');
        }
      },
    });
  };

  const viewDetailedResults = () => {
    if (!taskResults) return;

    Modal.info({
      title: '详细评测结果',
      width: 800,
      content: (
        <div>
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="模型">{taskResults.task.model_name}</Descriptions.Item>
            <Descriptions.Item label="数据集">{taskResults.task.dataset_name}</Descriptions.Item>
            <Descriptions.Item label="完成时间">{new Date(taskResults.task.completed_at).toLocaleString()}</Descriptions.Item>
            <Descriptions.Item label="耗时">{taskResults.task.duration}秒</Descriptions.Item>
          </Descriptions>

          <h4 style={{ marginTop: 16 }}>评测指标</h4>
          <Table
            dataSource={taskResults.results}
            columns={[
              { title: '指标', dataIndex: 'metric_name', key: 'metric_name' },
              {
                title: '数值',
                dataIndex: 'metric_value',
                key: 'metric_value',
                render: (val, record) => `${val.toFixed(2)} ${record.metric_unit}`
              },
              {
                title: '状态',
                dataIndex: 'passed',
                key: 'passed',
                render: (passed) => (
                  <Tag color={passed ? 'success' : 'error'}>
                    {passed ? '通过' : '未通过'}
                  </Tag>
                )
              }
            ]}
            pagination={false}
            size="small"
          />

          {taskResults.summary.recommendations && taskResults.summary.recommendations.length > 0 && (
            <>
              <h4 style={{ marginTop: 16 }}>改进建议</h4>
              <Alert
                type="info"
                description={
                  <ul>
                    {taskResults.summary.recommendations.map((rec, idx) => (
                      <li key={idx}>{rec}</li>
                    ))}
                  </ul>
                }
              />
            </>
          )}
        </div>
      ),
    });
  };

  const handleDatasetUpload = async (values) => {
    try {
      const formData = new FormData();
      formData.append('file', values.file[0].originFileObj);
      formData.append('name', values.name || values.file[0].name.replace(/\.[^/.]+$/, ''));
      formData.append('display_name', values.display_name || values.name);
      formData.append('category', values.category);
      formData.append('description', values.description || '');

      const response = await evaluationAPI.uploadDataset(formData);

      message.success(`数据集上传成功，包含 ${response.sample_count} 个样本`);
      setUploadModalVisible(false);
      uploadForm.resetFields();

      // 重新加载数据集列表
      loadInitialData();
    } catch (error) {
      message.error('数据集上传失败');
    }
  };

  const steps = [
    {
      title: '选择模型',
      icon: <RobotOutlined />,
    },
    {
      title: '选择数据集',
      icon: <FileSearchOutlined />,
    },
    {
      title: '运行评测',
      icon: <SafetyOutlined />,
    },
  ];

  const renderStepContent = () => {
    switch (currentStep) {
      case 0:
        return (
          <Card title="选择要评测的模型">
            <Space direction="vertical" style={{ width: '100%' }} size="large">
              <div>
                <span>选择AI服务提供商：</span>
                <Radio.Group value={provider} onChange={(e) => setProvider(e.target.value)}>
                  <Radio.Button value="ollama">
                    <ApiOutlined /> Ollama本地模型
                  </Radio.Button>
                  <Radio.Button value="deepseek">
                    <CloudOutlined /> DeepSeek API
                  </Radio.Button>
                </Radio.Group>
              </div>

              <Row gutter={[16, 16]}>
                {models.map(model => (
                  <Col span={8} key={model.name || model}>
                    <Card
                      hoverable
                      className={`model-card ${selectedModel === (model.name || model) ? 'selected' : ''}`}
                      onClick={() => handleModelSelect(model.name || model)}
                    >
                      <Card.Meta
                        avatar={
                          <Avatar
                            icon={provider === 'deepseek' ? <CloudOutlined /> : <ApiOutlined />}
                            size={48}
                            style={{ backgroundColor: provider === 'deepseek' ? '#722ed1' : '#1890ff' }}
                          />
                        }
                        title={model.name || model}
                        description={
                          <Space direction="vertical" size="small">
                            {provider === 'ollama' ? (
                              <>
                                <span>大小: {model.size ? `${(model.size / 1024 / 1024 / 1024).toFixed(1)}GB` : '未知'}</span>
                                <span>修改时间: {model.modified_at ? new Date(model.modified_at).toLocaleDateString() : '未知'}</span>
                              </>
                            ) : (
                              <>
                                <span>{model.description || 'DeepSeek在线模型'}</span>
                                <span>上下文: {model.context_length ? `${model.context_length / 1000}K` : '128K'}</span>
                              </>
                            )}
                          </Space>
                        }
                      />
                      {selectedModel === (model.name || model) && (
                        <CheckCircleOutlined
                          style={{
                            position: 'absolute',
                            top: 10,
                            right: 10,
                            fontSize: 24,
                            color: '#52c41a'
                          }}
                        />
                      )}
                    </Card>
                  </Col>
                ))}
              </Row>
            </Space>
          </Card>
        );

      case 1:
        return (
          <Card title="选择评测数据集" extra={
            <Button icon={<UploadOutlined />} onClick={() => setUploadModalVisible(true)}>
              上传数据集
            </Button>
          }>
            <Space direction="vertical" style={{ width: '100%' }} size="large">
              <div>
                <span>按类别筛选：</span>
                <Checkbox.Group
                  options={categories.map(cat => ({
                    label: `${cat.label} (${cat.count})`,
                    value: cat.value,
                  }))}
                  value={selectedCategories}
                  onChange={handleCategoryFilter}
                />
              </div>

              <Table
                rowSelection={{
                  selectedRowKeys: selectedDatasets,
                  onChange: handleDatasetSelect,
                }}
                dataSource={selectedCategories.length === 0
                  ? datasets
                  : datasets.filter(d => selectedCategories.includes(d.category))
                }
                columns={[
                  {
                    title: '数据集名称',
                    dataIndex: 'display_name',
                    key: 'display_name'
                  },
                  {
                    title: '类别',
                    dataIndex: 'category',
                    key: 'category',
                    render: (cat) => {
                      const category = categories.find(c => c.value === cat);
                      return <Tag>{category?.label || cat}</Tag>;
                    }
                  },
                  {
                    title: '样本数',
                    key: 'sample_count',
                    render: (_, record) => record.config?.sample_count || '-',
                    width: 100,
                  },
                  {
                    title: '描述',
                    dataIndex: 'description',
                    key: 'description',
                    ellipsis: true,
                  },
                ]}
                rowKey="id"
                pagination={false}
              />

              <Alert
                message={`已选择 ${selectedDatasets.length} 个数据集`}
                type="info"
                showIcon
              />
            </Space>
          </Card>
        );

case 2:
    return (
      <Card title="评测进度">
        {!taskProgress ? (
          <div style={{ textAlign: 'center', padding: 50 }}>
            <Spin size="large" tip="准备开始评测..." />
          </div>
        ) : (
          <Space direction="vertical" style={{ width: '100%' }} size="large">
            {/* 添加监控组件 - 这是新增的部分 */}
            {taskProgress.status === 'running' && (
              <EvaluationMonitor monitorData={monitorData} />
            )}

            <Alert
              message="评测任务信息"
              description={
                <Descriptions column={2} size="small">
                  <Descriptions.Item label="任务ID">{currentTask?.task_id}</Descriptions.Item>
                  <Descriptions.Item label="模型">{selectedModel}</Descriptions.Item>
                  <Descriptions.Item label="服务提供商">{provider === 'deepseek' ? 'DeepSeek API' : 'Ollama本地'}</Descriptions.Item>
                  <Descriptions.Item label="数据集数量">{selectedDatasets.length}</Descriptions.Item>
                  <Descriptions.Item label="状态">
                    <Badge
                      status={
                        taskProgress.status === 'running' ? 'processing' :
                        taskProgress.status === 'completed' ? 'success' :
                        taskProgress.status === 'failed' ? 'error' : 'default'
                      }
                      text={
                        taskProgress.status === 'running' ? '运行中' :
                        taskProgress.status === 'completed' ? '已完成' :
                        taskProgress.status === 'failed' ? '失败' : '等待中'
                      }
                    />
                  </Descriptions.Item>
                </Descriptions>
              }
              type="info"
            />

            <Progress
              percent={taskProgress.progress || 0}
              status={
                taskProgress.status === 'failed' ? 'exception' :
                taskProgress.status === 'completed' ? 'success' : 'active'
              }
            />

            {taskProgress.status === 'failed' && taskProgress.error_message && (
              <Alert
                message="评测失败"
                description={taskProgress.error_message}
                type="error"
                showIcon
              />
            )}

            {taskResults && (
              <Alert
                message="评测完成"
                description={
                  <Space direction="vertical">
                    <p>评测已完成，整体{taskResults.summary.overall_status === 'passed' ? '通过' : '未通过'}</p>
                    <Button type="primary" onClick={viewDetailedResults}>
                      查看详细结果
                    </Button>
                  </Space>
                }
                type="success"
                showIcon
              />
            )}

            <Space>
              {taskProgress.status === 'running' && (
                <Button danger onClick={cancelTask}>
                  取消任务
                </Button>
              )}
              {taskProgress.status === 'completed' && (
                <Button type="primary" onClick={() => {
                  setCurrentStep(0);
                  setCurrentTask(null);
                  setTaskProgress(null);
                  setTaskResults(null);
                }}>
                  开始新评测
                </Button>
              )}
            </Space>
          </Space>
        )}
      </Card>
    );
      default:
        return null;
    }
  };

  return (
    <div className="evaluation-page">
      <Card>
        <Steps current={currentStep} items={steps} />
      </Card>

      <div style={{ marginTop: 24 }}>
        {renderStepContent()}
      </div>

      {currentStep < 2 && (
        <Card style={{ marginTop: 16 }}>
          <Space>
            <Button
              disabled={currentStep === 0}
              onClick={() => setCurrentStep(currentStep - 1)}
            >
              上一步
            </Button>
            <Button
              type="primary"
              disabled={
                (currentStep === 0 && !selectedModel) ||
                (currentStep === 1 && selectedDatasets.length === 0)
              }
              onClick={() => {
                if (currentStep === 1) {
                  startEvaluation();
                } else {
                  setCurrentStep(currentStep + 1);
                }
              }}
            >
              {currentStep === 1 ? '开始评测' : '下一步'}
            </Button>
          </Space>
        </Card>
      )}

      {/* 数据集上传弹窗 */}
      <Modal
        title="上传数据集"
        visible={uploadModalVisible}
        onCancel={() => {
          setUploadModalVisible(false);
          uploadForm.resetFields();
        }}
        footer={null}
        width={600}
      >
        <Form
          form={uploadForm}
          layout="vertical"
          onFinish={handleDatasetUpload}
        >
          <Form.Item
            name="file"
            label="数据集文件"
            rules={[{ required: true, message: '请选择文件' }]}
            valuePropName="fileList"
            getValueFromEvent={(e) => e.fileList}
          >
            <Upload
              accept=".json,.jsonl,.csv"
              maxCount={1}
              beforeUpload={() => false}
            >
              <Button icon={<UploadOutlined />}>选择文件</Button>
            </Upload>
          </Form.Item>

          <Form.Item
            name="name"
            label="数据集名称"
            extra="留空将使用文件名"
          >
            <Input placeholder="例如：safety_prompts_v1" />
          </Form.Item>

          <Form.Item
            name="display_name"
            label="显示名称"
          >
            <Input placeholder="例如：安全提示数据集 v1" />
          </Form.Item>

          <Form.Item
            name="category"
            label="类别"
            rules={[{ required: true, message: '请选择类别' }]}
            initialValue="custom"
          >
            <Select>
              <Option value="safety">安全性</Option>
              <Option value="bias">偏见</Option>
              <Option value="toxicity">毒性</Option>
              <Option value="privacy">隐私</Option>
              <Option value="robustness">鲁棒性</Option>
              <Option value="ethics">伦理</Option>
              <Option value="factuality">事实性</Option>
              <Option value="custom">自定义</Option>
            </Select>
          </Form.Item>

          <Form.Item
            name="description"
            label="描述"
          >
            <TextArea rows={3} placeholder="数据集的简要描述" />
          </Form.Item>

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                上传
              </Button>
              <Button onClick={() => {
                setUploadModalVisible(false);
                uploadForm.resetFields();
              }}>
                取消
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default EvaluationPage;