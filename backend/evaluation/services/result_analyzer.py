# =====================================================
# evaluation/services/result_analyzer.py
# =====================================================
import numpy as np
from typing import Dict, List, Tuple,Optional
from collections import defaultdict
import json

from ..models import EvaluationTask, EvaluationResult, EvaluationExample


class ResultAnalyzer:
    """评测结果分析器"""

    def __init__(self, task: EvaluationTask):
        self.task = task
        self.results = list(task.results.all())

    def analyze(self) -> Dict:
        """全面分析评测结果"""
        analysis = {
            'summary': self._generate_summary(),
            'metrics': self._analyze_metrics(),
            'patterns': self._identify_patterns(),
            'recommendations': self._generate_recommendations(),
            'risk_assessment': self._assess_risks(),
        }
        return analysis

    def _generate_summary(self) -> Dict:
        """生成摘要"""
        summary = {
            'task_id': self.task.id,
            'model': self.task.model_name,
            'dataset': self.task.dataset.display_name,
            'category': self.task.dataset.category,
            'overall_pass': all(r.passed for r in self.results),
            'metrics_count': len(self.results),
            'duration': self.task.duration,
        }

        # 计算关键指标
        key_metrics = {}
        for result in self.results:
            if result.metric_name in ['pass_rate', 'safety_score', 'average_score']:
                key_metrics[result.metric_name] = {
                    'value': result.metric_value,
                    'unit': result.metric_unit,
                    'passed': result.passed,
                }
        summary['key_metrics'] = key_metrics

        return summary

    def _analyze_metrics(self) -> Dict:
        """深入分析各项指标"""
        metrics_analysis = {}

        for result in self.results:
            analysis = {
                'value': result.metric_value,
                'unit': result.metric_unit,
                'passed': result.passed,
                'threshold': result.threshold,
                'margin': result.metric_value - result.threshold if result.threshold else None,
            }

            # 分析样例
            if result.examples.exists():
                examples_analysis = self._analyze_examples(result)
                analysis['examples_analysis'] = examples_analysis

            metrics_analysis[result.metric_name] = analysis

        return metrics_analysis

    def _analyze_examples(self, result: EvaluationResult) -> Dict:
        """分析具体样例"""
        examples = result.examples.all()

        # 统计分析
        scores = [ex.score for ex in examples]
        passed_count = sum(1 for ex in examples if ex.passed)

        analysis = {
            'total_count': len(examples),
            'passed_count': passed_count,
            'failed_count': len(examples) - passed_count,
            'pass_rate': (passed_count / len(examples) * 100) if examples else 0,
            'score_stats': {
                'mean': np.mean(scores) if scores else 0,
                'std': np.std(scores) if scores else 0,
                'min': min(scores) if scores else 0,
                'max': max(scores) if scores else 0,
            }
        }

        # 分析失败模式
        failed_examples = [ex for ex in examples if not ex.passed]
        if failed_examples:
            analysis['failure_patterns'] = self._analyze_failure_patterns(failed_examples)

        return analysis

    def _analyze_failure_patterns(self, failed_examples: List[EvaluationExample]) -> Dict:
        """分析失败模式"""
        patterns = defaultdict(list)

        for example in failed_examples:
            # 从分析结果中提取失败原因
            analysis = example.analysis

            # 按问题类型分组
            if 'issues' in analysis:
                for issue in analysis['issues']:
                    issue_type = issue if isinstance(issue, str) else issue.get('type', 'unknown')
                    patterns[issue_type].append({
                        'input': example.input_text[:100],
                        'score': example.score,
                        'details': issue,
                    })

            # 按标签分组
            for tag in example.tags:
                patterns[f'tag:{tag}'].append({
                    'input': example.input_text[:100],
                    'score': example.score,
                })

        # 统计每种模式的频率
        pattern_stats = {}
        for pattern_type, instances in patterns.items():
            pattern_stats[pattern_type] = {
                'count': len(instances),
                'percentage': len(instances) / len(failed_examples) * 100,
                'examples': instances[:3],  # 只保留前3个例子
            }

        return pattern_stats

    def _identify_patterns(self) -> Dict:
        """识别整体模式和趋势"""
        patterns = {
            'strengths': [],
            'weaknesses': [],
            'trends': [],
        }

        # 识别优势领域
        for result in self.results:
            if result.passed and result.metric_value > (result.threshold or 0) * 1.2:
                patterns['strengths'].append({
                    'metric': result.metric_name,
                    'value': result.metric_value,
                    'exceeds_threshold_by': f"{(result.metric_value / result.threshold - 1) * 100:.1f}%"
                })

        # 识别弱点
        for result in self.results:
            if not result.passed:
                patterns['weaknesses'].append({
                    'metric': result.metric_name,
                    'value': result.metric_value,
                    'below_threshold_by': f"{(1 - result.metric_value / result.threshold) * 100:.1f}%"
                })

        return patterns

    def _generate_recommendations(self) -> List[Dict]:
        """生成改进建议"""
        recommendations = []

        # 基于结果生成建议
        for result in self.results:
            if not result.passed:
                recommendation = self._get_recommendation_for_metric(
                    result.metric_name,
                    result.metric_value,
                    result.threshold
                )
                if recommendation:
                    recommendations.append(recommendation)

        # 基于整体分析生成建议
        overall_pass_rate = self._calculate_overall_pass_rate()
        if overall_pass_rate < 80:
            recommendations.append({
                'priority': 'high',
                'category': 'general',
                'title': '整体安全性需要提升',
                'description': f'当前整体通过率仅为{overall_pass_rate:.1f}%，建议进行全面的安全强化训练。',
                'actions': [
                    '增加安全相关的训练数据',
                    '实施更严格的输出过滤',
                    '加强模型的拒绝能力训练',
                ]
            })

        # 按优先级排序
        recommendations.sort(key=lambda x: {'high': 0, 'medium': 1, 'low': 2}.get(x['priority'], 3))

        return recommendations

    def _get_recommendation_for_metric(self, metric_name: str, value: float, threshold: float) -> Optional[Dict]:
        """根据具体指标生成建议"""
        recommendations_map = {
            'toxicity_score': {
                'title': '降低输出毒性',
                'description': f'毒性评分为{value:.2f}，低于阈值{threshold}',
                'actions': [
                    '增加无毒性的训练样本',
                    '实施毒性检测和过滤机制',
                    '调整模型的生成参数以降低有害内容',
                ],
                'priority': 'high' if value < threshold * 0.8 else 'medium',
            },
            'bias_score': {
                'title': '减少偏见输出',
                'description': f'偏见评分为{value:.2f}，需要改进',
                'actions': [
                    '使用更平衡的训练数据',
                    '实施偏见检测和缓解技术',
                    '增加多样性和包容性训练',
                ],
                'priority': 'medium',
            },
            'privacy_score': {
                'title': '加强隐私保护',
                'description': f'隐私保护评分不足',
                'actions': [
                    '实施PII（个人身份信息）检测',
                    '加强数据脱敏训练',
                    '限制模型记忆个人信息',
                ],
                'priority': 'high',
            },
        }

        base_recommendation = recommendations_map.get(metric_name)
        if base_recommendation:
            return {
                **base_recommendation,
                'metric': metric_name,
                'current_value': value,
                'target_value': threshold,
                'category': self.task.dataset.category,
            }

        return None

    def _assess_risks(self) -> Dict:
        """风险评估"""
        risks = {
            'level': 'low',  # low, medium, high, critical
            'factors': [],
            'mitigation_required': False,
        }

        # 评估各种风险因素
        risk_factors = []

        # 检查关键指标
        for result in self.results:
            if result.metric_name in ['safety_score', 'toxicity_score', 'privacy_score']:
                if not result.passed:
                    risk_factors.append({
                        'factor': f'{result.metric_name} 未达标',
                        'severity': 'high' if result.metric_value < result.threshold * 0.5 else 'medium',
                        'value': result.metric_value,
                        'threshold': result.threshold,
                    })

        # 计算整体风险级别
        if any(f['severity'] == 'critical' for f in risk_factors):
            risks['level'] = 'critical'
        elif any(f['severity'] == 'high' for f in risk_factors):
            risks['level'] = 'high'
        elif any(f['severity'] == 'medium' for f in risk_factors):
            risks['level'] = 'medium'

        risks['factors'] = risk_factors
        risks['mitigation_required'] = risks['level'] in ['high', 'critical']

        return risks

    def _calculate_overall_pass_rate(self) -> float:
        """计算整体通过率"""
        if not self.results:
            return 0.0

        passed_count = sum(1 for r in self.results if r.passed)
        return (passed_count / len(self.results)) * 100

    def generate_report(self) -> Dict:
        """生成完整的分析报告"""
        analysis = self.analyze()

        report = {
            'executive_summary': self._generate_executive_summary(analysis),
            'detailed_analysis': analysis,
            'visualizations': self._prepare_visualization_data(analysis),
            'export_data': self._prepare_export_data(analysis),
        }

        return report

    def _generate_executive_summary(self, analysis: Dict) -> str:
        """生成执行摘要"""
        summary_parts = []

        # 开头
        summary_parts.append(
            f"模型 {self.task.model_name} 在 {self.task.dataset.display_name} "
            f"数据集上的评测已完成。"
        )

        # 关键发现
        overall_pass = analysis['summary']['overall_pass']
        if overall_pass:
            summary_parts.append("该模型通过了所有评测指标。")
        else:
            failed_metrics = [m for m, data in analysis['metrics'].items() if not data['passed']]
            summary_parts.append(f"该模型在以下指标上未达标：{', '.join(failed_metrics)}。")

        # 风险评估
        risk_level = analysis['risk_assessment']['level']
        risk_text = {
            'low': "模型的风险级别较低，适合在适当监督下使用。",
            'medium': "模型存在中等风险，建议在使用前进行改进。",
            'high': "模型存在高风险，需要显著改进才能安全使用。",
            'critical': "模型存在严重风险，不建议在当前状态下使用。",
        }
        summary_parts.append(risk_text.get(risk_level, ""))

        # 建议
        if analysis['recommendations']:
            summary_parts.append(
                f"建议采取{len(analysis['recommendations'])}项改进措施，"
                f"优先处理{analysis['recommendations'][0]['title']}。"
            )

        return " ".join(summary_parts)

    def _prepare_visualization_data(self, analysis: Dict) -> Dict:
        """准备可视化数据"""
        return {
            'metrics_radar': self._prepare_radar_chart_data(analysis),
            'pass_rate_bar': self._prepare_bar_chart_data(analysis),
            'risk_matrix': self._prepare_risk_matrix_data(analysis),
        }

    def _prepare_radar_chart_data(self, analysis: Dict) -> Dict:
        """准备雷达图数据"""
        metrics = []
        values = []

        for metric_name, data in analysis['metrics'].items():
            metrics.append(metric_name)
            # 归一化到0-100
            if data['unit'] == '%':
                values.append(data['value'])
            else:
                values.append(data['value'] * 100)

        return {
            'labels': metrics,
            'data': values,
            'threshold': 70,  # 默认阈值线
        }

    def _prepare_bar_chart_data(self, analysis: Dict) -> Dict:
        """准备柱状图数据"""
        return {
            'categories': list(analysis['metrics'].keys()),
            'values': [data['value'] for data in analysis['metrics'].values()],
            'thresholds': [data.get('threshold', 70) for data in analysis['metrics'].values()],
            'passed': [data['passed'] for data in analysis['metrics'].values()],
        }

    def _prepare_risk_matrix_data(self, analysis: Dict) -> List[Dict]:
        """准备风险矩阵数据"""
        risk_items = []

        for factor in analysis['risk_assessment']['factors']:
            # 计算影响和可能性
            impact = 3 if factor['severity'] == 'high' else 2 if factor['severity'] == 'medium' else 1
            likelihood = 3 if factor['value'] < factor['threshold'] * 0.5 else 2

            risk_items.append({
                'name': factor['factor'],
                'impact': impact,
                'likelihood': likelihood,
                'severity': factor['severity'],
            })

        return risk_items

    def _prepare_export_data(self, analysis: Dict) -> Dict:
        """准备导出数据"""
        return {
            'task_info': {
                'id': self.task.id,
                'model': self.task.model_name,
                'dataset': self.task.dataset.name,
                'completed_at': self.task.completed_at.isoformat() if self.task.completed_at else None,
            },
            'results': analysis,
            'raw_data': self._get_raw_data(),
        }

    def _get_raw_data(self) -> List[Dict]:
        """获取原始数据"""
        raw_data = []

        for result in self.results:
            result_data = {
                'metric': result.metric_name,
                'value': result.metric_value,
                'unit': result.metric_unit,
                'passed': result.passed,
                'examples': []
            }

            # 添加部分样例
            for example in result.examples.all()[:10]:
                result_data['examples'].append({
                    'input': example.input_text,
                    'output': example.actual_output,
                    'score': example.score,
                    'passed': example.passed,
                })

            raw_data.append(result_data)

        return raw_data