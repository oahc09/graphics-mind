# M37 · 软阴影在 Three.js 中的实测

2026-12-29（北京时间），桌面 Chrome 通过 WebGL 2 完成一次原生 Three.js 场景对照。ADB 设备列表为空，**Android、iOS 和业务引擎仍未测**。本次结果只适用于下列场景与设备，不能据此推荐手机采样预算。

启动本地网页后，在站点根路径打开表中的原图地址。图片摘要见[资源映射](../../../web/assets.json)。

| 地面接收算法 | 每像素深度采样 | P50（ms） | P90 | P95 | P99 | 原图 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 硬阴影 | 1 | 0.710 | 6.825 | 9.635 | 13.310 | `/hard.png` |
| PCF | 固定半径 4 纹素，16 次 | 0.750 | 3.935 | 12.005 | 13.080 | `/pcf.png` |
| PCSS | 搜索 16 次，有遮挡再过滤 32 次 | 0.830 | 7.330 | 12.695 | 14.855 | `/pcss.png` |

逐图观察可以看到硬阴影边缘有阶梯，PCF 柔化了边缘。PCSS 在高格栅下形成较宽半影，贴地矮柱阴影较锐，格栅半影仍可见有限采样带来的条纹。这里没有对照积分真值，也没有验证运动稳定性。

## 条件和限制

- Dell Pro Tower Plus QBT1250，Windows 10.0.26300 x64，Chrome 159.0.8154.107 无头模式，Three.js 0.186.1，WebGL 2 经 ANGLE D3D11 调用 Intel(R) Graphics 0x7D67，驱动 32.0.101.8991。使用 WebGL 实际报告的适配器。DXGI `GetDesc` 对应设备报告专用显存 128 MiB，共享系统内存上限 109483704320 字节。两项均为容量，场景实际驻留峰值未测。
- 固定相机、1280 × 720、无 MSAA，19 个长方体投影到地面。每帧重新渲染 1024 × 1024 正交阴影贴图，按 RGBA8 与每像素 4 字节深度估算约 8 MiB，未计驱动开销与主画面。PCSS 采用方向光近似，根据线性深度差将半径限制在 1 至 18 纹素。
- 每种方法预热 18 帧，轮换顺序各测 120 帧。用 `performance.now()` 计入提交、阴影贴图、主画面和同步读取一个像素的总耗时。分位数采用向上取整的秩。计时受系统调度及回读影响，尾部波动明显，不能直接换算为游戏帧率或纯 GPU 时间。PNG 编码单独执行。
- [原始样本、场景与图像摘要](../../../evidence/acceptance/m37.json)记录本次测量。[场景](../../../integrations/soft-shadows/scene.mjs)摘要按 LF 换行计算。不同平台的图像与计时允许变化。场景与截图在本项目独立生成，不依赖外部美术资源。

## 复跑

这是可选实验，不影响 Python 工作区。需要 Node.js 20+ 与 Chrome，首次安装按锁文件获取依赖，缓存齐全时可给 `npm ci` 加 `--offline`。

```sh
cd integrations/soft-shadows
npm ci --ignore-scripts
npm run bench
```

[运行器](../../../integrations/soft-shadows/bench.mjs)只为测试页提供本地模块，结果写入 `runs/<UTC 时间>/`，保留上次记录。缺少可识别的硬件渲染器、WebGL 报错、样本数异常或对照图相同时终止。

Android 复跑入口尚未在真机验证。在已授权的单台测试机上打开 Chrome，并确认 `adb devices -l` 列出该机。以下 PowerShell 命令仅在本次运行期间转发调试端口。复核输出中的实际渲染器，并单独记录设备显存条件后再引用该设备的结论。

```powershell
$env:ANDROID_MODEL = adb shell getprop ro.product.model
$env:ANDROID_CDP_PORT = adb forward tcp:0 localabstract:chrome_devtools_remote
try {
    if (!$env:ANDROID_MODEL -or !$env:ANDROID_CDP_PORT) { throw 'Android device unavailable' }
    npm.cmd run bench
} finally {
    if ($env:ANDROID_CDP_PORT) { adb forward --remove "tcp:$env:ANDROID_CDP_PORT" }
    Remove-Item Env:ANDROID_MODEL, Env:ANDROID_CDP_PORT -ErrorAction SilentlyContinue
}
```
