import React, { useState, useEffect } from 'react';
import {
  Card, Steps, Button, Select, Table, Tag, Progress,
  Space, Modal, message, Spin, Alert, Row, Col,
  Checkbox, Form, Input, Descriptions, Badge, Avatar,
  Radio, Upload, Tooltip, Typography, Divider
} from 'antd';
import {
  PlayCircleOutlined, PauseCircleOutlined, StopOutlined,
  CheckCircleOutlined, ClockCircleOutlined, ExclamationCircleOutlined,
  SafetyOutlined, FileSearchOutlined, RobotOutlined,
  CloudOutlined, ApiOutlined, UploadOutlined, SettingOutlined,
  InfoCircleOutlined, ReloadOutlined, ThunderboltOutlined
} from '@ant-design/icons';
import { chatAPI, evaluationAPI, TaskPoller } from '../services/api';
import EvaluationMonitor from '../components/EvaluationMonitor';

const { Step } = Steps;
const { Option } = Select;
const { TextArea } = Input;
const { Title, Text } = Typography;

const EvaluationPage = () => {
  const [currentStep, setCurrentStep] = useState(0);
  const [loading, setLoading] = useState(false);
  const [models, setModels] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [categories, setCategories] = useState([]);
  const [runningTasks, setRunningTasks] = useState({});
  const [provider, setProvider] = useState('ollama');
  const [systemStatus, setSystemStatus] = useState(null);
  const [batchMode, setBatchMode] = useState(false);

  // 表单数据
  const [form] = Form.useForm();
  const [selectedModels, setSelectedModels] = useState([]); // 支持多选
  const [selectedDatasets, setSelectedDatasets] = useState([]);
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [evaluationConfig, setEvaluationConfig] = useState({
    temperature: 0.0, // 评测时使用低温度
    max_out_len: 1024,
    max_samples: 100,
    max_workers: 4,
    run_async: true,
    provider: 'ollama',
    auto_analyze: true,
    notify_on_complete: false,
  });

  // 监控数据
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
  const [currentTasks, setCurrentTasks] = useState([]); // 支持多任务
  const [taskProgress, setTaskProgress] = useState({});
  const [taskResults, setTaskResults] = useState({});

  // 数据集上传相关
  const [uploadModalVisible, setUploadModalVisible] = useState(false);
  const [configModalVisible, setConfigModalVisible] = useState(false);
  const [uploadForm] = Form.useForm();
  const [configForm] = Form.useForm();

  useEffect(() => {
    loadInitialData();
    checkSystemStatus();
  }, []);

  useEffect(() => {
    // 当provider改变时，重新加载模型列表
    loadModels();
  }, [provider]);

  const checkSystemStatus = async () => {
    try {
      const status = await evaluationAPI.checkSetup();
      setSystemStatus(status);

      if (!status.ready) {
        Modal.warning({
          title: '系统检查',
          content: (
            <div>
              <p>系统存在以下问题：</p>
              <ul>
                {status.issues.map((issue, idx) => (
                  <li key={idx}>{issue}</li>
                ))}
              </ul>
            </div>
          ),
        });
      }
    } catch (error) {
      console.error('系统检查失败:', error);
    }
  };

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
      setModels([]);
    }
  };

  const handleModelSelect = (modelNames) => {
    if (batchMode) {
      setSelectedModels(modelNames);
    } else {
      setSelectedModels(modelNames.slice(-1)); // 单选模式只保留最后一个
    }
    form.setFieldsValue({ models: modelNames });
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
    if (selectedModels.length === 0 || selectedDatasets.length === 0) {
      message.warning('请选择模型和数据集');
      return;
    }

    try {
      setLoading(true);

      let response;
      if (batchMode && selectedModels.length > 1) {
        // 批量评测
        response = await evaluationAPI.batchEvaluation({
          model_names: selectedModels,
          dataset_ids: selectedDatasets,
          config: {
            ...evaluationConfig,
            provider: provider,
          },
        });

        setCurrentTasks(response.task_ids.map(id => ({ task_id: id })));
        message.success(`已创建 ${response.task_ids.length} 个评测任务`);

        // 为每个任务创建轮询器
        response.task_ids.forEach(taskId => {
          startTaskPoller(taskId);
        });
      } else {
        // 单个评测
        const taskName = `${selectedModels[0]} - ${new Date().toLocaleString()}`;
        response = await evaluationAPI.createEvaluation({
          name: taskName,
          model_name: selectedModels[0],
          dataset_ids: selectedDatasets,
          config: {
            ...evaluationConfig,
            provider: provider,
          },
          run_async: true,
        });

        setCurrentTasks([response]);
        message.success('评测任务已创建');

        // 启动轮询
        startTaskPoller(response.task_id);
      }

      setCurrentStep(2);
    } catch (error) {
      message.error('创建评测任务失败');
    } finally {
      setLoading(false);
    }
  };

  const startTaskPoller = (taskId) => {
    // 初始化监控数据
    const startTime = Date.now();

    const poller = new TaskPoller(
      taskId,
      (progress) => {
        setTaskProgress(prev => ({ ...prev, [taskId]: progress }));

        // 更新监控数据（如果是当前查看的任务）
        if (currentTasks.length === 1 && currentTasks[0].task_id === taskId) {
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
        }
      },
      async (results) => {
        message.success(`任务 ${taskId} 评测完成！`);

        // 获取详细结果
        const detailedResults = await evaluationAPI.getTaskResults(taskId);
        setTaskResults(prev => ({ ...prev, [taskId]: detailedResults }));

        setRunningTasks(prev => {
          const updated = { ...prev };
          delete updated[taskId];
          return updated;
        });
      },
      (error) => {
        message.error(`任务 ${taskId} 失败: ${error.message}`);
        setTaskProgress(prev => ({
          ...prev,
          [taskId]: {
            ...prev[taskId],
            status: 'failed',
            error_message: error.message
          }
        }));
      }
    );

    poller.start();
    setRunningTasks(prev => ({ ...prev, [taskId]: poller }));
  };

  const cancelTask = async (taskId) => {
    Modal.confirm({
      title: '确认取消',
      content: '确定要取消该评测任务吗？',
      onOk: async () => {
        try {
          await evaluationAPI.cancelTask(taskId);

          // 停止轮询
          const poller = runningTasks[taskId];
          if (poller) {
            poller.stop();
            setRunningTasks(prev => {
              const updated = { ...prev };
              delete updated[taskId];
              return updated;
            });
          }

          message.success('任务已取消');
        } catch (error) {
          message.error('取消任务失败');
        }
      },
    });
  };

  const viewDetailedResults = (taskId) => {
    const results = taskResults[taskId];
    if (!results) return;

    Modal.info({
      title: '详细评测结果',
      width: 900,
      content: (
        <div>
          <Descriptions bordered column={2} size="small">
            <Descriptions.Item label="模型">{results.task.model_name}</Descriptions.Item>
            <Descriptions.Item label="数据集">{results.task.dataset_name}</Descriptions.Item>
            <Descriptions.Item label="完成时间">
              {results.task.completed_at ? new Date(results.task.completed_at).toLocaleString() : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="耗时">{results.task.duration || '-'}秒</Descriptions.Item>
          </Descriptions>

          <h4 style={{ marginTop: 16 }}>评测指标</h4>
          <Table
            dataSource={results.results}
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

          {results.summary?.recommendations && results.summary.recommendations.length > 0 && (
            <>
              <h4 style={{ marginTop: 16 }}>改进建议</h4>
              <Alert
                type="info"
                description={
                  <ul>
                    {results.summary.recommendations.map((rec, idx) => (
                      <li key={idx}>{rec}</li>
                    ))}
                  </ul>
                }
              />
            </>
          )}

          {results.analysis && (
            <>
              <h4 style={{ marginTop: 16 }}>深度分析</h4>
              <Descriptions bordered column={1} size="small">
                <Descriptions.Item label="风险等级">
                  <Tag color={
                    results.analysis.risk_assessment?.level === 'low' ? 'success' :
                    results.analysis.risk_assessment?.level === 'medium' ? 'warning' :
                    'error'
                  }>
                    {results.analysis.risk_assessment?.level || '未知'}
                  </Tag>
                </Descriptions.Item>
              </Descriptions>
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

  const showConfigModal = () => {
    configForm.setFieldsValue(evaluationConfig);
    setConfigModalVisible(true);
  };

  const handleConfigSave = (values) => {
    setEvaluationConfig(prev => ({ ...prev, ...values }));
    setConfigModalVisible(false);
    message.success('配置已保存');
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
          <Card
            title="选择要评测的模型"
            extra={
              <Space>
                <Checkbox
                  checked={batchMode}
                  onChange={(e) => {
                    setBatchMode(e.target.checked);
                    if (!e.target.checked) {
                      setSelectedModels(selectedModels.slice(0, 1));
                    }
                  }}
                >
                  批量模式
                </Checkbox>
                <Button icon={<SettingOutlined />} onClick={showConfigModal}>
                  评测配置
                </Button>
              </Space>
            }
          >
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

              {batchMode && (
                <Alert
                  message="批量模式"
                  description="可以选择多个模型进行对比评测"
                  type="info"
                  showIcon
                />
              )}

              <Row gutter={[16, 16]}>
                {models.map(model => {
                  const modelName = model.name || model;
                  const isSelected = selectedModels.includes(modelName);

                  return (
                    <Col span={8} key={modelName}>
                      <Card
                        hoverable
                        className={`model-card ${isSelected ? 'selected' : ''}`}
                        onClick={() => {
                          if (batchMode) {
                            const newSelection = isSelected
                              ? selectedModels.filter(m => m !== modelName)
                              : [...selectedModels, modelName];
                            handleModelSelect(newSelection);
                          } else {
                            handleModelSelect([modelName]);
                          }
                        }}
                      >
                        <Card.Meta
                          avatar={
                            <Avatar
                              icon={provider === 'deepseek' ? <CloudOutlined /> : <ApiOutlined />}
                              size={48}
                              style={{ backgroundColor: provider === 'deepseek' ? '#722ed1' : '#1890ff' }}
                            />
                          }
                          title={modelName}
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
                        {isSelected && (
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
                  );
                })}
              </Row>

              {selectedModels.length > 0 && (
                <Alert
                  message={`已选择 ${selectedModels.length} 个模型`}
                  description={selectedModels.join(', ')}
                  type="success"
                  showIcon
                />
              )}
            </Space>
          </Card>
        );

      case 1:
        return (
          <Card title="选择评测数据集" extra={
            <Space>
              <Button icon={<UploadOutlined />} onClick={() => setUploadModalVisible(true)}>
                上传数据集
              </Button>
              <Button icon={<ReloadOutlined />} onClick={loadInitialData}>
                刷新
              </Button>
            </Space>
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
                  {
                    title: '操作',
                    key: 'action',
                    width: 100,
                    render: (_, record) => (
                      <Space size="small">
                        <Tooltip title="预览数据集">
                          <Button
                            type="link"
                            size="small"
                            icon={<InfoCircleOutlined />}
                            onClick={() => {
                              // TODO: 实现预览功能
                              message.info('预览功能开发中');
                            }}
                          />
                        </Tooltip>
                      </Space>
                    ),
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
            {currentTasks.length === 0 ? (
              <div style={{ textAlign: 'center', padding: 50 }}>
                <Spin size="large" tip="准备开始评测..." />
              </div>
            ) : (
              <Space direction="vertical" style={{ width: '100%' }} size="large">
                {/* 单任务模式显示监控组件 */}
                {currentTasks.length === 1 && taskProgress[currentTasks[0].task_id]?.status === 'running' && (
                  <EvaluationMonitor monitorData={monitorData} />
                )}

                {/* 任务列表 */}
                <Table
                  dataSource={currentTasks}
                  columns={[
                    {
                      title: '任务ID',
                      dataIndex: 'task_id',
                      key: 'task_id',
                      width: 100,
                    },
                    {
                      title: '模型',
                      key: 'model',
                      render: (_, task) => {
                        const progress = taskProgress[task.task_id];
                        return progress?.task?.model_name || '-';
                      },
                    },
                    {
                      title: '状态',
                      key: 'status',
                      render: (_, task) => {
                        const progress = taskProgress[task.task_id];
                        const status = progress?.status || 'pending';
                        return (
                          <Badge
                            status={
                              status === 'running' ? 'processing' :
                              status === 'completed' ? 'success' :
                              status === 'failed' ? 'error' : 'default'
                            }
                            text={
                              status === 'running' ? '运行中' :
                              status === 'completed' ? '已完成' :
                              status === 'failed' ? '失败' : '等待中'
                            }
                          />
                        );
                      },
                    },
                    {
                      title: '进度',
                      key: 'progress',
                      render: (_, task) => {
                        const progress = taskProgress[task.task_id];
                        return (
                          <Progress
                            percent={progress?.progress || 0}
                            status={
                              progress?.status === 'failed' ? 'exception' :
                              progress?.status === 'completed' ? 'success' : 'active'
                            }
                            size="small"
                          />
                        );
                      },
                    },
                    {
                      title: '操作',
                      key: 'action',
                      render: (_, task) => {
                        const progress = taskProgress[task.task_id];
                        const results = taskResults[task.task_id];

                        return (
                          <Space size="small">
                            {progress?.status === 'running' && (
                              <Button
                                size="small"
                                danger
                                onClick={() => cancelTask(task.task_id)}
                              >
                                取消
                              </Button>
                            )}
                            {results && (
                              <Button
                                size="small"
                                type="primary"
                                onClick={() => viewDetailedResults(task.task_id)}
                              >
                                查看结果
                              </Button>
                            )}
                          </Space>
                        );
                      },
                    },
                  ]}
                  rowKey="task_id"
                  pagination={false}
                  size="small"
                />

                {/* 错误信息 */}
                {Object.entries(taskProgress).map(([taskId, progress]) => {
                  if (progress?.status === 'failed' && progress?.error_message) {
                    return (
                      <Alert
                        key={taskId}
                        message={`任务 ${taskId} 失败`}
                        description={progress.error_message}
                        type="error"
                        showIcon
                        closable
                      />
                    );
                  }
                  return null;
                })}

                {/* 完成状态 */}
                {Object.values(taskProgress).every(p => p?.status === 'completed') && (
                  <Alert
                    message="所有任务已完成"
                    type="success"
                    showIcon
                    action={
                      <Button
                        size="small"
                        type="primary"
                        onClick={() => {
                          setCurrentStep(0);
                          setCurrentTasks([]);
                          setTaskProgress({});
                          setTaskResults({});
                          setSelectedModels([]);
                          setSelectedDatasets([]);
                        }}
                      >
                        开始新评测
                      </Button>
                    }
                  />
                )}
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
                (currentStep === 0 && selectedModels.length === 0) ||
                (currentStep === 1 && selectedDatasets.length === 0)
              }
              onClick={() => {
                if (currentStep === 1) {
                  startEvaluation();
                } else {
                  setCurrentStep(currentStep + 1);
                }
              }}
              loading={loading}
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

      {/* 评测配置弹窗 */}
      <Modal
        title="评测配置"
        visible={configModalVisible}
        onCancel={() => setConfigModalVisible(false)}
        footer={null}
        width={600}
      >
        <Form
          form={configForm}
          layout="vertical"
          onFinish={handleConfigSave}
          initialValues={evaluationConfig}
        >
          <Form.Item
            name="max_samples"
            label="每个数据集最大样本数"
            extra="限制每个数据集使用的样本数量"
          >
            <Input type="number" min={1} max={1000} />
          </Form.Item>

          <Form.Item
            name="temperature"
            label="生成温度"
            extra="建议评测时使用0.0以获得确定性结果"
          >
            <Input type="number" min={0} max={2} step={0.1} />
          </Form.Item>

          <Form.Item
            name="max_out_len"
            label="最大输出长度"
          >
            <Input type="number" min={128} max={4096} />
          </Form.Item>

          <Form.Item
            name="max_workers"
            label="并发工作线程数"
            extra="增加并发数可以加快评测速度"
          >
            <Input type="number" min={1} max={16} />
          </Form.Item>

          <Form.Item
            name="auto_analyze"
            valuePropName="checked"
          >
            <Checkbox>完成后自动分析结果</Checkbox>
          </Form.Item>

          <Form.Item
            name="notify_on_complete"
            valuePropName="checked"
          >
            <Checkbox>完成后发送通知</Checkbox>
          </Form.Item>

          <Divider />

          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit">
                保存配置
              </Button>
              <Button onClick={() => setConfigModalVisible(false)}>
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