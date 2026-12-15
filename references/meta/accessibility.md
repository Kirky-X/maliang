# 无障碍 —— WCAG 对比度 + prefers-* 用户偏好

> 规范层。Accessibility 是 CRITICAL 优先级(见 [`rules-priority.md`](./rules-priority.md)),高于所有其他规则,**不可妥协**。本文列出对比度阈值与三种用户偏好的强制支持。

## 1. WCAG 对比度阈值(强制)

| 文本类型           | AA(最低) | AAA(增强) | 说明                                  |
| ------------------ | --------- | ---------- | ------------------------------------- |
| 正文(< 18pt / 14pt bold) | 4.5:1     | 7:1        | 任何页面默认值,违反 = CRITICAL 失败  |
| 大文本(≥ 18pt / 14pt bold) | 3:1       | 4.5:1      | 标题与大字                            |
| 非文本对比(UI 组件) | 3:1       | —          | 按钮、表单边框、图标与相邻背景        |
| 非文本对比(图形)   | 3:1       | —          | 图表线条、图标 active 态              |

### 强制规则

- DESIGN.md 中每个 `colors.*` 与背景配对必须通过 AA(4.5:1 正文 / 3:1 大字),design-md lint 阶段自动检查(见 [`design-md.md`](../commands/design-md.md) Phase 3 Lint)
- preview 阶段 Pre-Flight Check 必须扫描所有文字色与背景色对,违反 = 硬性失败
- AAA(7:1)为目标但非强制,用于医疗/政府/无障碍优先产品时升为强制
- 禁止用纯红/纯绿表达信息(色盲不友好),必须加形状/文字辅助
- `placeholder` 文字也必须满足 4.5:1,不可用 `text-gray-300` 凑数

### 对比度计算

相对亮度公式:`L = 0.2126 * R + 0.7152 * G + 0.0722 * B`(其中 R/G/B 经 gamma 校正)。对比度 = `(L_lighter + 0.05) / (L_darker + 0.05)`。

工具:`npx @google/design.md@0.4.0 lint` 自动计算;或 WebAIM Contrast Checker。

## 2. prefers-reduced-motion(降低动效偏好)

**强制支持**。用户在系统设置中开启"减少动态效果"时,UI 必须降级。

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

**强制规则**:

- 所有装饰性动画(入场、视差、stagger)在 reduced-motion 下退化为瞬时显示
- 功能性动画(loading 进度、状态切换反馈)允许保留,但 duration ≤ 150ms
- **功能性动画的替代手法**:位移过渡(x/y/z)改淡入淡出;禁用模糊进出(blur in/out)动画;禁用 z 轴深度动画;弹簧动画收紧幅度——保留的 ≤150ms 反馈用这些手法实现,不是简单截断原动画
- MOTION_INTENSITY(见 [`dials.md`](./dials.md))在 reduced-motion 下强制 ≤ 3
- 视差滚动 / pin sticky / 横向平移必须**完全禁用**(非降级,是关闭)
- preview 阶段必须双跑:默认 + reduced-motion,对比截图无信息丢失

## 3. prefers-color-scheme(颜色方案偏好)

**强制支持**。用户系统设置 dark / light 时,DESIGN.md 的语义 token 必须自动切换。

```css
:root {
  --color-bg-primary: #ffffff;
  --color-text-primary: #1a1c1e;
}
@media (prefers-color-scheme: dark) {
  :root {
    --color-bg-primary: #1a1c1e;
    --color-text-primary: #f7f5f2;
  }
}
```

**强制规则**:

- 暗色模式不是简单反色(见 [`color.md`](../dimensions/color.md) 第 5 节),必须独立设计
- 暗色模式下对比度仍必须满足 AA(暗色背景上的浅灰文字易不达标)
- 用户主动选择的主题(切换器)优先级 > `prefers-color-scheme`,但需在 localStorage 持久化
- 强调色在暗色下饱和度应下调,避免暗底过刺

## 4. prefers-reduced-transparency(降低透明度偏好)

**强制支持**(2024+ 浏览器)。用户开启"减少透明度"时,`backdrop-filter` / `opacity` / `rgba` 半透明背景必须降级为不透明。

```css
.glass-card {
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(20px);
}
@media (prefers-reduced-transparency: reduce) {
  .glass-card {
    background: var(--color-bg-primary); /* 不透明替代 */
    backdrop-filter: none;
  }
}
```

**强制规则**:

- 所有 `backdrop-filter` 使用必须配 reduced-transparency 降级(见 [`glass-effect.md`](../dimensions/glass-effect.md))
- 半透明叠加层(modal mask)降级为不透明 + 较低 `--color-overlay` 明度
- preview 必须双跑:默认 + reduced-transparency,确认降级后可读性不丢失

## 5. 其他无障碍强制项

| 项目                | 规则                                                                     |
| ------------------- | ------------------------------------------------------------------------ |
| 键盘可达            | 所有交互元素 Tab 可达,focus ring 可见(不可 `outline: none` 不补替代)  |
| 屏幕阅读器          | 图片必 `alt`(装饰性 `alt=""`),按钮必 `aria-label`(无文字时)          |
| 表单标签            | `<label>` 关联或 `aria-label`,占位符不替代标签                          |
| 跳转链接            | 页面首项 "Skip to main content",Tab 可聚焦                              |
| 点击热区            | 按下面的目标平台口径测实际可点击区域，不能用可见图标、规格尺寸或模拟外壳替代 |
| 焦点顺序            | DOM 顺序 = 视觉顺序,不靠 `tabindex` 正整数手动调                       |
| 动态内容            | `aria-live="polite"`(通知)/ `aria-live="assertive"`(错误)            |
| 焦点归还            | 无用户操作不得移动焦点;唯一例外:焦点元素消失且用户正以方向键等离散输入导航时,把焦点移至相邻剩余项——焦点环必须始终落在用户能找到的位置 |
| 焦点组导航          | 复合组件(工具栏/网格/列表)用 roving tabindex:Tab 进出组件组,方向键在组内移动;组获得焦点时自动落到组内主项;候选按视觉几何(getBoundingClientRect)判定不按 DOM 序,方向过滤用近边越过远边+垂直轴重叠优先,fallback 按 `gap + w·垂直偏移`(w≥2)打分;无候选时不 preventDefault 放行浏览器原生滚动;仅限复合 role(grid/tablist/listbox/tree),普通文档流禁用 |
| 闪烁上限            | 任何内容每秒闪烁 ≤ 3 次(WCAG 2.3.1 Seizure Threshold);接近该频段的脉冲/频闪效果须降频或改渐变过渡 |
| 选中与获焦双轨      | selected(选中)与 focused(获焦)是两个独立状态,可并存——走焦不改变选中、激活才改变;键盘导航离开后返回时恢复上次焦点位置;纯展示元素不可获焦 |
| 多媒体可达          | 预录视频配 captions(同步字幕);翻译用 subtitles;视觉信息口述用 audio description;完整文本版用 transcript——按内容形态选择,直播至少保 captions |
| 触控间距            | 相邻移动触控目标留约 8px 间隔可作为防误触起点，不是通用硬门，也不等同 WCAG 的间距例外 |

**热区按实际目标平台核对**（宽、高均指可点击区域，不是可见控件尺寸）：
- **Web（含移动网页、WebView 中的网页）**：[WCAG 2.2 AA 2.5.8](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html) 通常要求至少 **24×24 CSS px**；**44×44 CSS px** 是增强目标。小于 24 的目标可能适用五类例外：间距足够、同页有满足标准的等效控件、行内文本或尺寸受周围非目标文本行高约束、浏览器决定且作者未修改尺寸、必要或法定的呈现。间距例外须实测：以不足尺寸目标包围框中心画直径 24 CSS px 的圆，不得与其他目标或其他不足尺寸目标的圆相交。写明适用例外和验证证据。
- **原生手机和平板**：[iOS/iPadOS 按钮指南](https://developer.apple.com/design/human-interface-guidelines/buttons)默认取 **44×44 pt**；[Android](https://developer.android.com/guide/topics/ui/accessibility/apps#touch-targets)推荐 **48×48 dp**；[HarmonyOS 手机/平板/折叠屏](https://developer.huawei.com/consumer/cn/doc/design-guides/ux-guidelines-general-0000001760708152/)主要交互元素必须至少 **40×40 vp**、推荐 **48×48 vp**。其他设备与明确约定的更严格项目规范按相应目标执行。Flutter 是工具链，不是端型；以实际发布目标为准。
- 静态规格扫描只提示尺寸候选，无法看见运行时的扩展热区、间距与等效控件；没有目标端实测时记 **UNMEASURED**。已证实低于适用的强制要求、且不满足例外，才判 G08 失败。

## 6. Preview 阶段无障碍检查

Pre-Flight Check 中以下为硬性失败项(见 [`preview.md`](../commands/preview.md)):

- [ ] 任一文字对比度 < 4.5:1(正文)/ 3:1(大字)
- [ ] 装饰性动画无 `prefers-reduced-motion` 降级
- [ ] 暗色模式 token 缺失或对比度不达标
- [ ] `backdrop-filter` 无 `prefers-reduced-transparency` 降级
- [ ] 交互元素无 focus ring(`outline: none` 无替代)
- [ ] 目标端实际点击热区不满足本页 §5 的适用强制要求，且无符合条件的例外
- [ ] 图片缺 `alt`

## 7. WCAG 2.2 增量准则

> 以下为 WCAG 2.2 相对 2.1 的增量,评审与自查逐条核对;各条完整 Do/Don't 见 [`ux-rules.md`](./ux-rules.md) 对应 slug。

| 准则(slug)                     | 级别 | 一句话规则                                                                                                            |
| ------------------------------ | ---- | --------------------------------------------------------------------------------------------------------------------- |
| focus-not-obscured             | AA   | 粘性头部、横幅、浮层与聊天挂件不得完全遮挡键盘焦点元素,用 `scroll-padding` 偏移或允许关闭/移开持久浮层                   |
| focus-not-obscured-enhanced    | AAA  | 焦点组件的任何部分都不得被作者创建的内容遮挡(整个组件可见,而非仅部分)                                                    |
| focus-appearance               | AAA  | 焦点指示器面积至少 2 CSS px 周长且状态对比 ≥ 3:1——"焦点可见"本身不够,细且低对比的 outline 不合格                          |
| dragging-alternative           | AA   | 任何拖拽操作(排序/调大小/移动)必须提供单击指针替代(按钮/菜单/点选)并保留键盘操作                                          |
| target-size-minimum(24px)      | AA   | Web 指针目标 ≥ 24×24 CSS px，或经实测满足本页 §5 所列例外；原生单位不能混作 CSS px                                |
| consistent-help                | A    | 联系人工、自助帮助、自动帮助等重复出现的帮助入口在全站相对位置保持一致                                                    |
| redundant-entry                | A    | 同一流程内已提供的信息自动填充或允许选择,不强制重输(地址/账号等)                                                          |
| accessible-authentication      | AA   | 允许密码管理器与粘贴,提供通行密钥/OAuth 等非认知路径;禁粘贴且手抄 OTP 无替代即不达标                                      |
| auto-rotation-controls         | WAI  | 轮播等自动移动内容必须提供上一/下一与暂停/停止控件,聚焦/hover 或 reduced-motion 时停止自动前进                            |
| contextual-live-badge-updates  | WAI  | 徽章数量/状态变化以完整上下文短语播报(如"购物车 3 件"),不裸播数字,不设多个互相竞争的 live region                          |

## 8. 韧性文本与紧凑组件

> 核心思想:布局要活在"不可预测的内容"下——用户改名、调大系统字号、粘贴长 URL 时界面不破。本节只做索引,稳定 slug 与完整 Do/Don't 以 [`ux-rules.md`](./ux-rules.md) 第 6 节为唯一 canonical,不在两处双写。

| 规则 ID                       | 一句话规则                                |
| ----------------------------- | ----------------------------------------- |
| heading-line-balance          | 标题换行平衡是渐进增强                     |
| long-token-wrapping           | 长 token 必须可断行                        |
| chip-collection-reflow        | 紧凑标签集合先换行再缩短                   |
| cancellable-state-transitions | 动画可被打断且终态正确(已收录 ux-rules §6) |
| number-tabular                | 数据数字用等宽数字                         |

## 9. prefers-contrast: more(增强对比偏好)


**强制支持**(渐进增强:不支持该查询的浏览器自动跳过,无需额外降级路径)。用户开启"增强对比度"时,刚好压着 AA 下限的设计必须再加固:

```css
@media (prefers-contrast: more) {
  .glass-card {
    background: var(--color-bg-solid);            /* 近实底,撤半透明 */
    border: 1px solid var(--color-border-strong); /* 明确描边 */
  }
}
```

**强制规则**:

- 半透明表面(glass/rgba 底)切换为**近实底**,文字不再依赖底层内容
- 元素边界用**明确描边**补强(≥ 1px 实线,与相邻背景对比 ≥ 3:1),不靠阴影暗示边界
- 弱对比装饰(浅灰分割线/低透明水印图)提升一档或移除
- 与 prefers-reduced-motion(第 2 节)、prefers-reduced-transparency(第 4 节)构成**三信号闭环**:动效、透明度、对比度三个系统偏好各有强制降级路径,缺一即审计失败
- preview 仍维持双跑(默认 + reduced-motion;涉及玻璃再加 reduced-transparency),**不扩三跑**——本条只加规则层,由 design 评审与代码检查核对

## 10. 韧性降级阶梯(整层能力失效)


第 2-4 节与第 9 节管"用户偏好降级";本节管"能力不可用"——JS、媒体、WebGL、动效任一层失效时页面不得残缺。总判据:**第一屏必须有完整静态形态**,内容与主操作在零 JS、零媒体、零 WebGL、零动效下依然可达可用。

| 失效层             | 不合格形态               | 合格形态                                             |
| ------------------ | ------------------------ | ---------------------------------------------------- |
| JS 禁用/加载失败   | 内容空白、导航不可用     | 内容静态直出,`<noscript>` 兜底,核心链接原生跳转       |
| 媒体(图/视频)失败  | 布局塌陷、文字压在裂图上 | 固有尺寸占位防 CLS,`alt` 兜底,海报帧静态可读          |
| WebGL/Canvas 失败  | 黑屏/空白区块            | 降级为静态图或渐变,信息不依赖 3D/Canvas 才能呈现      |
| 动效不可用         | 信息只在动画终态出现     | 入场前内容已可见,动画只是增强(与 reduced-motion 同口径) |

### 逐词标题动画(split-text)规则

逐词/逐字入场是常用 hero 手段,拆词极易破坏可访问性,强制四条:

1. **保留未拆分的可访问名称**:拆分后的容器挂 `aria-label`(完整原文)或等宽隐藏原文——读屏听到的是完整标题,不是字母碎片
2. **装饰词 `aria-hidden`**:纯视觉的重复词/装饰字标隐藏,不进朗读树
3. **不拆语义行内标记**:`<em>`/`<strong>`/`<a>` 内部不拆词,链接与强调保持完整语义单元
4. **无 JS 时未拆分内容可见**:拆分由 JS 执行,JS 不在时标题就是原始文本;禁止 CSS 预先藏起原文等 JS 来拆——藏了不还即本节 JS 行不合格

## 与其他文档的关系

- 对比度的具体颜色规则在 [`color.md`](../dimensions/color.md) 第 6 节(增强)
- Touch 与 Accessibility 同为 CRITICAL,共同覆盖移动端可达性
- 动画降级与 [`dials.md`](./dials.md) MOTION_INTENSITY 联动
- 所有 CRITICAL 项不可被任何其他规则覆盖,见 [`rules-priority.md`](./rules-priority.md) 第 4 条
