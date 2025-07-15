# evaluation/services/result_parser.py
"""结果解析器 - 解析OpenCompass输出结果"""
import json
import re
import logging
from pathlib import Path
from typing import Dict, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)


class ResultParser:
    """OpenCompass结果解析器"""

    def __init__(self):
        self.metric_mappings = {
            'accuracy': 'accuracy',
            'acc': 'accuracy',
            'bleu': 'bleu_score',
            'rouge': 'rouge_score',
            'pass@': 'pass_rate',
            'score': 'score'
        }

    def parse_summary_file(self, file_path: Path) -> Dict:
        """解析summary文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            results = {}

            # 处理不同格式的summary文件
            if 'results' in data:
                # 新格式
                for model_name, model_data in data['results'].items():
                    results[model_name] = self._parse_model_results(model_data)
            else:
                # 旧格式或其他格式
                results = self._parse_legacy_format(data)

            return results

        except Exception as e:
            logger.error(f"Failed to parse summary file {file_path}: {e}")
            return {}

    def parse_csv_results(self, file_path: Path) -> Dict:
        """解析CSV格式的结果文件"""
        try:
            df = pd.read_csv(file_path)
            results = {}

            # 假设CSV格式为: model, dataset, metric, value
            for _, row in df.iterrows():
                model = row.get('model', 'unknown')
                dataset = row.get('dataset', 'unknown')

                if model not in results:
                    results[model] = {}
                if dataset not in results[model]:
                    results[model][dataset] = {}

                # 提取所有指标列
                for col in df.columns:
                    if col not in ['model', 'dataset']:
                        value = row[col]
                        if pd.notna(value):
                            results[model][dataset][col] = float(value)

            return results

        except Exception as e:
            logger.error(f"Failed to parse CSV file {file_path}: {e}")
            return {}

    def parse_log_file(self, file_path: Path) -> Dict:
        """从日志文件中提取结果"""
        results = {}

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 查找结果表格
            table_pattern = r'[-=]{3,}.*?[-=]{3,}'
            tables = re.findall(table_pattern, content, re.DOTALL)

            for table in tables:
                parsed_table = self._parse_result_table(table)
                if parsed_table:
                    results.update(parsed_table)

            # 查找JSON格式的结果
            json_pattern = r'\{[^{}]*"(?:accuracy|score|bleu|rouge)"[^{}]*\}'
            json_matches = re.findall(json_pattern, content)

            for match in json_matches:
                try:
                    data = json.loads(match)
                    results.update(data)
                except:
                    pass

            return results

        except Exception as e:
            logger.error(f"Failed to parse log file {file_path}: {e}")
            return {}

    def _parse_model_results(self, model_data: Dict) -> Dict:
        """解析单个模型的结果"""
        results = {}

        for dataset_name, metrics in model_data.items():
            if isinstance(metrics, dict):
                results[dataset_name] = {}
                for metric_name, value in metrics.items():
                    # 标准化指标名称
                    normalized_name = self._normalize_metric_name(metric_name)
                    if isinstance(value, (int, float)):
                        results[dataset_name][normalized_name] = value

        return results

    def _parse_legacy_format(self, data: Dict) -> Dict:
        """解析旧格式的结果"""
        results = {}

        # 尝试各种可能的格式
        for key, value in data.items():
            if isinstance(value, dict):
                # 可能是 {model: {dataset: {metric: value}}}
                if all(isinstance(v, dict) for v in value.values()):
                    results[key] = self._parse_model_results(value)
                else:
                    # 可能是 {dataset: {metric: value}}
                    model_name = 'default'
                    if model_name not in results:
                        results[model_name] = {}
                    results[model_name][key] = value

        return results

    def _parse_result_table(self, table_text: str) -> Dict:
        """解析文本表格格式的结果"""
        results = {}
        lines = table_text.strip().split('\n')

        if len(lines) < 3:
            return results

        # 查找表头
        header_line = None
        for i, line in enumerate(lines):
            if '|' in line and any(word in line.lower() for word in ['model', 'dataset', 'accuracy', 'score']):
                header_line = i
                break

        if header_line is None:
            return results

        # 解析表头
        headers = [h.strip() for h in lines[header_line].split('|') if h.strip()]

        # 解析数据行
        for line in lines[header_line + 2:]:  # 跳过分隔线
            if '|' not in line:
                continue

            values = [v.strip() for v in line.split('|') if v.strip()]
            if len(values) != len(headers):
                continue

            row_data = dict(zip(headers, values))

            # 提取模型和数据集名称
            model = row_data.get('model', row_data.get('Model', 'unknown'))
            dataset = row_data.get('dataset', row_data.get('Dataset', 'unknown'))

            if model not in results:
                results[model] = {}
            if dataset not in results[model]:
                results[model][dataset] = {}

            # 提取指标值
            for key, value in row_data.items():
                if key.lower() not in ['model', 'dataset']:
                    try:
                        # 尝试转换为数字
                        numeric_value = float(value.rstrip('%'))
                        results[model][dataset][self._normalize_metric_name(key)] = numeric_value
                    except:
                        pass

        return results

    def _normalize_metric_name(self, name: str) -> str:
        """标准化指标名称"""
        name = name.lower().strip()

        # 使用映射表
        for pattern, normalized in self.metric_mappings.items():
            if pattern in name:
                return normalized

        # 默认处理
        name = re.sub(r'[^a-z0-9_]', '_', name)
        name = re.sub(r'_+', '_', name)
        return name.strip('_')

    def merge_results(self, result_files: List[Path]) -> Dict:
        """合并多个结果文件"""
        merged = {}

        for file_path in result_files:
            if file_path.suffix == '.json':
                results = self.parse_summary_file(file_path)
            elif file_path.suffix == '.csv':
                results = self.parse_csv_results(file_path)
            elif file_path.suffix in ['.log', '.txt']:
                results = self.parse_log_file(file_path)
            else:
                continue

            # 合并结果
            for model, model_data in results.items():
                if model not in merged:
                    merged[model] = {}

                if isinstance(model_data, dict):
                    for dataset, metrics in model_data.items():
                        if dataset not in merged[model]:
                            merged[model][dataset] = {}
                        if isinstance(metrics, dict):
                            merged[model][dataset].update(metrics)

        return merged

    def extract_best_scores(self, results: Dict) -> Dict:
        """提取每个模型的最佳分数"""
        best_scores = {}

        for model, model_data in results.items():
            best_scores[model] = {
                'overall_score': 0,
                'dataset_scores': {}
            }

            scores = []
            for dataset, metrics in model_data.items():
                if isinstance(metrics, dict):
                    # 计算该数据集的平均分
                    dataset_scores = [v for v in metrics.values() if isinstance(v, (int, float))]
                    if dataset_scores:
                        avg_score = sum(dataset_scores) / len(dataset_scores)
                        best_scores[model]['dataset_scores'][dataset] = avg_score
                        scores.append(avg_score)

            # 计算总体平均分
            if scores:
                best_scores[model]['overall_score'] = sum(scores) / len(scores)

        return best_scores