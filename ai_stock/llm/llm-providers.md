# LLM Provider Configuration

Configure the provider directly in Web settings or `.env`. Choose one model
with `LITELLM_MODEL` in `provider/model` format, and set its provider API key.
When the model is blank, DSA infers one from configured provider keys.
Web settings display the current runtime model even when no override is saved;
focus the field to enter an override, or leave it blank for automatic selection.
主模型未设置时，网页设置会显示当前运行模型；点击输入框可设置覆盖值，
留空则根据已配置的密钥自动选择。

| Provider | API key | Example model |
| --- | --- | --- |
| Anspire | `ANSPIRE_API_KEYS` | Set `ANSPIRE_LLM_MODEL` or use the default |
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek/deepseek-v4-flash` |
| Gemini | `GEMINI_API_KEY` | `gemini/gemini-3.1-pro-preview` |
| OpenAI | `OPENAI_API_KEY` | `openai/gpt-5.5` |

For Anspire, `ANSPIRE_LLM_ENABLED` enables its OpenAI-compatible gateway.
Without an explicit selection it is used when no OpenAI key is configured.
`ANSPIRE_LLM_BASE_URL` and
`ANSPIRE_LLM_MODEL` can override its defaults. The first Anspire key is used
for AI; the shared list remains available to news search.

Web settings show each provider's base URL and model as read-only values.
Use Enable to switch providers immediately; the selected provider must have an
API key. This saves its edited key, if any, without saving other pending edits.
The selection writes `LLM_ACTIVE_PROVIDER` and `LITELLM_MODEL` to `.env`.
Clear `LLM_ACTIVE_PROVIDER` to restore legacy automatic OpenAI/Anspire routing.
The selected primary model is shown for its provider; otherwise the provider's
default is shown. Custom model and endpoint overrides remain available in `.env`
and through Primary Model. The Anspire API key is shared with news search.
When other Anspire search keys exist, replace the first key before saving or
remove the remaining keys in Data sources.

网页设置中各服务商的地址和模型为只读；当前服务商显示所选主模型，其余显示
默认模型。仍可通过 `.env` 和主模型配置自定义模型和地址。Anspire API Key 与
新闻搜索共用；如果还有其他 Anspire 搜索密钥，请先替换第一个密钥，或在数据源
设置中移除其余密钥后再保存。
点击“启用”可立即切换服务商，所选服务商必须有 API Key；其已编辑的密钥会
一并保存，其他未保存的修改不受影响。切换会写入 `LLM_ACTIVE_PROVIDER` 和
`LITELLM_MODEL`；清空前者可恢复原有的 OpenAI/Anspire 自动路由。

`LLM_TEMPERATURE` controls sampling for all providers and defaults to `0.7`.
Some models require their own default or do not support temperature.
Agent requests use the same primary model as regular analysis. `VISION_MODEL`
selects a vision model.

The removed `GEMINI_TEMPERATURE` and `OPENAI_TEMPERATURE` settings are ignored
and left in `.env`. To retain a previous value, set `LLM_TEMPERATURE` to it.
所有服务商共用 `LLM_TEMPERATURE`，默认值为 `0.7`。已移除的
`GEMINI_TEMPERATURE` 和 `OPENAI_TEMPERATURE` 会被忽略，不会自动从 `.env`
删除；如需保留旧值，请将其设置为 `LLM_TEMPERATURE`。部分模型不支持温度设置。

New `analysis_history` rows record the model and temperature from the final
successful AI request used for the report. When temperature is omitted, its
value is NULL because the provider default is unknown. Existing rows remain NULL;
combined market reviews record the final successful request.
新的 `analysis_history` 记录保存生成报告时最后一次成功 AI 请求的模型和温度。
如果请求未指定温度，由于服务商默认值未知，该字段为 NULL。旧记录保持 NULL；
合并市场复盘记录最后一次成功请求。

New Ask replies also save and display the final successful AI request's model
and temperature. Earlier replies have no recorded values and remain unlabeled.
新的问股回复也会保存并显示最后一次成功 AI 请求的模型和温度；旧回复没有记录，
不会显示这些信息。

The removed `AGENT_LITELLM_MODEL` setting is ignored and is not deleted from
`.env`. To retain its model, set `LITELLM_MODEL` to that value; this changes
the primary model for both regular analysis and Agent workflows.
已移除的 `AGENT_LITELLM_MODEL` 配置会被忽略，不会自动从 `.env` 删除。如需
继续使用该模型，请将其设置为 `LITELLM_MODEL`，普通分析和 Agent 将使用同一模型。

AI model channels, channel connection tests, model discovery and capability
tests have been removed. Existing `LLM_CHANNELS` and `LLM_<NAME>_*` values are
ignored and are not deleted from `.env`. If you used them, configure the
appropriate direct API key, model and, for an OpenAI-compatible service,
`OPENAI_BASE_URL` before restarting. Notification channels are unaffected.

模型渠道、连接测试、模型发现及能力检测已移除。旧的 `LLM_CHANNELS` 和
`LLM_<NAME>_*` 配置会被忽略，不会自动从 `.env` 删除。请在重启前配置对应的
服务商密钥和模型；OpenAI 兼容服务还需配置 `OPENAI_BASE_URL`。通知渠道不受影响。

DSA does not switch models when a request fails; it reports the selected
model's error. Removed fallback and routing settings are ignored.

Keep credentials private and never commit real API keys. Provider models,
access, endpoints and pricing may change; verify them with your provider. See
the [starter configuration](../../.env.example) and
[LiteLLM provider documentation](https://docs.litellm.ai/docs/providers).
