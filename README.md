# rule-set

家庭网络使用的分流规则，支持 Shadowrocket、PassWall2 和 v2rayN（Xray）。

## OpenAI

在现有配置的 `[Rule]` 里加入以下一行，按需把 `PROXY` 换成你的策略组名称。

```ini
RULE-SET,https://raw.githubusercontent.com/scubers/rule-set/main/shadowrocket/openai.list,PROXY
```

放在通用 AI、代理、GEOIP 和 FINAL 之前。首页「全局路由」选择「配置」。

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

## v2rayN

### 完整 Shadowrocket General

在装有小火箭的 Mac 上运行 `uv run v2rayn/generate-general.py`。入口是 `shadowrocket/extended-home.conf`。生成器展开固定版本的 `lazy_group.conf` 和远程规则，读取小火箭的国家与 ASN 数据。结果写到 `v2rayn/generated/`。

- `general-xray.json` 导入 v2rayN 路由编辑器，使用 Xray 和 `IPIfNonMatch`。普通节点作为 Xray 默认出口，独立节点备注使用 `Claude Japan fixed` 和 `OpenAI US fixed`。其它手选组按 General 的首选项映射，也可通过 `--bindings` 提供策略名到 v2rayN 出口的 JSON。
- `general-dns.json` 是 v2rayN 的 `SimpleDNSItem` 设置片段。它包含直连系统 DNS、代理 DoH 和家庭 hosts。
- `general-report.json` 记录规则源版本、规则覆盖、出口绑定及兼容差异。按 User-Agent 或 URL 匹配的规则和应用层重写留在小火箭。Xray 的域名解析策略按方案生效，逐条 `no-resolve` 仍存在差异。

### 简版路由

[home-xray.json](v2rayn/home-xray.json) 可导入 v2rayN 7.24.4 的路由规则编辑器。它包含 Claude 专线、OpenAI、广告拦截、国内和内网直连，以及普通代理流量。OpenAI 沿用默认代理。若要与 Shadowrocket 的美国策略一致，可在导入后把 OpenAI 的出站改成自己的美国节点。

1. 先导入 Claude 日本固定节点，并将独立节点的备注设为 `Claude Japan fixed`。如果节点来自订阅，右键选「克隆所选」，再把克隆移到「移至订阅分组 → 所有」，最后给克隆改备注。直接改订阅节点的备注会在刷新时被还原，v2rayN 找不到备注就会回落到普通代理。节点参数变更时，更新独立副本并保持该备注唯一。
2. 在「设置 → 路由设置」新建方案，在规则编辑器里从文件导入 JSON，保持文件顺序，给该方案的 Xray 域名策略选 `IPOnDemand`。沿用客户端的 DNS 设置。
3. 选用 Xray 内核，设平时的普通代理节点为默认节点，再启用新方案。可通过客户端本地代理访问 `https://claude.ai/cdn-cgi/trace` 和 `https://www.cloudflare.com/cdn-cgi/trace`，比较 `ip`、`loc` 并核对直连域名。若 Xray 提示缺少分类，更新上文的 GeoSite 和 GeoIP 规则库。

Claude 或 OpenAI 的独立列表有改动时，同步更新对应的 v2rayN 规则。Claude 分类、登录验证域名或入站网段有改动时，一并核对 PassWall2 模板。
