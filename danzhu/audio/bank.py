"""独立 WAV 的离线清单。先校验整套，再向播放后端提交任何一个样本。"""
import os

from .synth import SFX_SEED, SR, shared_rng


DIRECTORY = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "sfx"))
# 不能从实际加载成功的集合反推应有数量。flight 已停用，但生成时仍须走过其配方。
NAMES = tuple("""
    peg0 peg1 peg2 peg3 peg4 peg5 wall0 wall1 div0 div1
    ratchet0 ratchet1 ratchet2 ratchet3 ratchet4 ratchet5 charge_full rail launch
    riser pocket bounce win0 win1 win2 win3 win4 win5 win6 lose click error
    coin ready cash top0 top1 bead0 bead1 bead2
""".split())


def load(*, pcm=False, cache_dir=None):
    """返回 {名字: 文件路径或 PCM} 和是否沿用上次的音效库。缺件时由调用方回退。"""
    import hashlib
    import json

    with open(os.path.join(DIRECTORY, "bank.sfx"), "rb") as f:
        raw = f.read()
    manifest = json.loads(raw)
    if (manifest["rate"] != SR or manifest["seed"] != SFX_SEED
            or tuple(manifest["files"]) != NAMES):
        raise ValueError("音效清单与配方不符")
    result = {}
    for name, digest in manifest["files"].items():
        path = os.path.join(DIRECTORY, name + ".wav")
        with open(path, "rb") as f:
            data = f.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("音效文件损坏: " + name)
        # 本项目 pcm_to_wav 固定输出 44 字节头，由打包前检查逐字节核对。
        result[name] = data[44:] if pcm else path

    # 旧版首次合成会消耗撞钉音色共用的随机流。Android 再次命中缓存时不消耗，
    # 桌面 PCM 每次都合成。只记录库指纹，不把 APK 里的 WAV 再复制一遍。
    cached = False
    if cache_dir is not None:
        marker = os.path.join(cache_dir, "bundled")
        fingerprint = hashlib.sha256(raw).digest()
        try:
            with open(marker, "rb") as f:
                cached = f.read() == fingerprint
        except OSError:
            pass
    if not cached:
        version, state, gaussian = manifest["rng"]
        shared_rng().setstate((version, tuple(state), gaussian))
        if cache_dir is not None:
            try:
                with open(marker, "wb") as f:
                    f.write(fingerprint)
            except OSError:
                pass  # 只读环境也能使用内置音效。
    return result, cached
