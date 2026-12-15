"""生成独立游戏音效。python tools/bake_sfx.py --check 只校验，不写入资源。"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from danzhu.audio import bank, synth  # noqa: E402


def generate(directory, check=False):
    def emit(filename, data):
        path = directory / filename
        if check:
            if path.read_bytes() != data:
                raise ValueError("音效需重新生成: " + str(path))
        else:
            path.write_bytes(data)

    if not check:
        directory.mkdir(exist_ok=True, parents=True)
    sounds = synth.bake_bank()
    del sounds["flight"]
    if tuple(sounds) != bank.NAMES:
        raise ValueError("请同步更新 bank.NAMES 与音效配方")
    hashes = {}
    for name, pcm in sounds.items():
        wav = synth.pcm_to_wav(pcm)
        hashes[name] = hashlib.sha256(wav).hexdigest()
        emit(name + ".wav", wav)
    index = dict(rate=synth.SR, seed=synth.SFX_SEED, files=hashes, rng=synth.shared_rng().getstate())
    emit("bank.sfx", (json.dumps(index, separators=(",", ":")) + "\n").encode("ascii"))
    print("OK:", len(sounds), "WAV,", sum(map(len, sounds.values())), "bytes PCM")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    generate(Path(bank.DIRECTORY), parser.parse_args().check)
