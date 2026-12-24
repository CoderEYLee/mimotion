# -*- coding: utf8 -*-
import math
import traceback
from datetime import datetime
import pytz
import uuid

import json
import random
import re
import time
import os

from util.aes_help import encrypt_data, decrypt_data
import util.zepp_helper as zeppHelper
import util.push_util as push_util

# 获取默认值转int
def get_int_value_default(_config: dict, _key, default):
    _config.setdefault(_key, default)
    return int(_config.get(_key))


# 读取账号级int配置：缺失时回退内置默认值
def get_account_int(account, key, default):
    val = account.get(key) if account else None
    if val is None or val == '':
        return default
    return int(val)


# 获取当前时间对应的最大和最小步数
def get_min_max_by_time(hour=None, minute=None, account=None):
    if hour is None:
        hour = time_bj.hour
    if minute is None:
        minute = time_bj.minute
    time_rate = min((hour * 60 + minute) / (16 * 60), 1)
    min_step = get_account_int(account, 'MIN_STEP', 18000)
    max_step = get_account_int(account, 'MAX_STEP', 25000)
    return int(time_rate * min_step), int(time_rate * max_step)


# 虚拟ip地址
def fake_ip():
    # 随便找的国内IP段：223.64.0.0 - 223.117.255.255
    return f"{223}.{random.randint(64, 117)}.{random.randint(0, 255)}.{random.randint(0, 255)}"


# 账号脱敏
def desensitize_user_name(user):
    if len(user) <= 8:
        ln = max(math.floor(len(user) / 3), 1)
        return f'{user[:ln]}***{user[-ln:]}'
    return f'{user[:3]}****{user[-4:]}'


# 获取北京时间
def get_beijing_time():
    target_timezone = pytz.timezone('Asia/Shanghai')
    # 获取当前时间
    return datetime.now().astimezone(target_timezone)


# 格式化时间
def format_now():
    return get_beijing_time().strftime("%Y-%m-%d %H:%M:%S")


# 获取时间戳
def get_time():
    current_time = get_beijing_time()
    return "%.0f" % (current_time.timestamp() * 1000)


# 获取登录code
def get_access_token(location):
    code_pattern = re.compile("(?<=access=).*?(?=&)")
    result = code_pattern.findall(location)
    if result is None or len(result) == 0:
        return None
    return result[0]


def get_error_code(location):
    code_pattern = re.compile("(?<=error=).*?(?=&)")
    result = code_pattern.findall(location)
    if result is None or len(result) == 0:
        return None
    return result[0]


class MiMotionRunner:
    def __init__(self, _user, _passwd):
        self.user_id = None
        self.device_id = str(uuid.uuid4())
        user = str(_user)
        password = str(_passwd)
        self.invalid = False
        self.log_str = ""
        if user == '' or password == '':
            self.error = "用户名或密码填写有误！"
            self.invalid = True
            pass
        self.password = password
        if (user.startswith("+86")) or "@" in user:
            user = user
        else:
            user = "+86" + user
        if user.startswith("+86"):
            self.is_phone = True
        else:
            self.is_phone = False
        self.user = user
        # self.fake_ip_addr = fake_ip()
        # self.log_str += f"创建虚拟ip地址：{self.fake_ip_addr}\n"

    # 登录
    def login(self):
        user_token_info = user_tokens.get(self.user)
        if user_token_info is not None:
            self.log_str += "命中加密缓存(encrypted_tokens.data)：检测到本账号已保存的 token，尝试复用缓存登录\n"
            access_token = user_token_info.get("access_token")
            login_token = user_token_info.get("login_token")
            app_token = user_token_info.get("app_token")
            self.device_id = user_token_info.get("device_id")
            self.user_id = user_token_info.get("user_id")
            if self.device_id is None:
                self.device_id = str(uuid.uuid4())
                user_token_info["device_id"] = self.device_id
            ok, msg = zeppHelper.check_app_token(app_token)
            if ok:
                self.log_str += "复用缓存的 app_token 登录成功（无需重新登录）\n"
                return app_token
            else:
                self.log_str += f"缓存的 app_token 已失效，尝试用缓存的 login_token 刷新 last grant time: {user_token_info.get('app_token_time')}\n"
                # 检查login_token是否可用
                app_token, msg = zeppHelper.grant_app_token(login_token)
                if app_token is None:
                    self.log_str += f"缓存的 login_token 已失效，尝试用缓存的 access_token 重新获取 last grant time: {user_token_info.get('login_token_time')}\n"
                    login_token, app_token, user_id, msg = zeppHelper.grant_login_tokens(access_token, self.device_id,
                                                                                         self.is_phone)
                    if login_token is None:
                        self.log_str += f"缓存的 access_token 也已失效：{msg} last grant time:{user_token_info.get('access_token_time')}\n"
                    else:
                        user_token_info["login_token"] = login_token
                        user_token_info["app_token"] = app_token
                        user_token_info["user_id"] = user_id
                        user_token_info["login_token_time"] = get_time()
                        user_token_info["app_token_time"] = get_time()
                        self.user_id = user_id
                        self.log_str += "使用缓存的 access_token 重新获取 login_token/app_token 成功\n"
                        return app_token
                else:
                    self.log_str += "使用缓存的 login_token 刷新 app_token 成功\n"
                    user_token_info["app_token"] = app_token
                    user_token_info["app_token_time"] = get_time()
                    return app_token

        # 缓存不可用（无缓存或各级 token 均失效），使用账号密码重新登录
        self.log_str += "无可用缓存 token，使用账号密码(来自CONFIG的PWD)重新登录\n"
        access_token, msg = zeppHelper.login_access_token(self.user, self.password)
        if access_token is None:
            self.log_str += "登录获取accessToken失败：%s" % msg
            return None
        # print(f"device_id:{self.device_id} isPhone: {self.is_phone}")
        login_token, app_token, user_id, msg = zeppHelper.grant_login_tokens(access_token, self.device_id,
                                                                             self.is_phone)
        if login_token is None:
            self.log_str += f"登录提取的 access_token 无效：{msg}"
            return None

        user_token_info = dict()
        user_token_info["access_token"] = access_token
        user_token_info["login_token"] = login_token
        user_token_info["app_token"] = app_token
        user_token_info["user_id"] = user_id
        # 记录token获取时间
        user_token_info["access_token_time"] = get_time()
        user_token_info["login_token_time"] = get_time()
        user_token_info["app_token_time"] = get_time()
        if self.device_id is None:
            self.device_id = uuid.uuid4()
        user_token_info["device_id"] = self.device_id
        user_tokens[self.user] = user_token_info
        self.log_str += "账号密码登录成功，已生成新的 token 并写入内存缓存，稍后将在 persist 阶段加密写入 encrypted_tokens.data\n"
        return app_token

    # 主函数
    def login_and_post_step(self, min_step, max_step):
        if self.invalid:
            return "账号或密码配置有误", False
        app_token = self.login()
        if app_token is None:
            return "登陆失败！", False

        step = str(random.randint(min_step, max_step))
        self.log_str += f"已设置为随机步数范围({min_step}~{max_step}) 随机值:{step}\n"

        # 跨天检测 & 步数递增检测
        token_info = user_tokens.get(self.user)
        last_step = token_info.get("last_step") if token_info else None
        last_step_time = token_info.get("last_step_time") if token_info else None

        if last_step and last_step_time:
            bj_tz = pytz.timezone("Asia/Shanghai")
            today = get_beijing_time().strftime("%Y-%m-%d")
            last_date = datetime.fromtimestamp(int(last_step_time) / 1000, bj_tz).strftime("%Y-%m-%d")
            if today == last_date:
                # 同一天：步数必须大于上次
                if int(step) <= int(last_step):
                    msg = f"今日已提交 {last_step} 步，本次随机 {step} 步未超过，跳过"
                    self.log_str += msg + "\n"
                    return msg, False
                print(f"[Runner] 今日已提交 {last_step} 步，本次 {step} 步 > 上次，继续执行")
            else:
                print(f"[Runner] 上次提交: {last_date} {last_step} 步，已跨天，继续执行")

        ok, msg = zeppHelper.post_fake_brand_data(step, app_token, self.user_id)
        if ok and self.user in user_tokens:
            user_tokens[self.user]["last_step"] = step
            user_tokens[self.user]["last_step_time"] = get_time()
        return f"修改步数（{step}）[" + msg + "]", ok


def is_account_expired(account, now_bj) -> bool:
    expire_date = account.get('EXPIRE_DATE') if isinstance(account, dict) else None
    if not expire_date:
        return False
    try:
        # 统一按北京时间日期判断，格式 YYYY-MM-DD，过期当天即跳过
        expire_dt = datetime.strptime(str(expire_date).strip(), "%Y-%m-%d")
    except (ValueError, TypeError):
        # 格式不合法时不视为过期，继续执行账号，避免误跳过
        print(f"EXPIRE_DATE 格式不正确({expire_date})，忽略过期检查")
        return False
    return now_bj.date() >= expire_dt.date()


def run_single_account(total, idx, account):
    idx_info = ""
    if idx is not None:
        idx_info = f"[{idx + 1}/{total}]"
    user_mi = account.get('USER')
    passwd_mi = account.get('PWD')
    log_str = f"[{format_now()}]\n{idx_info}账号：{desensitize_user_name(user_mi)}\n"
    # 过期检查：超过 EXPIRE_DATE 当天即跳过该账号
    if is_account_expired(account, time_bj):
        expire_date = account.get('EXPIRE_DATE')
        msg = f"账号已过期(过期时间: {expire_date})，跳过执行"
        log_str += msg + "\n"
        print(log_str)
        return {"user": user_mi, "success": False, "expired": True, "msg": msg}
    try:
        runner = MiMotionRunner(user_mi, passwd_mi)
        account_min, account_max = get_min_max_by_time(account=account)
        exec_msg, success = runner.login_and_post_step(account_min, account_max)
        log_str += runner.log_str
        log_str += f'{exec_msg}\n'
        exec_result = {"user": user_mi, "success": success,
                       "msg": exec_msg}
    except Exception as e:
        tb = traceback.format_exc()
        log_str += f"执行异常:{tb}\n"
        # 完整堆栈只打到日志，推送里只给一行摘要
        exec_result = {"user": user_mi, "success": False,
                       "msg": f"执行异常：{type(e).__name__}: {e}"}
    print(log_str)
    return exec_result


def execute():
    total = len(accounts)
    exec_results = []
    if use_concurrent:
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            exec_results = list(executor.map(lambda x: run_single_account(total, x[0], x[1]),
                                             enumerate(accounts)))
    else:
        for idx, account in enumerate(accounts):
            exec_results.append(run_single_account(total, idx, account))
            if idx < total - 1:
                # 每个账号之间间隔一定时间请求一次，避免接口请求过于频繁导致异常
                time.sleep(sleep_seconds)
    if encrypt_support:
        persist_user_tokens()
    success_count = 0
    expired_count = 0
    push_results = []
    for result in exec_results:
        push_results.append(result)
        if result.get('expired') is True:
            expired_count += 1
        elif result['success'] is True:
            success_count += 1
    failed_count = total - success_count - expired_count
    summary = f"\nGithub账号总数{total},成功{success_count},失败{failed_count},过期{expired_count}"
    print(summary)
    push_util.push_results(push_results, summary, push_config)


def prepare_user_tokens() -> dict:
    data_path = r"encrypted_tokens.data"
    if os.path.exists(data_path):
        with open(data_path, 'rb') as f:
            data = f.read()
        try:
            decrypted_data = decrypt_data(data, aes_key, None)
            # 假设原始明文为 UTF-8 编码文本
            loaded = json.loads(decrypted_data.decode('utf-8', errors='strict'))
            print(f"已读取加密缓存文件 {data_path}，AES解密成功，共加载 {len(loaded)} 个账号的 token 缓存")
            return loaded
        except:
            print("密钥不正确或者加密内容损坏，放弃已保存的 token 缓存，将使用账号密码重新登录")
            return dict()
    else:
        print(f"未找到加密缓存文件 {data_path}，将使用账号密码登录")
        return dict()


def persist_user_tokens():
    data_path = r"encrypted_tokens.data"
    origin_str = json.dumps(user_tokens, ensure_ascii=False)
    cipher_data = encrypt_data(origin_str.encode("utf-8"), aes_key, None)
    with open(data_path, 'wb') as f:
        f.write(cipher_data)
        f.flush()
        f.close()
    print(f"已将 {len(user_tokens)} 个账号的 token 加密写入缓存文件 {data_path}（使用 AES_KEY）")


if __name__ == "__main__":
    # 北京时间
    time_bj = get_beijing_time()
    encrypt_support = False
    user_tokens = dict()
    if os.environ.__contains__("AES_KEY") is True:
        aes_key = os.environ.get("AES_KEY")
        if aes_key is not None:
            aes_key = aes_key.encode('utf-8')
            if len(aes_key) == 16:
                encrypt_support = True
        if encrypt_support:
            user_tokens = prepare_user_tokens()
        else:
            print("AES_KEY未设置或者无效 无法使用加密保存功能")
    if os.environ.__contains__("CONFIG") is False:
        print("未配置CONFIG变量，无法执行")
        exit(1)
    else:
        # region 初始化参数
        config = dict()
        try:
            config = dict(json.loads(os.environ.get("CONFIG")))
        except:
            print("CONFIG格式不正确，请检查Secret配置，请严格按照JSON格式：使用双引号包裹字段和值，逗号不能多也不能少")
            traceback.print_exc()
            exit(1)
        # 创建推送配置对象
        push_config = push_util.PushConfig(
            push_plus_token=config.get('PUSH_PLUS_TOKEN'),
            push_plus_hour=config.get('PUSH_PLUS_HOUR'),
            push_plus_max=get_int_value_default(config, 'PUSH_PLUS_MAX', 30),
            push_wechat_webhook_key=config.get('PUSH_WECHAT_WEBHOOK_KEY'),
            push_feishu_webhook_key=config.get('PUSH_FEISHU_WEBHOOK_KEY'),
            telegram_bot_token=config.get('TELEGRAM_BOT_TOKEN'),
            telegram_chat_id=config.get('TELEGRAM_CHAT_ID'),
            push_user_full_name=config.get('PUSH_USER_FULL_NAME')
        )
        sleep_seconds = config.get('SLEEP_GAP')
        if sleep_seconds is None or sleep_seconds == '':
            sleep_seconds = 5
        sleep_seconds = float(sleep_seconds)
        accounts = config.get('ACCOUNTS')
        if not isinstance(accounts, list) or len(accounts) == 0:
            print("未正确配置 ACCOUNTS 账号数组，无法执行")
            exit(1)
        for i, acc in enumerate(accounts):
            if not isinstance(acc, dict) or not acc.get('USER') or not acc.get('PWD'):
                print(f"ACCOUNTS[{i}] 配置不正确，必须包含 USER 和 PWD")
                exit(1)
        use_concurrent = config.get('USE_CONCURRENT')
        if use_concurrent is not None and use_concurrent == 'True':
            use_concurrent = True
        else:
            print(f"多账号执行间隔：{sleep_seconds}")
            use_concurrent = False
        # endregion
        execute()
