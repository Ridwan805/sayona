"""Install the verified whisper.cpp English model beside Sayona. No audio is captured."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

_BASE = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RUNTIME = _BASE / ".voice-runtime"
if not RUNTIME.is_dir():
    _src_runtime = Path(__file__).resolve().parent / ".voice-runtime"
    if _src_runtime.is_dir():
        RUNTIME = _src_runtime
MODEL = RUNTIME / "ggml-base.en.bin"
DIGEST = "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002"


def download():
    RUNTIME.mkdir(exist_ok=True)
    if MODEL.is_file() and sha256(MODEL.read_bytes()).hexdigest() == DIGEST:
        return
    url = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + MODEL.name
    with tempfile.TemporaryDirectory(dir=RUNTIME) as folder:
        path = Path(folder) / MODEL.name
        digest = sha256()
        with urlopen(url, timeout=90) as response, path.open("wb") as output:
            while block := response.read(1024 * 1024):
                digest.update(block)
                output.write(block)
        if digest.hexdigest() != DIGEST:
            raise ValueError("The downloaded voice model did not pass verification.")
        path.replace(MODEL)


if __name__ == "__main__":
    download()
    print("Verified offline speech model", MODEL)
