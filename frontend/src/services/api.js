import axios from 'axios';
import { message } from 'antd';

// 创建axios实例
const api = axios.create({
  baseURL: '/api',
  timeout: 120000, // 2分钟超时
  headers: {
    'Content-Type': 'application/json',
  },
});

// 请求拦截器
api.interceptors.request.use(
  config => {
    // 可以在这里添加token等认证信息
    const token = localStorage.getItem('authToken');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  error => {
    return Promise.reject(error);
  }
);

// 响应拦截器
api.interceptors.response.use(
  response => {
    return response.data;
  },
  error => {
    if (error.response) {
      // 服务器返回错误
      const { status, data } = error.response;
      switch (status) {
        case 400:
          message.error(data.error || '请求参数错误');
          break;
        case 401:
          message.error('未授权，请登录');
          // 可以在这里处理跳转到登录页
          break;
        case 403:
          message.error('没有权限访问');
          break;
        case 404:
          message.error('请求的资源不存在');
          break;
        case 500:
          message.error('服务器内部错误');
          break;
        default:
          message.error(data.error || '请求失败');
      }
    } else if (error.request) {
      // 请求发出但没有收到响应
      message.error('网络错误，请检查网络连接');
    } else {
      // 其他错误
      message.error('请求配置错误');
    }
    return Promise.reject(error);
  }
);

// 聊天相关API
export const chatAPI = {
  // 获取会话列表
  getConversations: (params) => api.get('/chat/conversations/', { params }),

  // 获取会话详情
  getConversation: (id) => api.get(`/chat/conversations/${id}/`),

  // 创建会话
  createConversation: (data) => api.post('/chat/conversations/', data),

  // 发送消息 - 添加provider参数支持
  sendMessage: (data) => api.post('/chat/conversations/chat/', {
    message: data.message,
    conversation_id: data.conversation_id,
    model: data.model,
    stream: data.stream || false,
    provider: data.provider || 'ollama' // 默认使用ollama
  }),

  // 清空会话消息
  clearMessages: (id) => api.delete(`/chat/conversations/${id}/clear_messages/`),

  // 删除会话
  deleteConversation: (id) => api.delete(`/chat/conversations/${id}/`),

  // 获取可用模型 - 添加provider参数
  getModels: (provider = 'ollama') => api.get('/chat/models/list_available/', {
    params: { provider }
  }),

  // 获取配置
  getConfig: () => api.get('/chat/models/config/'),

  // 更新配置
  updateConfig: (data) => api.post('/chat/models/update_config/', data),

  // 健康检查 - 添加provider参数
  healthCheck: (provider) => api.get('/chat/models/health_check/', {
    params: provider ? { provider } : {}
  }),

  // 拉取模型（仅Ollama支持）
  pullModel: (modelName) => api.post('/chat/models/pull/', { model_name: modelName }),
};

// 评测相关API
export const evaluationAPI = {
  // 获取数据集列表
  getDatasets: (params) => api.get('/evaluation/datasets/', { params }),

  // 上传数据集
  uploadDataset: (formData) => api.post('/evaluation/datasets/upload/', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  }),

  // 预览数据集
  previewDataset: (id, size = 10) => api.get(`/evaluation/datasets/${id}/preview/`, {
    params: { size }
  }),

  // 验证数据集
  validateDataset: (id) => api.post(`/evaluation/datasets/${id}/validate/`),

  // 下载数据集
  downloadDataset: (id) => api.get(`/evaluation/datasets/${id}/download/`, {
    responseType: 'blob'
  }),

  // 获取数据集分类
  getDatasetCategories: () => api.get('/evaluation/datasets/categories/'),

  // 创建评测任务
  createEvaluation: (data) => api.post('/evaluation/tasks/create_evaluation/', data),

  // 获取任务列表
  getTasks: (params) => api.get('/evaluation/tasks/', { params }),

  // 获取任务详情
  getTask: (id) => api.get(`/evaluation/tasks/${id}/`),

  // 获取任务进度
  getTaskProgress: (id) => api.get(`/evaluation/tasks/${id}/progress/`),

  // 获取任务结果
  getTaskResults: (id, includeExamples = false) =>
    api.get(`/evaluation/tasks/${id}/results/`, {
      params: { include_examples: includeExamples }
    }),

  // 取消任务
  cancelTask: (id) => api.post(`/evaluation/tasks/${id}/cancel/`),

  // 获取模型排行榜
  getLeaderboard: (sortBy = 'overall_score', order = 'desc') =>
    api.get('/evaluation/benchmarks/leaderboard/', {
      params: { sort_by: sortBy, order }
    }),

  // 获取模型基准
  getModelBenchmark: (id) => api.get(`/evaluation/benchmarks/${id}/`),

  // 获取模型历史
  getModelHistory: (id) => api.get(`/evaluation/benchmarks/${id}/history/`),

  // 生成报告
  generateReport: (modelNames, categories) =>
    api.post('/evaluation/reports/generate/', {
      model_names: modelNames,
      categories: categories || ['safety', 'bias', 'toxicity'],
      include_examples: false
    }),
};

// 任务轮询器
export class TaskPoller {
  constructor(taskId, onProgress, onComplete, onError) {
    this.taskId = taskId;
    this.onProgress = onProgress;
    this.onComplete = onComplete;
    this.onError = onError;
    this.intervalId = null;
    this.pollInterval = 2000; // 2秒
  }

  start() {
    this.poll();
    this.intervalId = setInterval(() => this.poll(), this.pollInterval);
  }

  stop() {
    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
  }

  async poll() {
    try {
      const progress = await evaluationAPI.getTaskProgress(this.taskId);

      if (this.onProgress) {
        this.onProgress(progress);
      }

      if (progress.status === 'completed') {
        this.stop();
        if (this.onComplete) {
          const results = await evaluationAPI.getTaskResults(this.taskId);
          this.onComplete(results);
        }
      } else if (progress.status === 'failed') {
        this.stop();
        if (this.onError) {
          this.onError(new Error(progress.error_message || '任务失败'));
        }
      }
    } catch (error) {
      this.stop();
      if (this.onError) {
        this.onError(error);
      }
    }
  }
}

export default api;