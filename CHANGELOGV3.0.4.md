# V3.0.4 更新说明

2026 年 12 月 31 日 · [下载 Windows 安装包](https://github.com/SakikoTogawa0214/EVEM_CBG_SearchPlus/releases/download/v3.0.4/EVE_CBG_SearchPlus_v3.0.4_Setup.exe)

## 修复资产连续读取失败

V3.0.3 的 Windows 安装包漏掉了 Python 初始化 HTTPS 时需要的证书策略文件。列表和价格仍能读取，但新商品无法入库，已有商品会反复沿用旧资产。V3.0.4 补齐了文件，并在生成安装包前检查 TLS 初始化和证书加载。

- 扫描时通过 Playwright 的 `context.request` 读取静态资产，复用当前 Chrome 调试会话，保持 HTTPS 证书校验。
- 运行日志会显示 HTTP 状态码、证书、代理、连接、超时或数据解析错误。日志不记录原始请求头、响应正文和登录凭据。
- 资产读取失败时仍保留旧资产。没有可用资产的新商品会留待下次更新。

## 如何升级

1. 退出旧版，备份原安装目录中的 `eve_full_data.json`。
2. 运行 `EVE_CBG_SearchPlus_v3.0.4_Setup.exe`，选择原目录覆盖安装，无需先卸载。
3. 保持藏宝阁登录，重新点击“更新数据”。此前未入库的商品和沿用旧数据的资产会在再次扫到时刷新。

## 验证结果

67 项自动化测试全部通过。用新包中的模块连接 Chrome 调试会话，复测了此前读取失败的 8 个商品，均成功解析。另在独立构建目录中验证了缺少证书策略文件时自检会失败，恢复文件后自检通过。

安装包 SHA-256

```text
7e92c9a081e28cb8f3416df8f11386c47573c6bd73e77af1fbe7a15a714cc7a4
```
