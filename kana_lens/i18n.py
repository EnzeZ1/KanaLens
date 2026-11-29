"""Small explicit UI catalogue; Japanese source text is never translated here."""
from __future__ import annotations


_EN = {
    "Kana Lens · 设置": "Kana Lens · Settings",
    "连接你的视觉模型": "Connect your vision model",
    "填一次即可。每次查询会将选中的截图或输入文字发送到这里。":
        "Set up once. Each lookup sends only your selected image or entered text to this service.",
    "API Key；本机服务可留空": "API key; optional for a local service",
    "在这台电脑上记住 Key（Windows 用户加密）": "Remember key on this PC (Windows user encryption)",
    "API 地址": "API address",
    "模型名称": "Model",
    "界面和解释语言": "Interface and explanation language",
    "语言 / Language": "Language / 语言",
    "默认使用 gpt-6-luna，需可用的 API 额度。也可填写支持图片输入的兼容接口。\n"
    "本地服务示例：http://127.0.0.1:11434/v1；模型需自行安装并支持视觉。\n"
    "只保存设置和你主动收藏的生词；截图不写入文件。":
        "The default model is gpt-6-luna and requires API credit. Compatible vision APIs also work.\n"
        "Local example: http://127.0.0.1:11434/v1. Install a vision-capable local model separately.\n"
        "Only settings and words you explicitly save are stored. Screenshots are never saved to files.",
    "保存设置": "Save settings",
    "取消": "Cancel",
    "请检查设置": "Check settings",
    "Kana Lens {version}\n点击显示 / 隐藏主窗口；拖动可移动；右键菜单":
        "Kana Lens {version}\nClick to show / hide the panel; drag to move; right-click for menu",
    "打开 Kana Lens {version}": "Open Kana Lens {version}",
    "框选查询  Ctrl+Alt+Q": "Capture text  Ctrl+Alt+Q",
    "显示悬浮按钮": "Show floating button",
    "设置": "Settings",
    "版本 / 程序位置": "About / program location",
    "退出": "Exit",
    "Kana Lens {version} · Ctrl+Alt+Q 拖框截图": "Kana Lens {version} · Ctrl+Alt+Q to capture text",
    "固定窗口 ·「あ」开关 · 手动拖框": "Fixed panel · あ toggles · Drag to capture",
    "收起": "Hide",
    "＋  截图查词": "+  Capture text",
    "看示例": "Example",
    "Ctrl+Alt+Q  拖动截图　 ·　「あ」显示 / 隐藏窗口":
        "Ctrl+Alt+Q: drag to capture · あ: show / hide panel",
    "也可以输入日语，如：油断するな": "Or type Japanese, e.g. 油断するな",
    "查词": "Look up",
    "上一条查询": "Previous lookup",
    "下一条查询": "Next lookup",
    "复制": "Copy",
    "收藏本次": "Save words",
    "导出生词": "Export words",
    "就绪 · 点「截图查词」后按住鼠标拖框": "Ready · Click Capture text, then drag a selection",
    "遇到生词，框起来。": "See a new word? Select it.",
    "1　点「あ」显示或隐藏主窗口\n\n2　点「截图查词」，按住鼠标拖框\n\n3　松开鼠标，在原位置查看解释":
        "1  Click あ to show or hide the panel\n\n2  Click Capture text, then drag over Japanese text\n\n"
        "3  Release to see the explanation in this panel",
    "想更准确？把生词和附近一句台词一起框进去。":
        "For better context, include the surrounding sentence in your selection.",
    "「看示例」无需联网。查询使用你配置的视觉模型；没有后台自动识别。":
        "Example works offline. Lookups use your configured vision model; nothing is scanned automatically.",
    "界面示例 · 这条内容未调用 API": "Example · No API request was made",
    "示例台词 · 非实时识别": "Example text · Not a live capture",
    "识别到的日语": "Recognized Japanese",
    "未识别到清晰的日语文字。": "No clear Japanese text was recognized.",
    "原形  ": "Dictionary form  ",
    "例句": "Example",
    "读音待确认：": "Reading uncertain: ",
    "补充：": "Note: ",
    "读音或识别有不确定之处，建议框入更多上下文。":
        "The reading or recognition is uncertain. Try including more context.",
    "这条记录的解释语言是{language}；新查询将使用当前语言。":
        "This saved result is in {language}. New lookups use your current language.",
    "中文": "Chinese",
    "英语": "English",
    "本次启动的查询记录 · {index} / {total}": "Session history · {index} / {total}",
    "请先在设置里填写可用的 API Key 或本地模型地址。":
        "Enter a valid API key or local model address in Settings first.",
    "没有找到显示器。": "No display was found.",
    "没有截取到游戏画面。请将游戏切换到无边框窗口模式后再试。":
        "The game screen could not be captured. Try borderless windowed mode.",
    "正在读日语并整理解释… 可按 Esc 收起，结果会在窗口里保留。":
        "Reading Japanese… Press Esc to hide; the result will remain in this panel.",
    "查询未完成。请检查网络和模型设置后重试。":
        "The lookup did not finish. Check your connection and model settings, then retry.",
    "使用本次启动的缓存 · 未重复请求": "Using the session cache · No extra request",
    "已读懂 · {elapsed:.1f} 秒 · Esc 收起": "Ready · {elapsed:.1f} s · Esc to hide",
    "这次没有查到": "No result this time",
    "可以重新框选更清楚的文字，或检查设置后再试。":
        "Select clearer text, or check Settings and try again.",
    "设置已保存。": "Settings saved.",
    "设置已保存；Key 仅在本次启动中保留。": "Settings saved; the key is kept only for this session.",
    "设置未保存": "Settings not saved",
    "已复制读音、解释和例句。": "Readings, meanings, and examples copied.",
    "已收藏本次生词 · 新增 {count} 条，已有词条已更新":
        "Words saved · {count} new; existing entries updated",
    "收藏未完成": "Could not save words",
    "还没有收藏生词。查词后点「收藏本次」，再导出 CSV。":
        "No saved words yet. Choose Save words after a lookup, then export CSV.",
    "CSV 文件 (*.csv)": "CSV files (*.csv)",
    "已导出 {count} 条生词。": "Exported {count} saved words.",
    "导出未完成": "Export failed",
    "Kana Lens {version}\n\n「あ」显示 / 隐藏主窗口\n「截图查词」开始手动拖框\n查询结果保持窗口原位置":
        "Kana Lens {version}\n\nあ shows / hides the panel\nCapture text starts a drag selection\n"
        "Results stay where you positioned the panel",
    "当前运行的程序：\n": "Running program:\n",
    "确定": "OK",
    "API Key 过长，请检查粘贴的内容。": "The API key is too long. Check the pasted value.",
    "生词本格式不正确；请先备份并检查 vocabulary.json。":
        "The vocabulary file is invalid. Back up and check vocabulary.json first.",
    "框选区域为空，请重新选择。": "The selection is empty. Please select an area again.",
    "没有截取到画面；请试试游戏的无边框窗口模式。":
        "No screen image was captured. Try borderless windowed mode.",
    "截图编码失败，请重新框选。": "The screenshot could not be encoded. Please select it again.",
    "按住鼠标左键拖动，框住要查询的日语\n松开即查询 · Esc / 右键取消":
        "Hold the left mouse button and drag over Japanese text\nRelease to look up · Esc / right-click to cancel",
    "Kana Lens {version} · 启动提示": "Kana Lens {version} · Already running",
    "检测到已有 Kana Lens 正在运行。\n\n"
    "请先右键旧程序的「あ」或系统托盘图标，选择「退出」。\n"
    "点窗口的 × 只是隐藏，旧快捷键仍然会生效。\n\n"
    "完全退出后，请重新启动 Kana Lens。\n新版窗口左上角会明确显示 Kana Lens {version}。":
        "Kana Lens is already running.\n\n"
        "Right-click the existing あ button or tray icon and choose Exit first.\n"
        "Closing the panel with × only hides it; its shortcut may remain active.\n\n"
        "After exiting, start Kana Lens again.\nThe new panel will show Kana Lens {version}.",
}


def tr(lang: str, source: str, **values: object) -> str:
    """Translate a known UI string, then substitute named values if supplied."""
    text = _EN.get(source, source) if lang == "en" else source
    return text.format(**values) if values else text
