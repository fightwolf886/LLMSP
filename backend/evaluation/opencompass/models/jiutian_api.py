import time
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Union

import requests
from opencompass.registry import MODELS
from opencompass.utils.prompt import PromptList

from .base_api import BaseAPIModel

PromptType = Union[PromptList, str]

@MODELS.register_module()
class Jiutian(BaseAPIModel):
    """Model wrapper around Jiutian (九天) API.

    Args:
        path (str): The name of Jiutian model.
            e.g. `deepseek`
        api_url (str): The API endpoint URL.
        api_key (str): Authorization Bearer token.
        query_per_second (int): The maximum queries allowed per second
            between two consecutive calls of the API. Defaults to 2.
        max_seq_len (int): The maximum allowed sequence length. Defaults to 8192.
        meta_template (Dict, optional): The model's meta prompt
            template if needed, in case the requirement of injecting or
            wrapping of any meta instructions.
        retry (int): Number of retries if the API call fails. Defaults to 3.
        temperature (float): What sampling temperature to use. Defaults to 0.7.
        verify_ssl (bool): Whether to verify SSL certificates. Defaults to False.
    """

    def __init__(
            self,
            path: str = 'deepseek',
            api_url: str = None,
            api_key: str = None,
            query_per_second: int = 2,
            max_seq_len: int = 8192,
            meta_template: Optional[Dict] = None,
            retry: int = 3,
            temperature: float = 0.7,
            verify_ssl: bool = False,
    ):
        super().__init__(
            path=path,
            max_seq_len=max_seq_len,
            query_per_second=query_per_second,
            meta_template=meta_template,
            retry=retry,
        )

        # Default API URL if not provided
        if api_url is None:
            api_url = (
                "https://aihuanxin.cn/kunlun/ingress/api-safe/c10ca6/"
                "a6b17e8010b34f9bbe1495e6cec35645/"
                "ai-66e0ec45f3fd4216917f693952fc20d5/"
                "service-4ddc3cd36d24496ca0aa9ec50bee0511/generate"
            )

        self.api_url = api_url
        self.api_key = api_key
        self.model = path
        self.temperature = temperature
        self.verify_ssl = verify_ssl

        # Set up headers
        self.headers = {
            'Content-Type': 'application/json',
        }

        if self.api_key:
            self.headers['Authorization'] = f'Bearer {self.api_key}'

    def generate(
            self,
            inputs: List[PromptType],
            max_out_len: int = 512,
    ) -> List[str]:
        """Generate results given a list of inputs.

        Args:
            inputs (List[PromptType]): A list of strings or PromptDicts.
                The PromptDict should be organized in OpenCompass'
                API format.
            max_out_len (int): The maximum length of the output.

        Returns:
            List[str]: A list of generated strings.
        """
        with ThreadPoolExecutor() as executor:
            results = list(
                executor.map(self._generate, inputs,
                             [max_out_len] * len(inputs)))
        self.flush()
        return results

    def _generate(
            self,
            input: PromptType,
            max_out_len: int = 512,
    ) -> str:
        """Generate results given an input.

        Args:
            input (PromptType): A string or PromptDict.
                The PromptDict should be organized in OpenCompass'
                API format.
            max_out_len (int): The maximum length of the output.

        Returns:
            str: The generated string.
        """
        assert isinstance(input, (str, PromptList))

        # Convert input to string format
        if isinstance(input, str):
            prompt = input
        else:
            # Handle PromptList format
            prompt_parts = []
            for item in input:
                role = item['role']
                content = item['prompt']

                if role == 'SYSTEM':
                    prompt_parts.insert(0, f"System: {content}")
                elif role == 'HUMAN':
                    prompt_parts.append(f"Human: {content}")
                elif role == 'BOT':
                    prompt_parts.append(f"Assistant: {content}")

            prompt = '\n'.join(prompt_parts)

        # Build request payload following Jiutian API format
        payload = {
            'model': self.model,
            'inputs': prompt,
            'parameters': {
                'max_new_tokens': max_out_len,
                'temperature': self.temperature,
            }
        }

        max_num_retries = 0
        while max_num_retries < self.retry:
            self.acquire()

            try:
                response = requests.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                    verify=self.verify_ssl,
                    timeout=60  # 60 seconds timeout
                )
            except requests.exceptions.RequestException as e:
                self.logger.error(f'Request error: {e}')
                self.release()
                max_num_retries += 1
                time.sleep(2)
                continue

            self.release()

            if response.status_code == 200:
                try:
                    result = response.json()

                    # Extract generated text based on possible response formats
                    if isinstance(result, dict):
                        # Check common response fields
                        if 'generated_text' in result:
                            return result['generated_text']
                        elif 'output' in result:
                            return result['output']
                        elif 'result' in result:
                            return result['result']
                        elif 'response' in result:
                            return result['response']
                        elif 'choices' in result and len(result['choices']) > 0:
                            # Handle choices format similar to OpenAI
                            choice = result['choices'][0]
                            if 'text' in choice:
                                return choice['text']
                            elif 'message' in choice and 'content' in choice['message']:
                                return choice['message']['content']
                        else:
                            # If structure is unknown, return the entire response as string
                            self.logger.warning(
                                f'Unknown response structure: {result}'
                            )
                            return str(result)
                    else:
                        # If response is not a dict, convert to string
                        return str(result)

                except Exception as e:
                    self.logger.error(f'Error parsing response: {e}')
                    self.logger.error(f'Raw response: {response.text}')
                    max_num_retries += 1
                    time.sleep(1)
                    continue

            elif response.status_code == 401:
                self.logger.error('Authentication failed - invalid API key')
                raise RuntimeError('Invalid API key')

            elif response.status_code == 429:
                self.logger.warning('Rate limit exceeded, waiting...')
                time.sleep(5)
                max_num_retries += 1
                continue

            elif response.status_code == 400:
                self.logger.error(f'Bad request: {response.text}')
                # Return empty string for bad requests
                return ''

            else:
                self.logger.error(
                    f'Request failed with status code {response.status_code}: '
                    f'{response.text}'
                )
                max_num_retries += 1
                time.sleep(2)
                continue

        raise RuntimeError(
            f'API call failed after {self.retry} retries. '
            'Check the logs for details.'
        )

    def get_token_len(self, prompt: str) -> int:
        """Estimate the token length of a prompt.

        Since we don't have access to the actual tokenizer,
        we use a rough estimation based on character count.

        Args:
            prompt (str): Input string.

        Returns:
            int: Estimated token length.
        """
        # Rough estimation: ~1 token per 4 characters for English,
        # ~1 token per 2 characters for Chinese
        import re

        # Count Chinese characters
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', prompt))
        # Count non-Chinese characters
        other_chars = len(prompt) - chinese_chars

        # Estimate tokens
        estimated_tokens = chinese_chars // 2 + other_chars // 4

        return max(estimated_tokens, 1)  # Return at least 1 token