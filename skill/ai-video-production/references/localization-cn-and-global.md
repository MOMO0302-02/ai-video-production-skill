# 全球本地化、节日截单、安全区与排版语速（视/图统一）

## 一、市场安全区与披露

| 市场 | 安全区与画幅 | 调性与披露 |
| :--- | :--- | :--- |
| **抖音/千川** | `9:16` 底 `22%`(`y<=1497`) 右 `16%` | 禁极限/医疗词；留 AIGC 元数据 |
| **小红书/淘宝** | `3:4` 底 `18%`；商详 `1:1`/`3:4` 留 `5–8%` | 反硬广；商详静音前 `2s` 看懂、`<=10` 字 |
| **欧美澳新** | `9:16` / Amazon `1:1` | `#ad`/FR `Publicité`/DE `Werbung`（首帧+带价尾卡均可见）；分 `en-US/GB/AU`；德法西俄 `+20–35%` |
| **东南亚 SEA** | `9:16` 顶 `>=0.14` 底 `22%` 右 `16%` | 无证禁 `Halal`；常夏零冬景；PH `Taglish`，ID/MS `+20–30%` |
| **日韩 JP/KR** | 克制数据重质感 | JP `PR`/`広告`+`です・ます調`；KR `광고`/`협찬`+`존댓말` |
| **中东/拉美** | `9:16` | AR **`RTL`**(`dir="rtl"`+`<bdi>`)；BR **`pt-BR`**+`#publi`(Pix/parcelamento)；`es-419/MX`(无息才 `sem juros`) |

## 二、截单、禁忌、制式与语速排版

- **截单与季节**：按发帖/上架日 `+7–21d` 核节点，过日清零圣诞装饰/标签/BGM；**AU/BR 12–2 月盛夏**、**SEA 常夏**禁雪景冬装；BR 情人节 `6/12`、UK 母亲节 `3` 月、ES/MX `1/6` 三王节。
- **地道禁忌（母片零烘焙字；离线不编造热梗）**：`en-US` `color/trash can` vs `en-GB` `colour/bin` vs `en-AU` `arvo`；`pt-BR` 禁 `pt-PT`(`telemóvel`)；`es-MX` 禁 `coger`/`vosotros`；
  `es-ES` 用本地俗名+`€` 符号（如 `≈ 4,90 €`，不用 `EUR`）；`fr-FR` 忌直译；JP/KR 守敬体。
- **制式与三轨独立**：**右舵 RHD**（UK/AU/NZ/JP/SG/MY/TH/ID/HK/IE/CY/MT），余 **LHD**；**仅 US 英制**，余全公制+单币种本地符号（`€/£/$`）；优先 USB-C；中东/SEA 禁左手递物/露鞋底/酒猪；禁裸国旗 Emoji。
  跨国独立定制 VO/排版/披露（自然流无披露/CTA）；`L1/L2/L3` 实证、`T1/T2/T3` 商标（写 `compatible with...` 禁 `#magsafe`/`#applewatch`/`#lego`）。
- **语速与渲染**：按 `0.85` 终剪核词数：EN/PT-BR/DE/FR **`<=145 WPM`**，ES `135–155`，ID/MS `120–140`，AR `110–135`，ZH `220–260 字/min`；VO `<=1.10x`（超长删冗余或扩 B-roll）；
  字幕 `<=2` 行，`x=470`(`<=868px`)，商详 `<=floor(width*0.88)`；`$0` HTML/CSS+Chromium+Pillow 渲多语（`AR` `dir="rtl"`+`<bdi>`、`TH >=1.35×`、`VI` NFC+`>=1.30×`），静图缺 Raqm+Chromium 返 `fail_closed_refuse`。
