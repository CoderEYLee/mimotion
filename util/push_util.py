import json

import requests
from datetime import datetime
import math
import pytz


def get_beijing_time():
    """获取北京时间"""
    target_timezone = pytz.timezone('Asia/Shanghai')
    return datetime.now().astimezone(target_timezone)


def format_now():
    """格式化当前时间"""
    return get_beijing_time().strftime("%Y-%m-%d %H:%M:%S")


NOTIFY_HEADING = "执行步数通知（github）"
NOTIFY_SOURCE = "来源：https://github.com/CoderEYLee/mimotion"


def notification_title():
    """推送标题：时间单独一行，下一行是通知名称"""
    return f"{format_now()}{NOTIFY_HEADING}"


def append_notify_source(content):
    """在推送正文末尾加上来源链接"""
    return f"{content.rstrip()}\n{NOTIFY_SOURCE}"


def desensitize_user_name(user):
    """账号脱敏：短账号保留首尾各 1/3，长账号保留前3后4"""
    if not user:
        return user
    user = str(user)
    if len(user) <= 8:
        ln = max(math.floor(len(user) / 3), 1)
        return f'{user[:ln]}***{user[-ln:]}'
    return f'{user[:3]}****{user[-4:]}'



def short_push_msg(msg, max_len=160):
    """推送里只保留一行短摘要，完整堆栈不要发到飞书等通知"""
    if msg is None:
        return ""
    first = str(msg).strip().splitlines()[0]
    if len(first) > max_len:
        return first[:max_len] + "…"
    return first


def display_user(user, config: 'PushConfig'):
    """根据推送配置决定是否脱敏展示账号"""
    if config.push_user_full_name is True:
        return user
    return desensitize_user_name(user)


class PushConfig:
    """推送配置类"""

    def __init__(self,
                 push_plus_token=None,
                 push_plus_hour=None,
                 push_plus_max=30,
                 push_wechat_webhook_key=None,
                 push_feishu_webhook_key=None,
                 telegram_bot_token=None,
                 telegram_chat_id=None,
                 push_user_full_name=False):
        self.push_plus_token = push_plus_token
        self.push_plus_hour = push_plus_hour
        self.push_plus_max = int(push_plus_max) if push_plus_max else 30
        self.push_wechat_webhook_key = push_wechat_webhook_key
        self.push_feishu_webhook_key = push_feishu_webhook_key
        self.telegram_bot_token = telegram_bot_token
        self.telegram_chat_id = telegram_chat_id
        # 推送中账号是否显示完整明文，默认 False 脱敏
        self.push_user_full_name = self._parse_bool(push_user_full_name)

    @staticmethod
    def _parse_bool(val):
        if isinstance(val, bool):
            return val
        if val is None:
            return False
        return str(val).strip().lower() == 'true'


def push_plus(token, title, content):
    """
    推送消息类型为html 需要在外部组装html代码的content
    :param token: PUSHPLUS 的token
    :param title: 推送标题
    :param content: 推送内容
    :return: none
    """
    requestUrl = f"http://www.pushplus.plus/send"
    data = {
        "token": token,
        "title": title,
        "content": content,
        "template": "html",
        "channel": "wechat"
    }
    try:
        response = requests.post(requestUrl, data=data)
        if response.status_code == 200:
            json_res = response.json()
            print(f"pushplus推送完毕：{json_res['code']}-{json_res['msg']}")
        else:
            print("pushplus推送失败")
    except requests.exceptions.RequestException as e:
        print(f"pushplus推送网络异常: {e}")
    except Exception as e:
        print(f"pushplus推送未知异常: {e}")


def push_wechat_webhook(key, title, content):
    """
    推送企业微信通知，WebHook方式，需要注册企业微信并配置机器人到对应的推送群。然后提取对应的key

    :param key: WebHook机器人的key
    :param title: 推送标题
    :param content: 推送内容，虽然支持markdown，但是在使用微信插件时，消息不能被完整展示，直接使用纯文本效果会更好
    :return:
    """

    requestUrl = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}"

    payload = {
        "msgtype": "markdown_v2",
        "markdown_v2": {
            "content": buildWeChatContent(title, content)
        }
    }

    try:
        response = requests.post(requestUrl, json=payload)
        if response.status_code == 200:
            json_res = response.json()
            if json_res.get('errcode') == 0:
                print(f"企业微信推送完毕：{json_res['errmsg']}")
            else:
                print(f"企业微信推送失败：{json_res.get('errmsg', '未知错误')}")
        else:
            print("企业微信推送失败")
    except requests.exceptions.RequestException as e:
        print(f"企业微信推送异常: {e}")
    except Exception as e:
        print(f"企业微信推送发生未知异常: {e}")


def buildWeChatContent(title, content) -> str:
    return f"""{title}\n{content}"""

def push_feishu_webhook(key, title, content, header_title=None, header_subtitle=None, source=None):
    """
    推送飞书通知，WebHook方式，需要注册飞书并配置机器人到对应的推送群。然后提取对应的key
    使用互动卡片 JSON schema 2.0：锁屏摘要(config.summary)与群内正文(body)使用同一段文案，便于对比效果。
    :param key: WebHook机器人的key
    :param title: 推送标题（放入卡片 header）
    :param content: 推送内容
    :return:
    """

    requestUrl = f"https://open.feishu.cn/open-apis/bot/v2/hook/{key}"

    # 锁屏摘要与群内正文保持一致（标题+正文）
    card_text = f"{title}\n{content}" if str(title).strip() else str(content)
    if header_title is None:
        header_title = str(title).replace("\n", " ").strip() or "通知"
    else:
        header_title = str(header_title).strip() or "通知"

    payload = {
        "msg_type": "interactive",
        "card": {
            "schema": "2.0",
            "config": {
                "update_multi": True,
                "width_mode": "fill",
                "summary": {
                    "content": card_text
                }
            },
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": header_title
                },
                "template": "blue"
            },
            "body": {
                "elements": [
                    {
                        "tag": "markdown",
                        "content": card_text
                    }
                ]
            }
        }
    }
    if header_subtitle is not None and str(header_subtitle).strip():
        payload["card"]["header"]["subtitle"] = {
            "tag": "plain_text",
            "content": str(header_subtitle).strip()
        }
    # 来源单独放在分割线下面，不跟在正文最后一行后面
    if source is not None and str(source).strip():
        payload["card"]["config"]["summary"]["content"] = f"{card_text}\n{str(source).strip()}"
        payload["card"]["body"]["elements"].extend([
            {"tag": "hr"},
            {
                "tag": "markdown",
                "content": str(source).strip()
            }
        ])

    try:
        response = requests.post(requestUrl, json=payload)
        if response.status_code == 200:
            json_res = response.json()
            if json_res.get('StatusCode') == 0 or json_res.get('code') == 0:
                print(f"飞书推送完毕：{json_res.get('msg', 'ok')}")
            else:
                print(f"飞书推送失败：{json_res.get('msg', '未知错误')}")
        else:
            print("飞书推送失败")
    except requests.exceptions.RequestException as e:
        print(f"飞书推送异常: {e}")
    except Exception as e:
        print(f"飞书推送发生未知异常: {e}")

def push_telegram_bot(bot_token, chat_id, content):
    """
    推送消息类型为html 需要在外部组装html content
    :param bot_token: telegram bot token
    :param chat_id: telegram bot chat_id
    :param content: 推送内容
    :return: none
    """
    requestUrl = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    try:
        chat_id_int = int(chat_id)
    except (ValueError, TypeError):
        print(
            f"telegram推送失败：chat_id 不是合法整数（当前值：{chat_id}），请检查 TELEGRAM_CHAT_ID / INSPECT_TELEGRAM_CHAT_ID 配置")
        return

    payload = {
        "chat_id": chat_id_int,
        "text": content,
        "parse_mode": "HTML"
    }
    # 注意：requestUrl 中包含 bot token，payload["text"] 在提取配置场景含明文密码，
    # 二者均不得在公开仓库的 GitHub Actions 日志中明文打印，故此处只打印脱敏信息。
    print("post to url: https://api.telegram.org/bot***/sendMessage (token已隐藏)")
    print(f"payload: chat_id={chat_id_int}, text长度={len(content)} (内容已隐藏，避免泄露敏感信息)")
    try:
        response = requests.post(requestUrl, json=payload)
        if response.status_code == 200:
            json_res = response.json()
            if json_res.get('ok') is True:
                print(f"telegram bot推送完毕：{json_res['result']['message_id']}")
            else:
                print(f"telegram bot推送失败: {json.dumps(json_res)}")
        else:
            print(f"telegram bot推送失败: {response.status_code}")
    except requests.exceptions.RequestException as e:
        print(f"telegram bot推送异常: {e}")
    except Exception as e:
        print(f"telegram bot推送发生未知异常: {e}")


def push_results(exec_results, summary, config: PushConfig):
    """推送所有结果"""
    if not_in_push_time_range(config):
        return
    push_to_push_plus(exec_results, summary, config)
    push_to_wechat_webhook(exec_results, summary, config)
    push_to_telegram_bot(exec_results, summary, config)
    push_to_feishu_webhook(exec_results, summary, config)


def not_in_push_time_range(config: PushConfig) -> bool:
    """检查是否在推送时间范围内"""
    if not config.push_plus_hour:
        return False  # 如果没有设置推送时间，则总是推送

    time_bj = get_beijing_time()

    # 首先根据时间判断，如果匹配 直接返回
    if config.push_plus_hour.isdigit():
        if time_bj.hour == int(config.push_plus_hour):
            print(f"当前设置推送整点为：{config.push_plus_hour}, 当前整点为：{time_bj.hour}，执行推送")
            return False

    # 如果时间不匹配，检查cron_change_time文件中的记录
    # 读取cron_change_time文件中的最后一行数据：“next exec time: UTC(7:35) 北京时间(15:35)” 中的整点数
    # 然后用来对比是否当前时间，避免因为Actions执行延迟导致推送失效
    try:
        with open('cron_change_time', 'r') as f:
            lines = f.readlines()
            if lines:
                last_line = lines[-1].strip()
                # 提取北京时间的小时数
                import re
                match = re.search(r'北京时间\(0?(\d+):\d+\)', last_line)
                if match:
                    cron_hour = int(match.group(1))
                    if int(config.push_plus_hour) == cron_hour:
                        print(
                            f"当前设置推送整点为：{config.push_plus_hour}, 根据执行记录，本次执行整点为：{cron_hour}，执行推送")
                        return False
    except Exception as e:
        print(f"读取cron_change_time文件出错: {e}")
    print(f"当前整点时间为：{time_bj}，不在配置的推送时间，不执行推送")
    return True


def push_to_push_plus(exec_results, summary, config: PushConfig):
    """推送到PushPlus"""
    # 判断是否需要pushplus推送
    if config.push_plus_token and config.push_plus_token != '' and config.push_plus_token != 'NO':
        html = f'<div>{format_now()}</div><div>{NOTIFY_HEADING}</div><div>{summary}</div>'
        if len(exec_results) >= config.push_plus_max:
            html += '<div>账号数量过多，详细情况请前往github actions中查看</div>'
        else:
            html += '<ul>'
            for exec_result in exec_results:
                user_display = display_user(exec_result["user"], config)
                if exec_result.get('expired') is True:
                    html += f'<li><span>账号：{user_display}</span>已过期，{short_push_msg(exec_result["msg"])}</li>'
                    continue
                success = exec_result['success']
                if success is not None and success is True:
                    html += f'<li><span>账号：{user_display}</span>刷步数成功，接口返回：{short_push_msg(exec_result["msg"])}</li>'
                else:
                    html += f'<li><span>账号：{user_display}</span>刷步数失败，失败原因：{short_push_msg(exec_result["msg"])}</li>'
            html += '</ul>'
        html += f'<div>{NOTIFY_SOURCE}</div>'
        push_plus(config.push_plus_token, NOTIFY_HEADING, html)
    else:
        print("未配置 PUSH_PLUS_TOKEN 跳过PUSHPLUS推送")


def push_to_wechat_webhook(exec_results, summary, config: PushConfig):
    """推送到企业微信"""
    # 判断是否需要微信推送
    if config.push_wechat_webhook_key and config.push_wechat_webhook_key != '' and config.push_wechat_webhook_key != 'NO':

        content = f'{summary}'
        if len(exec_results) >= config.push_plus_max:
            content += '\n- 账号数量过多，详细情况请前往github actions中查看'
        else:
            for exec_result in exec_results:
                user_display = display_user(exec_result["user"], config)
                if exec_result.get('expired') is True:
                    content += f'\n- 账号：{user_display}已过期，{short_push_msg(exec_result["msg"])}'
                    continue
                success = exec_result['success']
                if success is not None and success is True:
                    content += f'\n- 账号：{user_display}刷步数成功，接口返回：{short_push_msg(exec_result["msg"])}'
                else:
                    content += f'\n- 账号：{user_display}刷步数失败，失败原因：{short_push_msg(exec_result["msg"])}'
        content = append_notify_source(content)
        push_wechat_webhook(config.push_wechat_webhook_key, notification_title(), content)
    else:
        print("未配置 WECHAT_WEBHOOK_KEY 跳过微信推送")


def push_to_telegram_bot(exec_results, summary, config: PushConfig):
    """推送到Telegram"""
    # 判断是否需要telegram推送
    if (config.telegram_bot_token and config.telegram_bot_token != '' and config.telegram_bot_token != 'NO' and
            config.telegram_chat_id and config.telegram_chat_id != ''):
        html = f'{notification_title()}\n<b>{summary.strip()}</b>'
        if len(exec_results) >= config.push_plus_max:
            html += '<blockquote>账号数量过多，详细情况请前往github actions中查看</blockquote>'
        else:
            for exec_result in exec_results:
                user_display = display_user(exec_result["user"], config)
                if exec_result.get('expired') is True:
                    html += f'<pre><blockquote>账号：{user_display}</blockquote>已过期，<b>{short_push_msg(exec_result["msg"])}</b></pre>'
                    continue
                success = exec_result['success']
                if success is not None and success is True:
                    html += f'<pre><blockquote>账号：{user_display}</blockquote>刷步数成功，接口返回：<b>{short_push_msg(exec_result["msg"])}</b></pre>'
                else:
                    html += f'<pre><blockquote>账号：{user_display}</blockquote>刷步数失败，失败原因：<b>{short_push_msg(exec_result["msg"])}</b></pre>'
        html = append_notify_source(html)
        push_telegram_bot(config.telegram_bot_token, config.telegram_chat_id, html)
    else:
        print("未配置 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID 跳过telegram推送")

def push_to_feishu_webhook(exec_results, summary, config: PushConfig):
    """推送到飞书"""
    # 判断是否需要飞书推送
    if config.push_feishu_webhook_key and config.push_feishu_webhook_key != '' and config.push_feishu_webhook_key != 'NO':

        # 去掉 summary 开头的空行，锁屏摘要从「Github 执行」开始，尽量多展示内容
        content = f'{summary}'.lstrip()
        if len(exec_results) >= config.push_plus_max:
            content += '\n- 账号数量过多，详细情况请前往github actions中查看'
        else:
            for exec_result in exec_results:
                user_display = display_user(exec_result["user"], config)
                if exec_result.get('expired') is True:
                    content += f'\n- 账号：{user_display}已过期，{short_push_msg(exec_result["msg"])}'
                    continue
                success = exec_result['success']
                if success is not None and success is True:
                    content += f'\n- 账号：{user_display}刷步数成功，接口返回：{short_push_msg(exec_result["msg"])}'
                else:
                    content += f'\n- 账号：{user_display}刷步数失败，失败原因：{short_push_msg(exec_result["msg"])}'
        # 时间放到蓝色标题栏、标题正下方（header.subtitle）。来源单独成块，上面加分割线
        content = content.rstrip()
        push_feishu_webhook(
            config.push_feishu_webhook_key,
            "",
            content,
            header_title=NOTIFY_HEADING,
            header_subtitle=format_now(),
            source=NOTIFY_SOURCE,
        )
    else:
        print("未配置 FEISHU_WEBHOOK_KEY 跳过飞书推送")
