"""Beginner-facing help copy for the desktop UI."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ManualTopic:
    id: str
    title: str
    keywords: tuple[str, ...]
    html: str


HELP_CONNECTION_INFO = """
<b>同一个 MCP 服务可同时连接 ChatGPT 和 Gemini，无需选择或切换客户端。</b><br><br>
<b>标准连接地址</b>用于 Gemini 等支持自动注册的客户端；<b>ChatGPT 免登录地址</b>用于保留原有 No Auth 兼容方式。
Gemini 只需粘贴标准地址，在 Google 页面完成首次授权；无需手填 Client ID、Client secret 或回调地址。旧 ChatGPT 配置保持不变。<br><br>
已有 ChatGPT 使用 No Auth 时，继续使用“<b>ChatGPT 免登录地址</b>”。该地址已经包含访问码，等同密码；仅可粘贴到你自己的受信任连接，切勿分享、截图或写入文档。重新生成访问码会立即使旧地址失效。<br><br>
地址是否长期不变，取决于你在“项目设置 → 连接方式”中的选择。
"""

HELP_GATEWAY_PORT = """
<b>这是公网连接进入 MCP DevBridge 后使用的本机端口。</b><br><br>
大多数用户不需要修改它，保持默认即可。只有端口被其它软件占用，或你在 Cloudflare / ngrok
中已经手工指定了不同端口时才需要调整。<br><br>
可以把端口理解成一栋楼里的“房间号”：公网地址负责找到这台电脑，端口负责找到 MCP DevBridge。
"""

HELP_CONNECTION_METHOD = """
<b>四种方式的区别：</b><br><br>
<b>Cloudflare 固定地址</b>：适合长期使用。地址固定，电脑或软件重启后 ChatGPT 通常不用重新配置。
需要你有一个 Cloudflare Tunnel 和固定域名。<br><br>
<b>ngrok 固定地址</b>：也是长期固定地址，适合已经在使用 ngrok Reserved Domain 的用户。
需要安装 ngrok 并准备固定域名。<br><br>
<b>Quick Tunnel 临时测试</b>：最省事，不需要 Cloudflare 账号或自己的域名。启动后软件会得到一个临时
trycloudflare.com 地址，复制到 ChatGPT 就能测试。但每次重新建立 Quick Tunnel 地址都会变化，
单机使用时需要在 ChatGPT 里换成新地址。加入 Multi-Device Hub 后，远端电脑的新地址会自动上报 Hub，
ChatGPT 仍只连接主 Hub 的固定地址。<br><br>
<b>仅本机</b>：完全不把服务暴露到互联网，只适合本机程序测试。网页端 ChatGPT / Gemini 无法从互联网访问它。<br><br>
<b>不知道怎么选？</b> 第一次体验用 Quick Tunnel；确定长期使用后优先 Cloudflare 固定地址；
只做本机调试选“仅本机”；已有 ngrok 基础设施再选 ngrok。
"""

HELP_PUBLIC_HOSTNAME = """
<b>公网域名就是你希望长期使用的互联网地址。</b><br><br>
例如你配置了 <code>mcp.example.com</code>，最终 MCP 地址通常就是
<code>https://mcp.example.com/mcp</code>。<br><br>
只有 Cloudflare 固定地址和 ngrok 固定地址需要填写。Quick Tunnel 会自动生成临时地址，“仅本机”不需要域名。
"""

HELP_TUNNEL_TOKEN = """
<b>这是 Cloudflare Named Tunnel 用来证明“这台电脑有权启动这个隧道”的凭据。</b><br><br>
它不是 ChatGPT 的登录密码，也不是 MCP 的访问令牌。通常从 Cloudflare Tunnel 配置中复制一次即可。
MCP DevBridge 会把它加密保存在 Windows 凭据存储中，不会写入项目文件或日志。<br><br>
只有选择“Cloudflare 固定地址”时需要它。
"""


MANUAL_TOPICS: tuple[ManualTopic, ...] = (
    ManualTopic(
        "first-use",
        "第一次使用：5 分钟完成连接",
        ("第一次", "开始", "安装", "项目", "启动"),
        """<h2>第一次使用：5 分钟完成连接</h2>
        <ol>
        <li>在“工作台”点击 <b>添加项目</b>，选择你真正要开发的项目文件夹。</li>
        <li>打开“项目设置”，确认权限模式。默认“完全访问”能力最完整，但请只在你信任的电脑和账号上使用。</li>
        <li>选择连接方式。第一次体验建议 <b>Quick Tunnel 临时测试</b>；长期使用建议 Cloudflare 固定地址。</li>
        <li>回到“工作台”，点击 <b>启动服务</b>。等状态变成“可以使用”。</li>
        <li>在“连接信息”中按需要复制标准 MCP 地址或 ChatGPT 兼容地址，再按“连接 ChatGPT”或“连接 Gemini”教程操作。</li>
        <li>最后到“诊断”运行一次完整检查。看到“可以正常使用”后再开始开发。</li>
        </ol>""",
    ),
    ManualTopic(
        "chatgpt",
        "连接 ChatGPT 网页端",
        ("chatgpt", "gpt", "plugin", "app", "网页", "连接"),
        """<h2>连接 ChatGPT 网页端</h2>
        <p>现有 ChatGPT 连接不必重新设置。首次接入时启动公网服务，并复制工作台中的 <b>ChatGPT 免登录地址</b>；它已经包含访问码。</p>
        <ol>
        <li>在 ChatGPT 中启用 Developer Mode，并在 Apps / 自定义应用设置中添加远程 MCP。</li>
        <li>如果选择 No Auth，直接粘贴 <b>ChatGPT 免登录地址</b>。网页端无法访问仅本机地址，必须使用公网连接。</li>
        <li>现有已连通的方式保留不变；支持 Bearer / OAuth 的其他客户端也可以使用各自的标准连接流程，不强制迁移旧连接。</li>
        <li>保存后回到对话，选择刚添加的 MCP DevBridge。</li>
        <li>可以先让 ChatGPT “列出当前项目”或“读取 README”，确认连接正常。</li>
        </ol>
        <p><b>权限提示：</b>ChatGPT 是否允许 MCP 执行写入/修改操作取决于你的套餐和工作区权限；如果只能读取而不能修改，不一定是 MCP DevBridge 故障。</p>
        <p><b>Quick Tunnel 用户：</b>如果软件重启后生成了新的临时地址，单机模式下需要回 ChatGPT 更新地址。</p>""",
    ),
    ManualTopic(
        "gemini",
        "连接 Gemini",
        ("gemini", "oauth", "connectors", "connected app"),
        """<h2>连接 Gemini</h2>
        <p>Gemini 的 Customize → Connectors → Custom 可添加远程 MCP 服务。可用性仍以当前 Google 账号和 Gemini 页面为准。</p>
        <ol>
        <li>在工作台确认已启动公网服务，点击 <b>复制标准地址（Gemini）</b>。</li>
        <li>在 Gemini 网页端打开 Customize → Connectors → Custom，粘贴标准地址，点击 Next。</li>
        <li>保留 Additional settings 中的 Client ID 与 Client secret 为空；本服务支持自动注册。</li>
        <li>阅读 Google 提示并完成首次账号关联与本服务原有的正常授权同意流程。</li>
        <li>连接成功后在 Gemini 中执行一次只读工具调用；需要访问某个项目时，在任务里提供完整路径或沿用工作区句柄。</li>
        </ol>""",
    ),
    ManualTopic(
        "connections",
        "怎么选择连接方式",
        ("连接方式", "cloudflare", "quick", "ngrok", "仅本机", "域名"),
        f"""<h2>怎么选择连接方式</h2>{HELP_CONNECTION_METHOD}
        <h3>快速判断</h3>
        <ul>
        <li>只想先试一下 → <b>Quick Tunnel</b></li>
        <li>准备每天使用 → <b>Cloudflare 固定地址</b></li>
        <li>公司/个人已经有 ngrok Reserved Domain → <b>ngrok 固定地址</b></li>
        <li>完全不需要网页端，只在本机测试 → <b>仅本机</b></li>
        </ul>""",
    ),
    ManualTopic(
        "quick",
        "Quick Tunnel：最快的临时连接",
        ("quick", "trycloudflare", "临时", "重启", "换地址"),
        """<h2>Quick Tunnel</h2>
        <p>它适合“我现在只想马上连通一次”。不需要 Cloudflare 账号，也不需要购买域名。</p>
        <ol>
        <li>项目设置 → 连接方式 → Quick Tunnel 临时测试。</li>
        <li>点击启动服务，等待软件生成一个 <code>https://xxxxx.trycloudflare.com/mcp</code> 地址。</li>
        <li>复制这个地址到 ChatGPT / Gemini。</li>
        </ol>
        <p><b>代价：</b>临时地址不是你的固定地址。重新建立 Quick Tunnel 时会换一个随机地址。
        如果这台电脑已经加入 Multi-Device Hub，软件会把新地址自动报告给 Hub，不需要修改主 Hub 在 ChatGPT 中的地址。</p>""",
    ),
    ManualTopic(
        "cloudflare",
        "Cloudflare 固定地址：长期使用",
        ("cloudflare", "固定", "tunnel token", "域名", "service url"),
        """<h2>Cloudflare 固定地址</h2>
        <p>这是推荐的长期连接方式。你给 MCP DevBridge 准备一个固定域名和 Cloudflare Named Tunnel，
        之后电脑重启、程序重启，ChatGPT 仍然使用同一个 MCP 地址。</p>
        <p>你通常只需要准备三项：固定域名、Tunnel Token、Cloudflare 中指向本机 Gateway 的 Service URL。
        “共享 Hub 端口”没有特殊需求时保持默认。</p>""",
    ),
    ManualTopic(
        "ngrok",
        "ngrok 固定地址",
        ("ngrok", "reserved domain", "固定"),
        """<h2>ngrok 固定地址</h2>
        <p>如果你已经使用 ngrok 并拥有 Reserved Domain，可以让 MCP DevBridge 复用它。
        体验上和 Cloudflare 固定地址类似：ChatGPT 里的 MCP 地址不需要每次重启都修改。</p>
        <p>如果你从未用过 ngrok，没有必要为了 MCP DevBridge 专门从这里开始；Quick Tunnel 或 Cloudflare 通常更容易理解。</p>""",
    ),
    ManualTopic(
        "multi-device",
        "两台或多台电脑：Multi-Device Hub",
        ("多设备", "hub", "朋友", "电脑", "配对", "心跳", "client id"),
        """<h2>Multi-Device Hub</h2>
        <p>正确目标是：<b>ChatGPT 只创建一个 App，只连接主 Hub 的固定 MCP 地址</b>。连接成功后，再在同一个会话里切换电脑和工作区。</p>
        <h3>主 Hub 电脑</h3>
        <ol><li>用 <b>Cloudflare 固定地址</b>或 ngrok 固定地址运行 Hub，例如 <code>https://mcp.example.com/mcp</code>。</li>
        <li>这个固定域名和它的 Cloudflare Tunnel Token <b>只能部署在主 Hub 电脑</b>。</li>
        <li>到“设备”页生成 6 位配对码，把“主 Hub MCP 地址 + 配对码”发给朋友。</li></ol>
        <h3>朋友电脑</h3>
        <ol><li>安装 MCP DevBridge，添加并启动项目。</li>
        <li>给朋友电脑准备一个<b>独立的回传地址</b>：推荐 Quick Tunnel，也可以使用 ngrok 或朋友自己的独立域名。不要复制主 Hub 的 Tunnel Token。</li>
        <li>到“设备”页输入主 Hub MCP 地址和配对码。<b>只需要首次配对一次</b>：成功后的 Hub 地址与设备凭据会安全持久化，之后双方电脑或软件重启都会自动恢复心跳，不需要再次输入配对码。</li></ol>
        <p>如果首次注册的 HTTP 响应刚好丢失，同一个“配对码 + 设备 ID”在成功后的 <b>30 分钟</b>内可以安全重试，Hub 会返回同一设备凭据，不会重复注册。</p>
        <h3>ChatGPT 怎么用</h3>
        <p>ChatGPT 仍然只连接主 Hub，例如 <code>https://mcp.example.com/mcp</code>，不要给朋友电脑再创建第二个同 URL App。</p>
        <p>之后可以让 AI 依次使用：<b>查看在线设备 → 切换设备 → 查看工作区 → 切换工作区</b>。只有一台设备或只有一个运行中的工作区时会自动选择，减少不必要的询问。</p>
        <p>朋友使用 Quick Tunnel 时，临时地址变化会通过心跳自动更新到主 Hub，因此 ChatGPT 中的固定 Hub URL 不需要跟着改。</p>
        <h3>独立固定连接</h3>
        <p>如果两台电脑分别长期使用独立 App，应为每台电脑创建自己的固定域名和独立 Tunnel，不要共用同一个 Tunnel。直接绑定临时 Quick 地址的 App 不会随地址变化自动更新；长期独立连接宜使用固定地址。</p>""",
    ),
    ManualTopic(
        "runtime",
        "安装与运行组件",
        ("安装", "依赖", "node", "uv", "uvx", "cloudflared", "环境"),
        """<h2>安装与运行组件</h2>
        <p>MCP DevBridge 正式安装包已经自带项目引擎所需的 <b>Node.js</b>、Windows 控制启动器 <b>uv/uvx</b> 和 <b>cloudflared</b>，普通用户不需要另外安装这些程序，也不需要手工修改 PATH。</p>
        <p>软件启动时会自动检查关键运行组件；“诊断”页也会显示组件状态。如果正式安装版提示 Node.js/uvx/cloudflared 缺失，通常意味着安装文件不完整，优先重新安装最新版，而不是自行修改系统环境。</p>
        <p><b>Windows 控制是可选功能。</b>首次启用时，内置 uvx 会联网获取项目锁定版本的 Windows-MCP；这一步只进入 uv 的用户缓存，不会把 Node.js/uv 全局安装到系统。</p>
        <p>“开发环境检测”里的 Python、Git、pytest、pyright 是给开发项目本身使用的工具链，不是启动 MCP DevBridge 桌面程序的前置依赖。</p>""",
    ),
    ManualTopic(
        "permissions",
        "权限与安全",
        ("权限", "只读", "完全访问", "安全", "令牌"),
        """<h2>权限与安全</h2>
        <p><b>只读</b>：适合只让 AI 看代码和分析问题。<br>
        <b>项目工作区</b>：AI 可以修改当前项目，但不会主动跨出项目目录。<br>
        <b>完全访问</b>：能力最完整，也意味着 AI 可以接触项目外的文件和系统命令。</p>
        <p>MCP 地址可以公开，但访问令牌应当像密码一样保管。MCP DevBridge 会把敏感凭据保存到 Windows 凭据存储，日志会做脱敏。</p>""",
    ),
    ManualTopic(
        "command-tasks",
        "命令任务怎么运行",
        ("任务", "命令", "异步", "构建", "打包", "task"),
        """<h2>命令任务怎么运行</h2>
        <p>MCP DevBridge 不再给命令设置固定执行时长。AI 每次执行命令时，系统都会立即创建一个后台任务并返回任务 ID。</p>
        <p>短命令通常很快完成，AI 会继续等待结果；构建、打包、长测试则可以一直在后台运行，直到自然结束或被取消。整个过程不需要先判断任务是“大型”还是“普通”。</p>
        <p>任务输出使用有界滚动缓存，长时间大量日志不会无限占用内存；较早的输出可能被省略，但不会因此停止任务。</p>
        <p><b>等待不会无限卡住：</b>单次等待默认 15 秒、最多 30 秒；如果一个任务连续 600 秒没有被 AI/客户端继续查看，系统会把编排状态标记为“需要接续”，但后台任务仍照常运行。下一次继续时会直接读取当前真实结果。</p>
        <p>注意：关闭、升级或重启 MCP DevBridge 会结束当前受管进程树，因此正在运行的任务不会跨软件重启继续运行。</p>""",
    ),
    ManualTopic(
        "diagnostics",
        "诊断与日志怎么看",
        ("诊断", "日志", "失败", "错误", "记录"),
        """<h2>诊断与日志怎么看</h2>
        <p>遇到“ChatGPT 连不上”时，先到 <b>诊断</b>，点击完整检查。顶部会直接告诉你“可以正常使用”还是“需要处理”。
        每个失败项都会给下一步，不要求你理解底层组件名称。</p>
        <p><b>日志 → 操作记录</b>回答“AI 刚才做了什么”；<b>日志 → 运行情况</b>回答“服务启动过程中发生了什么”；
        <b>日志 → 网络连接</b>回答“网页端的连接有没有到达这台电脑”。</p>""",
    ),
    ManualTopic(
        "faq",
        "常见问题",
        ("常见", "为什么", "连不上", "地址", "离线", "灰色"),
        """<h2>常见问题</h2>
        <p><b>为什么 Quick Tunnel 重启后连不上？</b><br>因为临时地址换了。复制工作台的新地址到 ChatGPT；如果它是 Hub 的远端设备则会自动更新。</p>
        <p><b>为什么某些设置在运行时变灰？</b><br>端口、权限和连接方式会决定服务如何启动，运行中修改会造成“界面和实际服务不一致”，所以只锁当前正在运行项目的这些启动参数。停止服务仍然可以点击，别的项目也不会被锁住。</p>
        <p><b>朋友电脑离线会怎样？</b><br>Hub 会把它显示为离线，不会把请求发过去。只有一台设备在线时会自动选择在线设备。</p>
        <p><b>为什么出现 Client ID not found？</b><br>最常见原因是把主 Hub 的同一个 Cloudflare Tunnel Token 又部署到了另一台电脑。同一个固定域名此时会把 OAuth 请求分流到不同机器，而每台机器保存的 OAuth Client ID 不同。请先停止远端电脑上的主 Hub Named Tunnel，改用 Quick Tunnel/ngrok/独立域名作为回传链路；然后在 ChatGPT 删除并重新创建一次主 Hub App，之后只保留这一个固定域名 App。</p>""",
    ),
)


def search_topics(query: str) -> list[ManualTopic]:
    needle = query.strip().casefold()
    if not needle:
        return list(MANUAL_TOPICS)
    return [
        topic
        for topic in MANUAL_TOPICS
        if needle in topic.title.casefold()
        or any(needle in keyword.casefold() for keyword in topic.keywords)
        or needle in topic.html.casefold()
    ]


def recommend_connection(*, internet_client: bool, long_term: bool, has_fixed_domain: bool) -> str:
    if not internet_client:
        return "推荐：仅本机。你不需要把开发服务发布到互联网。"
    if not long_term:
        return "推荐：Quick Tunnel。配置最少，适合先验证 ChatGPT / Gemini 能否正常使用。"
    if has_fixed_domain:
        return "推荐：Cloudflare 固定地址（已有 ngrok Reserved Domain 时也可选 ngrok）。长期使用时地址稳定，不用反复修改 ChatGPT。"
    return "推荐：先用 Quick Tunnel 完成验证；确定长期使用后再配置 Cloudflare 固定地址。"


__all__ = [
    "ManualTopic",
    "MANUAL_TOPICS",
    "search_topics",
    "recommend_connection",
    "HELP_CONNECTION_INFO",
    "HELP_GATEWAY_PORT",
    "HELP_CONNECTION_METHOD",
    "HELP_PUBLIC_HOSTNAME",
    "HELP_TUNNEL_TOKEN",
]
