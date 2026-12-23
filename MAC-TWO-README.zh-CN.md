# Turrit / Swiftgram 临时辅助包：GitHub Apple 工具链构建

本次只生成两个最小独立应用，主程序仅 return 0，不会自动扫描、删除或修复数据。
XCODE 命名的包采用 GitHub macOS、Apple clang 和 iPhoneOS SDK 构建。
LLVM18 命名的包采用 GitHub Ubuntu、LLVM/LLD 18 构建，属于并行对照版本，不使用 Xcode 或 Apple SDK。
两种版本均包含四种尺寸的普通 PNG 图标；以 manifest.json 的实际记录为准。

- TurritWidget-GH-XCODE-UNSIGNED.ipa：com.seastar.turrit.Widget；名称 Turrit Cleanup。
- SwiftgramWidget-GH-XCODE-UNSIGNED.ipa：app.swiftgram.ios.Widget；名称 Swiftgram Cleanup。

包内不包含签名证书、私钥、描述文件或手机信息。需要你在本地以有效证书和匹配描述文件正规签名。
保持 Bundle ID 不变，不要添加后缀。请确认系统实际完成安装；工具显示已提交安装请求不代表安装成功。
这是安装、删除临时 App 后再下载正版的实验流程；删除临时 App 可能清除对应扩展的本地数据。
无需打开这个临时应用。请先在 App 资源库或 iPhone 储存空间确认安装，再进行删除。

manifest.json 记录实际 Xcode、SDK、编译器、提交及校验和。
构建与静态检查不等于 iOS 27.0.1 实机验证；换用 Apple 工具链也不能保证排除签名、描述文件或系统安装状态问题。
方案参考 OrangeMagician/ios-app-conflict-fixer 的最小独立应用思路，此处未复制其 CLI。
