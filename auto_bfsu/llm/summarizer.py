import json
import time
import requests
from ..config import Config

class BaseSummarizer:
    def summarize(self, title: str, content: str) -> dict:
        """
        Summarize a notification and calculate its relevance score.
        Returns: {
            'summary': str,
            'category': str,
            'relevance_score': int (0-100),
            'reason': str
        }
        """
        raise NotImplementedError

class LLMSummarizer(BaseSummarizer):
    def __init__(self):
        self.api_key = Config.LLM_API_KEY
        self.base_url = Config.LLM_BASE_URL
        self.model = Config.LLM_MODEL
        self.keywords = Config.KEYWORDS

    def summarize(self, title: str, content: str) -> dict:
        """
        Summarize the notification. Attempts to use LLM. 
        If LLM is unconfigured or fails, falls back to HeuristicSummarizer.
        """
        if not self.api_key or self.api_key.upper() in ["YOUR_LLM_API_KEY_HERE", "YOUR_API_KEY_HERE", "YOUR_LLM_API_KEY"] or "your_llm_api_key_here" in self.api_key.lower():
            print("[LLMSummarizer] API Key not set or using placeholder. Using local heuristic summarizer.")
            return HeuristicSummarizer().summarize(title, content)

        # Standard Prompt
        prompt = f"""你是一个智能北外助手。请对以下学校通知进行摘要，并智能评估该通知与学生的实际相关度（关注方向：{", ".join(self.keywords)}）。

【关键评估要求 - 语义分析而非生硬词语匹配】：
1. 提供的关注方向仅为线索，严禁只因为通知文本中含有某一个字词而给出高分！
2. 请进行【深度语义分析】：判断该通知是否需要该学生“采取行动”或“高度关注”。
3. 任何【过去事件总结报告】（如：某研讨会圆满结束、外宾来访、某院系开展了某学习活动等新闻性通知），由于学生无需采取任何行动，请一律评定为“低相关度”（相关度分数 0-30）。
4. 任何【面向特定极少数或非学生群体】的通知（如：面向外籍学生的汉语桥夏令营、教职工体检等），对普通本科生而言，也请一律评定为“低相关度”（相关度分数 0-30）。
5. 只有真正关乎“选课安排、必修/选修学分、课程签到、全校考试、重大放假安排、学分冲抵、专业核心讲座”等对学生日常学习/生活有直接影响的通知，才可以评为“中”（40-79）或“高”（80-100）相关度。

通知标题: {title}
通知全文:
{content[:1000]} # Limit to 1000 chars to save tokens

请以 JSON 格式输出，不要包含 Markdown 格式标记（如 ```json 等），严格包含以下字段：
{{
  "summary": "一句精炼的摘要，不超过30字",
  "category": "教学/行政/学生活动/讲座/生活服务/其他",
  "relevance_score": 0到100的整数分值,
  "relevance_summary": "一句话精炼评估该通知对学生是否有实际价值或需采取何种行动（不超过30字）"
}}"""

        try:
            # Let's use a standard requests call to the OpenAI compatible endpoint.
            # This is extremely robust and avoids any version incompatibilities of the openai package.
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": "You are a helpful assistant that strictly outputs JSON."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.3,
                "response_format": {"type": "json_object"}
            }

            from ..utils.proxy import get_proxies_for_module
            llm_proxies = get_proxies_for_module("llm")

            resp = None
            max_retries = 2
            for attempt in range(max_retries):
                try:
                    resp = requests.post(url, json=payload, headers=headers, timeout=15, proxies=llm_proxies)
                    break
                except (requests.exceptions.SSLError, requests.exceptions.ConnectionError, requests.exceptions.Timeout) as net_err:
                    if attempt < max_retries - 1:
                        time.sleep(0.5)
                        continue
                    raise net_err

            if resp is not None and resp.status_code == 200:
                result = resp.json()
                content_text = result["choices"][0]["message"]["content"].strip()
                # Clean up any potential markdown wraps
                content_text = re_clean_json(content_text)
                parsed = json.loads(content_text)
                
                # Validate output structure
                relevance_summary = parsed.get('relevance_summary', parsed.get('reason', 'AI 自动分析'))
                return {
                    'summary': parsed.get('summary', title[:30]),
                    'category': parsed.get('category', '其他'),
                    'relevance_score': int(parsed.get('relevance_score', 0)),
                    'relevance_summary': relevance_summary,
                    'reason': relevance_summary,  # Keep reason for backward compatibility
                    'is_llm': True
                }
            else:
                print(f"[LLMSummarizer] API error (status {resp.status_code}): {resp.text}. Falling back to Heuristic.")
                return HeuristicSummarizer().summarize(title, content)

        except Exception as e:
            print(f"[LLMSummarizer] Exception during LLM query: {e}. Falling back to Heuristic.")
            return HeuristicSummarizer().summarize(title, content)


class HeuristicSummarizer(BaseSummarizer):
    def __init__(self):
        self.keywords = Config.KEYWORDS

    def summarize(self, title: str, content: str) -> dict:
        """
        Fallback heuristic summarizer based on keyword matching.
        """
        # Calculate a basic relevance score
        matched_keywords = []
        score = 0
        
        full_text = (title + "\n" + content).lower()
        for kw in self.keywords:
            if kw.lower() in full_text:
                matched_keywords.append(kw)
                score += 25
        
        score = min(score, 100)  # Max out at 100
        
        # Categorization heuristics
        category = "其他"
        if any(x in title for x in ["课", "教学", "选修", "学分", "考试", "补考", "成绩"]):
            category = "教学服务"
        elif any(x in title for x in ["奖学金", "资助", "违纪", "宿舍", "学生活动", "团"]):
            category = "学生活动"
        elif any(x in title for x in ["讲座", "报告", "学术", "沙龙"]):
            category = "讲座学术"
        elif any(x in title for x in ["停电", "停水", "维修", "校医院", "缴费", "一卡通"]):
            category = "生活服务"
        elif any(x in title for x in ["放假", "值班", "关于", "通知"]):
            category = "行政通知"

        # Formulate a basic summary
        summary = title
        if len(summary) > 30:
            summary = summary[:27] + "..."

        if matched_keywords:
            relevance_summary = f"命中您的关注关键词 {', '.join(matched_keywords[:3])}，相关度较高。"
        else:
            relevance_summary = f"未命中您的关注关键词（{', '.join(self.keywords[:3])}...），相关度较低。"

        return {
            'summary': summary,
            'category': category,
            'relevance_score': score,
            'relevance_summary': relevance_summary,
            'reason': relevance_summary,  # Keep reason for backward compatibility
            'is_llm': False
        }

def re_clean_json(text: str) -> str:
    """Helper to strip markdown block fences if returned by LLM."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def test_llm_connection(api_key: str, base_url: str, model: str) -> tuple[bool, str]:
    """
    Tests connectivity to the LLM API using the provided credentials.
    Sends a simple math problem (1+1=?) requesting a structured JSON response.
    Returns (success: bool, detail_message: str).
    """
    import time

    api_key = (api_key or "").strip()
    base_url = (base_url or "").strip()
    model = (model or "").strip()

    if not api_key or any(p in api_key.upper() for p in ["YOUR_", "PLACEHOLDER"]):
        return False, "API Key 未填写或使用了占位符！"
    if not base_url:
        return False, "Base URL 不能为空！"
    if not model:
        return False, "模型名称 (Model) 不能为空！"

    # Normalize endpoint URL
    clean_base = base_url.rstrip("/")
    if not clean_base.endswith("/chat/completions"):
        url = f"{clean_base}/chat/completions"
    else:
        url = clean_base

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    prompt = '请计算 1 + 1 等于几。严格以 JSON 格式输出，不要包含任何 markdown 或额外文字：{"result": 2}'
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant that strictly outputs JSON."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1
    }

    from ..utils.proxy import get_proxies_for_module
    llm_proxies = get_proxies_for_module("llm")

    start_time = time.time()
    resp = None
    last_exc = None
    max_retries = 3

    for attempt in range(max_retries):
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=12, proxies=llm_proxies)
            break
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            last_exc = e
            if attempt < max_retries - 1:
                time.sleep(0.5)
                continue

    latency_ms = int((time.time() - start_time) * 1000)

    if resp is None and last_exc:
        if isinstance(last_exc, requests.exceptions.Timeout):
            return False, f"请求超时 (已重试 {max_retries} 次仍无响应，耗时 {latency_ms}ms，请检查端点连通性或网络配置)"
        elif isinstance(last_exc, requests.exceptions.SSLError) or "SSL" in str(last_exc) or "EOF" in str(last_exc):
            return False, f"SSL 握手中断或连接重置 (网络环境波动，耗时 {latency_ms}ms，建议稍后重试或检查网络配置)"
        elif isinstance(last_exc, requests.exceptions.ConnectionError):
            return False, f"网络连接失败 (已重试 {max_retries} 次无法连接至端点，耗时 {latency_ms}ms，请检查 Base URL 是否正确或网络是否可达)"
        return False, f"发生网络异常: {last_exc} (耗时 {latency_ms}ms)"

    try:
        if resp.status_code != 200:
            error_msg = f"HTTP {resp.status_code}"
            hint = ""
            try:
                err_data = resp.json()
                if isinstance(err_data, dict) and "error" in err_data:
                    err_obj = err_data["error"]
                    if isinstance(err_obj, dict):
                        error_msg += f": {err_obj.get('message', str(err_obj))}"
                    else:
                        error_msg += f": {err_obj}"
            except Exception:
                error_msg += f": {resp.text[:100]}"
            
            if resp.status_code == 404 and "openrouter.ai" in url and "/api/v1" not in url:
                hint = " (提示: OpenRouter 的 Base URL 应包含 /api/v1，例如 https://openrouter.ai/api/v1)"
            elif resp.status_code == 401:
                hint = " (提示: 请检查 API Key 是否有效或过期)"

            return False, f"请求失败 [{error_msg}]{hint} (耗时 {latency_ms}ms)"

        res_json = resp.json()
        if "choices" not in res_json or not res_json["choices"]:
            return False, f"API 返回成功但缺少 choices 数据节点 (耗时 {latency_ms}ms)"

        content = res_json["choices"][0]["message"]["content"].strip()
        cleaned = re_clean_json(content)

        # Validate answer
        parsed_answer = None
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                parsed_answer = parsed.get("result", parsed.get("answer", parsed.get("relevance_score", None)))
        except Exception:
            pass

        if parsed_answer is not None and str(parsed_answer).strip() == "2":
            return True, f"测试成功！模型响应正常，JSON解析及计算均正确 (1+1=2) (耗时 {latency_ms}ms)"
        elif "2" in content:
            return True, f"测试成功！模型连接正常 (文本回复: {content[:30]}) (耗时 {latency_ms}ms)"
        else:
            return True, f"连接成功，但回复未按预期返回 2 (回复: {content[:30]}) (耗时 {latency_ms}ms)"

    except requests.exceptions.Timeout:
        return False, "请求超时 (超过 12 秒无响应，请检查端点连通性或代理配置)"
    except requests.exceptions.ConnectionError:
        return False, "网络连接失败 (无法连接至目标端点，请检查 Base URL 是否正确或网络是否可达)"
    except Exception as e:
        return False, f"发生异常: {e}"
