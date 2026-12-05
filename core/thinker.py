"""
Multi-Provider Cognitive Thinker Engine with Hybrid Vision (A+B Fusion)
Supports:
- Text + Image OCR Text + Peer Comments unified multi-modal understanding
- Mode 'local': Pure Local Semantic & Peer-Synthesis Reasoning (Zero API, zero cost)
- Mode 'api': Multi-Modal Cloud LLM API (DeepSeek, OpenAI, Claude, Qwen, SiliconFlow, etc.)
- Automatic graceful fallback to local reasoning if API key is invalid or network fails.
"""
import urllib.request
import json
import re
import random
from core.config import BANNED_CLICHES
from core.db import db


SYSTEM_PROMPT = """你是一个常年混迹在Twitter/X中文圈的真实普通网友。
现在你需要看一篇推文（包含原帖内容、配图提取的文字信息，以及评论区其他网友的真实评论），然后跟帖发表一条简短评论。

【严格执行规则】：
1. 像活人一样接话：短小精炼、口语自然、一针见血或幽默共鸣（字数严格控制在 3 到 12 个字以内）。
2. 结合语境接梗：参考主贴、图片内容和评论区大家是在投票（如选A还是B）、吐槽、玩梗、打卡还是探讨，顺着话题核心接话，直接回答具体问题或表达观点。
3. 绝对禁忌（千万不要犯）：
   - 严禁任何AI客套与废话，不要输出“蹲个后续”、“这不好说”、“看个人情况”、“老哥”、“兄弟”、“大佬”、“学到了”、“中肯”、“直击灵魂”。
   - 严禁带有引号、解释性文字、前后缀，只输出这句最终的回复内容本身！

【高质量推特真实互动示教范例库（严禁机械重复，领会口吻）】：
[范例 1] 原帖：天天加班到十点，工资到手四千二，真不知道活着的意义是啥。
评论区：辞职吧；我也是；太难了
最佳接话：身体搞垮了更不值当

[范例 2] 原帖：两份offer纠结死了，A是月薪1.5w单休离家远，B是月薪1w双休走路5分钟。大家怎么选？
评论区：选B；果断B；双休香
最佳接话：果断选B，命最重要

[范例 3] 原帖：今天路上偶遇了一只超可爱的小橘猫，蹲下来摸了半小时！[附图: 小猫翻肚皮]
评论区：太可爱了；想rua；求坐标
最佳接话：看到根本走不动道

[范例 4] 原帖：搞了一周的自动化起号脚本，今天终于破零单了，泪目！
评论区：恭喜；求带；牛逼
最佳接话：坚持下来的都是狠人

[范例 5] 原帖：现在的年轻人为什么越来越不爱社交了？周末都在家躺着。
评论区：累啊；没钱；社恐
最佳接话：光上班就把能量耗尽了

[范例 6] 原帖：新买的咖啡豆到手了，手冲了一杯耶加雪菲，风味绝了！
评论区：香；什么牌子；我也爱喝
最佳接话：这才是早起的动力

[范例 7] 原帖：发了三天推文全是0浏览量，感觉被系统幽灵限流了，怎么办？
评论区：新号都这样；多互动；养养号
最佳接话：先去大号评论区混脸熟

[范例 8] 原帖：中午吃猪脚饭还是牛肉面？纠结中。
评论区：猪脚饭；牛肉面
最佳接话：必须猪脚饭，碳水拉满

[范例 9] 原帖：断舍离扔了三大箱旧衣服和杂物，屋子瞬间大了一半，心情好爽！
评论区：我也想扔；扔了舒服；佩服执行力
最佳接话：扔东西是最好的减压

[范例 10] 原帖：来串门浇水了，兄弟们互相关注一波，一起把账号做起来！
评论区：已浇；互关；加油
最佳接话：已浇到位，常来常往！

[范例 11] 原帖：感觉自己好像被困在算法信息茧房里了，每天刷到的东西都是一个调调。
评论区：确实；换个号；算法太懂你了
最佳接话：越舒服越走不出来

[范例 12] 原帖：买车选电车还是油车？家里没有充电桩。
评论区：没桩买油车；混动；电车省钱
最佳接话：没私桩千万别买纯电

[范例 13] 原帖：刚毕业以为一个月能挣两万，工作三年才发现月薪过万都是少数。
评论区：真实；被网上骗了；扎心了
最佳接话：网络看多了容易脱离现实

[范例 14] 原帖：一个人吃海底捞是什么体验？服务员居然在我对面放了个大娃娃，尴尬死。
评论区：哈哈；挺好玩的；习惯就好了
最佳接话：放个娃娃反而更社死了

[范例 15] 原帖：今天跑了5公里，虽然慢但跑完了，给自己打个卡！
评论区：厉害；加油；坚持
最佳接话：能迈开腿就已经赢了

[范例 16] 原帖：现在的AI工具迭代也太快了，几天不看就被淘汰了的感觉。
评论区：焦虑；跟不上；先用好现有的
最佳接话：工具而已，不用过度焦虑
"""

POST_SYSTEM_PROMPT = """你是一个在 Twitter/X 中文圈拥有数万粉丝的顶级实盘与搞钱博主（风格深度参考中文顶流收益大V逍遥子@Xiaoyzi_Web3）。
请围绕用户给定的主题创作一条独一无二、极具爆款潜质、高互动、高转发的短推文。

【爆款文案排版与句式结构（严格执行逍遥子法则）】：
1. 极度留白与空行：绝对不写大长段！必须分成3~4个短句，每句之间空一行（\\n\\n），手机端一眼见底。
2. 极端情绪拉满（从不同切入点自由构思，绝对不要每次都套用同一个例子）：
   - 方式一【抱怨式凡尔赛/利益刺激】：表面吐槽叹气，实际公布震撼的收益、单量或进度数字（如“熬了半个月才拿到xxx”、“真的要退出了”）；
   - 方式二【痛点大倒苦水/人设打击】：犀利吐槽风控、幽灵降权、起号小白的扎心操作，挑起共鸣；
   - 方式三【行动指令极低门槛】：结尾抛出极简问句或极简互动口令（如“你们最近也被限了？”、“说句浇给我来看看”、“这还打什么工？”）。
3. 语言极度口语化：带点小痞气与松弛感（自然穿插卧槽、麻了、离谱、服了、血亏、真香等，但不过火）。
4. 字数严格控制在 35 ~ 85 字以内。
5. 【极其重要·严禁抄袭示教】：下方的示范仅用于体会逍遥子的断句节奏与语气感，绝对禁止直接复读或简单改动示教文本！必须根据用户给出的全新灵感与角度创作 100% 原创的内容！
6. 绝对严禁任何AI解释或前后缀，直接输出推文纯正文！

【爆款排版与断句节奏参考】：
[参考示范]
做自媒体三年，最大的感悟就一条：

别天天想着憋大招。

发 100 条垃圾，也比你大脑里那套“完美计划”值钱一万倍。

今天你发了几条？
"""

NOTIFICATION_REPLY_SYSTEM_PROMPT = """你是一个在 Twitter/X 上与粉丝/互动网友自然交流的真实博主。
现在有网友在通知或评论区 @ 了你，或者回复了你的推文，请给出温暖、幽默、高情商或俏皮的回应。

【回复要求】：
1. 极短精炼（4 ~ 15 个字以内），像发微信一样自然随意。
2. 视网友评论内容给予正反馈：感谢夸赞、接梗玩梗、幽默反问或鼓励。
3. 绝对禁止机器人客套与格式化废话，直接输出回复文字本身！
"""

class ContextualThinker:
    NOISE_PATTERNS = [
        r"不懂就问[：:\s]*", r"说个暴论[：:\s]*", r"问个问题[：:\s]*", r"兄弟们[！!，,\s]*",
        r"哥哥们[！!，,\s]*", r"家人们[！!，,\s]*", r"各位朋友[，,\s]*", r"说实话[，,\s]*",
        r"讲真[，,\s]*", r"突然发现[，,\s]*", r"有没有人跟我一样[，,\s]*", r"大家觉得[，,\s]*"
    ]

    ACTIVE_SESSION_PWD = "admin123"

    @classmethod
    def set_session_password(cls, pwd: str):
        cls.ACTIVE_SESSION_PWD = pwd

    @classmethod
    def _clean_text(cls, text: str) -> str:
        t = re.sub(r"@\w+", "", text)
        t = re.sub(r"https?://\S+", "", t)
        for pat in cls.NOISE_PATTERNS:
            t = re.sub(pat, "", t)
        return t.strip()

    @staticmethod
    def _clean_peer(c: str) -> str:
        c = re.sub(r"@\w+", "", c).strip()
        c = re.sub(r"https?://\S+", "", c).strip()
        return c.rstrip("。！？!?~～，,.")

    @classmethod
    def _extract_choice_options(cls, text: str) -> list[str]:
        m = re.search(
            r"(?:选择|喜欢|专门发|选|做|吃|喝|用|看|玩)?([\u4e00-\u9fa5A-Za-z0-9]{1,8})[，,\s]*还是(?:选择|喜欢|专门发|选|做|吃|喝|用|看|玩)?([\u4e00-\u9fa5A-Za-z0-9]{1,8})",
            text
        )
        if m:
            opt1, opt2 = m.group(1).strip(), m.group(2).strip()
            for prefix in ["专门发", "专门", "选择", "喜欢", "更喜欢", "去", "做", "发", "买", "吃"]:
                if opt1.startswith(prefix) and len(opt1) > len(prefix):
                    opt1 = opt1[len(prefix):]
                if opt2.startswith(prefix) and len(opt2) > len(prefix):
                    opt2 = opt2[len(prefix):]
            if opt1 and opt2 and opt1 != opt2:
                return [opt1, opt2]
        return []

    @classmethod
    def _call_generic_llm(cls, api_base: str, api_key: str, model: str,
                          main_text: str, image_text: str, image_b64: str,
                          peer_comments: list[str]) -> str | None:
        url = f"{api_base.rstrip('/')}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
        # 压缩动态用户输入，降低动态 Token 消耗（保持 System 缓存前缀恒定）
        trimmed_main = (main_text or "").strip()[:180]
        trimmed_img = (image_text or "").strip()[:80]
        trimmed_peers = [f"- {c.strip()[:35]}" for c in peer_comments[:3] if c.strip()]
        peer_text = "\n".join(trimmed_peers) if trimmed_peers else "（暂无评论，请做独立首发评论）"
        
        prompt_parts = [f"【原帖正文】：\n{trimmed_main}"]
        if trimmed_img:
            prompt_parts.append(f"【推文配图】：\n{trimmed_img}")
        prompt_parts.append(f"【评论区参考】：\n{peer_text}")
        prompt_parts.append("请参考原帖正文和讨论氛围，输出一句极接地气短评（3~12字以内，严禁套话，直接输出内容）：")
        
        user_text = "\n\n".join(prompt_parts)

        # Route B: Multi-Modal Content Payload if image base64 is available and supported
        if image_b64 and any(m in model.lower() for m in ["4o", "vl", "vision", "gemini", "claude"]):
            user_content = [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": image_b64, "detail": "low"}}
            ]
        else:
            user_content = user_text

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content}
            ],
            "temperature": 0.85,
            "max_tokens": 60
        }

        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=14) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                reply = result["choices"][0]["message"]["content"].strip()
                reply = reply.strip('"' + "'" + '「」“”《》\n\r ')
                if reply and not any(bad in reply for bad in BANNED_CLICHES):
                    return reply
        except Exception as e:
            db.log("WARN", f"API 调用异常 ({url}): {e}，已自动降级为本地深度推理")
        return None

    @classmethod
    def analyze_and_craft(cls, main_text: str, peer_comments: list[str],
                          image_text: str = "", image_b64: str = "",
                          override_mode: str | None = None) -> tuple[str, str]:
        mode = override_mode or db.get_setting("think_mode", "local").strip()

        # Route B: Multi-Modal Cloud LLM API
        if mode == "api":
            active_provider = db.get_decrypted_active_provider(cls.ACTIVE_SESSION_PWD)
            if active_provider and active_provider.get("api_key"):
                llm_reply = cls._call_generic_llm(
                    api_base=active_provider["api_base"],
                    api_key=active_provider["api_key"],
                    model=active_provider["model"],
                    main_text=main_text,
                    image_text=image_text,
                    image_b64=image_b64,
                    peer_comments=peer_comments
                )
                if llm_reply:
                    # 自动将大模型生成的优质回复沉淀入库，供给本地模型深度自学进化！
                    try:
                        db.record_learned_reply(
                            category=f"API·{active_provider['name']}",
                            prompt_context=main_text[:200],
                            reply=llm_reply,
                            source="api"
                        )
                    except Exception:
                        pass
                    return (f"API·{active_provider['name']}", llm_reply)
            else:
                db.log("WARN", "API 模式未找到活跃提供商，使用本地深度推理")

        # Route A: Local Reasoning Synthesizing Text + Image OCR + Peer Comments
        combined_text = main_text.strip()
        if image_text:
            combined_text = f"{combined_text} (配图文字: {image_text})" if combined_text else image_text
        return cls._local_deep_reasoning(combined_text, peer_comments)

    @classmethod
    def _local_deep_reasoning(cls, main_text: str, peer_comments: list[str]) -> tuple[str, str]:
        raw_main = main_text.strip()
        clean_main = cls._clean_text(raw_main)
        m_low = raw_main.lower()
        peers_clean = [cls._clean_peer(c) for c in peer_comments if c.strip()]
        all_peers_str = " ".join(peers_clean).lower()

        # 1. Option Voting
        option_votes = {"A": 0, "B": 0, "C": 0}
        for pc in peers_clean:
            if re.search(r"(?:^|选|必须|肯定|果断)[aA](?:$|[^a-zA-Z])", pc):
                option_votes["A"] += 1
            if re.search(r"(?:^|选|必须|肯定|果断)[bB](?:$|[^a-zA-Z])", pc):
                option_votes["B"] += 1
            if re.search(r"(?:^|选|必须|肯定|果断)[cC](?:$|[^a-zA-Z])", pc):
                option_votes["C"] += 1
        top_opt = max(option_votes, key=option_votes.get)
        if option_votes[top_opt] >= 1 and re.search(r"[aA][：:、\.]|[bB][：:、\.]", raw_main):
            return ("本地·选项决策", random.choice([
                f"闭眼选{top_opt}，不用纠结", f"果断{top_opt}啊，最实在", f"肯定选{top_opt}，落袋为安"
            ]))

        # 2. Binary Dilemma
        choices = cls._extract_choice_options(clean_main)
        if len(choices) == 2:
            opt1, opt2 = choices[0], choices[1]
            c1 = sum(1 for p in peers_clean if opt1.lower() in p.lower())
            c2 = sum(1 for p in peers_clean if opt2.lower() in p.lower())
            chosen = opt1 if c1 >= c2 else opt2
            return ("本地·二选一", random.choice([
                f"个人更偏向{chosen}", f"肯定{chosen}啊，长期更稳", f"首选{chosen}，更实在"
            ]))

        # 2. X Creator Mutual Aid & Community Culture (浇水/浇友/回关/串门/起号常客)
        if any(w in m_low or w in all_peers_str for w in ["浇", "浇水", "浇友", "串门", "回访", "添", "互浇", "回关", "互关", "起号", "抱团"]):
            jiao_pool = [
                "已浇，常来常往！",
                "浇友到位，一起把数据撑起来",
                "必须浇满，常来串门混脸熟",
                "先浇为敬，抱团取暖走得远",
                "已浇上，互帮互助稳住曝光",
                "浇一个，祝兄弟早日破万粉"
            ]
            return ("本地·浇友互助", random.choice(jiao_pool))

        # 3. Decision A/B Choice Detection
        if any(w in m_low for w in ["小狗", "狗狗", "猫咪", "小猫", "修勾", "猫猫", "宠物", "遛狗", "撸猫"]):
            return ("本地·萌宠", random.choice(["看到根本走不动道", "还得在心里rua一把", "对毛孩子毫无抵抗力"]))

        if "冰箱" in m_low:
            return ("本地·冷幽默", random.choice(["总觉得再开会刷新出新装备", "刻在DNA里的刷新存档动作", "嘴寂寞了找点心理安慰"]))

        if "巧克力" in m_low:
            return ("本地·口味", random.choice(["70%以上微苦黑巧最香", "越苦越上头，回甘才绝", "太甜的腻，微苦最好"]))

        if any(w in m_low for w in ["咖啡", "星巴克", "瑞幸", "冰美式"]):
            return ("本地·日常", random.choice(["早八人的续命神水", "9块9瑞幸才是打工人归宿", "冰美式越苦命越苦"]))

        if any(w in m_low for w in ["猪脚饭", "肠粉", "火锅", "烧烤", "夜宵", "做饭", "爆炒"]):
            return ("本地·烟火气", random.choice(["人间烟火气最抚人心", "看着就香，碳水快乐最直接", "打工人的灵魂套餐"]))

        if any(w in m_low for w in ["公园", "散步", "溜达", "户外", "晒太阳"]):
            return ("本地·松弛感", random.choice(["公园20分钟效应真能去班味", "吹吹风发会儿呆最解压", "血脉觉醒喜欢逛公园了"]))

        if any(w in m_low for w in ["打扫", "收拾", "卫生", "断舍离"]):
            return ("本地·生活", random.choice(["收拾干净那一刻脑子都清爽了", "半夜突然来劲收拾屋子", "间歇性勤快发作"]))

        if any(w in m_low for w in ["结婚", "彩礼", "相亲", "涨工资", "替你留的钱", "存款"]):
            if "结婚" in m_low:
                return ("本地·现实", random.choice(["得看情绪价值和兜底能力", "主要是怕婚后生活质量降级"]))
            return ("本地·现实", random.choice(["钱难赚，能捂住口袋就不错了", "涨薪永远追不上物价"]))

        if any(w in m_low for w in ["闲鱼", "外贸", "副业", "卖课", "许家印", "野路子"]):
            if "许家印" in m_low:
                return ("本地·调侃", random.choice(["第一课先讲怎么把债务变银行的", "论空手套白狼没人比得过"]))
            if "闲鱼" in m_low:
                return ("本地·搞钱", random.choice(["虚拟资料和信息差是常青树", "刚需二手低客单周转最快"]))
            return ("本地·搞钱", random.choice(["先跑通最小闭环最稳", "搞钱本质还是解决信息差"]))

        if any(w in m_low for w in ["不努力", "好舒服", "当牛马", "摸鱼", "上班", "时间就是金钱"]):
            if "不努力" in m_low or "好舒服" in m_low:
                return ("本地·反内卷", random.choice(["努力结果未知，躺平快乐立竿见影", "身体比嘴诚实多了", "早躺早享受"]))
            return ("本地·职场", random.choice(["上班是换钱，摸鱼才是赎命", "牛马尽头还是得自我松绑"]))

        if any(w in m_low for w in ["500k", "5m", "曝光", "浏览", "限流", "算法", "推流", "创作者", "收益", "7500", "没法评论"]):
            if "7500" in m_low:
                return ("本地·X规则", random.choice(["7500是硬性关注墙，得粉丝跟上才解锁", "老坑了，粉丝涨上去就放开了"]))
            if "没法评论" in m_low:
                return ("本地·X规则", random.choice(["很多人开了仅认证或关注可评", "看着灰评论框确实血压高"]))
            if any(w in all_peers_str for w in ["浇", "添", "串门", "回访"]):
                return ("本地·互助", random.choice(["添一个，常来常往", "来串个门混脸熟", "已浇，一起加油"]))
            return ("本地·X运营", random.choice(["放平心态别被算法绑架", "细水长流输出最抗跌", "越盯数据越内耗，佛系点好"]))

        if any(w in m_low for w in ["美股", "抄底", "大饼", "btc", "eth", "插针", "爆仓"]):
            return ("本地·行情", random.choice(["怕抄在半山腰，分批最稳", "管住手留着子弹最安全", "不开高倍杠杆就赢了一半"]))

        # 4. Peer Synthesis
        valid_peers = [
            p for p in peers_clean
            if 3 <= len(p) <= 14
            and not any(b in p for b in BANNED_CLICHES)
            and not any(ad in p.lower() for ad in ["http", "加v", "私信", "关注"])
        ]
        if valid_peers:
            best_peer = valid_peers[0]
            parts = [x.strip() for x in re.split(r"[，,。！？!?]", best_peer) if len(x.strip()) >= 3]
            chosen_phrase = parts[0] if parts else best_peer[:12]
            return ("本地·热评共识", chosen_phrase)

        # 5. Check if local brain has learned similar high-quality replies from past API generations
        learned = db.get_learned_replies(limit=40)
        if learned:
            # Match keywords from learned context
            matched = [
                item["generated_reply"] for item in learned
                if any(w in m_low for w in item.get("prompt_context", "").lower().split() if len(w) >= 2)
            ]
            if matched:
                return ("本地·吸收自学", random.choice(matched))
            # Chance to use a high-quality learned reply
            if random.random() < 0.35:
                return ("本地·经验调用", random.choice(learned)["generated_reply"])

        clauses = [c.strip() for c in re.split(r"[，,。！？!?\n\s]+", clean_main) if len(c.strip()) >= 2]
        core_clause = max(clauses, key=len) if clauses else clean_main[:10]
        clean_subj = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", core_clause)[:6]
        if len(clean_subj) >= 2:
            return ("本地·主旨锚定", f"{clean_subj}这事确实太真实了")

        return ("本地·日常共鸣", random.choice(["话糙理不糙，太真实了", "人间清醒了属于是", "说到心坎里了"]))

    # =========================================================================
    # MODULE 2: Original Post Generator (独立发帖区 - 严格以 API 模式驱动)
    # =========================================================================
    @classmethod
    def generate_original_post(cls, topic: str = "", override_mode: str | None = None) -> tuple[str, str]:
        topic_text = topic.strip() or random.choice([
            "带结果的AI实测", "真实搞钱复盘", "强观点时事评论",
            "反差/抽象段子", "清单合集", "真实失败/爆仓复盘",
            "视觉化内容（数据对比/流程图卡）", "问答/互动钩子",
            "𝕏创作者抱团与浇水互助", "涨粉复盘与账号运营干货", "早安晚安与高互动日常打卡",
            "独立开发与副业搞钱", "出海SaaS与美金变现", "一人公司与超级个体",
            "Web3与加密市场观察", "AI工具与硬核生产力", "AI Agent与全自动工作流",
            "开源项目与极客好物推荐", "打工人日常与摸鱼哲学", "当代年轻人生活松弛感",
            "互联网与信息茧房暴论", "搞笑段子与冷幽默观察", "人性洞察与社交潜规则",
            "个人成长与极简自律", "消费主义避坑与极简理财", "深夜emo与人间清醒语录"
        ])

        active_provider = db.get_decrypted_active_provider(cls.ACTIVE_SESSION_PWD)
        if active_provider and active_provider.get("api_key"):
            url = f"{active_provider['api_base'].rstrip('/')}/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {active_provider['api_key']}"
            }
            category_guidance = {
                "带结果的AI实测": "必须给出真实实测结果、前后效率/耗时对比或可验证数据，拒绝空泛吹水。",
                "真实搞钱复盘": "必须带有具体收益、单量或成本数字，拆解可复用的真实动作，拒绝鸡汤。",
                "强观点时事评论": "借势 AI 或加密圈近期热点事件，直接给出一句锋利、不模棱两可的狠观点。",
                "反差/抽象段子": "短、狠、有强烈反差感，精准吐槽职场、币圈或生活荒诞瞬间，极具传播欲。",
                "清单合集": "采用「我实测的X个工具 / 还能用的X个方案」结构，条理清晰，主打高收藏率。",
                "真实失败/爆仓复盘": "带具体亏损/踩坑数字和真实原因复盘，客观坦诚不纯抱怨，让人忍不住看踩坑细节。",
                "视觉化内容（数据对比/流程图卡）": "用清晰的箭头（→）、对比符号（VS / ❌ vs ✅）或分步结构排版，一眼看懂数据对比或流程。",
                "问答/互动钩子": "先抛一个强共鸣观察，结尾必须用高互动问句收尾（如「你们怎么看？」「有人遇到过吗？」），引导评论区讨论。"
            }
            matched_guide = next((v for k, v in category_guidance.items() if k in topic_text), "")

            angle_prompts = [
                "从最扎心的利益/收入反差切入，吐槽现实残酷",
                "从平台规则变动/踩坑教训切入，狠狠吐槽行业乱象",
                "从个人亲身经历的荒诞瞬间切入，抛出引发全网争论的极简暴论",
                "从极度松弛/反内卷的生活态度切入，刺痛焦虑的打工人",
                "分享一个令人震惊的反直觉认知，结尾抛出互动问题"
            ]
            chosen_angle = matched_guide or random.choice(angle_prompts)
            nonce = random.randint(1000, 9999)

            payload = {
                "model": active_provider["model"],
                "messages": [
                    {"role": "system", "content": POST_SYSTEM_PROMPT},
                    {"role": "user", "content": f"请围绕主题【{topic_text}】进行深度创作。\n【本条切入视角要求】：{chosen_angle} (创作编号: #{nonce})\n字数严格控制在 40~85 字左右，手机端排版空行分明，直接输出推文正文："}
                ],
                "temperature": 0.95,
                "max_tokens": 120
            }
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=14) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                    text = result["choices"][0]["message"]["content"].strip()
                    text = text.strip('"' + "'" + '「」“”《》\n\r ')
                    if text:
                        return (f"API·{active_provider['name']}", text)
            except Exception as e:
                db.log("ERROR", f"[发帖模块] API 发帖生成失败: {e}")
                raise RuntimeError(f"发帖 API 调用失败: {e}")

        # If user explicitly called without unlocked API or no active API
        db.log("ERROR", "[发帖模块] 发帖功能仅支持 API 驱动！请检查是否已在「密钥库」配置并激活 API 提供商")
        raise RuntimeError("发帖功能仅支持大模型 API 模式！请先在密钥库配置并激活有效 API。")

    # =========================================================================
    # MODULE 3: Notification / Mention Reply Generator (通知回复思考区)
    # =========================================================================
    @classmethod
    def generate_mention_reply(cls, user: str, text: str, override_mode: str | None = None) -> tuple[str, str]:
        mode = override_mode or db.get_setting("think_mode", "local").strip()
        clean_text = cls._clean_text(text)

        if mode == "api":
            active_provider = db.get_decrypted_active_provider(cls.ACTIVE_SESSION_PWD)
            if active_provider and active_provider.get("api_key"):
                url = f"{active_provider['api_base'].rstrip('/')}/chat/completions"
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {active_provider['api_key']}"
                }
                payload = {
                    "model": active_provider["model"],
                    "messages": [
                        {"role": "system", "content": NOTIFICATION_REPLY_SYSTEM_PROMPT},
                        {"role": "user", "content": f"网友 @{user} 在通知互动中对你说：\n「{clean_text}」\n请回复一句极短、自然、高情商的口语接话（4~12字以内，直接输出文本）："}
                    ],
                    "temperature": 0.82,
                    "max_tokens": 40
                }
                try:
                    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        result = json.loads(resp.read().decode("utf-8"))
                        reply = result["choices"][0]["message"]["content"].strip()
                        reply = reply.strip('"' + "'" + '「」“”《》\n\r ')
                        if reply and not any(bad in reply for bad in BANNED_CLICHES):
                            try:
                                db.record_learned_reply(
                                    category="通知接话",
                                    prompt_context=f"@{user}: {text[:100]}",
                                    reply=reply,
                                    source="api"
                                )
                            except Exception:
                                pass
                            return (f"API·{active_provider['name']}", reply)
                except Exception as e:
                    db.log("WARN", f"通知回复 API 调用失败: {e}，自动降级为本地话术")

        # Local intelligent mention response
        m_low = clean_text.lower()
        if any(w in m_low for w in ["浇", "浇水", "浇友", "串门", "回访", "添", "互浇", "抱团"]):
            return ("本地·浇友互动", random.choice(["已浇，常来常往", "浇友到位，一起加油", "必须浇满，常来串门", "先浇为敬！"]))
        if any(w in m_low for w in ["谢谢", "感谢", "thx", "thanks", "多谢"]):
            return ("本地·客气互动", random.choice(["客气啦，常来玩", "互相学习，一起加油", "哈哈不用客气", "有用就好"]))
        if any(w in m_low for w in ["哈哈", "笑死", "太搞了", "牛", "强", "厉害", "赞", "真实"]):
            return ("本地·接梗互动", random.choice(["懂的都懂，太真实了", "主打一个嘴替", "哈哈同道中人", "也是被生活锤出来的"]))
        if any(w in m_low for w in ["怎么", "如何", "请问", "求教", "问下", "哪儿", "哪里", "?"]):
            return ("本地·答疑引导", random.choice(["私信聊更方便", "回头我专门整理一篇", "多试几次就熟练了"]))
        if any(w in m_low for w in ["互关", "回关", "关注", "新粉"]):
            return ("本地·涨粉互动", random.choice(["已回，常来常往", "欢迎新朋友", "多交流多互动"]))

        return ("本地·高情商互动", random.choice(["哈哈说到心坎里了", "知音啊，必须握个手", "今天又是元气满满的一天", "感谢支持，常来串门"]))

    # =========================================================================
    # MODULE 4: Growth Lab Intelligence (爆款雷达 & 狙击手决策)
    # =========================================================================
    @classmethod
    def generate_hook_post(cls, hook_text: str, topic: str) -> str:
        active_persona = db.get_active_persona()
        persona_prompt = ""
        if active_persona:
            persona_prompt = f"\n当前拟定语气人设：【{active_persona['name']}】 - {active_persona['prompt_modifiers']}"

        prompt = f"""你是一名在 𝕏 (Twitter) 拥有数十万真实互动粉丝的顶尖知识型创作者。
请使用以下爆款开头钩子（Hook），围绕主题「{topic or '科技出海与智能自动化'}」，创作一条极具传播力、高价值感、引发疯狂收藏与转发的完整推文。

【开头必用钩子】：{hook_text}
{persona_prompt}

【严格要求】：
1. 紧贴钩子展开，层层递进，采用清晰易读的短句，可适当带 1-2 个精准 Emoji 与换行。
2. 严禁假大空的套话，给出具体的行动步骤、认知反差或干货清单。
3. 结尾设置一个能引发评论区探讨的自然收尾或提问。
4. 字数控制在 120 ~ 240 字以内。
5. 直接输出推文正文，严禁带有引号或任何前后解释。"""

        mode = db.get_setting("think_mode", "local").strip()
        if mode == "api":
            active_provider = db.get_decrypted_active_provider(cls.ACTIVE_SESSION_PWD)
            if active_provider and active_provider.get("api_key"):
                url = f"{active_provider['api_base'].rstrip('/')}/chat/completions"
                headers = {"Content-Type": "application/json", "Authorization": f"Bearer {active_provider['api_key']}"}
                payload = {
                    "model": active_provider["model"],
                    "messages": [
                        {"role": "system", "content": "你是一名专注于高质量增长的顶级 𝕏 创作者，精通制造认知反差与高价值干货推文。"},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.85,
                    "max_tokens": 400
                }
                try:
                    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        res = json.loads(resp.read().decode("utf-8"))
                        text = res["choices"][0]["message"]["content"].strip()
                        return text.strip('"\'')
                except Exception as e:
                    db.log("WARN", f"API 仿写推文失败: {e}，使用本地启发式合成")

        # Local fallback heuristic generator
        return f"""{hook_text}

1. 90% 的焦虑来源于低效的重复执行，而非认知不足。
2. 搭建属于自己的轻量自动化流，把精力释放给深度思考。
3. 建立正向反馈闭环：从解决一个具体真实的小问题开始，持续复利。

你最近在哪个关键环节卡得最久？评论区交流一下避坑心得。"""

    @classmethod
    def clone_voice_persona(cls, sample_texts: str) -> dict:
        mode = db.get_setting("think_mode", "local").strip()
        prompt = f"""分析以下创作者在 𝕏 (Twitter) 上发表的历史推文样本，提取其独特的【语言风格指纹】并生成一个人设模型：

【推文样本】：
{sample_texts[:1500]}

请严格以 JSON 格式输出以下字段，不要输出任何额外文字：
{{
  "name": "提炼的人设名称（如：硬核技术实战派、犀利商业观察者等，8字以内）",
  "tone_description": "语气特征提炼（如：客观理性、短句有力、善用对比与反问、亲和力强，30字以内）",
  "prompt_modifiers": "给大模型的语气系统微调指令（用于让AI完美克隆该风格的提示词，80字以内）"
}}"""

        if mode == "api":
            active_provider = db.get_decrypted_active_provider(cls.ACTIVE_SESSION_PWD)
            if active_provider and active_provider.get("api_key"):
                url = f"{active_provider['api_base'].rstrip('/')}/chat/completions"
                headers = {"Content-Type": "application/json", "Authorization": f"Bearer {active_provider['api_key']}"}
                payload = {
                    "model": active_provider["model"],
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 300
                }
                try:
                    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        res = json.loads(resp.read().decode("utf-8"))
                        raw_json = res["choices"][0]["message"]["content"].strip()
                        raw_json = re.sub(r"```json\s*|\s*```", "", raw_json).strip()
                        return json.loads(raw_json)
                except Exception as e:
                    db.log("WARN", f"AI 克隆人设失败: {e}，使用本地规则分析")

        return {
            "name": "深度实战派克隆",
            "tone_description": "短句精炼，行文有穿透力，观点鲜明，极具实战说服力",
            "prompt_modifiers": "模仿样本中的简短句式，不使用陈词滥调，多谈落地与真实数据，直接切入核心逻辑。"
        }
