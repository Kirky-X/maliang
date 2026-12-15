# component 子命令 —— 单组件路由

> 当 brief 是**一个元素**而非一个页面时（"做个按钮" / "这个输入框很廉价" / "单独一个 toast"），走本流程替代 `draw-md` 的页面机制：保留 craft floor 与现有 token，跳过骨架 / 引擎 / 轮换，逐项核对八类状态、交付**实际适用的状态 + 预览文件**。页面级的状态检查见 [`preview-checklist.md`](preview-checklist.md) §5.7（那是页面完成度的子集）；本文件是**组件粒度**的完整清单与几何纪律。
>

> **CHECKPOINT 与无人值守**:无人值守时按 [`SKILL.md`](../../SKILL.md)「无人值守与 CHECKPOINT 降级」节的默认取值表执行,不逐点阻塞;自选决定与理由写入交付说明。

## §0 范围检测 —— 两个信号路由

在进入任何模式判定之前运行。**≥2 条命中 → 走组件流程**：

- brief 点名**单个 UI 元素**：button · input · textarea · select · checkbox · radio · switch · slider · card · modal · drawer · dropdown · menu · tooltip · popover · tab strip · chip · badge · tag · avatar · breadcrumb · pagination · toast · snackbar · banner · accordion row · date picker · file upload
- brief **≤ 30 词且只指一件事**
- 目标是**单个组件文件**（`Button.tsx` / `components/input.css` / `Card.vue` / `ui/toast.svelte`）
- 用户说"就这个 X" / "单独一个 Y" / "只改这个"

**反向信号——命中任一仍走页面流程**：点名多个 section、要布局、说"页面 / 落地页 / dashboard / 设置页"。

**含糊时问恰好一个问题然后执行**："一张定价卡，还是整个定价页？" 用户不回应时**默认组件**——改向一个组件远比改向一整页便宜。

## §1 组件路线保留什么

- **所属表面继承模式**：仪表盘里的按钮是 Operate register（[`../meta/surface-modes.md`](../meta/surface-modes.md)），发布页里的按钮是 Persuade/Experience。无上下文可读时问用户，默认 Operate。
- **沿用现有品牌与 token**。中性色染色、半透明、发丝线和带色阴影是可选手法，不另加到已有组件中；保持对比度等无障碍要求。
- **现有 token 优先**。先读项目：存在 `DESIGN.md` / `tokens.css` / `:root` 块时，组件**按名消费 token**（`var(--accent)`），不发明任何字面量。往锁定了 accent 的项目里自带一个 `#4F46E5` 是缺陷，不是设计。
- 按 [AI Tells 豁免总则](../meta/ai-tells.md)区分有依据的品牌选择与无理由的装饰，不因风格命中就重写项目资产。
- 有动效就必须 `prefers-reduced-motion` 降级；路线选型见 [`../motion-skeletons/INDEX.md`](../motion-skeletons/INDEX.md)（组件级动效几乎总是 R1）。

- 指定外部组件或特效时，按[前端参考](../meta/frontend-references.md)拆出语义、状态和事件，保留项目现有控件。玻璃只是呈现层，按[玻璃降级](../dimensions/glass-advanced.md)核对首帧和故障态。

## §2 组件路线跳过什么（明确说出来）

Design Read、骨架选型、hero 引擎、整页 dials、跨次轮换日志——组件没有 hero 也没有 section，跳过这些**并且告知用户跳过了**。交互模式选型仍可用 [`../vocabulary/`](../vocabulary/) 各表（如 toast 用 `toast-queue-handoff`，见 [`sheet-drawer.md`](../vocabulary/sheet-drawer.md)）。

## §3 八类状态：逐项核对，只实现适用项

交付组件实际会遇到的状态。不适用的在验收记录注明原因，未测的标未验证，不用静态图凑数。例如同步页签要验选中和焦点，但没有请求就不造 loading、error、success；异步提交要验等待、防重、失败恢复及可感知的结果。

| 状态 | 要求 |
| --- | --- |
| **default** | 静息态 |
| **hover** | 支持悬停输入时提供指针反馈，用 `@media (hover: hover)` 等约束，触屏不残留 |
| **focus-visible** | 可见 ring，与相邻表面对比 **≥3:1**；**绝不动画它的出现**——键盘用户需要它即时落位。用 `outline` + `outline-offset`，不用 `border` |
| **active** | 有按压／激活动作时立即反馈，可沿用原生状态；位置或填充变化只是实现选择 |
| **disabled** | 仅当业务确实允许不可用时。用原生 `disabled`，或 `aria-disabled="true"` 并拦截鼠标与键盘动作；在适用的输入方式下有可辨识反馈，而不是只调透明度 |
| **loading** | 仅异步等待适用。即时反馈、防重；仍在等待时按 [Doherty 分档](../meta/ux-laws.md#doherty-阈值量化映射与降级阶梯)延迟显示等待状态，预留空间避免回流 |
| **error** | 可失败或可校验时说明原因和修法（如「密码需 8 位以上」），提供实际可用的恢复动作 |
| **success** | 有提交结果时让用户感知。若结果已经清楚可见且辅助技术可感知，不额外弹 toast |

**不要只看八张静态图**：可逆动作在过渡中反向一次（菜单打开一半就关闭、开关立即切回），确认从当前位置返回、最终状态和焦点正确、遮罩不残留。提交类动作不做反向试验；在本地测试替身上检查等待中重复输入不会二次提交，失败后可重试。仅有强制样式或截图时，交互仍记未验证。

**改布局即破坏的几何纪律：**

- **状态间禁止改 `border-width`**。default/hover/focus/error 全部同宽；状态走 `background-color` / `border-color` / `outline` / `box-shadow`——宽度一变邻居全移一像素。
- **focus ring 用 `outline` 不用 `border`**，静息时预置 `outline: 2px solid transparent`，激活零几何位移。
- **表单行统一基高**：按表单布局共享对齐基线；视觉高度与[目标平台热区](../meta/accessibility.md#5-其他无障碍强制项)分开约束。
- **预留辅助/错误槽位**：`min-height: 1lh` 即使为空，错误出现时页面不下沉。

与既有规范的关系：[`../vocabulary/states.md`](../vocabulary/states.md) 管页面级 Loading/Empty/Error；本表把同样的纪律收到**单个控件**粒度并补齐 `active`、锐化 `focus` 为 `:focus-visible`。

## §4 交付两文件

1. **组件本体**：匹配项目既有约定（`Button.tsx` / `Button.vue` / `button.css` + markup），token 按名消费，禁止内联字面量色值。
2. **`<Name>.preview.html`**：独立页面，展示实际适用的状态并加标签。需要定格对照时可把真实伪类映射为展示态（如 `:hover` 与 `.is-hover`），但不能替代真实交互验证。用户打开一次确认后即删——交付时明确说明它不是生产代码。

## §5 与 draw-md / preview 的关系

- 组件构建**不写** `build-log.json`、**不盖** variation-engine 印章（跨次轮换是页面级概念）；但若项目已有 DESIGN.md，产出的 token 用法须与其一致。
- 组件并入页面后，由 [`preview-checklist.md`](preview-checklist.md) §5.7 在页面级复检。
- 模式词汇（微交互命名 / 进度确认 / 抽屉链路）照常从 [`../vocabulary/`](../vocabulary/) 取用。
