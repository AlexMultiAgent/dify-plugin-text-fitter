# 10 万字长文塞不进上下文？用 Text Fitter 裁到刚刚好

> 微信公众号推广文章 · 中文主稿
>
> 备选标题：
> 1. Text Fitter｜把长文本，裁到刚刚好
> 2. Context 要溢出？让 Text Fitter 把长文本裁到刚刚好
> 3. Text Fitter：给 Dify 工作流加一道上下文防线

**摘要**：Context 一满，工作流就断。Text Fitter 在文本进入 LLM 之前，完成一次本地、可解释、零依赖的裁剪。

---

TEXT FITTER · v0.0.5 · DIFY TOOL PLUGIN

# 把长文本，裁到刚刚好

**Context 一满，工作流就断。**
在文本进入 LLM 之前，先完成一次本地、可解释的裁剪。

`#Dify 插件` `#本地运行` `#零依赖` `#抽取式裁剪`

---

## 00 / 问题

本地部署或资源受限的 LLM，实际可用上下文往往小于官方规格：

- 显存限制
- 并发需求
- `--max-model-len` 等服务参数

文档解析、网页抓取、长对话，一旦超限，下游 LLM 直接报错。

## 01 / 解法

**Text Fitter** 是 Dify 工作流里的前置裁剪节点：**Smart Trim**。

- 未超限 → 原文透传，一个字符都不改
- 超限 → 抽取得分最高的句子，输出严格 ≤ `max_chars`

全部处理在本地内存完成：**不需要 API Key，不发起网络请求，仅使用 Python 标准库。**

## 02 / 原理

```text
INPUT
  └─ Sentence Split ── 中 / 日 / 英标点 · 缩写保护
     └─ Score ── 0.3 × Position + 0.5 × TF-IDF + 0.2 × Length
        └─ Select ── MMR (λ = 0.7) | Greedy
           └─ Reorder ── 按原文顺序重排
              └─ OUTPUT ── len ≤ max_chars
```

三件事，让它不只是“截断”：

- **定位而非改写**：按偏移量切分句子，标点、空白、换行原样保留。
- **相关性 × 多样性**：MMR 默认 `λ = 0.7`，减少重复表达；`greedy` 模式适合超大文档。
- **永远守住契约**：即使没有完整句子能放下，也会在句子或词边界安全回退，输出不超过 `max_chars`。

参数只有四个：

```text
text        待处理文本
max_chars   字符阈值，默认 30000
method      mmr（默认）| greedy
mmr_lambda  相关性与多样性的权重，默认 0.7
```

## 03 / 可观测

裁剪后不只是返回一段文本，还给出完整处理元数据：

| 输出 | 说明 |
| --- | --- |
| `text` | 处理后的文本 |
| `original_char_count` | 原始字符数 |
| `processed_char_count` | 输出字符数 |
| `was_trimmed` | 是否发生裁剪 |
| `compression_ratio` | 压缩比，未裁剪时为 1.0 |
| `algorithm` | 实际使用的算法路径 |

`algorithm` 会明确记录实际路径：

```text
passthrough · greedy · mmr · mmr_prefilter
boundary_truncation · error_truncation
```

## 04 / 工程质感

- **60 项单元测试 + 96% 语句覆盖率**，CI 覆盖率门禁 ≥ 80%
- **Atheris 模糊测试** · 守住“输出永不超限”契约
- **CodeQL 静态分析** + 依赖审计
- **OpenSSF Best Practices · Silver**
- 每个 Release 包均由 **Sigstore 无密钥签名**与构建来源证明
- MMR 位掩码优化：2000 句中文文档从 13–28 秒降至约 1–2 秒
- MIT License · 要求 Dify 1.14.0+

### 什么是 OpenSSF Best Practices Silver？

OpenSSF（Open Source Security Foundation）维护的开源项目实践基线，覆盖漏洞披露、许可证、测试、CI 与静态分析、发布流程、治理文档等维度。Silver 是高于 Passing 的等级；Text Fitter 的每一项结论都能在仓库里找到对应证据（`SECURITY.md`、测试、CI、发布说明、`.bestpractices.json`）。

> 它是基于证据的自评徽章，不是第三方安全审计。真正的“无密钥签名 + 构建来源证明”由每个 Release 的 Sigstore attestation 提供。

## 05 / 开始使用

1. 打开 Dify → **插件** → **市场**，搜索 **Text Fitter** 安装；也可以从 GitHub Releases 下载 `.difypkg` 手动上传。
2. 在 Workflow / Chatflow 中添加 **Smart Trim** 节点，把上游长文本接入 `text`。
3. 设置 `max_chars`（默认 `30000`），把节点的 `text` 输出接到下游 LLM。

> 字符不是 token。请按你的模型分词器换算，并预留约 20% 上下文给提示词和输出。

## 06 / 边界

它不是 LLM 摘要器的替代品。Text Fitter 只做抽取，不合并、不改写。

- **适合**：报告、论文、合同、对话记录；中度压缩。
- **不适合**：小说与创意文本；极限压缩；需要综合改写的场景。

---

## LINKS

- GitHub：<https://github.com/AlexMultiAgent/dify-plugin-text-fitter>
- Issues：<https://github.com/AlexMultiAgent/dify-plugin-text-fitter/issues>
- 安装：Dify Marketplace 搜索 **Text Fitter**

验证发布包：

```bash
gh attestation verify text_fitter-0.0.5.difypkg \
  --repo AlexMultiAgent/dify-plugin-text-fitter
```

**TEXT FITTER 0.0.5 · LOCAL FIRST · MIT**
