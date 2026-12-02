
import os
import re
import uuid
import hmac

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI


# ==========================================
# 1. 基础配置与访问验证
# ==========================================

load_dotenv()

st.set_page_config(
    page_title="AI游戏叙事助手",
    page_icon="🎮",
    layout="wide"
)

# 每个会话最多生成次数
MAX_GENERATIONS = 5


def get_config(name):
    """优先读取 Streamlit Cloud Secrets，其次读取本地环境变量。"""
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None

    if value:
        return str(value)

    return os.getenv(name, "")


api_key = get_config("DEEPSEEK_API_KEY")
invite_code = get_config("INVITE_CODE")

st.title("🎮 AI 游戏叙事助手")
st.caption("游戏 NPC 对话生成与叙事辅助工具")

if not api_key:
    st.error("未配置 DeepSeek API Key，请检查服务器 Secrets 或本地 .env 文件。")
    st.stop()

if not invite_code:
    st.error("网站尚未配置邀请码，请联系管理员。")
    st.stop()


# ==========================================
# 2. 邀请码验证
# ==========================================

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if not st.session_state.authenticated:

    st.subheader("访问验证")
    st.write("本工具采用邀请码访问，请输入有效的邀请码。")

    with st.form("invite_form"):
        entered_code = st.text_input(
            "邀请码",
            type="password",
            placeholder="请输入邀请码"
        )

        submitted = st.form_submit_button(
            "验证并进入",
            use_container_width=True
        )

    if submitted:
        if hmac.compare_digest(entered_code, invite_code):
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("邀请码错误，请重新输入。")

    st.stop()


# ==========================================
# 3. API 客户端
# ==========================================

client = OpenAI(
    api_key=api_key,
    base_url="https://api.deepseek.com"
)


# ==========================================
# 4. 初始化状态
# ==========================================

if "generation_count" not in st.session_state:
    st.session_state.generation_count = 0

if "characters" not in st.session_state:
    st.session_state.characters = [
        {"id": str(uuid.uuid4())}
    ]

if "results" not in st.session_state:
    st.session_state.results = []

if "last_prompt" not in st.session_state:
    st.session_state.last_prompt = ""

if "last_version_count" not in st.session_state:
    st.session_state.last_version_count = 3

if "participant_ids" not in st.session_state:
    st.session_state.participant_ids = [
        item["id"] for item in st.session_state.characters
    ]


# ==========================================
# 5. 侧边栏与退出登录
# ==========================================

with st.sidebar:

    st.success("已通过邀请码验证")

    used_count = st.session_state.generation_count
    remaining_count = MAX_GENERATIONS - used_count

    st.metric(
        "本次会话剩余生成次数",
        f"{remaining_count} / {MAX_GENERATIONS}"
    )

    st.caption(
        "生成次数按 API 调用计算，首次生成和重新生成共用额度。"
    )

    if remaining_count <= 0:
        st.warning("本次会话的生成次数已用完。")

    if st.button("退出登录"):
        st.session_state.authenticated = False
        st.rerun()


# ==========================================
# 6. 多角色管理
# ==========================================

st.header("一、角色设定")

st.caption(
    "可以自由添加多个角色。每个角色拥有独立的设定文本，"
    "不需要按照固定项目填写。"
)

if st.button("＋ 添加角色", use_container_width=True):

    new_id = str(uuid.uuid4())

    st.session_state.characters.append(
        {"id": new_id}
    )

    st.session_state.participant_ids.append(new_id)

    st.rerun()


for index, character_data in enumerate(
    st.session_state.characters
):

    character_id = character_data["id"]

    with st.container(border=True):

        col1, col2 = st.columns([5, 1])

        with col1:
            st.markdown(f"**角色 {index + 1}**")

        with col2:

            delete_clicked = st.button(
                "删除",
                key=f"delete_{character_id}",
                use_container_width=True
            )

        if delete_clicked:

            st.session_state.characters = [
                item
                for item in st.session_state.characters
                if item["id"] != character_id
            ]

            st.session_state.participant_ids = [
                item
                for item in st.session_state.participant_ids
                if item != character_id
            ]

            st.rerun()

        st.text_input(
            "角色名称",
            placeholder="例如：市谷有咲",
            key=f"name_{character_id}"
        )

        st.text_area(
            "角色设定（自由描述）",
            placeholder=(
                "可以描述角色的性格、背景、行为习惯、"
                "语言风格、人物关系、行为边界等。\n\n"
                "不需要逐项填写，可以自由组织语言，"
                "也可以直接粘贴完整的人物档案。"
            ),
            height=150,
            key=f"description_{character_id}"
        )


# ==========================================
# 7. 参与角色与主要角色
# ==========================================

st.subheader("对话角色选择")

character_ids = [
    item["id"] for item in st.session_state.characters
]

st.session_state.participant_ids = [
    item
    for item in st.session_state.participant_ids
    if item in character_ids
]

character_names = {}

for index, character_id in enumerate(character_ids):

    name = st.session_state.get(
        f"name_{character_id}", ""
    ).strip()

    character_names[character_id] = (
        name if name else f"未命名角色 {index + 1}"
    )


if character_ids:

    selected_ids = st.multiselect(
        "选择参与本次对话的角色",
        options=character_ids,
        default=st.session_state.participant_ids,
        format_func=lambda x: character_names[x],
        key="participant_selector"
    )

    st.session_state.participant_ids = selected_ids

    if selected_ids:

        if (
            "main_character_id" not in st.session_state
            or st.session_state.main_character_id not in selected_ids
        ):
            st.session_state.main_character_id = selected_ids[0]

        st.selectbox(
            "主要表现角色",
            options=selected_ids,
            format_func=lambda x: character_names[x],
            key="main_character_id"
        )

    else:
        st.warning("请至少选择一个参与对话的角色。")

else:
    st.warning("目前没有角色，请先添加角色。")


# ==========================================
# 8. 剧情设定
# ==========================================

st.divider()
st.header("二、剧情设定")

scene = st.text_area(
    "当前场景",
    placeholder="描述对话发生的地点、时间、环境和现场情况。",
    height=100
)

event_background = st.text_area(
    "事件背景",
    placeholder="描述对话发生之前的事件，以及角色已经知道的信息。",
    height=100
)

dialogue_goal = st.text_input(
    "对话目的",
    placeholder="例如：拒绝请求，同时透露一条重要线索。"
)

required_information = st.text_area(
    "必须传达的信息",
    placeholder="本段对话必须包含哪些信息？没有则留空。",
    height=80
)

hidden_information = st.text_area(
    "隐藏信息与潜台词",
    placeholder="有哪些信息不能直接说出？角色是否有所隐瞒？没有则留空。",
    height=80
)

ending_state = st.text_area(
    "对话结束状态",
    placeholder="对话结束后，剧情应该推进到什么状态？没有则留空。",
    height=80
)


# ==========================================
# 9. 生成参数
# ==========================================

st.divider()
st.header("三、生成控制")

col1, col2 = st.columns(2)

with col1:

    target_length = st.number_input(
        "目标字数",
        min_value=50,
        max_value=2000,
        value=300,
        step=50,
        help="每个版本的目标字数，不包含版本标题。"
    )

    version_count = st.selectbox(
        "生成版本数量",
        options=[2, 3],
        index=1,
        key="version_count_selector"
    )

with col2:

    emotion_level = st.select_slider(
        "情绪表现强度",
        options=["克制", "适中", "强烈"],
        value="适中"
    )

    action_level = st.select_slider(
        "动作与神态描写",
        options=["少量", "适中", "丰富"],
        value="适中"
    )

    dialogue_level = st.select_slider(
        "台词与叙述比例",
        options=["以台词为主", "均衡", "以叙述为主"],
        value="以台词为主"
    )


# ==========================================
# 10. 每个版本独立选择风格
# ==========================================

st.subheader("各版本叙事风格")

st.caption(
    "每个版本都有独立的风格选择框。"
    "可以为不同版本选择不同风格，也可以选择相同风格。"
)

style_options = [
    "自然日常",
    "轻松幽默",
    "戏剧化",
    "严肃克制",
    "悬疑紧张",
    "温情细腻",
    "自定义"
]

version_labels = ["一", "二", "三"]

version_styles = []
version_custom_styles = []

style_columns = st.columns(version_count)

for index in range(version_count):

    with style_columns[index]:

        st.markdown(f"**版本{version_labels[index]}**")

        selected_style = st.selectbox(
            f"选择版本{version_labels[index]}的叙事风格",
            options=style_options,
            index=0,
            key=f"independent_style_{index}"
        )

        version_styles.append(selected_style)

        if selected_style == "自定义":

            custom_style = st.text_input(
                f"版本{version_labels[index]}的自定义风格",
                placeholder="例如：黑色幽默、冷峻现实主义",
                key=f"independent_custom_style_{index}"
            )

        else:
            custom_style = ""

        version_custom_styles.append(custom_style)


custom_requirements = st.text_area(
    "额外创作要求",
    placeholder=(
        "可以填写任何额外要求，例如：\n"
        "避免使用某些词语；\n"
        "不要让角色主动透露某条线索；\n"
        "减少旁白；\n"
        "让角色表现得更加不坦率。"
    ),
    height=120
)


# ==========================================
# 11. 构建提示词
# ==========================================

def build_prompt():

    selected_ids = st.session_state.participant_ids

    if not selected_ids:
        return None

    if not dialogue_goal.strip():
        return None

    if not scene.strip():
        return None

    if not any(
        st.session_state.get(f"name_{item}", "").strip()
        for item in selected_ids
    ):
        return None

    # 收集所有角色资料
    role_information = []

    for index, item in enumerate(st.session_state.characters):

        character_id = item["id"]

        name = st.session_state.get(
            f"name_{character_id}", ""
        ).strip()

        description = st.session_state.get(
            f"description_{character_id}", ""
        ).strip()

        status = (
            "参与本次对话"
            if character_id in selected_ids
            else "不直接参与本次对话，可作为背景关系参考"
        )

        role_information.append(
            f"""
角色 {index + 1}：
名称：{name if name else "未命名"}
参与状态：{status}
角色设定：
{description if description else "用户未提供更多设定。不得擅自补充未经确认的角色事实。"}
"""
        )

    roles_text = "\n".join(role_information)

    # 主要角色
    main_id = st.session_state.main_character_id
    main_name = character_names[main_id]

    # 实际参与对话的角色
    active_names = [
        character_names[item]
        for item in selected_ids
    ]

    # 为每个版本单独构建风格说明
    version_directions = []
    output_titles = []

    for index in range(version_count):

        selected_style = version_styles[index]
        custom_style = version_custom_styles[index].strip()

        if selected_style == "自定义":
            actual_style = custom_style if custom_style else "自然日常"
        else:
            actual_style = selected_style

        version_directions.append(
            f"""
版本{version_labels[index]}：
叙事风格：{actual_style}

请让这一风格实际体现在：
- 台词的语言特点和表达方式
- 角色之间的互动方式
- 情绪变化和表达程度
- 对话节奏及叙事结构

不能只在标题中标注风格名称。
"""
        )

        output_titles.append(
            f"【版本{version_labels[index]}：{actual_style}】"
        )

    directions_text = "\n".join(version_directions)
    titles_text = "\n".join(output_titles)

    prompt = f"""
你是一名具有商业游戏项目经验的专业游戏文案策划。
你的任务是根据用户提供的角色资料和剧情要求，创作高质量的游戏对话文本。

====================
一、角色资料
====================

{roles_text}

实际参与对话的角色：
{", ".join(active_names)}

主要表现角色：
{main_name}

角色设定使用规则：

1. 用户提供的角色资料是创作依据，不得擅自改变。
2. 用户可以自由组织角色设定，不要求必须包含性格、背景、语言习惯等所有项目。
3. 不得将未提供的信息当作已经确定的事实。
4. 不得为了让角色设定看起来完整而自行补充重要经历、人物关系或世界观。
5. 可以根据已有资料进行合理的文学性表达，但必须区分合理推断与既定事实。
6. 不同角色必须保持独立的语言习惯、行为逻辑和人物特征。
7. 角色之间的关系应影响对话方式，不能让所有角色使用相同的表达风格。

====================
二、剧情资料
====================

当前场景：
{scene}

事件背景：
{event_background if event_background.strip() else "未特别指定"}

对话目的：
{dialogue_goal}

必须传达的信息：
{required_information if required_information.strip() else "未特别指定"}

隐藏信息与潜台词：
{hidden_information if hidden_information.strip() else "未特别指定"}

对话结束状态：
{ending_state if ending_state.strip() else "由对话目的和情境自然决定"}

剧情处理规则：

1. 对话必须服务于明确的剧情目的。
2. 不得遗漏用户指定的必要信息。
3. 隐藏信息应通过暗示、回避、反应或其他合理方式表现，不得直接泄露。
4. 对话必须具有合理的交流逻辑和因果关系。
5. 不得让角色无缘无故透露自己不应该知道的信息。
6. 不得擅自改变事件背景和既定剧情。
7. 让对话推动人物关系、传递信息或推进剧情，避免无意义的闲聊。

====================
三、共同生成参数
====================

每个版本的目标字数：
约 {target_length} 字。

字数要求：
尽量控制在目标字数的上下 10% 范围内。
以中文字符及有意义的文字内容为主要统计依据。
标点、空格和版本标题不计入目标字数。
不得为了凑字数重复内容，也不得为了缩短文本而省略必要信息。

情绪表现强度：
{emotion_level}

动作与神态描写：
{action_level}

台词与叙述比例：
{dialogue_level}

额外创作要求：
{custom_requirements if custom_requirements.strip() else "无"}

====================
四、各版本独立风格要求
====================

{directions_text}

版本差异要求：

1. 每个版本必须严格遵循自己指定的叙事风格。
2. 不同版本应在语言策略、人物互动、情绪处理或叙事节奏上体现风格差异。
3. 如果多个版本选择相同风格，也应尝试采用不同的具体表达和叙事处理方式。
4. 不得为了制造差异而改变角色设定、核心事件、必要信息和对话结束状态。
5. 不得只替换词语或调整句式来制造版本差异。
6. 不得将某一个版本的风格错误地应用到其他版本。

====================
五、文本质量要求
====================

1. 人物性格应通过语言、动作和反应自然体现，不要直接介绍人物性格。
2. 对话必须符合人物身份、关系和当前情境。
3. 避免套路化台词、重复表达和机械式的情绪描写。
4. 避免所有角色都使用相同的语气、句式和口癖。
5. 避免过度使用省略号、感叹号和无意义的停顿。
6. 动作描写必须具有叙事价值，不要为每一句台词添加动作。
7. 不要用旁白反复解释台词已经表达的情绪。
8. 避免空洞、刻意文学化或过度修饰的表达。
9. 注意信息密度，避免让角色长篇大论地解释背景。
10. 保持人物行为的连续性，不能为了制造冲突而突然改变性格。
11. 对话应当具有自然的节奏，允许打断、沉默、回避和言外之意。
12. 输出应符合实际游戏文本的使用需求，而非小说式的无限扩写。

====================
六、输出格式
====================

请严格按照以下格式输出：

{titles_text}

每个标题下方写出对应的完整对话内容。

必须按照指定顺序输出全部版本，不得遗漏。
不要输出创作思路、分析过程、评价或其他无关说明。
只输出最终对话文本。
"""

    return prompt


# ==========================================
# 12. 生成与解析
# ==========================================

def parse_results(content):

    pattern = r"【版本[一二三123][^】]*】"

    matches = list(re.finditer(pattern, content))

    results = []

    if not matches:
        return [
            {
                "title": "生成结果",
                "content": content.strip()
            }
        ]

    for index, match in enumerate(matches):

        start = match.end()

        if index + 1 < len(matches):
            end = matches[index + 1].start()
        else:
            end = len(content)

        body = content[start:end].strip()

        results.append(
            {
                "title": match.group().strip("【】"),
                "content": body
            }
        )

    return results


def generate_dialogue(prompt, count):

    # 再次检查次数，防止绕过按钮禁用状态
    if st.session_state.generation_count >= MAX_GENERATIONS:

        st.error(
            f"本次会话最多只能生成 {MAX_GENERATIONS} 次，"
            "当前次数已经用完。"
        )
        return

    # 在发起 API 请求前计数，避免失败请求不计入额度
    st.session_state.generation_count += 1

    try:

        with st.spinner("AI 正在创作，请稍候……"):

            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一名专业的商业游戏叙事策划。"
                            "严格遵循用户提供的角色、剧情和文本要求。"
                        )
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.85
            )

            content = response.choices[0].message.content

            if not content:
                st.error("模型没有返回有效内容，请重新尝试。")
                return

            results = parse_results(content)

            if len(results) != count:
                st.warning(
                    f"模型返回了 {len(results)} 个版本，"
                    f"预期为 {count} 个。请检查生成结果。"
                )

            st.session_state.results = results
            st.session_state.last_prompt = prompt
            st.session_state.last_version_count = count

    except Exception as e:

        st.error(f"生成失败：{e}")


# ==========================================
# 13. 生成按钮
# ==========================================

st.divider()
st.header("四、生成对话")

used_count = st.session_state.generation_count
remaining_count = MAX_GENERATIONS - used_count

st.caption(
    f"本次会话已使用 {used_count}/{MAX_GENERATIONS} 次生成额度，"
    f"剩余 {remaining_count} 次。"
)

limit_reached = remaining_count <= 0

if limit_reached:
    st.warning(
        "本次会话的生成次数已用完，无法继续调用 API。"
    )

generate_clicked = st.button(
    "✨ 生成 NPC 对话",
    type="primary",
    use_container_width=True,
    disabled=limit_reached
)

if generate_clicked:

    prompt = build_prompt()

    if prompt is None:

        st.warning(
            "请至少添加一个角色，填写参与角色的名称、当前场景和对话目的，"
            "并选择参与对话的角色。"
        )

    else:

        generate_dialogue(
            prompt,
            version_count
        )


# ==========================================
# 14. 展示生成结果
# ==========================================

if st.session_state.results:

    st.divider()
    st.header("五、生成结果")

    results = st.session_state.results

    if len(results) > 1:

        tabs = st.tabs(
            [
                item["title"]
                for item in results
            ]
        )

        for tab, item in zip(tabs, results):

            with tab:
                st.markdown(item["content"])

    else:

        st.markdown(results[0]["content"])

    st.divider()

    regenerate_disabled = (
        st.session_state.generation_count >= MAX_GENERATIONS
    )

    if st.button(
        "🔄 使用原设定重新生成",
        use_container_width=True,
        disabled=regenerate_disabled
    ):

        generate_dialogue(
            st.session_state.last_prompt,
            st.session_state.last_version_count
        )
