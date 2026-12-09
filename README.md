# rule-set

家庭网络使用的分流规则，支持 Shadowrocket 和 PassWall2。

## 通用 AI（OpenAI、Gemini、Antigravity）

家庭版和外出版将两份清单交给同一个「通用 AI」策略组，首选 America。自定义配置可引用：

```ini
RULE-SET,https://raw.githubusercontent.com/scubers/rule-set/main/shadowrocket/openai.list,通用 AI
RULE-SET,https://raw.githubusercontent.com/scubers/rule-set/main/shadowrocket/google-ai.list,通用 AI
```

两条规则放在 Claude 专属规则之后、普通代理和兜底之前。Google 清单覆盖 Gemini 网页、AI Studio、开发者 API、Code Assist 和 Antigravity 的指定域名。PassWall2 模板在 `AI` 段保留社区 AI 分类，并补齐两份清单的域名和关键字，出口沿用路由器默认节点。

包含 ChatGPT、Codex、API、Sora 及登录验证域名。核心域名参考 [OpenAI 网络建议](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps)，动态 CDN 使用关键字规则，共享服务仅保留精确主机名。

## Claude

在现有配置的 `[Rule]` 里加入以下一行，按需把 `Claude-Japan` 换成你的策略组名称。

```ini
RULE-SET,https://raw.githubusercontent.com/scubers/rule-set/main/shadowrocket/claude.list,Claude-Japan
```

放在直连例外、广告拦截之后，通用 AI、代理、GEOIP 和 FINAL 之前。首页「全局路由」选择「配置」。

域名基于 v2fly 的 Anthropic 列表，并补充 Claude 使用的精确主机名。IP 段按 Anthropic 公布的 API 和 Console 入站范围整理，核对于 2026-11-18。 [v2fly Anthropic 规则](https://github.com/v2fly/domain-list-community/blob/6766d09f4a951f4f11d822891a9736606cd910ac/data/anthropic) · [上游 MIT 许可证](LICENSE.v2fly) · [Anthropic 官方 IP 列表](https://platform.claude.com/docs/zh-CN/api/ip-addresses)

## Shadowrocket 场景配置

先在 Shadowrocket 中保留名为 `lazy_group.conf` 的[底层配置](https://johnshall.github.io/Shadowrocket-ADBlock-Rules-Forever/lazy_group.conf)，再导入两份扩展配置。两份都直接引用 `lazy_group.conf`，共用 DNS、Claude、OpenAI 和普通流量规则。

| 场景 | 配置 | 家庭网络 |
|---|---|---|
| 家庭 Wi‑Fi | [extended-home.conf](shadowrocket/extended-home.conf) | `jr-router.com` 和 `jr-nas.com` 直连 |
| 默认、蜂窝 | [extended-outside.conf](shadowrocket/extended-outside.conf) | `jr-router.com`、`jr-nas.com` 和 `192.168.18.0/24` 通过 `WIREGUARD-HOME` |

在「首页 → 全局路由 → 场景设置」将家庭 Wi‑Fi 绑定家庭版，将默认场景和已有的蜂窝场景绑定外出版。保存后将全局路由选为「场景」。外出版的 `WIREGUARD-HOME` 匹配名称以 `WG-` 开头的节点（大小写均可）。关闭小火箭的 iCloud 自动同步后，每台设备只给自己的回家节点使用该前缀，并保留本机的 WireGuard 私钥和隧道地址。若本机有多个匹配项，在组内手选其一。新增设备沿用同一份外出版。

共用配置只改 `extended-home.conf`，然后在仓库根目录运行 `python3 shadowrocket/generate-outside.py` 更新外出版。用 `python3 shadowrocket/generate-outside.py --check` 检查两份是否同步。维护外出专用的回家规则和旁路设置时，在生成器中修改。更新底层配置后，核对它的 `skip-proxy` 和 `tun-excluded-routes` 是否有变化。

## PassWall2

[shunt.uci](passwall2/shunt.uci) 记录 Xray 分流规则、顺序和出口绑定。按文件顺序在 LuCI 建立或核对分流规则，再配置 `rulenode`。两个 `REPLACE_*` 对应自己的默认节点和 Claude 固定日本节点。用自用域名替换 `direct.example.invalid`，并补齐自己需要的代理例外。

将 PassWall2 的全局节点选为 `rulenode`。规则库使用 [GeoSite](https://github.com/Loyalsoldier/v2ray-rules-dat) 和 [GeoIP](https://github.com/Loyalsoldier/geoip)。启用前核对两条节点绑定和规则顺序。此文件只含分流段，直接覆盖 `/etc/config/passwall2` 会丢失订阅、节点、DNS 和访问控制设置。

Claude 分类、登录验证域名或入站网段有改动时，一并核对 PassWall2 模板。
