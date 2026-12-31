# ![CopperToys](docs/images/logo-horizontal.svg)

**让嘉立创 EDA 专业版可编程。**

用 Python、命令行或 AI 编程助手处理 EasyEDA Pro 的 `.eprj3` 工程。从原理图上的一个引脚追踪到 PCB 焊盘，预览布局改动，投板前再核对导出的 Gerber 和钻孔文件。

[English](README.md) · [官网](https://coppertoys.chihosin.ink/zh-cn/) · [一键安装](#一键安装) · [快速上手](#快速上手) · [配置助手](https://coppertoys.chihosin.ink/zh-cn/docs/agent/) · [文档](https://coppertoys.chihosin.ink/zh-cn/docs/)

![Simcom A7680C Shield 四层 LTE 扩展板，板上有 A7680C 模组、USB-C 接口、SIM 卡座、天线和 Arduino 加长排母](docs/images/a7680c-shield-hero.png)

[**Simcom A7680C Shield**](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/) · [布线与铺铜](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#routing-around-the-antenna) · [射频与 USB](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#rf-feed-and-usb) · [热分析](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#where-does-the-heat-go)

## 如何用在自己的工程上？

[读取已保存的工程](https://coppertoys.chihosin.ink/zh-cn/docs/project/)，无需启动编辑器。还没有工程？可以先[生成 Orbit 双层测试板](#快速上手)。

| 要解决的问题 | 从哪里开始 |
| --- | --- |
| 这个信号接到了哪里？ | [逐页核对原理图引脚与 PCB 焊盘](https://coppertoys.chihosin.ink/zh-cn/docs/schematics/#match-a-net-to-its-pads)，再检查铜层是否连通。 |
| 改布局会影响哪些约束？ | [复用设计规则](examples/README.md#reuse-layout-rules-before-placement)，锁定连接器和安装孔，再[预览改动](https://coppertoys.chihosin.ink/zh-cn/docs/design/#preview-a-candidate)。 |
| 布线有哪些地方值得复查？ | [生成分层图并检查走线夹角](https://coppertoys.chihosin.ink/zh-cn/docs/inspection/)。用[射频或热仿真](https://coppertoys.chihosin.ink/zh-cn/docs/simulation/)比较方案。 |
| 交给工厂的文件和设计一致吗？ | [核对 Gerber 和钻孔文件](https://coppertoys.chihosin.ink/zh-cn/docs/fabrication/)，再检查[装配表](docs/Assembly.md)和 [3D 模型](https://coppertoys.chihosin.ink/zh-cn/docs/fabrication/#3d-preview)。 |

## 一键安装

以下说明适用于 [v0.7.0](https://github.com/chihosin/coppertoys/releases/tag/v0.7.0)。如需从源码安装，请参阅[本地安装指南](docs/GettingStarted.md#local-installation)。

安装程序将独立的 Python 3.12 环境、SDK、Cruncher、KiTherm 和 openEMS 适配器安装到用户目录下的 `~/.local`。

[Stable / Main / Nightly](https://coppertoys.chihosin.ink/zh-cn/docs/start/#updates) · `coppertoys upgrade --channel main` · `coppertoys upgrade --channel nightly` · `coppertoys upgrade --channel stable`

**Linux 和 macOS**

```sh
curl -fsSL https://coppertoys.chihosin.ink/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
coppertoys doctor --install
```

**Windows x64 · PowerShell 5.1 或 7**

```powershell
irm https://coppertoys.chihosin.ink/install.ps1 | iex
coppertoys doctor --install
```

要在后续终端会话中使用这些命令，请按[安装指南](https://coppertoys.chihosin.ink/zh-cn/docs/start/#managed-installation)设置用户 PATH。

- **使用 AI 助手** · 运行 `coppertoys skill install`，然后在 Codex 或其他支持 `~/.agents/skills` 的助手中新开会话。
- **使用专业版或射频仿真** · [配置客户端和求解器](https://coppertoys.chihosin.ink/zh-cn/docs/start/#managed-installation)后，运行 `coppertoys doctor --all` 检查。Windows 需先单独安装这两个原生工具。
- **热分析** · 安装脚本包含 KiTherm 求解依赖。Linux ARM64 目前只支持模型转换，暂不支持网格求解。

## 快速上手

生成 **Orbit** 双层测试板，无需安装嘉立创 EDA 专业版。

如果已从源码安装并激活虚拟环境，在仓库根目录的 Bash 中设置 `OUT="$(mktemp -d)"`，再运行 `python examples/orbit.py "$OUT/orbit"`。使用一键安装的用户可按下方命令下载示例。

**Linux 和 macOS**

```sh
OUT="$(mktemp -d)"
curl -fsSL https://raw.githubusercontent.com/chihosin/coppertoys/v0.7.0/examples/orbit.py -o "$OUT/orbit.py"
coppertoys python "$OUT/orbit.py" "$OUT/orbit"
echo "$OUT/orbit"
```

**Windows PowerShell**

```powershell
$OUT = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $OUT | Out-Null
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/chihosin/coppertoys/v0.7.0/examples/orbit.py -OutFile "$OUT\orbit.py"
coppertoys python "$OUT\orbit.py" "$OUT\orbit"
Write-Output "$OUT\orbit"
```

打开终端最后输出的目录，用浏览器查看 **board.svg**（板面）和 **copper.svg**（铜层）。脚本会检查 73 个焊盘、152 段走线和 33 个过孔。正常情况下，短路、网络断开和悬空线端的数量都应为 0。

接下来可以[生成交互式 3D 预览、导出生产文件并运行热仿真](https://coppertoys.chihosin.ink/zh-cn/examples/orbit/)。已有自己的工程？可以直接[离线检查已保存的 PCB](https://coppertoys.chihosin.ink/zh-cn/docs/project/)。

## 一条网络，三种查询方式

哪些焊盘接到了 USB 的 D+ 信号？先在 Bash 中[设置工程路径和 Board UUID](https://coppertoys.chihosin.ink/zh-cn/docs/project/)，再把下面的 `USB_DP` 换成工程中的实际网络名。

### 命令行

查看 [CLI](https://coppertoys.chihosin.ink/zh-cn/docs/reference/#command-line) 返回的 `pins` 列表。每条记录都包含位号、引脚、焊盘和源文件位置。

```sh
export NET="USB_DP"
coppertoys native-index --path "$MANIFEST" --board "$BOARD" --net "$NET"
```

### Python

在同一终端中用 [Python SDK](https://coppertoys.chihosin.ink/zh-cn/docs/reference/#python-sdk) 读取相同的记录，逐行打印位号、引脚和焊盘。

```python
from os import environ
from coppertoys import Project

project = Project.read(environ["MANIFEST"])
pcb = project.board(environ["BOARD"]).pcb
for pin in pcb.connections(environ["NET"])["pins"]:
    print(pin["ref"], pin["pin"], pin["pad"])
```

### 配合 AI 编程助手使用

Python SDK 内置了说明设计和验证步骤的 [Skill](src/py/coppertoys/skills/coppertoys/SKILL.md)。[配置好编程助手](https://coppertoys.chihosin.ink/zh-cn/docs/agent/)后，可以先试一次只读检查。

> 这块板的 USB D+ 接到了哪些焊盘？请列出位号、引脚、焊盘，以及对应的源文件和行号。说明如何核对铜层是否连通。不要修改工程。

遇到工具缺失、操作不便或报错时，助手可以[起草反馈](https://coppertoys.chihosin.ink/zh-cn/docs/agent/#report-a-problem)。你可以先查看标题和正文，再选择公开提交到 GitHub、修改或跳过。

## 从工程到生产文件

1. **确认版本。** 离线工具读取上次保存的整个工程目录。用 `coppertoys native-index` 记录目录摘要，选定目标 Board 和 PCB。
2. **预览修改。** 用 [Python SDK](https://coppertoys.chihosin.ink/zh-cn/docs/reference/#python-sdk) 查询器件、网络和规则，逐项检查拟议改动。原件保持不变。
3. **在副本上验证。** 在嘉立创 EDA 专业版中使用全新的 **HALF_OFFLINE** 副本。重铺铜、保存并重新打开后，运行设计规则检查（DRC），再独立检查实际铜层。
4. **核对交付物。** 用 [Cruncher](packages/coppertoys_cruncher/README.md) 的 `ctc` 命令生成图纸和生产文件，核对图层顺序、孔位及装配版本。

原理图定义哪些引脚应该相连。铜层检查回答它们在板上是否真的连通。投板前还要[核对各项检查覆盖的范围](https://coppertoys.chihosin.ink/zh-cn/docs/verification/)和工厂要求。

## 布线与铺铜

Simcom A7680C Shield 是一块四层 LTE 扩展板。设计从两张原理图和既定的机械约束开始，用 CopperToys 完成器件布局、41 个网络的布线和重新铺铜后的连通性检查。

左图是顶层，黄色为射频馈线。右图从板底观察，蓝色为 USB 差分对。两图中橙色的大片铜区分别承担 VBAT 和 5 V 供电。

![Simcom A7680C Shield 顶层和底层铜箔分布，展示天线净空区、射频馈线、USB 差分对和电源铺铜](docs/images/a7680c-shield-routing.png)

STATUS 网络上有一处 45° 分支通过了编辑器的 DRC。CopperToys 检查走线中心线的夹角时发现了它。[查看这处锐角的修正前后对比](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#a-junction-that-passed-drc)。

## 射频与 USB

沿着图中亮线，可以从模组的射频引脚一路找到匹配网络。实验性的 [openEMS 适配器](packages/coppertoys_openems/README.md)读取已保存的铜箔和叠层数据，展示不同频率下的电场分布。

![Simcom A7680C Shield 顶层铜箔上方 0.4 mm 的电场分布，900 MHz、1.8 GHz 和 2.6 GHz 共用同一相对色标](docs/images/a7680c-shield-field.png)

本次仿真将天线焊盘留空。[查看射频馈线与 USB 四端口结果](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#rf-feed-and-usb)，或用[参考传输线示例](packages/coppertoys_openems/README.md#try-a-reference-line)在本地试跑。

## 热分析

**如果只能先测一个点，温度探头该放在哪里？** 在环境温度为 25 °C、总发热功率同为 3 W 的持续发射工况下，[KiTherm 仿真](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#where-does-the-heat-go)显示，供电方式会改变热点的位置。

- 通过排母输入 5 V 时，稳压器 **U1** 最热，预计达到 **124.3 °C**。
- 通过 USB-C 供电时，二极管 **D10** 最热，预计达到 **98.9 °C**。

![相同温标下两种供电方式的仿真温度分布，热点从天线附近的稳压器移至 USB-C 附近的输入二极管](docs/images/a7680c-shield-thermal.png)

这些数值是稳态仿真预测的器件封装温度，不能直接当作芯片结温或实测结果。可以[查看模型假设](https://coppertoys.chihosin.ink/zh-cn/examples/a7680c/#where-does-the-heat-go)，也可以[在本地运行 Orbit 热仿真示例](https://coppertoys.chihosin.ink/zh-cn/examples/orbit/#which-part-gets-hottest)。

## 工具与许可证

CopperToys 是独立项目。原创内容 © 2026 Chiho Sin。涉及第三方代码和资源的文件及其许可见[第三方声明](THIRD_PARTY_NOTICES.md)。

[Python SDK](https://coppertoys.chihosin.ink/zh-cn/docs/reference/#python-sdk)和[Cruncher 命令行工具](packages/coppertoys_cruncher/README.md)采用 [MIT 许可证](LICENSE)。[openEMS 适配器](packages/coppertoys_openems/README.md)也采用 MIT 许可证，仿真需要单独安装求解器。可选的[热分析包 coppertoys-kitherm](packages/coppertoys_kitherm/NOTICE.md) 内置 KiTherm，采用 GPL-3.0-or-later 许可证。嘉立创 EDA 专业版需单独安装。

[示例](https://coppertoys.chihosin.ink/zh-cn/examples/) · [参与贡献](CONTRIBUTING.md) · [反馈问题](https://github.com/chihosin/coppertoys/issues/new/choose) · [安全政策](SECURITY.md) · [更新日志](CHANGELOG.md) · [第三方声明](THIRD_PARTY_NOTICES.md)
