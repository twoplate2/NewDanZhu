# -*- coding: utf-8 -*-
"""p4a hook: 注入 AndroidManifest / 启动主题。

⚠️ 本文件是**正则改 manifest 文本**, 一个字符改错不会报错、只会静默不生效 ——
   改动前先看老工程 `DanZhu/android/p4a/hook.py`(函数体与这份逐行相同)与
   `DanZhu/android/BUILD_APK.md`。

干三件事:
  1) 主 activity 强制 `screenOrientation=fullSensor`(四方向随重力) + `resizeableActivity=true`。
     ⚠️ 与 spec 的 `orientation` / `android.manifest.orientation` 是**同一件事**, 这里是兜底:
        p4a 对多个 --orientation 可能写 `unspecified`。锁竖屏时代(sensorPortrait+targetSdk30)已结束。
  2) 给 application 换成 `@style/PlinkoTheme`, 只把启动窗口底色改成和 presplash 同一个 #0b1220。

  3) application声明appCategory=game，普通游戏与所有benchmark共享游戏身份。

⚠️ `android.presplash_color`(buildozer.spec) == `danzhu/config.py::VEIL_BG` ==
   本文件 styles.xml 里那个 `windowSplashScreenBackground` —— **三处必须同值**,
   `tests/fx_gates.py` 有门禁逐字比(改一处忘一处 = 一次启动里看到两种颜色)。

p4a hook 函数只接收一个参数 self(ToolchainCL 实例); before_apk_build 在
current_directory(dist.dist_dir) 块内执行, cwd 即 dist 目录。
"""
import os
import re

try:
    from pythonforandroid.logger import info
except Exception:
    info = print


def _find_manifest(self):
    candidates = [
        os.path.join('src', 'main', 'AndroidManifest.xml'),
        'AndroidManifest.xml',
    ]
    for c in candidates:
        if os.path.exists(c):
            return os.path.abspath(c)
    try:
        base = self.ctx.distribution.dist_dir
        for c in candidates:
            p = os.path.join(base, c)
            if os.path.exists(p):
                return p
    except Exception:
        pass
    return None


def _inject_manifest(self):
    """主 activity 强制 screenOrientation=fullSensor(四方向随重力) + resizeableActivity=true。
    targetSdk>=31 时 12L+ 大屏对"可 resize+全方向"的 app 给全屏窗口; 不给这两个声明
    会被塞 letterbox 兼容盒(app 改不了盒子宽高)。p4a 对多个 --orientation 可能写
    unspecified, 这里兜底强制改回。"""
    manifest = _find_manifest(self)
    if not manifest:
        info('[hook] AndroidManifest.xml 未找到, 跳过')
        return 0
    with open(manifest, 'r', encoding='utf-8') as f:
        xml = f.read()

    changed = 0
    m_act = re.search(r'<activity[^>]*org\.kivy\.android\.PythonActivity[^>]*?>', xml)
    if not m_act:
        info('[hook] PythonActivity 标签未找到, 跳过')
        return 0
    tag = m_act.group(0)

    # 1) screenOrientation=fullSensor
    m_orient = re.search(r'android:screenOrientation="[^"]*"', tag)
    if m_orient:
        if m_orient.group(0) != 'android:screenOrientation="fullSensor"':
            tag = tag.replace(m_orient.group(0), 'android:screenOrientation="fullSensor"')
            changed += 1
    else:
        close = tag.rfind("/>") if tag.endswith("/>") else tag.rfind(">")
        tag = tag[:close] + ' android:screenOrientation="fullSensor"' + tag[close:]
        changed += 1

    # 2) resizeableActivity=true(31+ 默认即 true, 显式写双保险)
    m_rs = re.search(r'android:resizeableActivity="[^"]*"', tag)
    if m_rs:
        if m_rs.group(0) != 'android:resizeableActivity="true"':
            tag = tag.replace(m_rs.group(0), 'android:resizeableActivity="true"')
            changed += 1
    else:
        close = tag.rfind("/>") if tag.endswith("/>") else tag.rfind(">")
        tag = tag[:close] + ' android:resizeableActivity="true"' + tag[close:]
        changed += 1

    if changed:
        xml = xml[:m_act.start()] + tag + xml[m_act.end():]
        with open(manifest, 'w', encoding='utf-8') as f:
            f.write(xml)
    info('[hook] fullSensor+resizeable 注入: changed=%d' % changed)
    return changed


def _inject_game_category(self):
    """同一APK的所有入口共用游戏分类，不依赖启动的是游戏还是benchmark。"""
    manifest = _find_manifest(self)
    if not manifest:
        info('[hook] AndroidManifest.xml not generated yet; game category pending')
        return 0
    with open(manifest, encoding='utf-8') as f:
        xml = f.read()
    match = re.search(r'<application\b[^>]*>', xml)
    if match is None:
        raise RuntimeError('application tag missing from AndroidManifest.xml')
    tag = match.group(0)
    old = re.search(r"android:appCategory\s*=\s*(['\"])[^'\"]*\1", tag)
    if old:
        updated = tag[:old.start()] + 'android:appCategory="game"' + tag[old.end():]
    else:
        updated = tag[:-1] + ' android:appCategory="game">'
    if updated == tag:
        return 0
    xml = xml[:match.start()] + updated + xml[match.end():]
    with open(manifest, 'w', encoding='utf-8') as f:
        f.write(xml)
    info('[hook] application appCategory=game')
    return 1


def _inject_theme(self):
    """把"应用启动窗口"的底色改成和 presplash 同一个 #0b1220。

    病根(真机录屏量出来的): 冷启动 0.15~0.22s 那一段, 应用窗口已经开了、presplash 还没画上去,
    屏幕上是**一片中性灰黑**(实测 #181314) —— 既不是 presplash 的底色, 也不是纯黑, 是系统那层
    starting window 的默认底色。它和后面的棋盘之间就是一个**突变**。Android 12+ 起这层由主题的
    `windowSplashScreenBackground` 决定; 本 app 用的是框架主题(p4a 默认), 没有自定义 style,
    所以这里补一个继承它的主题, **只改底色**。

    ⚠️ `parent` 必须和 p4a 原来那个一致(NoTitleBar), 否则会在别处改变行为;
    ⚠️ 图标**必须换成透明的**(`plinko_blank`)。不换的话这层会画**应用图标**(玩家先后两次报
       「打开 app 后有一个奇怪的图标」)。那个图标尺寸由平台定死(288dp), 跟我们那行字对不上,
       **没法**改成"标题" —— 只能让它什么都不画。"""
    res_dir = os.path.join('src', 'main', 'res', 'values')
    drw_dir = os.path.join('src', 'main', 'res', 'drawable')
    try:
        for d in (res_dir, drw_dir):
            if not os.path.isdir(d):
                os.makedirs(d)
        # 一张**全透明**的 1dp 方块 —— 拿它顶掉系统启动图上那个应用图标。
        with open(os.path.join(drw_dir, 'plinko_blank.xml'), 'w', encoding='utf-8') as f:
            f.write(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<shape xmlns:android="http://schemas.android.com/apk/res/android"\n'
                '    android:shape="rectangle">\n'
                '    <solid android:color="#00000000"/>\n'
                '    <size android:width="1dp" android:height="1dp"/>\n'
                '</shape>\n')
        styles = os.path.join(res_dir, 'styles.xml')
        with open(styles, 'w', encoding='utf-8') as f:
            f.write(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<resources>\n'
                '    <style name="PlinkoTheme" parent="@android:style/Theme.NoTitleBar">\n'
                '        <item name="android:windowSplashScreenBackground">#0b1220</item>\n'
                '        <item name="android:windowSplashScreenIconBackgroundColor">#0b1220</item>\n'
                '        <item name="android:windowSplashScreenAnimatedIcon">@drawable/plinko_blank</item>\n'
                '    </style>\n'
                '</resources>\n')
        info('[hook] 主题 res/values/styles.xml + 透明图标已写入')
    except Exception as e:
        info('[hook] 主题写入失败(跳过): %r' % (e,))
        return 0

    manifest = _find_manifest(self)
    if not manifest:
        return 0
    with open(manifest, 'r', encoding='utf-8') as f:
        xml = f.read()
    m_app = re.search(r'<application[^>]*?>', xml)
    if not m_app:
        info('[hook] <application> 标签未找到, 主题跳过')
        return 0
    tag = m_app.group(0)
    if 'android:theme="@style/PlinkoTheme"' in tag:
        return 0
    m_th = re.search(r'android:theme="[^"]*"', tag)
    if m_th:
        tag = tag.replace(m_th.group(0), 'android:theme="@style/PlinkoTheme"')
    else:
        tag = tag[:tag.rfind('>')] + ' android:theme="@style/PlinkoTheme">' + tag[tag.rfind('>') + 1:]
    xml = xml[:m_app.start()] + tag + xml[m_app.end():]
    with open(manifest, 'w', encoding='utf-8') as f:
        f.write(xml)
    info('[hook] application theme -> @style/PlinkoTheme')
    return 1


def before_apk_build(self):
    """gradle assemble 前: 注入 manifest(此时改才影响最终 APK)。
    ⚠️ 不再降 targetSdk —— 30 兼容模式是大屏 letterbox 盒的元凶, 保持 spec 的 33。"""
    info('[hook] before_apk_build 开始')
    _inject_manifest(self)
    _inject_game_category(self)
    _inject_theme(self)


def after_apk_build(self):
    """兜底(幂等): 万一 before 没跑到, 再试一次。"""
    info('[hook] after_apk_build 兜底')
    _inject_manifest(self)
    _inject_game_category(self)
    _inject_theme(self)


def before_apk_assemble(self):
    """Gradle 的 jniLibs.srcDir 为 libs，按本次构建的 ABI 生成测试库。"""
    import subprocess
    from pathlib import Path
    source = Path(__file__).resolve().with_name('hp.cpp')
    for arch in self.ctx.archs:
        out = Path('libs') / arch.arch / 'libdanzhu_hp.so'
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([arch.clang_exe, '--target=' + arch.target, '-std=c++17',
                        '-O3', '-fno-fast-math', '-ffp-contract=off', '-fno-exceptions', '-fno-rtti',
                        '-shared', '-fPIC', '-Wl,-z,defs', '-Wl,-z,max-page-size=16384',
                        str(source), '-lm', '-o', str(out)], check=True)
