# Egern / Surge 冲突辅助包（未签名、实验性）

这是根据诊断日志中的两个标识生成的最小独立应用，不包含 Egern 或 Surge 的代码：
- EgernWidget-UNSIGNED.ipa：com.bytecrossing.Egern.EgernWidget
- SurgeWidget-UNSIGNED.ipa：com.nssurge.inc.surge-ios.we

程序只有返回零的 main 函数，不需要打开，不会自动删除、扫描或修复任何数据。
构建参考 https://github.com/OrangeMagician/ios-app-conflict-fixer 的最小辅助应用方案；
本目录的构建脚本为独立实现，未复制该项目 CLI。

## 当前状态与限制
- IPA 未签名，不可直接安装。必须使用你自己的有效证书及匹配的描述文件进行正规签名。
- 描述文件必须覆盖手机 UDID、签名证书，以及对应的精确 Bundle ID。仅“有证书”并不保证能够安装。
- 不要让签名工具自动更换 Bundle ID。签名后的 application-identifier 也必须匹配描述文件。
- 不要导入 LiveContainer 作为容器内应用；此方案需要系统安装服务直接登记上述标识。
- 最小系统版本为 iOS 18.0；你的 iOS 27.0.1 尚无实机验证。
- 上游手工流程的成功报告仅在一台 iPhone 12 Pro Max / iOS 18.5 上，不是本构建的验证。
- 安装、卸载这类辅助应用可能删除对应扩展的本地数据，需要重新导入配置或登录。
- 构建成功、辅助应用安装成功、辅助应用卸载成功，均不等于原 App 已修复。
- 最终须从 App Store 安装正版，并打开检查。VPN、通知及配置需另行验证。

## 使用前
先在本地核对描述文件，不要将证书、私钥、证书密码、UDID 或原始诊断日志提交至 GitHub。
如果系统里已经存在同标识的正常独立应用，不要安装辅助包。
保留未修改的签名资料和数据备份。
这两个 IPA 不包含 embedded.mobileprovision，也不包含开发者私钥或证书。

## 构建
在装有 Xcode 的 Mac 上运行 python3 build_unsigned.py。
GitHub Actions 工作流只编译、检查并上传未签名产物；不使用签名 secrets，不连接手机。
dist/manifest.json 记录构建提交、标识、文件大小及校验结果，SHA256SUMS.txt 记录校验和。

## Windows
Windows 可执行后续正规签名与 ideviceinstaller 安装、卸载，但本工程不自动执行这些步骤。
先核对签名资料覆盖范围，再按实际安装结果决定后续操作；不要盲目批量卸载。

## 验证边界
构建任务只检查 arm64 可执行文件、IPA 结构、精确 Bundle ID 和无签名材料；不验证手机是否接受安装。

## Linux 备用构建
由于 GitHub macOS 编译机持续未分配，当前工作流改用 Ubuntu 官方 LLVM/LLD 18 包交叉编译同一行 C 源码。该方案不使用 Xcode 或 Apple SDK；链接描述仅记录手机系统自带 libSystem 的名称，不包含其实现或任何第三方 App 代码。
生成的 IPA 会检查 ARM64 Mach-O、iOS 平台、18.0 最低系统、LC_MAIN 入口、两条返回指令、系统动态链接器、唯一 libSystem 依赖、无签名、精确 Bundle ID 和 ZIP 完整性。这些静态检查不能代替实机签名、安装和原 App 重装验证。
保留 build_unsigned.py 供有 Xcode 的 Mac 对照构建；当前产物 manifest 标明 Linux LLVM/LLD 来源。
