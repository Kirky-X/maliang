#!/usr/bin/env python3
"""preview —— preview 域合并入口(2→1):check / serve。

用法(子命令 + 各自原参数透传):
    python3 scripts/preview.py check <preview 目录> [options]   # Pre-Flight 可脚本化检查(静态)
    python3 scripts/preview.py serve [options]                  # 本地回传服务(selection.json 桥,长驻)

页内运行时探针(G44/G45 对齐与动效四相位)是浏览器侧 JS 资产
scripts/preview-lint.js(`<script>` 注入临时副本暴露 __maliangLint()/
__maliangMotion),语言边界不并入本入口;浏览器实测类子命令
(states/interactive/capture)在 verify.py。

退出码: check 沿用原三态(0=看了没问题 / 1=看了有问题 / 2=没能检查,
canonical 见 scripts/EXIT-CODES.md);serve 为服务进程。
各节实现为原独立脚本全文并入,顶层名除 main 外零改名。
依赖: Python 3 标准库(无第三方依赖)。
"""
from __future__ import annotations  # serve 节需要,合并后提升(须先于一切 import)

import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: preview.py {check|serve} [args...]")
        return 2
    dispatch = {
        "check": _main_check,
        "serve": _main_serve,
    }
    if argv[0] not in dispatch:
        print("[ERROR] 未知子命令: " + argv[0] + "(可用: check, serve)")
        return 2
    return dispatch[argv[0]](argv[1:])

# ============================================================
# 来源节: preview-check.py (子命令: check)

# ---- 原 preview-check.py 模块说明 ----
"""preview Pre-Flight Check 自动化检查脚本。

用法:
    python3 scripts/preview-check.py <html_file_or_dir> [--format {text,json}]

输入: 单个 HTML 预览文件,或含 HTML 文件的目录。
退出码: 见 scripts/EXIT-CODES.md(0=看了没问题 / 1=看了有问题 / 2=没能检查;#16)。
        仅 warning 为提示,不拦截(退出码 0);无 HTML 文件属「没能检查」(退出码 2)。
依赖: Python 3 标准库(无第三方依赖)。

覆盖 preview-checklist.md 中可脚本化的检查项(实测 51/143 项),
其余需浏览器/视觉验证的项标记为 MANUAL。

检查分组(对应 preview-checklist.md §5.1-§5.13;§5.0 为运行时过程区,
§5.14-§5.16 为交付完备/真机/加固运行时项,脚本均不覆盖):
  5.1  AI Tells       — lorem ipsum / 整数凑数 / unsplash / Google Fonts 阻塞
  5.2  Performance    — img 尺寸 / font-display / z-index / backdrop-filter / will-change
  5.3  WCAG 对比度    — 正文/大文本/placeholder/disabled 对比度 / 暗色模式 / 纯红绿
                        (静态解析 <style> 内 color×background 组合;CDN 框架默认色与
                         focus ring 为 MANUAL)
  5.4  用户偏好       — prefers-reduced-motion / prefers-color-scheme / prefers-reduced-transparency
  5.5  交互可达       — alt / aria-label / skip-link / tabindex / label / focus ring
  5.6  Token 完整性   — {token} 残留 / 硬编码颜色字号间距 / z-index / kebab-case
                        (:root 内的 CSS 变量定义是 token 解析锚点,豁免硬编码检查)
                        + CSS 静默失败:孤儿类选择器 / 未定义 var()
  5.7  交互状态       — hover/active/focus/disabled/tactile 存在性(静态代理,框架
                        CDN 提供的样式降级为 warning;outline:none 无替代为 error)
  5.8  LLM 截断信号   — // .../TODO / 空泛词 / placeholder 占比
  5.9  动画动机       — duration / stagger / translateY / easing / linear
  5.10 排版细节       — em-dash / eyebrow / 标题字数 / 中英空格 / 标点
  5.11 视觉一致性锁   — 阴影档位 / 字号档位
  5.12 Hero 适配      — 100svh / picture+srcset / video poster / CTA 数
  5.13 Core Web Vitals — 运行时指标(LCP/CLS/INP/FCP/TBT),全部 MANUAL,
                        需浏览器实测;5.2 的 img 尺寸/font-display 是其静态前置
"""
# ---- 模块说明结束 ----
import argparse
import json
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------
# 正则常量(按 checklist 分组)
# ---------------------------------------------------------------------------

# --- 5.1 AI Tells ---
LOREM_IPSUM_RE = re.compile(r"lorem\s+ipsum", re.IGNORECASE)
INTEGER_NUMBER_RE = re.compile(r"\b(?:100|1000|10000|10k|100k|1M|10M)\b")
UNSPLASH_RANDOM_RE = re.compile(r"source\.unsplash\.com/random", re.IGNORECASE)
GOOGLE_FONTS_BLOCK_RE = re.compile(
    r"""<link[^>]+fonts\.googleapis\.com[^>]*>""", re.IGNORECASE
)

# --- 5.2 Performance ---
IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
FONT_DISPLAY_SWAP_RE = re.compile(r"font-display\s*:\s*swap", re.IGNORECASE)
Z_INDEX_MAGIC_RE = re.compile(r"z-index\s*:\s*(\d+)", re.IGNORECASE)
BACKDROP_FILTER_RE = re.compile(r"backdrop-filter\s*:", re.IGNORECASE)
WILL_CHANGE_RE = re.compile(r"will-change\s*:", re.IGNORECASE)

# --- 5.4 用户偏好 ---
REDUCED_MOTION_RE = re.compile(r"prefers-reduced-motion", re.IGNORECASE)
COLOR_SCHEME_RE = re.compile(r"prefers-color-scheme", re.IGNORECASE)
REDUCED_TRANSPARENCY_RE = re.compile(
    r"prefers-reduced-transparency", re.IGNORECASE
)

# --- 5.5 交互可达 ---
SKIP_LINK_RE = re.compile(
    r"""<a[^>]+(?:href=["']#main["']|class=["'][^"']*skip[^"']*["'])[^>]*>""",
    re.IGNORECASE,
)
POSITIVE_TABINDEX_RE = re.compile(r"""tabindex\s*=\s*["'](\d+)["']""", re.IGNORECASE)

# --- 5.6 Token 完整性 ---
TOKEN_RESIDUE_RE = re.compile(r"\{([a-z][a-z0-9-]*)\}")
HEX_COLOR_RE = re.compile(
    r"(?<![a-zA-Z0-9])#[0-9A-Fa-f]{8}\b|#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b"
)
RGBA_COLOR_RE = re.compile(r"rgba?\([^)]*\)", re.IGNORECASE)
HARDCODED_PX_FONT_RE = re.compile(r"font(?:-size)?\s*:\s*\d+px", re.IGNORECASE)
HARDCODED_PX_SPACING_RE = re.compile(
    r"(?:margin|padding|gap)\s*:[^;]*\d+px", re.IGNORECASE
)
CAMEL_CASE_RE = re.compile(r"[a-z][A-Z]")
SNAKE_CASE_VAR_RE = re.compile(r"--\w+_\w+")

# --- 5.8 LLM 截断信号 ---
TRUNCATION_COMMENT_RE = re.compile(
    r"//\s*(?:\.\.\.|其余类似|TODO|FIXME|HACK|xxx)", re.IGNORECASE
)
VAGUE_WORDS_RE = re.compile(
    r"\b(?:现代设计|简约风格|高端大气|next-generation|cutting-edge|world-class)\b",
    re.IGNORECASE,
)

# --- 5.9 动画 ---
DURATION_MS_RE = re.compile(r"(?:animation|transition).*?(\d+)ms", re.IGNORECASE)
STAGGER_MS_RE = re.compile(r"stagger.*?(\d+)ms", re.IGNORECASE)
TRANSLATE_Y_RE = re.compile(r"translateY\s*\(\s*(-?\d+)px", re.IGNORECASE)
LINEAR_EASING_RE = re.compile(
    r"(?:animation|transition)-timing-function\s*:\s*linear\b", re.IGNORECASE
)

# --- 5.10 排版 ---
EM_DASH_ASCII_RE = re.compile(r"(?<=[\u4e00-\u9fff])--(?=[\u4e00-\u9fff])")
EYEBROW_RE = re.compile(
    r"""class=["'][^"']*(?:eyebrow|overline|kicker)[^"']*["']""", re.IGNORECASE
)
CJK_LATIN_SPACE_RE = re.compile(r"[\u4e00-\u9fff][A-Za-z]|[A-Za-z][\u4e00-\u9fff]")

# --- 5.11 视觉一致性 ---
BOX_SHADOW_RE = re.compile(r"box-shadow\s*:", re.IGNORECASE)
FONT_SIZE_DECL_RE = re.compile(r"font-size\s*:\s*(\d+(?:\.\d+)?)(px|rem|em)", re.IGNORECASE)

# --- 5.12 Hero ---
FULLSCREEN_VH_RE = re.compile(r"100vh(?!\s*;.*svh)", re.IGNORECASE)
SRCSET_RE = re.compile(r"srcset\s*=", re.IGNORECASE)
PICTURE_TAG_RE = re.compile(r"<picture\b", re.IGNORECASE)
VIDEO_TAG_RE = re.compile(r"<video\b[^>]*>", re.IGNORECASE)

# --- 5.3 WCAG 对比度 ---
STYLE_BLOCK_RE = re.compile(r"<style[^>]*>(.*?)</style>", re.DOTALL | re.IGNORECASE)
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_CUSTOM_PROP_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;}]+)")
HEX_COLOR_FULL_RE = re.compile(
    r"^#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$"
)
RGB_FUNC_FULL_RE = re.compile(r"^rgba?\(([^)]*)\)$", re.IGNORECASE)
CSS_VAR_USE_RE = re.compile(
    r"^var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+?))?\s*\)$", re.IGNORECASE
)
GRADIENT_RE = re.compile(r"gradient\(", re.IGNORECASE)
PLACEHOLDER_PSEUDO_RE = re.compile(r"::placeholder|:placeholder-shown", re.IGNORECASE)
DISABLED_SELECTOR_RE = re.compile(r":disabled|\[disabled\]|[.\[]" + r"[\w-]*disabled", re.IGNORECASE)
FONT_SIZE_PX_RE = re.compile(r"^([\d.]+)(px|rem|em)$", re.IGNORECASE)
FONT_WEIGHT_RE = re.compile(r"^(?:\d{3}|bold)$", re.IGNORECASE)
PURE_RED_GREEN_RE = re.compile(
    r"^#(?:f00|ff0000|008000|0f0|00ff00)$|^rgba?\(\s*(?:255\s*,\s*0+\s*,\s*0+|0+\s*,\s*128\s*,\s*0+|0+\s*,\s*255\s*,\s*0+)\s*\)$",
    re.IGNORECASE,
)

# 有限命名色表(对比度静态解析用;覆盖常见 fallback 值)
NAMED_COLORS = {
    "white": (255, 255, 255, 1), "black": (0, 0, 0, 1),
    "red": (255, 0, 0, 1), "green": (0, 128, 0, 1),
    "blue": (0, 0, 255, 1), "yellow": (255, 255, 0, 1),
    "orange": (255, 165, 0, 1), "purple": (128, 0, 128, 1),
    "gray": (128, 128, 128, 1), "grey": (128, 128, 128, 1),
    "silver": (192, 192, 192, 1), "lime": (0, 255, 0, 1),
    "maroon": (128, 0, 0, 1), "navy": (0, 0, 128, 1),
    "olive": (128, 128, 0, 1), "teal": (0, 128, 128, 1),
    "aqua": (0, 255, 255, 1), "cyan": (0, 255, 255, 1),
    "fuchsia": (255, 0, 255, 1), "magenta": (255, 0, 255, 1),
    "pink": (255, 192, 203, 1), "brown": (165, 42, 42, 1),
    "transparent": (0, 0, 0, 0),
}

# --- 5.7 交互状态 ---
STATE_HOVER_RE = re.compile(r":hover\b")
STATE_ACTIVE_RE = re.compile(r":active\b")
STATE_FOCUS_RE = re.compile(r":focus(?:-visible)?\b")
STATE_DISABLED_RE = re.compile(r":disabled|\[disabled\]|[\.\[][\w-]*disabled|\bdisabled\s*:", re.IGNORECASE)
ACTIVE_BLOCK_RE = re.compile(r":active[^{]*\{([^}]*)\}", re.IGNORECASE)
OUTLINE_NONE_RE = re.compile(r"outline\s*:\s*(?:none|0)\s*[;}]", re.IGNORECASE)
FOCUS_ALT_RE = re.compile(
    r":focus[^{]*\{[^}]*(?:outline[^;:}]*\s*:[^;}]*(?:none|0)|box-shadow)", re.IGNORECASE
)
FOCUS_RING_OVERRIDE_RE = re.compile(
    r":focus(?:-visible)?[^{]*\{[^}]*box-shadow", re.IGNORECASE
)

# --- 5.6 CSS 静默失败(孤儿类选择器 / 未定义 var()) ---
CLASS_ATTR_RE = re.compile(
    r"""class\s*=\s*(?:"([^"]*)"|'([^']*)'|\\"([^"\\]*)\\")""", re.IGNORECASE
)
STRING_LITERAL_RE = re.compile(r"""(['"`])((?:\\.|(?!\1)[^\\])*)\1""", re.DOTALL)
CLASS_TOKEN_RE = re.compile(r"^[A-Za-z][\w-]*$")
SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
CSS_AT_BLOCK_RE = re.compile(r"@(?:-webkit-|-moz-|-o-)?(?:keyframes|font-face)\b")
CSS_CLASS_IN_SELECTOR_RE = re.compile(r"\.([A-Za-z0-9_-]+)")
CSS_VAR_DEF_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:")
CSS_VAR_SETPROPERTY_RE = re.compile(r"""setProperty\(\s*['"`](--[A-Za-z0-9_-]+)""")
CSS_VAR_USE_ANY_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)")

# 框架 CDN 运行时生成的类 / 变量前缀:检测到对应框架时,这些名字静态不可见,不参与比对
FRAMEWORK_PREFIXES = (
    ("el-", ("element-plus", "elementplus")),
    ("ant-", ("ant-design", "antd", "ant.design")),
    ("van-", ("vant",)),
    ("arco-", ("arco-design", "arco.design", "arco-design")),
    ("n-", ("naive-ui", "naiveui")),
)

# React 通道(Tailwind Play CDN)标记:工具类由运行时生成,静态孤儿类比对不适用。
# shadcn/Motif 主题变量(--background 等)在模板 :root 显式定义,非 CDN 运行时产物,
# 正常参与 5.6 比对,不在此豁免。
TAILWIND_CDN_MARKERS = ("cdn.tailwindcss.com", "tailwindcss.com")


def _has_tailwind_cdn(text):
    """检测 React 通道模板是否加载 Tailwind Play CDN。"""
    lower = text.lower()
    return any(marker in lower for marker in TAILWIND_CDN_MARKERS)


def _detected_framework_prefixes(text):
    """返回当前文件加载的框架 CDN 对应的类/变量前缀集合。"""
    lower = text.lower()
    return {
        prefix
        for prefix, markers in FRAMEWORK_PREFIXES
        if any(marker in lower for marker in markers)
    }


NON_PROSE_BLOCK_RE = re.compile(
    r"<script\b[^>]*>[\s\S]*?</script>|<svg\b[^>]*>[\s\S]*?</svg>",
    re.IGNORECASE,
)


def _non_prose_line_mask(text):
    """返回 <script>/<svg> 块覆盖的 1-based 行号集合。

    JSX 表达式({children} 等)不是 token 残留的语义对象;SVG path 坐标不是
    "整数凑数"文案 tell 的语义对象——两处检查按块级豁免(来源:e2e-friction-fixes,
    E2E 冒烟 friction ②③)。
    """
    mask = set()
    for m in NON_PROSE_BLOCK_RE.finditer(text):
        start_line = text.count("\n", 0, m.start()) + 1
        end_line = text.count("\n", 0, m.end()) + 1
        mask.update(range(start_line, end_line + 1))
    return mask


# --- HTML 解析辅助 ---
ALT_ATTR_RE = re.compile(r"""<img\b[^>]*\balt\s*=\s*["']""", re.IGNORECASE)
ARIA_LABEL_RE = re.compile(r"""aria-label\s*=\s*["']""", re.IGNORECASE)
LABEL_TAG_RE = re.compile(r"<label\b", re.IGNORECASE)
INPUT_TAG_RE = re.compile(r"<(?:input|select|textarea)\b", re.IGNORECASE)
BUTTON_TAG_RE = re.compile(r"<(?:button|a)\b[^>]*>", re.IGNORECASE)
# 完整 <button> 元素(开标签 + 内部内容),供可访问名静态判定(5.5.5)
BUTTON_ELEM_RE = re.compile(
    r"""<button\b([^>]*)>(.*?)</button>""", re.IGNORECASE | re.DOTALL
)
IMG_WITH_ALT_RE = re.compile(
    r"""<img\b[^>]*\balt\s*=\s*["'][^"']+["']""", re.IGNORECASE
)


# ---------------------------------------------------------------------------
# HTML 解析器(轻量,提取结构化信息)
# ---------------------------------------------------------------------------


class _LightHTMLParser(HTMLParser):
    """轻量 HTML 解析器,提取 img/button/input/a 标签属性。"""

    def __init__(self):
        super().__init__()
        self.images = []          # list of dict(attrs)
        self.buttons = []         # list of dict(attrs)
        self.inputs = []          # list of dict(attrs)
        self.links = []           # list of dict(attrs)
        self.labels = []          # list of dict(attrs)
        self.videos = []          # list of dict(attrs)
        self._tag_stack = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        d["_line"] = self.getpos()[0]
        tag_lower = tag.lower()
        if tag_lower == "img":
            self.images.append(d)
        elif tag_lower in ("button",):
            self.buttons.append(d)
        elif tag_lower in ("input", "select", "textarea"):
            self.inputs.append(d)
        elif tag_lower == "a":
            self.links.append(d)
        elif tag_lower == "label":
            self.labels.append(d)
        elif tag_lower == "video":
            self.videos.append(d)
        self._tag_stack.append(tag_lower)

    def handle_endtag(self, tag):
        if self._tag_stack and self._tag_stack[-1] == tag.lower():
            self._tag_stack.pop()


def _parse_html(text):
    """解析 HTML 文本,返回 _LightHTMLParser 实例。"""
    parser = _LightHTMLParser()
    try:
        parser.feed(text)
    except Exception:
        pass  # 容错: HTML 不规范不中断检查
    return parser


# ---------------------------------------------------------------------------
# 检查函数(每项返回 list of (severity, file, line, rule, message))
# ---------------------------------------------------------------------------


def _r(sev, line, rule, msg):
    """构造结果元组。"""
    return (sev, line, rule, msg)


# --- 5.1 AI Tells ---

def check_5_1_ai_tells(text, fname):
    """5.1 AI Tells 可自动化检查(4 项/15 项)。"""
    results = []
    lines = text.splitlines()

    # 5.1.10: lorem ipsum 残留
    for i, line in enumerate(lines, 1):
        if LOREM_IPSUM_RE.search(line):
            results.append(_r("ERROR", i, "ai-tells.lorem-ipsum",
                              "lorem ipsum 残留: " + fname))

    # 5.1.11: 整数凑数(100/1k/10k 等)
    non_prose = _non_prose_line_mask(text)
    for i, line in enumerate(lines, 1):
        if i in non_prose:
            continue
        for m in INTEGER_NUMBER_RE.finditer(line):
            # 排除 CSS 属性值、HTML 数值属性与自定义属性(如 --motion-duration-instant: 100ms)
            ctx = line[max(0, m.start() - 30):m.end() + 30]
            if re.search(
                r"(?:font-size|width|height|margin|padding|gap|z-index|opacity"
                r"|duration|delay|scale|stroke|tabindex|weight|flex|max-|min-"
                r"|border|radius|srcset|blob)[\w-]*\s*[=:]", ctx,
            ):
                continue
            results.append(_r("ERROR", i, "ai-tells.integer-number",
                              "整数凑数: " + m.group(0) + ",应使用带尾数的真实风数据"))

    # 5.1.14: unsplash random 占位
    for i, line in enumerate(lines, 1):
        if UNSPLASH_RANDOM_RE.search(line):
            results.append(_r("ERROR", i, "ai-tells.unsplash-random",
                              "source.unsplash.com/random 占位图"))

    # 5.1.15: Google Fonts CDN 阻塞首屏
    if GOOGLE_FONTS_BLOCK_RE.search(text):
        # 检查是否有 preconnect
        if "preconnect" not in text[:text.find("fonts.googleapis.com") + 100].lower():
            results.append(_r("ERROR", 0, "ai-tells.google-fonts-block",
                              "Google Fonts CDN 阻塞首屏(缺少 preconnect)"))

    return results


# --- 5.2 Performance ---

def check_5_2_performance(text, parser, fname):
    """5.2 Performance 可自动化检查(5 项/10 项)。"""
    results = []

    # 5.2.1: img 缺少 width+height 或 aspect-ratio
    for img in parser.images:
        line = img.get("_line", 0)
        has_w = "width" in img
        has_h = "height" in img
        # 检查 style 中是否有 aspect-ratio
        style = img.get("style", "")
        has_ar = "aspect-ratio" in style
        if not (has_w and has_h) and not has_ar:
            results.append(_r("ERROR", line, "perf.img-dimensions",
                              "img 缺少 width+height 或 aspect-ratio"))

    # 5.2.2: font-display: swap(检查 @font-face 块)
    if "@font-face" in text and not FONT_DISPLAY_SWAP_RE.search(text):
        results.append(_r("ERROR", 0, "perf.font-display",
                          "@font-face 缺少 font-display: swap"))

    # 5.2.5: z-index 魔法值(非 CSS 变量引用)
    for m in Z_INDEX_MAGIC_RE.finditer(text):
        # 排除 var(--xxx) 内的值
        start = max(0, m.start() - 30)
        ctx = text[start:m.start()]
        if "var(" not in ctx:
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "perf.z-index-magic",
                              "z-index 魔法值: " + m.group(0) + ",应使用 token"))

    # 5.2.9: backdrop-filter ≤ 3 个
    bf_count = len(BACKDROP_FILTER_RE.findall(text))
    if bf_count > 3:
        results.append(_r("ERROR", 0, "perf.backdrop-filter",
                          "backdrop-filter 使用 " + str(bf_count) + " 处(>3)"))

    # 5.2.10: will-change 非常驻(检查是否在动画完成后移除)
    # 简化检查: 若 CSS 中有 will-change 且 JS 中无 removeProperty 清除
    has_will_change_css = bool(re.search(
        r"(?:^|\{)[^}]*will-change\s*:", text, re.IGNORECASE | re.MULTILINE
    ))
    has_will_change_cleanup = bool(re.search(
        r"""(?:removeProperty\s*\(\s*["']will-change["']\)|\.willChange\s*=\s*["']|will-change.*onComplete|onComplete.*will-change)""",
        text, re.IGNORECASE,
    ))
    if has_will_change_css and not has_will_change_cleanup:
        results.append(_r("ERROR", 0, "perf.will-change-persistent",
                          "will-change 常驻未移除(应在动画完成后清除)"))

    return results


# --- 5.3 WCAG 对比度(静态 CSS 解析) ---

def _collect_css_rules(css_text):
    """把一段 CSS 拆成规则列表 [(selector, declarations_text, media)]。

    处理一层 @media 嵌套;忽略 @font-face/@keyframes 等非选择器块。
    调用方需先剥离注释。
    """
    rules = []

    def _split_blocks(segment, media):
        i, n = 0, len(segment)
        while i < n:
            brace = segment.find("{", i)
            if brace == -1:
                break
            selector = segment[i:brace].strip()
            # 找配对右括号(允许一层嵌套)
            depth, j = 1, brace + 1
            while j < n and depth:
                if segment[j] == "{":
                    depth += 1
                elif segment[j] == "}":
                    depth -= 1
                j += 1
            body = segment[brace + 1:j - 1]
            if selector.startswith("@"):
                if selector.startswith(("@media", "@supports")):
                    _split_blocks(body, selector.split("(")[0].strip().lstrip("@"))
                # @font-face / @keyframes 等跳过
            elif ";" not in selector and "{" not in selector:
                rules.append((selector, body, media))
            i = j

    _split_blocks(css_text, None)
    return rules


def _parse_declarations(decls_text):
    """把声明文本解析为 dict(prop 小写 -> value 原文)。"""
    result = {}
    for decl in decls_text.split(";"):
        if ":" not in decl:
            continue
        prop, _, value = decl.partition(":")
        prop = prop.strip().lower()
        if prop:
            result[prop] = value.strip()
    return result


def _resolve_css_value(value, var_map, depth=0):
    """解析 var(--x, fallback) 引用,返回最终字面值;解析失败返回 None。"""
    if depth > 8 or value is None:
        return None
    value = value.strip()
    m = CSS_VAR_USE_RE.match(value)
    if m:
        name, fallback = m.group(1), m.group(2)
        if name in var_map:
            return _resolve_css_value(var_map[name], var_map, depth + 1)
        if fallback is not None:
            return _resolve_css_value(fallback, var_map, depth + 1)
        return None
    return value


def _color_to_rgba(value):
    """把颜色字面值转 (r, g, b, a);不支持的形式(渐变/相对色)返回 None。"""
    if not value:
        return None
    v = value.strip().lower()
    if GRADIENT_RE.search(v) or v in ("inherit", "initial", "currentcolor", "none"):
        return None
    if HEX_COLOR_FULL_RE.match(v):
        h = v[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = int(h[6:8], 16) / 255.0 if len(h) == 8 else 1.0
        return (r, g, b, a)
    m = RGB_FUNC_FULL_RE.match(v)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        if len(parts) < 3:
            return None
        try:
            rgb = []
            for p in parts[:3]:
                rgb.append(int(round(float(p.rstrip("%")) * 2.55 if p.endswith("%") else float(p))))
            a = float(parts[3]) if len(parts) > 3 else 1.0
            return (rgb[0], rgb[1], rgb[2], a)
        except ValueError:
            return None
    return NAMED_COLORS.get(v)



def _contrast_ratio(fg, bg):
    """对比度;fg 含 alpha 时先合成到 bg 上(浮点合成不取整,全库统一口径)。"""
    import maliang_common
    l1 = maliang_common.relative_luminance(maliang_common.blend_alpha(fg, bg))
    l2 = maliang_common.relative_luminance(tuple(v / 255.0 for v in bg[:3]))
    return maliang_common.contrast_ratio(l1, l2)


def check_5_3_contrast(text, parser, fname):
    """5.3 WCAG 对比度可自动化检查(6 项/8 项)。

    静态解析 <style> 块:对每条同时声明 color 与 background 的规则计算对比度。
    覆盖:正文 ≥4.5 / 大文本 ≥3 / disabled ≥3 / placeholder ≥4.5 /
    暗色模式(@media 内规则) / 纯红绿告警。
    MANUAL:UI 组件边框 ≥3、focus ring ≥3(需渲染后测量)。
    无法解析的组合(渐变/透明/未知变量)跳过不猜测 — 静态扫描通过是底线,
    不是对比度达标的证明,渲染验证仍由 preview 第 4 节承担。
    """
    results = []
    for style_block in STYLE_BLOCK_RE.findall(text):
        block_start = text.find(style_block)  # 近似行号(内容重复块取首个)
        css = CSS_COMMENT_RE.sub("", style_block)
        rules = _collect_css_rules(css)

        # 自定义属性表:light = 非媒体查询内定义;每类 media 单独合并覆盖
        light_vars = {}
        media_vars = {}
        for _, body, media in rules:
            for m in CSS_CUSTOM_PROP_RE.finditer(body):
                name, val = m.group(1), m.group(2).strip()
                if media is None:
                    light_vars[name] = val
                else:
                    media_vars.setdefault(media, dict(light_vars))[name] = val

        default_bg = None
        for selector, body, media in rules:
            var_map = light_vars if media is None else media_vars.get(media, light_vars)
            decls = _parse_declarations(body)
            fg_raw = decls.get("color")
            bg_raw = decls.get("background-color") or decls.get("background")

            # 记录页面默认背景(body / :root / html)
            sel_l = selector.strip().lower()
            if bg_raw:
                bg_def = _color_to_rgba(_resolve_css_value(bg_raw, var_map))
                if bg_def and bg_def[3] >= 1.0 and (
                    sel_l in ("body", ":root", "html", "*", ".device-screen")
                    or sel_l.endswith("body")
                ):
                    default_bg = bg_def

            if not fg_raw:
                continue

            fg_color = _color_to_rgba(_resolve_css_value(fg_raw, var_map))
            if bg_raw:
                bg_resolved = _resolve_css_value(bg_raw, var_map)
                effective_bg = _color_to_rgba(bg_resolved) if bg_resolved else None
            else:
                effective_bg = default_bg  # 未声明背景时沿用页面默认
            if fg_color is None or effective_bg is None:
                continue  # 渐变/透明/无法解析 → MANUAL,不猜测

            # 阈值:disabled 3.0;大文本(≥24px,或 ≥18.66px 且 weight≥700)3.0;其余 4.5
            threshold, kind = 4.5, "text"
            if DISABLED_SELECTOR_RE.search(selector):
                threshold, kind = 3.0, "disabled"
            elif PLACEHOLDER_PSEUDO_RE.search(selector):
                threshold, kind = 4.5, "placeholder"
            else:
                fs = FONT_SIZE_PX_RE.match(decls.get("font-size", ""))
                if fs:
                    size_px = float(fs.group(1)) * (
                        16.0 if fs.group(2).lower() in ("rem", "em") else 1.0
                    )
                    fw = decls.get("font-weight", "")
                    fw_bold = fw.isdigit() and float(fw) >= 700
                    if size_px >= 24 or (size_px >= 18.66 and fw_bold):
                        threshold, kind = 3.0, "large-text"

            ratio = _contrast_ratio(fg_color, effective_bg)
            line_no = text[:block_start].count("\n") + 1
            if ratio < threshold:
                results.append(_r(
                    "ERROR", line_no, "contrast.low",
                    "{}对比度 {:.2f}:1 < {:.1f}:1(selector: {})".format(
                        kind, ratio, threshold, selector.strip()[:40]),
                ))
            if kind == "text" and PURE_RED_GREEN_RE.match(fg_raw.strip().lower()):
                results.append(_r(
                    "WARN", line_no, "contrast.pure-red-green",
                    "纯红/纯绿表达信息,色盲不友好(selector: {})".format(selector.strip()[:40]),
                ))
    return results


# --- 5.4 用户偏好 ---

def check_5_4_user_prefs(text, fname):
    """5.4 用户偏好可自动化检查(3 项/6 项)。"""
    results = []

    # 5.4.1: 装饰性动画含 prefers-reduced-motion 降级
    has_animation = bool(re.search(
        r"(?:animation|transition|@keyframes|gsap|ScrollTrigger)", text, re.IGNORECASE
    ))
    if has_animation and not REDUCED_MOTION_RE.search(text):
        results.append(_r("ERROR", 0, "a11y-pref.reduced-motion",
                          "含动画但缺少 prefers-reduced-motion 降级"))

    # 5.4.3: 暗色模式 prefers-color-scheme
    has_dark_colors = bool(re.search(
        r"(?:prefers-color-scheme\s*:\s*dark|data-theme.*dark|\[data-mode.*dark\])",
        text, re.IGNORECASE,
    ))
    if has_dark_colors and not COLOR_SCHEME_RE.search(text):
        results.append(_r("WARN", 0, "a11y-pref.color-scheme",
                          "含暗色模式但缺少 prefers-color-scheme 切换"))

    # 5.4.4: backdrop-filter 含 prefers-reduced-transparency 降级
    if BACKDROP_FILTER_RE.search(text) and not REDUCED_TRANSPARENCY_RE.search(text):
        results.append(_r("WARN", 0, "a11y-pref.reduced-transparency",
                          "含 backdrop-filter 但缺少 prefers-reduced-transparency 降级"))

    return results


# --- 5.5 交互可达 ---

def _has_accessible_name(open_tag, inner):
    """静态判断按钮是否有可访问名(5.5.5,ux-rules slug: aria-labels)。

    满足任一即视为有名:
    - aria-label / aria-labelledby 属性(含 Vue 绑定 :aria-label / v-bind:aria-label)
    - title 属性(含 :title 绑定)
    - 非空可见文本(剥标签后仍有字符)
    - 模板插值文本({{ }},渲染后由数据提供)
    - 内嵌 <img alt="非空">(图标按钮的图片名)
    """
    if re.search(r"(?<![\w-])aria-label(?:ledby)?\s*[=:]", open_tag, re.IGNORECASE):
        return True
    if re.search(r"(?<![\w-])title\s*[=:]", open_tag, re.IGNORECASE):
        return True
    text_content = re.sub(r"<[^>]+>", " ", inner)
    if "{{" in inner or text_content.strip():
        return True
    if IMG_WITH_ALT_RE.search(inner):
        return True
    return False


def check_5_5_accessibility(text, parser, fname):
    """5.5 交互可达可自动化检查(5 项/8 项)。"""
    results = []

    # 5.5.4: img 缺少 alt
    for img in parser.images:
        line = img.get("_line", 0)
        if "alt" not in img:
            results.append(_r("ERROR", line, "a11y.img-alt",
                              "img 缺少 alt 属性"))

    # 5.5.5: 无文字按钮缺少可访问名(ux-rules aria-labels,静态判定:
    # aria 属性 / title / 可见文本 / 插值绑定 / 内嵌 img alt 任一即可)
    for m in BUTTON_ELEM_RE.finditer(text):
        line = text[:m.start()].count("\n") + 1
        if _has_accessible_name(m.group(1), m.group(2)):
            continue
        results.append(_r("ERROR", line, "a11y.aria-label",
                          "按钮无可访问名(缺 aria-label/aria-labelledby 且无文本/title/alt)"))

    # 5.5.7: Skip to main content
    if not SKIP_LINK_RE.search(text):
        results.append(_r("ERROR", 0, "a11y.skip-link",
                          "缺少 'Skip to main content' 跳转链接"))

    # 5.5.8: 正整数 tabindex
    for m in POSITIVE_TABINDEX_RE.finditer(text):
        val = int(m.group(1))
        if val > 0:
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "a11y.tabindex-positive",
                              "正整数 tabindex=" + str(val) + "(应 ≤ 0)"))

    # 5.5.6: 表单 input 缺少 label
    for inp in parser.inputs:
        line = inp.get("_line", 0)
        inp_type = inp.get("type", "text").lower()
        if inp_type in ("hidden", "submit", "button", "reset", "image"):
            continue
        has_label = ("id" in inp and
                     bool(re.search(
                         r"""<label[^>]+for\s*=\s*["']""" + re.escape(inp["id"]) + r"""["']""",
                         text, re.IGNORECASE)))
        has_aria = "aria-label" in inp or "aria-labelledby" in inp
        has_placeholder = "placeholder" in inp
        if not has_label and not has_aria:
            sev = "WARN" if has_placeholder else "ERROR"
            results.append(_r(sev, line, "a11y.input-label",
                              "表单 input(type=" + inp_type + ") 缺少 label/aria-label"))

    return results


# --- 5.6 Token 完整性 ---

def check_5_6_tokens(text, fname):
    """5.6 Token 完整性可自动化检查(5 项/10 项)。

    覆盖:{token} 残留 / 硬编码颜色 / 硬编码字号(5.6.3)/ 硬编码间距(5.6.4)
    / kebab-case。:root 内的 CSS 变量定义是 token 解析锚点,豁免硬编码检查。
    严重级:硬编码字号 ERROR;硬编码间距 WARN(静态代理 — 既有 preview 产物
    存在 token 与 px 混排,shorthand 上下文静态无法完全确认;checklist 将其列为
    硬性失败,以脚本输出严重级为准时按 WARN 处置)。
    """
    results = []
    lines = text.splitlines()

    # 5.6.1: {token-name} 占位符残留
    non_prose = _non_prose_line_mask(text)
    for i, line in enumerate(lines, 1):
        # 跳过 <script> 块(JSX 表达式非残留)与注释
        if i in non_prose:
            continue
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
            continue
        for m in TOKEN_RESIDUE_RE.finditer(line):
            results.append(_r("ERROR", i, "token.residue",
                              "{token} 占位符残留: {" + m.group(1) + "}"))

    # 5.6.2: 硬编码颜色(在 style/CSS 中)
    # 仅检查 <style> 块内的颜色;:root 内的 CSS 自定义属性定义是 token.md
    # 解析后的合法落点(preview.md §3"CSS 变量已从 token.md 注入 :root"),
    # 其值豁免 — 但 :root 内非自定义属性声明仍受检。
    # 声明级剥离(非按行):LLM 生成的 HTML 常把多个变量挤在一行。
    # CSS 注释先剥离:注释中的色值是文档说明,不是生效样式。
    style_blocks = re.findall(r"<style[^>]*>(.*?)</style>", text, re.DOTALL | re.IGNORECASE)
    css_var_def_re = re.compile(r"--[\w-]+\s*:[^;}]*;?")

    def _strip_root_var_defs(block):
        block = CSS_COMMENT_RE.sub("", block)

        def _repl(m):
            return css_var_def_re.sub("", m.group(0))
        return re.sub(r":root[^{]*\{[^}]*\}", _repl, block)

    for raw_block in style_blocks:
        # 行号锚点须在剥离前用原文块定位(剥离注释/var 定义后 text.find 会失配)
        block_start_offset = text.find(raw_block)
        block = _strip_root_var_defs(raw_block)
        for m in HEX_COLOR_RE.finditer(block):
            line_no = text[:block_start_offset].count("\n") + block[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line_no, "token.hardcoded-color",
                              "硬编码颜色: " + m.group(0)))
        for m in RGBA_COLOR_RE.finditer(block):
            line_no = text[:block_start_offset].count("\n") + block[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line_no, "token.hardcoded-color",
                              "硬编码颜色: " + m.group(0)))
        # 5.6.3: 硬编码字号(CSS 注释已在剥离 var 定义时移除,文档说明豁免)
        for m in HARDCODED_PX_FONT_RE.finditer(block):
            line_no = text[:block_start_offset].count("\n") + block[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line_no, "token.hardcoded-font-size",
                              "硬编码字号: " + m.group(0) + ",应引用 font-size token"))
        # 5.6.4: 硬编码间距(静态代理,降级 WARN,见函数 docstring)
        for m in HARDCODED_PX_SPACING_RE.finditer(block):
            line_no = text[:block_start_offset].count("\n") + block[:m.start()].count("\n") + 1
            results.append(_r("WARN", line_no, "token.hardcoded-spacing",
                              "硬编码间距: " + m.group(0) + ",应引用 spacing token"))

    # 5.6.10: CSS 变量命名 kebab-case(无 camelCase / snake_case)
    css_var_re = re.compile(r"--([a-zA-Z][\w-]*)")
    for m in css_var_re.finditer(text):
        var_name = m.group(1)
        if CAMEL_CASE_RE.search(var_name):
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "token.camelCase",
                              "CSS 变量含 camelCase: --" + var_name + ",应 kebab-case"))
        if SNAKE_CASE_VAR_RE.search("--" + var_name):
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "token.snake_case",
                              "CSS 变量含 snake_case: --" + var_name + ",应 kebab-case"))

    return results


# --- 5.6 CSS 静默失败:孤儿类选择器 / 未定义 var()(#30) ---

def _remove_css_at_blocks(css):
    """剔除 @keyframes / @font-face 块(含配对花括号),避免其内容被当成选择器。"""
    while True:
        m = CSS_AT_BLOCK_RE.search(css)
        if not m:
            return css
        open_brace = css.find("{", m.start())
        if open_brace == -1:
            return css[: m.start()]
        depth, i = 1, open_brace + 1
        while i < len(css) and depth:
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                depth -= 1
            i += 1
        css = css[: m.start()] + css[i:]


def _iter_css_selectors(css):
    """遍历样式表中的选择器,产出 (选择器原文, 在 css 中的起始下标)。

    调用方需先剥离注释与 @keyframes/@font-face;@media/@supports 外层前导
    跳过,其内部规则照常产出。
    """
    for m in re.finditer(r"([^{}]+)\{", css):
        selector = m.group(1).strip()
        if not selector or selector.startswith("@"):
            continue
        for part in selector.split(","):
            part = part.strip()
            if not part or part.startswith("@") or part in ("from", "to"):
                continue
            if re.search(r"%\s*$", part):
                continue
            yield part, m.start()


def collect_used_classes(text):
    """收集全文档出现过的类名(宁宽勿窄,只用于孤儿比对)。

    覆盖三类写法:class="..." 属性(含 Vue :class / v-bind:class 绑定)、
    绑定值里的字符串字面量(如 :class="{ 'is-selected': ok }")、
    <script> 块里的全部字符串字面量(classList.add('x') / className = 'a b')。
    """
    used = set()

    def _add_tokens(value):
        for token in value.split():
            if CLASS_TOKEN_RE.match(token):
                used.add(token)

    for m in CLASS_ATTR_RE.finditer(text):
        value = m.group(1) or m.group(2) or m.group(3) or ""
        _add_tokens(value)
        for lit in STRING_LITERAL_RE.finditer(value):
            _add_tokens(lit.group(2))

    for block in SCRIPT_BLOCK_RE.findall(text):
        for lit in STRING_LITERAL_RE.finditer(block):
            _add_tokens(lit.group(2))

    return used


def check_5_6_css_orphans(text, fname):
    """5.6 CSS 静默失败之一:孤儿类选择器(样式表定义、页面没有任何元素用到)。

    静态比对:类选择器(剥离属性选择器与伪类/伪元素后取 .class)vs 全文档类
    使用面。框架 CDN 在运行时生成的类(检测到 Element Plus 时的 el-* 等)
    静态不可见,不参与比对。后果量级:一个 1320px max-width 容器因类名写错
    静默退化为 721px,纯静态门(对比度/axe)看不出来。
    """
    results = []
    used = collect_used_classes(text)
    framework_prefixes = _detected_framework_prefixes(text)
    reported = set()

    if _has_tailwind_cdn(text):
        # React 通道:Tailwind Play CDN 运行时生成工具类,静态比对必然全量误报。
        # 显式跳过并报 WARN(不算通过也不算失败),由会话纪律的未测量清单承接。
        return [_r(
            "WARN", 1, "css.orphan-class",
            "检测到 Tailwind Play CDN:工具类由运行时生成,静态孤儿类比对不适用,"
            "本项检查已显式跳过(checklist §5.6,列入未测量清单)",
        )]

    for raw_block in STYLE_BLOCK_RE.findall(text):
        block_start = text.find(raw_block)
        css = _remove_css_at_blocks(CSS_COMMENT_RE.sub("", raw_block))
        for selector, idx in _iter_css_selectors(css):
            cleaned = re.sub(r"\[[^\]]*\]", "", selector)              # 属性选择器
            cleaned = re.sub(r"::?[a-zA-Z-]+(\([^)]*\))?", "", cleaned)  # 伪类/伪元素
            for cm in CSS_CLASS_IN_SELECTOR_RE.finditer(cleaned):
                cls = cm.group(1)
                if cls in used or cls in reported:
                    continue
                if any(cls.startswith(p) for p in framework_prefixes):
                    continue
                reported.add(cls)
                line_no = text[:block_start].count("\n") + css[:idx].count("\n") + 1
                results.append(_r(
                    "ERROR", line_no, "css.orphan-class",
                    '类选择器 "{}" 定义了但页面无元素使用(.{};checklist §5.6)'
                    .format(selector.strip()[:48], cls),
                ))
    return results


def check_5_6_css_vars(text, fname):
    """5.6 CSS 静默失败之二:var(--x) 使用但本文件从未定义。

    定义面:CSS 声明 `--x:`、内联 style、JS setProperty("--x")。
    框架 CDN 自带主题变量(el-* 等,由外部样式表在运行时提供)降级 WARN 并
    注明,不误报 ERROR。
    """
    results = []
    defined = set(CSS_VAR_DEF_RE.findall(text))
    defined.update(CSS_VAR_SETPROPERTY_RE.findall(text))
    framework_prefixes = _detected_framework_prefixes(text)

    missing = {}
    for m in CSS_VAR_USE_ANY_RE.finditer(text):
        name = m.group(1)
        if name not in defined:
            missing.setdefault(name, []).append(m.start())

    for name, offsets in sorted(missing.items()):
        line_no = text[: offsets[0]].count("\n") + 1
        bare = name[2:]  # 去掉 -- 前缀再比框架前缀
        if any(bare.startswith(p) for p in framework_prefixes):
            results.append(_r(
                "WARN", line_no, "css.undefined-var",
                "var({}) 使用 {} 次,本文件未定义(疑似框架 CDN 主题变量,"
                "静态不可确认;checklist §5.6)".format(name, len(offsets)),
            ))
        else:
            results.append(_r(
                "ERROR", line_no, "css.undefined-var",
                "var({}) 使用 {} 次但本文件从未定义(--{} 在任何 :root/"
                "setProperty 中都找不到;checklist §5.6)".format(
                    name, len(offsets), name[2:]),
            ))
    return results


# --- 5.7 完整交互状态(静态代理) ---

def check_5_7_states(text, parser, fname):
    """5.7 完整交互状态可自动化检查(6 项/8 项)。

    静态代理:页面存在交互元素(button/a/input)而 <style> 缺对应状态选择器时报告。
    框架 CDN(Element Plus 等)自带状态样式,静态无法确认 → 状态存在性降级为
    WARN;outline:none 且无 :focus 替代是确定性违规 → ERROR。
    MANUAL:业务状态适用性、等待与结果反馈（需运行时交互验证）。
    """
    results = []
    has_interactive = bool(parser.buttons or parser.links or parser.inputs)
    style_text = "\n".join(STYLE_BLOCK_RE.findall(text))

    # 5.7.9(确定性): outline: none 而无 :focus 替代(focus ring 移除)
    outline_match = OUTLINE_NONE_RE.search(text)
    if outline_match:
        has_focus_alt = bool(
            FOCUS_ALT_RE.search(text) and FOCUS_RING_OVERRIDE_RE.search(text)
        )
        line = text[:outline_match.start()].count("\n") + 1
        if not has_focus_alt:
            results.append(_r("ERROR", line, "state.focus-ring-removed",
                              "outline: none 且 :focus 无 box-shadow/outline 替代(focus ring 不可见)"))

    if not has_interactive or not style_text:
        return results

    # 5.7.1: 适用状态的 CSS 线索(WARN — 可能由原生或框架提供)
    if not STATE_HOVER_RE.search(style_text):
        results.append(_r("WARN", 0, "state.no-hover",
                          "存在交互元素但 <style> 无 :hover 态(若由框架 CDN 提供可忽略)"))
    if not STATE_ACTIVE_RE.search(style_text):
        results.append(_r("WARN", 0, "state.no-active",
                          "存在交互元素但 <style> 无 :active 态(若由框架 CDN 提供可忽略)"))
    if not STATE_FOCUS_RE.search(style_text):
        results.append(_r("WARN", 0, "state.no-focus",
                          "存在交互元素但 <style> 无 :focus/:focus-visible 态(若由框架 CDN 提供可忽略)"))
    has_disabled = any(
        "disabled" in attrs or attrs.get("aria-disabled") == "true"
        for attrs in parser.buttons + parser.links + parser.inputs
    )
    if has_disabled and not STATE_DISABLED_RE.search(style_text):
        results.append(_r("WARN", 0, "state.no-disabled",
                          "发现禁用控件但 <style> 无 disabled 规则；核对原生或框架反馈"))

    # 5.7.6: Tactile Feedback(:active 内有 transform 按压反馈)
    active_blocks = ACTIVE_BLOCK_RE.findall(style_text)
    if active_blocks and not any("transform" in b for b in active_blocks):
        results.append(_r("WARN", 0, "state.no-tactile",
                          ":active 态无 transform 按压反馈(建议 scale(0.97))"))

    return results


# --- 5.8 LLM 截断信号 ---

def check_5_8_llm_truncation(text, fname):
    """5.8 LLM 截断信号可自动化检查(2 项/8 项)。"""
    results = []
    lines = text.splitlines()

    # 5.8.2: 代码块含 // ... / // TODO 等截断信号
    for i, line in enumerate(lines, 1):
        if TRUNCATION_COMMENT_RE.search(line):
            results.append(_r("ERROR", i, "llm.truncation-comment",
                              "代码截断信号: " + line.strip()[:60]))

    # 5.8.7: 空泛词("现代设计"等)
    for i, line in enumerate(lines, 1):
        for m in VAGUE_WORDS_RE.finditer(line):
            results.append(_r("ERROR", i, "llm.vague-words",
                              "空泛词: " + m.group(0) + ",应描述具体特征"))

    return results


# --- 5.9 动画动机 ---

def check_5_9_animation(text, fname):
    """5.9 动画动机可自动化检查(4 项/7 项)。"""
    results = []

    # 5.9.3: 入场动画 duration ≤ 400ms
    # （与 validate.py draw-md 检查11 的 400ms 硬约束对齐——原先这里放宽到 600ms，
    #   400-600ms 区间实现违反规格时双门全绿，属双门槛漂移，已统一为 400ms）
    for m in DURATION_MS_RE.finditer(text):
        duration = int(m.group(1))
        if duration > 400:
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "anim.duration",
                              "动画 duration " + str(duration) + "ms > 400ms"))

    # 5.9.4: stagger 间隔 ≤ 120ms
    for m in STAGGER_MS_RE.finditer(text):
        stagger = int(m.group(1))
        if stagger > 120:
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "anim.stagger",
                              "stagger 间隔 " + str(stagger) + "ms > 120ms"))

    # 5.9.5: translateY 偏移 ≤ 30px
    for m in TRANSLATE_Y_RE.finditer(text):
        offset = abs(int(m.group(1)))
        if offset > 30:
            line = text[:m.start()].count("\n") + 1
            results.append(_r("ERROR", line, "anim.translateY",
                              "translateY 偏移 " + str(offset) + "px > 30px(防眩晕)"))

    # 5.9.6: 缓动函数非 linear
    for m in LINEAR_EASING_RE.finditer(text):
        line = text[:m.start()].count("\n") + 1
        results.append(_r("ERROR", line, "anim.linear-easing",
                          "缓动函数为 linear,应用 ease-out / cubic-bezier"))

    return results


# --- 5.10 排版细节 ---

def check_5_10_typography(text, fname):
    """5.10 排版细节可自动化检查(3 项/6 项,全部为 warning)。"""
    results = []
    lines = text.splitlines()

    # 5.10.1: 中文场景 em-dash(禁止 -- 代替)
    for i, line in enumerate(lines, 1):
        if EM_DASH_ASCII_RE.search(line):
            results.append(_r("WARN", i, "typo.em-dash-ascii",
                              "中文场景用 -- 代替破折号,应用 ——(全角)"))

    # 5.10.2: eyebrow 计数 ≤ 1
    eyebrow_matches = EYEBROW_RE.findall(text)
    if len(eyebrow_matches) > 1:
        results.append(_r("WARN", 0, "typo.eyebrow-count",
                          "eyebrow 数量 " + str(len(eyebrow_matches)) + " > 1(每页 ≤ 1)"))

    # 5.10.5: 中英文混排空格
    for i, line in enumerate(lines, 1):
        # 跳过 HTML 标签和代码块
        stripped = line.strip()
        if stripped.startswith("<") or stripped.startswith("```"):
            continue
        for m in CJK_LATIN_SPACE_RE.finditer(line):
            results.append(_r("WARN", i, "typo.cjk-latin-space",
                              "中英文间缺少空格: ..." + m.group(0) + "..."))
            break  # 每行仅报一次

    return results


# --- 5.11 视觉一致性锁 ---

def check_5_11_visual_consistency(text, fname):
    """5.11 视觉一致性锁可自动化检查(2 项/5 项)。"""
    results = []

    # 5.11.4: 阴影档位 ≤ 3 档
    shadows = set()
    for m in BOX_SHADOW_RE.finditer(text):
        # 提取 box-shadow 值
        start = m.end()
        end = text.find(";", start)
        if end == -1:
            end = text.find("}", start)
        if end > start:
            val = text[start:end].strip()
            # 用模糊半径作为档位标识
            blur_m = re.search(r"(\d+)px\s+(?:\d+px\s+)?(\d+)px", val)
            if blur_m:
                shadows.add(blur_m.group(2))  # spread radius
    if len(shadows) > 3:
        results.append(_r("WARN", 0, "visual.shadow-tiers",
                          "阴影档位 " + str(len(shadows)) + " > 3(应 ≤ 3 档 sm/md/lg)"))

    # 5.11.5: 字号档位 ≤ 7 档
    font_sizes = set()
    for m in FONT_SIZE_DECL_RE.finditer(text):
        font_sizes.add(m.group(1) + m.group(2))
    if len(font_sizes) > 7:
        results.append(_r("WARN", 0, "visual.font-size-tiers",
                          "字号档位 " + str(len(font_sizes)) + " > 7(应 ≤ 7 档)"))

    return results


# --- 5.12 Hero 适配 ---

def check_5_12_hero(text, parser, fname):
    """5.12 Hero 适配可自动化检查(4 项/6 项)。"""
    results = []

    # 5.12.3: fullscreen 用 100svh 而非 100vh
    if "fullscreen" in text.lower():
        for m in FULLSCREEN_VH_RE.finditer(text):
            # 确认是 min-height 或 height 上下文
            start = max(0, m.start() - 40)
            ctx = text[start:m.start()]
            if "height" in ctx.lower():
                line = text[:m.start()].count("\n") + 1
                results.append(_r("ERROR", line, "hero.vh-not-svh",
                                  "fullscreen Hero 用 100vh 而非 100svh(移动端地址栏抖动)"))

    # 5.12.4: Hero 背景图有 <picture> + srcset
    bg_images = re.findall(
        r"""(?:hero|banner|background).*?<img\b[^>]*>""",
        text, re.IGNORECASE | re.DOTALL,
    )
    for bg in bg_images:
        if not PICTURE_TAG_RE.search(bg) and not SRCSET_RE.search(bg):
            results.append(_r("WARN", 0, "hero.no-srcset",
                              "Hero 背景图缺少 <picture> + srcset 断点"))

    # 5.12.5: Hero 视频含 poster + autoplay muted loop playsinline
    for vid in parser.videos:
        line = vid.get("_line", 0)
        required_attrs = ["poster", "autoplay", "muted", "loop", "playsinline"]
        missing = [a for a in required_attrs if a not in vid]
        if missing:
            results.append(_r("ERROR", line, "hero.video-attrs",
                              "Hero 视频缺少: " + ", ".join(missing)))

    # 5.12.6: Hero CTA ≤ 2 个(简化: 检查 hero 区域内的按钮/链接)
    hero_section = re.search(
        r"""(?:hero|banner).*?(?:</header>|</section>|<main)""",
        text, re.IGNORECASE | re.DOTALL,
    )
    if hero_section:
        hero_html = hero_section.group(0)
        cta_count = len(re.findall(
            r"""<(?:button|a\b[^>]*class=["'][^"']*(?:btn|cta|button)[^"']*["'])""",
            hero_html, re.IGNORECASE,
        ))
        if cta_count > 2:
            results.append(_r("ERROR", 0, "hero.cta-count",
                              "Hero CTA " + str(cta_count) + " 个(≤ 2)"))

    return results


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def collect_html_files(path):
    """收集 HTML 文件(单文件或目录)。"""
    if os.path.isfile(path):
        return [os.path.abspath(path)]
    if os.path.isdir(path):
        result = []
        for dp, _, fns in os.walk(path):
            for fn in fns:
                if fn.endswith(".html"):
                    result.append(os.path.abspath(os.path.join(dp, fn)))
        return sorted(result)
    return []


def run_all_checks(text, fname):
    """对单个 HTML 文件运行所有可自动化检查,返回结果列表。"""
    parser = _parse_html(text)
    results = []

    for check_fn in [
        check_5_1_ai_tells,
    ]:
        results.extend(check_fn(text, fname))

    for check_fn in [
        check_5_2_performance,
        check_5_3_contrast,
        check_5_5_accessibility,
        check_5_7_states,
        check_5_12_hero,
    ]:
        results.extend(check_fn(text, parser, fname))

    results.extend(check_5_4_user_prefs(text, fname))
    results.extend(check_5_6_tokens(text, fname))
    results.extend(check_5_6_css_orphans(text, fname))
    results.extend(check_5_6_css_vars(text, fname))
    results.extend(check_5_8_llm_truncation(text, fname))
    results.extend(check_5_9_animation(text, fname))
    results.extend(check_5_10_typography(text, fname))
    results.extend(check_5_11_visual_consistency(text, fname))

    return results


def _main_check(argv):
    parser = argparse.ArgumentParser(
        description="maliang preview Pre-Flight Check 自动化检查")
    parser.add_argument(
        "target", help="HTML 预览文件或目录")
    parser.add_argument(
        "--format", choices=["text", "json"], default="text",
        help="输出格式: text(默认) / json")
    args = parser.parse_args(argv)
    fmt = args.format

    target = os.path.abspath(args.target)
    files = collect_html_files(target)

    if fmt == "text":
        print("maliang preview Pre-Flight Check")
        print("=" * 40)
        print("目标: " + target)
        print("文件数: " + str(len(files)))
        print("")

    if not files:
        msg = "未找到 HTML 文件(没能检查,非通过): " + target
        if fmt == "json":
            print("[]")
            print("[ERROR] " + msg, file=sys.stderr)
        else:
            print("[ERROR] " + msg)
        return 2

    all_results = []
    for fpath in files:
        rel = os.path.relpath(fpath, os.path.dirname(target)) if os.path.isdir(target) else os.path.basename(fpath)
        with open(fpath, "r", encoding="utf-8") as f:
            text = f.read()
        file_results = run_all_checks(text, rel)
        # 添加文件名到结果
        for sev, line, rule, msg in file_results:
            all_results.append((sev, rel, line, rule, msg))

    # 排序
    severity_rank = {"ERROR": 0, "WARN": 1}
    all_results.sort(key=lambda r: (severity_rank.get(r[0], 9), r[1], r[2]))

    error_count = sum(1 for r in all_results if r[0] == "ERROR")
    warn_count = sum(1 for r in all_results if r[0] == "WARN")

    if fmt == "json":
        findings = [
            {"file": f, "line": ln, "severity": sev, "rule": rule, "message": msg}
            for (sev, f, ln, rule, msg) in all_results
        ]
        print(json.dumps(findings, ensure_ascii=False))
    else:
        for sev, f, ln, rule, msg in all_results:
            label = "[ERROR]" if sev == "ERROR" else "[WARN] "
            if ln > 0:
                print("{} {}:{} [{}] {}".format(label, f, ln, rule, msg))
            else:
                print("{} {} [{}] {}".format(label, f, rule, msg))
        print("")
        print("=" * 40)
        print("检查结果: {} errors, {} warnings".format(error_count, warn_count))
        print("覆盖: 51/143 项(实测可脚本化);其余 92 项需浏览器/视觉/运行时验证(MANUAL,见 checklist §5.0 与 §5.14-§5.16 及各分区运行时项)")
        if warn_count and not error_count:
            print("仅 warning:按 scripts/EXIT-CODES.md 不拦截(#16)")

    # 退出码(见 scripts/EXIT-CODES.md):0=看了没问题(允许 warning 提示);
    # 1=有 error;2=没能检查(在文件收集处返回)
    if error_count > 0:
        if fmt == "text":
            print("退出码: 1")
        return 1
    if fmt == "text":
        print("退出码: 0")
    return 0


# ============================================================
# 来源节: preview-server.py (子命令: serve)

# ---- 原 preview-server.py 模块说明 ----
"""preview-server —— 本地预览→用户选择回传桥（仅绑定 127.0.0.1）。

把风格对比页/预览页挂在本地 127.0.0.1 上打开，用户点「选择」→ 页面内确认弹层
**确认后**才写入 selection.json，同时把一句哨兵打到 stdout：
`MALIANG_DESIGN_SELECTION::{...}`。没有确认就不写盘；没有倒计时、没有超时默认、
没有推荐态自动写入——选择永远由用户的确认动作产生。

    python3 scripts/preview-server.py serve --file style-explorer.html [--exit-on-select]
    python3 scripts/preview-server.py <预览目录>            # 简写 = serve(目录内找对比页/索引页)
    python3 scripts/preview-server.py watch --selection selection.json [--stdin]
    python3 scripts/preview-server.py fallback-note

回传契约（explore.md / preview.md 的「回传协议」节引用本脚本）:
  - 认定「用户已选」= 三选一证据（已观察到 selection.json / 已见 stdout 哨兵 /
    对话中明确选择）；显式禁止把推荐态或页面默认高亮当作选择。
  - watcher 口径「事件优先、轮询并发兜底」: stdin 哨兵行是零延迟事件通道，
    文件轮询（--interval，默认 75ms）与事件通道**并发**运行而不是只在最后兜底。
  - 服务不可用时的降级：用 file:// 直接打开 + 剪贴板复制选择句，并明说
    「当前不会自动回传」（`fallback-note` 打印这句）；降级不等于静默降级。

stdout 哨兵（供 Agent/脚本解析）:
  MALIANG_PREVIEW_URL::{url}                      serve 就绪
  MALIANG_PREVIEW_SELECTION_FILE::{path}          selection 落盘位置
  MALIANG_DESIGN_SELECTION::{json}                serve 收到确认选择
  MALIANG_DESIGN_SELECTION_OBSERVED::{json}       watch 观察到选择
  MALIANG_DESIGN_SELECTION_TIMEOUT::{path}        watch 超时（未选择）

退出码: 见 scripts/EXIT-CODES.md(0=看了没问题 / 1=看了有问题 / 2=没能检查;#16)
  0 = 正常结束（serve 关停 / watch 观察到选择）
  1 = 运行中出错（端口绑定失败、selection 目录不可写等）
  2 = 没能检查或用法错误（--file 不存在 / watch 超时 / 参数错误）
依赖: Python 3 标准库(无第三方依赖)。
"""
# ---- 模块说明结束 ----

import argparse
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

BRIDGE_MARKER = "<!-- MALIANG_PREVIEW_BRIDGE -->"
SENTINEL_SELECTION = "MALIANG_DESIGN_SELECTION::"
SENTINEL_OBSERVED = "MALIANG_DESIGN_SELECTION_OBSERVED::"
SENTINEL_TIMEOUT = "MALIANG_DESIGN_SELECTION_TIMEOUT::"
FALLBACK_NOTE = (
    "当前服务不可用，已降级为 file:// 直接打开 + 复制选择句；"
    "这种方式不会自动回传，请把选择句粘贴给我。"
)
MIME = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
}


BRIDGE = BRIDGE_MARKER + r"""
<script>
/* 选择回传桥（幂等注入）：确认弹层确认后才 POST /api/select；无倒计时、无推荐态自动写入。 */
(function () {
  if (window.__maliangBridgeInstalled) return;
  window.__maliangBridgeInstalled = true;
  var optionSelector = '[data-design-option],[data-option],[data-choice],[data-direction],.card[data-name],article.option,.option';
  var pending = null;

  var style = document.createElement('style');
  style.textContent = [
    '.ml-bar{position:fixed;left:0;right:0;top:0;z-index:2147483000;height:52px;display:flex;align-items:center;gap:14px;',
    'padding:0 18px;background:rgba(251,251,250,.96);border-bottom:1px solid #d8dbe1;color:#191b21;',
    'font:500 13px/1.3 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;backdrop-filter:blur(12px)}',
    'body.ml-active{padding-top:52px!important}',
    '.ml-bar b{font-size:14px}',
    '.ml-bar .ml-hint{color:#5b6472}',
    '.ml-pick{display:inline-flex;align-items:center;justify-content:center;min-height:40px;margin-top:12px;padding:0 16px;',
    'border:1px solid #191b21;border-radius:8px;background:#191b21;color:#fff;font:600 13px/1.2 inherit;cursor:pointer}',
    '.ml-picked{outline:3px solid rgba(25,27,33,.78)!important;outline-offset:3px!important}',
    '.ml-picked .ml-pick{background:#168a5f;border-color:#168a5f}',
    '.ml-overlay{position:fixed;inset:0;z-index:2147483100;display:none;align-items:center;justify-content:center;background:rgba(15,23,42,.45)}',
    '.ml-overlay.open{display:flex}',
    '.ml-dialog{width:min(420px,92vw);background:#fff;border-radius:14px;padding:20px;color:#191b21;',
    'font:14px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;box-shadow:0 24px 60px rgba(15,23,42,.3)}',
    '.ml-dialog p{margin:6px 0 14px;color:#5b6472}',
    '.ml-dialog .ml-actions{display:flex;gap:10px;justify-content:flex-end}',
    '.ml-dialog button{font:inherit;padding:8px 16px;border-radius:8px;border:1px solid #d8dbe1;background:#fff;cursor:pointer}',
    '.ml-dialog button.ml-confirm{background:#191b21;color:#fff;border-color:#191b21}',
    '.ml-error{color:#b42318}'
  ].join('');
  document.head.appendChild(style);

  function ensureBar() {
    if (document.querySelector('.ml-bar')) return;
    var bar = document.createElement('div');
    bar.className = 'ml-bar';
    bar.innerHTML = '<b>预览回传桥</b><span class="ml-hint">点「选择此方向」→ 确认后写入 selection.json 并回传；取消不写任何文件。</span>';
    document.body.appendChild(bar);
    document.body.classList.add('ml-active');
  }

  function cardName(el, index) {
    return el.getAttribute('data-name') || el.getAttribute('data-design-option') ||
      (el.querySelector('h1,h2,h3') || {}).textContent || ('方向 ' + (index + 1));
  }

  function ensurePickButtons() {
    var cards = Array.prototype.slice.call(document.querySelectorAll(optionSelector));
    cards.forEach(function (el, index) {
      if (el.querySelector('.ml-pick')) return;
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'ml-pick';
      button.textContent = '选择此方向';
      button.addEventListener('click', function (event) {
        event.preventDefault();
        event.stopPropagation();
        openConfirm(el, index);
      });
      el.appendChild(button);
    });
  }

  function openConfirm(el, index) {
    pending = {id: el.getAttribute('data-id') || String(index + 1), name: cardName(el, index), element: el};
    var overlay = document.querySelector('.ml-overlay');
    overlay.querySelector('.ml-name').textContent = pending.name;
    overlay.classList.add('open');
    overlay.querySelector('.ml-confirm').focus();
  }

  function closeConfirm() {
    pending = null;
    document.querySelector('.ml-overlay').classList.remove('open');
  }

  function sendSelection() {
    if (!pending) return;
    var payload = {id: pending.id, name: pending.name, source: 'preview-confirm'};
    fetch('/api/select', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Maliang-Token': '__MALIANG_BRIDGE_TOKEN__'},
      body: JSON.stringify(payload)}).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    }).then(function () {
      document.querySelectorAll('.ml-picked').forEach(function (x) { x.classList.remove('ml-picked'); });
      if (pending.element) pending.element.classList.add('ml-picked');
      var dialog = document.querySelector('.ml-dialog');
      dialog.querySelector('p').textContent = '已回传：' + pending.name;
      dialog.querySelector('.ml-actions').innerHTML =
        '<button type="button" class="ml-ok">好</button>';
      dialog.querySelector('.ml-ok').addEventListener('click', closeConfirm);
      document.querySelector('.ml-confirm').style.display = 'none';
      document.querySelector('.ml-cancel').textContent = '关闭';
      pending = null;
    }).catch(function (error) {
      var dialog = document.querySelector('.ml-dialog');
      var err = dialog.querySelector('.ml-error');
      err.textContent = '回传失败（' + error.message + '）。请用页面里的「复制选择句」或直接说出选择——不会自动回传。';
      err.style.display = 'block';
    });
  }

  function ensureOverlay() {
    if (document.querySelector('.ml-overlay')) return;
    var overlay = document.createElement('div');
    overlay.className = 'ml-overlay';
    overlay.innerHTML = [
      '<div class="ml-dialog" role="dialog" aria-modal="true" aria-label="确认选择">',
      '<h2 style="margin:0;font-size:16px">确认选择「<span class="ml-name"></span>」？</h2>',
      '<p>确认后才写入 selection.json 并回传；取消不写任何文件。没有倒计时、不会自动替你选。</p>',
      '<div class="ml-error" style="display:none"></div>',
      '<div class="ml-actions"><button type="button" class="ml-cancel">取消</button>',
      '<button type="button" class="ml-confirm">确认选择</button></div></div>'
    ].join('');
    document.body.appendChild(overlay);
    overlay.addEventListener('click', function (event) {
      if (event.target === overlay) closeConfirm();
    });
    overlay.querySelector('.ml-cancel').addEventListener('click', closeConfirm);
    overlay.querySelector('.ml-confirm').addEventListener('click', sendSelection);
  }

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && document.querySelector('.ml-overlay.open')) { closeConfirm(); return; }
    if (event.target.closest('input,textarea,select,[contenteditable="true"]')) return;
    if (document.querySelector('.ml-overlay.open')) return;
    var index = ['1', '2', '3', '4', '5', '6', '7', '8', '9'].indexOf(event.key);
    if (index < 0) return;
    var cards = document.querySelectorAll(optionSelector);
    if (!cards[index]) return;
    event.preventDefault();
    openConfirm(cards[index], index);
  }, true);

  function boot() { ensureBar(); ensurePickButtons(); ensureOverlay(); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, {once: true});
  } else {
    boot();
  }
})();
</script>
"""


def inject_bridge(html: str, token: str = "") -> str:
    """幂等注入选择壳（已有 marker 不重复注入）。token 为本次会话回传令牌（跨源页面读不到）。"""
    bridge = BRIDGE.replace("__MALIANG_BRIDGE_TOKEN__", token)
    if BRIDGE_MARKER in html:
        return html
    if "</body>" in html:
        return html.replace("</body>", bridge + "\n</body>", 1)
    return html + "\n" + bridge


def _read_json_body(handler) -> dict:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0 or length > 1024 * 1024:
        raise ValueError("请求体缺失或超过 1MB")
    raw = handler.rfile.read(length).decode("utf-8")
    data = json.loads(raw or "{}")
    if not isinstance(data, dict):
        raise ValueError("请求体必须是 JSON 对象")
    return data


def write_selection(path: str, record: dict) -> None:
    """用户确认后的唯一写盘点（append 语义：整文件原子替换，由确认动作触发）。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".selection-", suffix=".tmp",
                                dir=os.path.dirname(os.path.abspath(path)))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def create_server(page: str, selection_path: str, quiet: bool = False):
    """构建绑定 127.0.0.1 的预览服务；返回 (server, url)。

    server.exit_on_select 置 True 时：收到确认选择、响应写完后自动关停。
    """
    page = os.path.realpath(page)
    root = os.path.dirname(page)
    selection_path = os.path.realpath(selection_path)
    token = secrets.token_urlsafe(24)  # 会话回传令牌：跨源页面读不到注入内容，拿不到 token

    class Handler(BaseHTTPRequestHandler):
        server_version = "maliang-preview/1.0"

        def log_message(self, fmt, *args):  # 默认日志太吵：只留错误
            if not quiet and str(args[1] if len(args) > 1 else "").startswith(("4", "5")):
                sys.stderr.write("preview-server: %s\n" % (fmt % args))

        def _send_json(self, status: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/api/health":
                return self._send_json(200, {"ok": True, "file": os.path.basename(page), "selectionFile": selection_path})
            if path == "/api/selection":
                try:
                    with open(selection_path, "r", encoding="utf-8") as f:
                        return self._send_json(200, {"ok": True, "selection": json.load(f)})
                except (OSError, ValueError):
                    return self._send_json(200, {"ok": True, "selection": None})
            try:
                target = page if path in ("/", "") else os.path.realpath(
                    os.path.join(root, "." + unquote(path)))
            except (ValueError, OSError):
                return self._send_json(400, {"ok": False, "error": "Bad request path"})
            if not (target == root or target.startswith(root + os.sep)) or not os.path.isfile(target):
                return self._send_json(404, {"ok": False, "error": "Not found"})
            try:
                with open(target, "rb") as f:
                    body = f.read()
                ext = os.path.splitext(target)[1].lower()
                if ext == ".html":
                    body = inject_bridge(body.decode("utf-8"), token).encode("utf-8")
            except UnicodeDecodeError:
                return self._send_json(400, {"ok": False, "error": "HTML 非 UTF-8，无法注入回传桥"})
            except OSError:
                return self._send_json(500, {"ok": False, "error": "读取失败"})
            self.send_response(200)
            self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/select":
                return self._send_json(404, {"ok": False, "error": "Not found"})
            origin = self.headers.get("Origin")
            expected_origin = "http://127.0.0.1:%d" % self.server.server_address[1]
            if origin and origin != expected_origin:
                return self._send_json(403, {"ok": False, "error": "跨源请求被拒绝"})
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return self._send_json(415, {"ok": False, "error": "Content-Type 必须为 application/json"})
            if self.headers.get("X-Maliang-Token") != token:
                return self._send_json(403, {"ok": False, "error": "缺少或错误的回传令牌"})
            try:
                data = _read_json_body(self)
            except (ValueError, json.JSONDecodeError) as exc:
                return self._send_json(400, {"ok": False, "error": str(exc)})
            record = {
                "id": str(data.get("id") or ""),
                "name": str(data.get("name") or ""),
                "notes": str(data.get("notes") or ""),
                "source": str(data.get("source") or "preview-confirm"),
                "receivedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            if not record["id"] and not record["name"]:
                return self._send_json(400, {"ok": False, "error": "id 与 name 至少一个非空"})
            try:
                write_selection(selection_path, record)
            except OSError as exc:
                return self._send_json(500, {"ok": False, "error": f"写盘失败: {exc}"})
            print(SENTINEL_SELECTION + json.dumps(record, ensure_ascii=False), flush=True)
            self._send_json(200, {"ok": True, "selection": record})
            if getattr(self.server, "exit_on_select", False) and not getattr(self.server, "exiting", False):
                self.server.exiting = True
                # 让响应先写完，再关停
                threading.Thread(target=self.server.shutdown, daemon=True).start()

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = Server(("127.0.0.1", 0), Handler)
    server.exit_on_select = False
    server.exiting = False
    server.bridge_token = token  # 测试与集成方读取（生产不暴露）
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    return server, url


def resolve_page(target: str, explicit: str | None) -> str:
    """把 <预览目录或 HTML> 解析为具体页面（explore/preview 文档的简写调用）。

    目录:优先 style-explorer.html → index.html → 目录内唯一 HTML;
    文件:按原样使用。两处都给(--file 与位置参数)视为歧义,显性报错。
    """
    if explicit and target:
        raise ValueError("位置参数与 --file 不能同时给（要打开哪个页面有歧义）")
    given = explicit or target
    if not given:
        raise ValueError("缺少要打开的页面:给 <预览目录或 HTML> 或 --file")
    if os.path.isdir(given):
        for name in ("style-explorer.html", "index.html"):
            candidate = os.path.join(given, name)
            if os.path.isfile(candidate):
                return candidate
        htmls = sorted(fn for fn in os.listdir(given) if fn.lower().endswith(".html"))
        if len(htmls) == 1:
            return os.path.join(given, htmls[0])
        raise ValueError(f"目录里没有 style-explorer.html / index.html,HTML 也不唯一: {given}")
    return given


def cmd_serve(args) -> int:
    try:
        page = resolve_page(args.target, args.file)
    except ValueError as exc:
        print(f"preview-server: {exc}", file=sys.stderr)
        return 2
    if not os.path.isfile(page):
        print(f"preview-server: 没能检查——页面不存在 {page}", file=sys.stderr)
        return 2
    selection = args.selection or os.path.join(os.path.dirname(os.path.abspath(page)), "selection.json")
    server, url = create_server(page, selection)
    server.exit_on_select = args.exit_on_select
    print(f"MALIANG_PREVIEW_URL::{url}", flush=True)
    print(f"MALIANG_PREVIEW_SELECTION_FILE::{os.path.realpath(selection)}", flush=True)
    print("确认弹层确认后才写 selection.json；取消不写任何文件（无倒计时、无默认选择）。", flush=True)
    if not args.no_open:
        try:
            opened = webbrowser.open(url)
            if not opened:
                print("提示：自动打开浏览器失败，请手动访问上面的 URL。", file=sys.stderr)
        except Exception as exc:
            print(f"提示：自动打开浏览器失败（{exc}），请手动访问上面的 URL。", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def cmd_watch(args) -> int:
    """事件优先、轮询并发兜底：stdin 哨兵行零延迟结算；文件轮询并发运行。"""
    selection = os.path.realpath(args.selection)
    done = threading.Event()
    result = {"record": None, "channel": None}

    def observe(record, channel):
        if record and not done.is_set():
            result["record"] = record
            result["channel"] = channel
            done.set()

    def read_file():
        try:
            with open(selection, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and (data.get("id") or data.get("name")):
                return data
        except (OSError, ValueError):
            return None
        return None

    observe(read_file(), "file-seed")  # 启动先查一次（文件已存在算已观察到）

    threads = []
    if args.stdin:
        def stdin_reader():
            for line in sys.stdin:
                marker = line.rfind(SENTINEL_SELECTION)
                if marker < 0:
                    continue
                try:
                    observe(json.loads(line[marker + len(SENTINEL_SELECTION):].strip()), "stdin-event")
                    return
                except ValueError:
                    continue
        thread = threading.Thread(target=stdin_reader, daemon=True)
        thread.start()
        threads.append(thread)

    def poller():
        # 轮询与事件通道并发运行（不是「仅兜底」）：兜住 stdio 不接管的进程形态
        while not done.is_set():
            observe(read_file(), "file-poll")
            done.wait(args.interval / 1000.0)
    thread = threading.Thread(target=poller, daemon=True)
    thread.start()
    threads.append(thread)

    if args.timeout > 0:
        done.wait(args.timeout / 1000.0)
    else:
        while not done.is_set():
            done.wait(0.2)
    if result["record"]:
        print(SENTINEL_OBSERVED + json.dumps(result["record"], ensure_ascii=False), flush=True)
        return 0
    if args.timeout > 0:
        print(f"{SENTINEL_TIMEOUT}{selection}", file=sys.stderr, flush=True)
        return 2
    print("preview-server: watch 被中断（未观察到选择）", file=sys.stderr)
    return 2


def cmd_fallback_note(_args) -> int:
    print(FALLBACK_NOTE)
    return 0


def _main_serve(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="preview-server.py",
        description="本地预览→用户选择回传桥（仅绑定 127.0.0.1；确认弹层确认后才写 selection.json）。",
        epilog="降级口径：服务不可用时用 file:// 直接打开 + 剪贴板复制选择句，并明说不会自动回传\n"
               "（`fallback-note` 打印这句；禁止把推荐态/默认高亮当作已选择）。\n"
               "watcher 口径：stdin 哨兵行是零延迟事件通道，文件轮询（默认 75ms）与其并发兜底。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="挂起预览页并接收确认选择")
    serve.add_argument("target", nargs="?", default="", help="预览目录或 HTML（目录按 style-explorer.html → index.html → 唯一 HTML 解析）")
    serve.add_argument("--file", default=None, help="要打开的 HTML（也可用位置参数;两者互斥）")
    serve.add_argument("--selection", default=None, help="selection.json 路径（默认页面同目录）")
    serve.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    serve.add_argument("--exit-on-select", action="store_true", help="收到确认选择后自动关闭服务")
    serve.set_defaults(func=cmd_serve)

    watch = sub.add_parser("watch", help="观察 selection.json（事件优先、轮询并发兜底）")
    watch.add_argument("--selection", required=True, help="selection.json 路径")
    watch.add_argument("--stdin", action="store_true", help="同时监听 stdin 里的 MALIANG_DESIGN_SELECTION:: 哨兵行")
    watch.add_argument("--interval", type=int, default=75, help="轮询间隔毫秒（默认 75；与事件通道并发）")
    watch.add_argument("--timeout", type=int, default=0, help="毫秒；0=不限时（默认；不做倒计时默认选择）")
    watch.set_defaults(func=cmd_watch)

    fallback = sub.add_parser("fallback-note", help="打印服务不可用时的降级说明句")
    fallback.set_defaults(func=cmd_fallback_note)

    raw = list(sys.argv[1:] if argv is None else argv)
    # 兼容文档简写:首个参数是路径(而非子命令/旗标)时按 serve 处理
    if raw and not raw[0].startswith("-") and raw[0] not in ("serve", "watch", "fallback-note"):
        raw = ["serve"] + raw
    args = parser.parse_args(raw)
    try:
        return args.func(args)
    except OSError as exc:
        print(f"preview-server: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
