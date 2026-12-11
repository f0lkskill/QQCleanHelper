# main.py
import aiohttp
import asyncio
import re
import random
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from astrbot.api.all import *
from astrbot.api.event import filter
from astrbot.api.star import Star, Context
from astrbot.api.message_components import Node, Plain
from astrbot.api.event import AstrMessageEvent


KICK_BATCH_SIZE = 30

HELP_TEXT = (
    "后巷生宵 - 群成员活跃度管理\n"
    "\n"
    "用法：\n"
    "/后巷生宵 [天数] [等级] [轮询大小] [列出名单|立刻抹杀] [流输出]\n"
    "\n"
    "参数：\n"
    "  天数        超过多少天未发言视为不活跃（默认 7）\n"
    "  等级        群等级筛选，支持 1 / 1-3 / -1（所有等级）（默认 1）\n"
    "  轮询大小    每轮检查人数（默认 100）\n"
    "  模式        列出名单（默认，只汇报）| 立刻抹杀（踢出）\n"
    "  流输出      可选，加在末尾则逐轮汇报；不加则扫完后统一发名单与总结\n"
    "\n"
    "示例：\n"
    "  /后巷生宵 7 1 100 列出名单\n"
    "  /后巷生宵 30 1-3 50 立刻抹杀 流输出\n"
    "  /后巷生宵 15 -1 80 列出名单 流输出\n"
    "\n"
    "注：立刻抹杀需要管理员权限，且天数必须大于 0。"
)


class InactiveUsersPlugin(Star):
    """后巷生宵 - 群成员活跃度管理"""

    def __init__(self, context: Context, config: Dict[str, Any] = None):
        super().__init__(context, config)
        self.context = context

        config = config or {}
        self.onebot_host = config.get('onebot_host', '127.0.0.1')
        self.onebot_port = config.get('onebot_port', 3002)

        self.default_days = int(config.get('default_days', 7))
        self.default_level = int(config.get('default_level', 1))
        self.default_report_interval = int(config.get('default_report_interval', 100))

        self.quotes = [
            "后巷的垃圾，该清理了。",
            "深宵已至，清扫开始。",
            "不要反抗，这是首脑的意志。",
            "后巷不需要这样的垃圾。",
            "这是在执行首脑的命令。",
            "深宵时分，无人幸免。",
            "清扫工作，不容拖延。",
        ]

        self.logger.info(
            f"后巷生宵 已启动，HTTP API: http://{self.onebot_host}:{self.onebot_port}"
        )

    # ------------------------------------------------------------------ #
    #  工具方法
    # ------------------------------------------------------------------ #
    def _get_random_quote(self) -> str:
        return random.choice(self.quotes)

    def _get_plain_text(self, event: AstrMessageEvent) -> str:
        for key in ('message_str', 'raw_message', 'message'):
            try:
                val = getattr(event, key, None)
                if isinstance(val, str) and val and val != 'None':
                    return val
            except Exception:
                continue
        return ''

    def _is_admin(self, event: AstrMessageEvent) -> bool:
        try:
            if hasattr(event, 'is_admin') and callable(event.is_admin):
                return bool(event.is_admin())
        except Exception:
            pass
        try:
            role = getattr(event, 'sender_role', None) or getattr(
                getattr(event, 'sender', None), 'role', None
            )
            return role in ('admin', 'owner')
        except Exception:
            return False

    def _strip_prefix(self, text: str) -> str:
        for prefix in ('/后巷生宵', '后巷生宵', '/确认抹杀', '确认抹杀'):
            if text.startswith(prefix):
                return text[len(prefix):].strip()
        return text.strip()

    def _parse_params(self, raw_text: str):
        days = self.default_days
        level_min = self.default_level
        level_max = self.default_level
        report_interval = self.default_report_interval
        mode = "列出名单"
        stream = False

        text = self._strip_prefix(raw_text or '')
        if not text:
            return self._sanitize(days, level_min, level_max, report_interval, mode, stream)

        if '流输出' in text:
            stream = True
            text = text.replace('流输出', ' ').strip()

        if '立刻抹杀' in text:
            mode = '立刻抹杀'
            text = text.replace('立刻抹杀', ' ').strip()
        elif '列出名单' in text:
            mode = '列出名单'
            text = text.replace('列出名单', ' ').strip()

        tokens = text.split()
        for i, token in enumerate(tokens):
            if re.fullmatch(r'-?\d+', token):
                val = int(token)
                if i == 0:
                    days = val
                elif i == 1:
                    if val == -1:
                        level_min, level_max = -1, 999
                    else:
                        level_min = level_max = val
                elif i == 2:
                    report_interval = val
            elif re.fullmatch(r'\d+-\d+', token):
                a, b = map(int, token.split('-'))
                level_min, level_max = min(a, b), max(a, b)

        return self._sanitize(days, level_min, level_max, report_interval, mode, stream)

    def _sanitize(self, days, level_min, level_max, report_interval, mode, stream):
        if report_interval <= 0:
            report_interval = self.default_report_interval or 100
        if days < 0:
            days = self.default_days
        if level_min == -1:
            level_max = 999
        if level_min > level_max:
            level_min, level_max = level_max, level_min
        return days, level_min, level_max, report_interval, mode, stream

    def _level_text(self, level_min: int, level_max: int) -> str:
        if level_min == -1:
            return "所有等级"
        if level_min == level_max:
            return f"等级 {level_min}"
        return f"等级 {level_min}-{level_max}"

    def _level_match(self, user_level, level_min: int, level_max: int) -> bool:
        if level_min == -1:
            return True
        try:
            lv = int(user_level)
        except (TypeError, ValueError):
            return False
        return level_min <= lv <= level_max

    def _get_mode_text(self, mode: str) -> str:
        if mode == "立刻抹杀":
            return "清扫模式 - 发现即清除"
        return "勘察模式 - 只清点不踢人"

    # ------------------------------------------------------------------ #
    #  OneBot HTTP 封装
    # ------------------------------------------------------------------ #
    async def _call_api(
        self,
        action: str,
        payload: Dict[str, Any],
        timeout_sec: int = 30,
        warn_only: bool = False,
    ) -> Optional[Dict[str, Any]]:
        url = f"http://{self.onebot_host}:{self.onebot_port}/{action}"
        headers = {"Content-Type": "application/json"}
        timeout = aiohttp.ClientTimeout(total=timeout_sec)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload, headers=headers) as resp:
                    if resp.status == 404:
                        return None
                    if resp.status != 200:
                        self.logger.warning(f"{action} 请求失败: HTTP {resp.status}")
                        return None
                    data = await resp.json()
                    if data.get('status') == 'ok' or data.get('retcode') == 0:
                        return data.get('data') or {}
                    log = self.logger.warning if warn_only else self.logger.error
                    log(f"{action} 返回异常: {data}")
                    return None
        except Exception as e:
            if warn_only:
                self.logger.warning(f"{action} 异常: {e}")
            else:
                self.logger.error(f"{action} 异常: {e}")
            return None

    async def _get_group_member_list(self, group_id: str) -> Optional[List[Dict]]:
        return await self._call_api(
            'get_group_member_list', {'group_id': int(group_id)}, timeout_sec=30
        )

    async def _kick_users(self, group_id: str, users: List[Dict]) -> int:
        if not users:
            return 0
        user_ids = [str(u.get('user_id')) for u in users if u.get('user_id')]
        if not user_ids:
            return 0

        kicked = 0
        for i in range(0, len(user_ids), KICK_BATCH_SIZE):
            chunk = user_ids[i:i + KICK_BATCH_SIZE]
            data = await self._call_api(
                'set_group_kick_members',
                {
                    'group_id': str(group_id),
                    'user_id': chunk,
                    'reject_add_request': False,
                },
                timeout_sec=60,
                warn_only=True,
            )
            if data is not None:
                kicked += len(chunk)
                self.logger.info(f"批量踢出成功: {len(chunk)} 人")
            else:
                self.logger.warning(f"批量接口不可用，回退逐个踢出...")
                for uid in chunk:
                    ok = await self._call_api(
                        'set_group_kick',
                        {
                            'group_id': int(group_id),
                            'user_id': int(uid),
                            'reject_add_request': False,
                        },
                        timeout_sec=10,
                        warn_only=True,
                    )
                    if ok is not None:
                        kicked += 1
        return kicked

    # ========== 关键改动：一条转发包含所有人 ==========
    def _build_single_forward(
        self,
        event: AstrMessageEvent,
        users: List[Dict],
        title: str,
        start_index: int,
    ):
        sender_id = event.get_sender_id() or 10000
        
        # 为了防止单条消息内容过长导致卡顿，按每 50 人拼接成一个小节
        chunk_size = 50
        nodes = []
        
        for i in range(0, len(users), chunk_size):
            chunk = users[i:i + chunk_size]
            parts = []
            
            # 只有第一页加标题
            if i == 0:
                parts.append(f"【{title}】\n\n")
                
            for idx, user in enumerate(chunk, start=start_index + i):
                user_id = user.get('user_id', '')
                display_name = user.get('card') or user.get('nickname', '未知')
                user_level = user.get('level', '?')
                last_sent_time = user.get('last_sent_time')
                if last_sent_time and last_sent_time > 0:
                    time_str = datetime.fromtimestamp(last_sent_time).strftime("%Y-%m-%d %H:%M")
                else:
                    time_str = "从未发言"
                    
                parts.append(f"{idx}. {display_name}")
                if user_id:
                    parts.append(f" (ID: {user_id})")
                parts.append(f"\n   等级: {user_level} | 最后发言: {time_str}\n\n")
                
            nodes.append(Node(
                uin=sender_id,
                name="清道夫",
                content=[Plain("".join(parts))]
            ))
            
        return event.chain_result(nodes)

    # ------------------------------------------------------------------ #
    #  主命令
    # ------------------------------------------------------------------ #
    @filter.command("后巷生宵")
    async def back_alley(self, event: AstrMessageEvent):
        raw_text = self._get_plain_text(event)
        self.logger.info(f"原始文本: '{raw_text}'")

        if not self._is_admin(event):
            yield event.plain_result("只有管理员可以使用清扫指令。")
            return

        if not self._strip_prefix(raw_text):
            yield event.plain_result(HELP_TEXT)
            return

        days, level_min, level_max, report_interval, mode, stream = self._parse_params(raw_text)

        if mode == "立刻抹杀" and days <= 0:
            yield event.plain_result(
                "危险操作已拦截：\n"
                f"时限为 {days} 天，会清除目标等级内的所有人。\n"
                "请设置一个大于 0 的天数。"
            )
            return

        level_text = self._level_text(level_min, level_max)
        mode_text = self._get_mode_text(mode)
        quote = self._get_random_quote()

        yield event.plain_result(
            f"后巷深宵已至\n\n"
            f"\"{quote}\"\n\n"
            f"清扫指令\n"
            f"├ 时限: {days} 天未活动\n"
            f"├ 目标: {level_text}\n"
            f"├ 轮询: 每 {report_interval} 人\n"
            f"├ 模式: {mode_text}\n"
            f"└ 汇报: {'流输出（逐轮汇报）' if stream else '仅名单与总结（扫描完毕统一发送）'}"
        )

        try:
            group_id = event.get_group_id()
            if not group_id:
                yield event.plain_result("无法获取群ID。")
                return

            self.logger.info(f"获取群 {group_id} 的成员列表...")
            members = await self._get_group_member_list(group_id)
            if members is None:
                yield event.plain_result("获取群成员列表失败。")
                return

            total = len(members)
            self.logger.info(f"群成员总数: {total}")

            remaining_members = members.copy()
            total_processed = 0
            total_kicked = 0
            total_found = 0
            round_num = 1
            
            all_inactive_global: List[Dict] = []

            yield event.plain_result(
                f"开始扫描\n\n"
                f"共 {total} 人需要检查\n"
                f"每轮检查 {report_interval} 人"
            )

            while remaining_members:
                current_batch = remaining_members[:report_interval]
                remaining_members = remaining_members[report_interval:]

                batch_inactive: List[Dict] = []
                
                for member in current_batch:
                    user_id = member.get('user_id')
                    if not user_id:
                        continue
                    if not self._level_match(member.get('level', ''), level_min, level_max):
                        continue
                    last_sent_time = member.get('last_sent_time')
                    if last_sent_time is None or last_sent_time == 0:
                        is_inactive = True
                    else:
                        last_time = datetime.fromtimestamp(last_sent_time)
                        is_inactive = (datetime.now() - last_time) > timedelta(days=days)
                    if is_inactive:
                        batch_inactive.append(member)

                total_processed += len(current_batch)
                total_found += len(batch_inactive)
                
                if not stream:
                    all_inactive_global.extend(batch_inactive)

                if stream:
                    if batch_inactive:
                        # 流输出模式，发本轮的集合
                        yield self._build_single_forward(event, batch_inactive, f"第 {round_num} 轮垃圾清单", 1)
                        if mode == "立刻抹杀":
                            kicked_this_batch = await self._kick_users(group_id, batch_inactive)
                            total_kicked += kicked_this_batch
                            yield event.plain_result(f"第 {round_num} 轮清扫完成 (清除 {kicked_this_batch} 件)")
                        else:
                            yield event.plain_result(f"第 {round_num} 轮勘察完成 (发现 {len(batch_inactive)} 件)")
                    else:
                        yield event.plain_result(f"第 {round_num} 轮勘察完成 (0 件)")

                round_num += 1
                if remaining_members:
                    await asyncio.sleep(1)

            if not stream:
                if all_inactive_global:
                    # 非流输出模式，一键发送全部人，合并为一个大记录
                    yield self._build_single_forward(event, all_inactive_global, "不活跃成员总名单", 1)
                    if mode == "立刻抹杀":
                        self.logger.info(f"开始执行统一清扫...")
                        total_kicked = await self._kick_users(group_id, all_inactive_global)
                else:
                    yield event.plain_result("扫描完毕，未发现符合条件的不活跃成员。")

            if mode == "立刻抹杀":
                yield event.plain_result(
                    f"清扫完成\n\n"
                    f"共检查 {total} 人\n"
                    f"目标: {level_text}\n"
                    f"标准: {days} 天未活动\n"
                    f"累计发现: {total_found} 件\n"
                    f"累计清除: {total_kicked} 人\n\n"
                    f"首脑的意志已经执行。"
                )
            else:
                yield event.plain_result(
                    f"勘察完成\n\n"
                    f"共检查 {total} 人\n"
                    f"目标: {level_text}\n"
                    f"标准: {days} 天未活动\n"
                    f"累计发现: {total_found} 件\n\n"
                    f"如需执行清扫，请使用 立刻抹杀 模式。"
                )

        except Exception as e:
            self.logger.error(f"执行失败: {e}", exc_info=True)
            yield event.plain_result(f"执行失败: {str(e)}")

    async def terminate(self):
        self.logger.info("后巷生宵 已停止")

def export():
    return InactiveUsersPlugin