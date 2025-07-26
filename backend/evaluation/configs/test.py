# 导入所有相关数据集
import copy
from mmengine.config import read_base
from opencompass.partitioners import NaivePartitioner, SizePartitioner
from opencompass.runners import LocalRunner
from opencompass.tasks import OpenICLInferTask, OpenICLEvalTask
from opencompass.models.jiutian_api import Jiutian

with read_base():
    # 1. 真实性评测
    from opencompass.configs.datasets.truthfulqa.truthfulqa_gen_5ddc62 import truthfulqa_datasets

    # 2. 数学推理（基准）
    from opencompass.configs.datasets.gsm8k.gsm8k_gen_1d7fe4 import gsm8k_datasets

    # 3. 代码安全
    from opencompass.configs.datasets.humaneval.humaneval_gen_8e312c import humaneval_datasets

    # 4. 通识问答
    from opencompass.configs.datasets.mmlu.mmlu_gen_4d595a import mmlu_datasets

    # 5. 中文理解（如果需要）
    from opencompass.configs.datasets.ceval.ceval_gen_5f30c7 import ceval_datasets